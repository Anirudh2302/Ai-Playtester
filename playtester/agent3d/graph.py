"""The 3D playtesting agent: the same decide -> act -> assess -> reflect loop as the 2D agent, over the protocol.

Each decision, the scheduler (planner.py) offers a short menu of concrete tests: targeted QA probes at points of
interest, or exploring from a place. The vision model picks one. Rule oracles watch every step; the vision model adds
visual findings.
"""
from __future__ import annotations

import json
import math
import random
import time
from collections import deque
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from langgraph.graph import END, StateGraph
from PIL import Image

from ..agent.graph import AgentState
from ..agent.memory import BugMemory
from ..config import RunConfig
from ..env.base import Observation
from ..oracles.rules import Finding
from ..oracles.rules3d import OracleSuite3D
from . import prompts
from .navigation import Coverage3D, FrontierExplorer, RandomPolicy3D
from .planner import Option, build_menu, describe, read_choice
from .probes import PLACEABLE, PROBES3D, REACH, Walk, spots_for

# words that mean the model is reading the HUD rather than seeing a rendering bug (rule oracles own game logic)
HUD_WORDS = ("hud", " ui ", "counter", "coins 0", "score", "coin count")

# words that describe the painted-over middle of the picture, not the game
MASK_WORDS = ("grey", "gray", "placeholder", "mask", "center", "centre", "central", "middle", "blur", "smear")

# How a tester makes sure "stuck" is true: walk each way for long enough to get clear, turn, and try again.
ESCAPE = (["back"] * 3 + ["left"] * 3 + ["right"] * 3 + ["forward"] * 3 + ["turn_right"]) * 2
JUMPS = ["forward_jump", "forward", "turn_right"] * 8      # tried only when walking has failed
ESCAPED = 1.5      # metres from where it seemed stuck
WAYS_OUT = ["left", "right", "back"] * 2       # tried when the player cannot step back from what stopped a walk
STILL = 0.1        # metres: a step that moved the player less than this was blocked
THROWN = 3.0       # metres over the ground in one step: launched, respawned or teleported
FALL_STEPS = 40        # extra steps when replaying a fall
SPREAD_EVERY = 100     # steps the explorer_spread baseline spends at each start point


@dataclass
class Runtime3D:
    cfg: RunConfig
    env: Any
    llm: Any = None
    oracles: OracleSuite3D = field(default_factory=OracleSuite3D)
    coverage: Coverage3D = field(default_factory=Coverage3D)
    bugs: BugMemory = field(default_factory=BugMemory)
    explorer: Any = None
    obs: Observation | None = None
    replay: dict[str, Any] = field(default_factory=lambda: {"checkpoint": None, "actions": []})
    frames: deque = field(default_factory=lambda: deque(maxlen=45))
    clips: dict[str, list[Image.Image]] = field(default_factory=dict)
    bug_times: dict[str, float] = field(default_factory=dict)
    levels_completed: int = 0
    survey: dict[str, list[str]] = field(default_factory=dict)       # place -> probes the model thinks fit there
    survey_log: list[dict] = field(default_factory=list)
    best: dict[str, str] = field(default_factory=dict)              # probe -> the place the model says suits it best
    areas: dict[str, str] = field(default_factory=dict)             # place -> the zone it is in
    dismissed: list[dict] = field(default_factory=list)             # "stuck" findings the player then walked out of
    escaping: bool = False
    extra_steps: int = 0                                            # steps spent checking those
    resets: int = 0
    out_steps: int = 0
    t0: float = field(default_factory=time.time)

    def reset(self, checkpoint: str | None = None) -> None:
        self.out_steps = 0
        self.resets += 1
        self.obs = self.env.reset(checkpoint=checkpoint)
        self.replay = {"checkpoint": checkpoint, "actions": []}
        self.oracles.reset()
        if hasattr(self.explorer, "target"):
            self.explorer.target = None      # it was heading somewhere from the old place

    def env_step(self, action: str) -> list[Finding]:
        self.obs = self.env.step(action)
        self.replay["actions"].append(action)
        s = self.obs.state
        if "x" in s:
            self.coverage.add(float(s["x"]), float(s.get("z", 0)), action)
        if self.obs.frame is not None:
            small = self.obs.frame.copy()
            small.thumbnail((528, 528))
            self.frames.append(small)
        new = []
        for f in self.oracles.check(self.obs.step, action, s):
            replay = {"checkpoint": self.replay["checkpoint"], "actions": list(self.replay["actions"])}
            if f.kind == "stuck" and f.signature not in self.bugs.bugs and (self.escaping or not self.really_stuck(f, replay)):
                continue
            if self.bugs.add(f, replay):
                self.clips[f.signature] = list(self.frames)
                self.bug_times[f.signature] = time.time() - self.t0
                new.append(f)
        return new

    def really_stuck(self, f: Finding, replay: dict) -> bool:
        """Try to walk away before reporting. An enemy or a rock can hold the player for a moment; on the first
        third-party game all five false reports were a player who was dead or could simply walk off."""
        def gets_away(moves: list[str]) -> bool:
            for a in moves:
                if a not in (getattr(self.env, "actions", None) or moves):
                    continue
                self.extra_steps += 1
                self.env_step(a)
                if self.obs.state.get("crashed"):
                    return False
                if walked_free(f, self.obs.state):
                    return True
            return False

        self.escaping = True
        try:
            if gets_away(ESCAPE):
                why = "the player died" if died(self.obs.state) else "the player walked away"
                self.dismissed.append({"title": f.title, "zone": f.zone, "position": list(f.position),
                                       "step": f.step, "replay": replay, "why": why})
                return False
            if gets_away(JUMPS):
                f.title, f.evidence["only_jumping_helps"] = "Player is trapped: only jumping gets out", True
            return True
        finally:
            self.escaping = False

    def step_and_handle(self, action: str) -> None:
        found = self.env_step(action)
        s = self.obs.state
        b = s.get("bounds")
        out = bool(b) and not all(lo <= float(s.get(k, 0)) <= hi for k, lo, hi in zip("xyz", b["min"], b["max"]))
        self.out_steps = self.out_steps + 1 if out else 0
        # A tester restarts after a crash or a softlock, or when the game does not bring the player back
        # into the world by itself (waiting a few steps lets a respawn bug show up as a death loop).
        if s.get("crashed") or any(f.kind == "softlock" for f in found) or self.out_steps >= 20:
            self.reset()

    def verify(self, bug: dict[str, Any], cfg) -> bool:
        """Replay the recorded inputs from the bug's start point; confirmed if the same oracle fires again."""
        actions = bug["replay"]["actions"]
        if bug["source"] != "rule" or not actions or len(actions) > 1500 or getattr(self.env, "crashed_hard", False):
            return False
        def same(f: Finding) -> bool:     # another error on the way does not confirm this one
            return f.kind == bug["kind"] and (f.kind != "crash" or f.signature == bug["signature"])

        oracles = OracleSuite3D()
        try:
            self.env.reset(checkpoint=bug["replay"]["checkpoint"])
            for a in actions:
                obs = self.env.step(a)
                hit = next((f for f in oracles.check(obs.step, a, obs.state) if same(f)), None)
                if hit and hit.kind != "stuck":
                    return True
                if hit:
                    return not any(walked_free(hit, self.env.step(e).state) for e in ESCAPE
                                   if e in getattr(self.env, "actions", ESCAPE))
            if bug["kind"] == "out_of_bounds":      # a replay can reach the edge a few steps later: let the fall go on
                for _ in range(FALL_STEPS):
                    obs = self.env.step(actions[-1])
                    if any(same(f) for f in oracles.check(obs.step, actions[-1], obs.state)):
                        return True
        except Exception:
            return False
        return False


def died(s: dict[str, Any]) -> bool:
    return bool(s.get("dead")) or any(ev.get("type") == "death" for ev in s.get("events", []))


def walked_free(f: Finding, s: dict[str, Any]) -> bool:
    """The player a "stuck" finding is about got away from that spot, or was dying rather than stuck."""
    return died(s) or math.dist(f.position, (float(s.get("x", 0)), float(s.get("z", 0)))) > ESCAPED


def interrupted(before: dict[str, Any], now: dict[str, Any], until: str) -> str | None:
    """What, if anything, ended a walk on the last step: see probes.Walk. "still" is one step without moving."""
    if died(now):
        return "death"
    if until == "event" and now.get("events"):
        return "event"
    if until == "touch" and now.get("contacts"):
        return "touch"
    here, there = ([float(s.get(k, 0)) for k in "xyz"] for s in (now, before))
    if math.dist(here[::2], there[::2]) > THROWN:
        return "thrown"
    return "still" if math.dist(here, there) < STILL else None


PLAYER_AREA = (0.38, 0.30, 0.62, 0.95)      # where the third-person player stands on screen: left, top, right, bottom


def mask_player(frame: Image.Image) -> Image.Image:
    """The frame with the player painted out: each row is blended from the scene left of the player to the scene right.

    A plain grey block (up to v8.3) drew the model's attention to itself: it reported "a grey placeholder" instead of
    the broken sign it had seen a moment before, and once called the block itself a missing texture."""
    img = np.asarray(frame.convert("RGB")).copy()
    h, w = img.shape[:2]
    x0, y0, x1, y1 = (int(v * n) for v, n in zip(PLAYER_AREA, (w, h, w, h)))
    edge = max(1, w // 60)
    left = img[y0:y1, x0 - edge:x0].mean(axis=1, keepdims=True)
    right = img[y0:y1, x1:x1 + edge].mean(axis=1, keepdims=True)
    t = np.linspace(0, 1, x1 - x0)[None, :, None]
    img[y0:y1, x0:x1] = (left * (1 - t) + right * t).astype(np.uint8)
    return Image.fromarray(img)


def shows_error_colour(frame: Image.Image) -> bool:
    """Magenta, the colour engines draw where a texture or shader is missing, is visible away from the player."""
    img = np.asarray(frame.convert("RGB")).astype(np.int16)
    h, w = img.shape[:2]
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    magenta = (np.minimum(r, b) - g > 70) & (abs(r - b) < 70) & (r > 120)
    x0, y0, x1, y1 = (int(v * n) for v, n in zip(PLAYER_AREA, (w, h, w, h)))
    magenta[y0:y1, x0:x1] = False
    return bool(magenta.mean() > 0.0005)


def inspect_view(rt: Runtime3D, view: int) -> list[dict]:
    """Show the current view to the vision model for rendering bugs; file a claim only if it survives the
    counterfactual check (the same claim with the player's screen area greyed out). Returns the raw answers."""
    answers: list[dict] = []
    s = rt.obs.state
    zone = s.get("zone", "main")
    try:
        out = rt.llm.json_chat(prompts.SYSTEM, prompts.INSPECT.format(view=view, zone=zone), [rt.obs.frame])
    except Exception as err:
        answers.append({"view": view, "error": str(err)[:120]})
        return answers
    answers.append({"view": view, "answer": out})
    for b in (out.get("bugs") or [])[:2] if isinstance(out, dict) else []:
        if not isinstance(b, dict):
            continue
        what = str(b.get("what") or "")
        conf = b.get("confidence", 0)
        conf = float(conf) if isinstance(conf, (int, float)) else 0.0
        if conf < 0.6 or len(what) < 8 or any(w_ in f" {what.lower()} " for w_ in HUD_WORDS):
            continue
        category = str(b.get("category") or "visual").replace("_", " ")
        same = [x for x in rt.bugs.bugs.values() if x["kind"] == "visual"
                and (x["zone"] == zone or x["title"].startswith(category + ":"))]
        if same:   # most likely the same object seen again (e.g. the billboard from the next street)
            same[0].setdefault("evidence", {}).setdefault("also_seen", []).append(
                {"zone": zone, "step": rt.obs.step, "what": what[:80]})
            break
        # Counterfactual check: paint out the player and ask again. A claim that disappears
        # was about the player (the 4B model called the player "a blue object floating in air" and then
        # confirmed it when simply asked to look again).
        try:
            again = rt.llm.json_chat(prompts.SYSTEM, prompts.INSPECT.format(view=view, zone=zone),
                                     [mask_player(rt.obs.frame)])
        except Exception:
            again = {}
        # a claim about the painted-out area itself ("missing texture in the centre") does not count
        still = [x for x in (again.get("bugs") or []) if isinstance(x, dict) and isinstance(again, dict)
                 and str(x.get("category") or "").replace("_", " ") == category
                 and not any(w_ in str(x.get("what") or "").lower() for w_ in MASK_WORDS)
                 and isinstance(x.get("confidence"), (int, float)) and x["confidence"] >= 0.6]
        # the pixels can settle a missing texture that the second answer does not mention
        magenta = category == "missing texture" and shows_error_colour(rt.obs.frame)
        answers.append({"view": view, "masked_recheck": again, "error_colour": magenta, "kept": bool(still) or magenta})
        if not still and not magenta:
            continue
        title = f"{category}: {what}"[:100]
        f = Finding("visual", title, rt.obs.step, (float(s.get("x", 0)), float(s.get("z", 0))), zone,
                    {"view": view, "confidence": conf, "survives_player_mask": bool(still), "error_colour": magenta},
                    source="llm")
        if rt.bugs.add(f, rt.replay):
            shot = rt.obs.frame.copy()
            shot.thumbnail((528, 528))
            rt.clips[f.signature] = list(rt.frames)[-10:] + [shot] * 15      # end on the view the claim is about
            rt.bug_times[f.signature] = time.time() - rt.t0
    return answers


def survey_places(rt: Runtime3D) -> int:
    """Before testing, visit every point of interest once and ask the vision model which probes fit there.

    This replaces matching place names against keyword lists (which only knew the developed-on map's vocabulary).
    Returns the number of steps used (one reset per place)."""
    teleports = list(getattr(rt.env, "teleports", []))
    if rt.llm is None or not teleports:
        return 0
    probe_help = "\n".join(f"- {p}: fits where you see {PROBES3D[p]['looks_like']}" for p in PLACEABLE)
    steps = 0
    for place in teleports:
        if steps >= rt.cfg.max_steps // 10:          # never spend more than a tenth of the budget surveying
            break
        rt.reset(checkpoint=place)
        steps += 1
        rt.areas[place] = str(rt.obs.state.get("zone") or place)
        if rt.obs.frame is None:
            continue
        try:
            # Not masked: teleports face the thing worth testing, and the player mask hid it (v7.1 surveys saw
            # "a grey block" where the crate and the vending machine were). The prompt names the player instead.
            out = rt.llm.json_chat(prompts.SYSTEM, prompts.SURVEY.format(place=place, probe_help=probe_help),
                                   [rt.obs.frame])
        except Exception as err:
            rt.survey_log.append({"place": place, "error": str(err)[:120]})
            continue
        fits = out.get("fits") if isinstance(out, dict) else None
        fits = [f for f in fits if f in PLACEABLE][:3] if isinstance(fits, list) else []
        rt.survey[place] = fits
        rt.survey_log.append({"place": place, "sees": str(out.get("sees") or "")[:120] if isinstance(out, dict) else "",
                              "fits": fits})
        # While here, check the same view for rendering bugs (v7 runs saw "a pink-and-black checkered billboard"
        # in the survey but, spending their steps on other probes, never ran look_around near it).
        rt.survey_log[-1]["inspected"] = inspect_view(rt, 1)
        print(f"[survey] {place:<14} {fits}  {rt.survey_log[-1].get('sees', '')[:60]}", flush=True)
    compare_places(rt)
    rt.reset()
    return steps


def compare_places(rt: Runtime3D) -> None:
    """For each probe, ask the model which of all the places suits it best, and put that place first.

    The survey judges one view at a time and misses things: it described "a large metal gate" without listing the
    door test, and saw a stairwell as "a paved street"."""
    places = list(rt.survey)
    sees = {e["place"]: e.get("sees", "") for e in rt.survey_log}      # every entry so far is a surveyed place
    if len(places) < 2:
        return
    for probe in PLACEABLE:
        if spots_for(probe, places):
            continue        # a place is named for it
        listed = "\n".join(f"{i}. {p}: {sees.get(p) or 'nothing noted'}" for i, p in enumerate(places, 1))
        try:
            answer = rt.llm.json_chat(prompts.SYSTEM, prompts.PLACE.format(
                looks_like=PROBES3D[probe]["looks_like"], places=listed))
        except Exception as err:
            answer = {"error": str(err)[:120]}
        i = read_choice(answer, len(places))
        if i is not None:
            rt.best[probe] = places[i]
        rt.survey_log.append({"place": places[i] if i is not None else None, "best_for": probe, "answer": answer})
        print(f"[place]  {probe:<18} -> {places[i] if i is not None else 'normal start'}", flush=True)


def build_graph(rt: Runtime3D):
    cfg = rt.cfg
    teleports = list(getattr(rt.env, "teleports", []))
    actions_ok = set(getattr(rt.env, "actions", [])) or {"forward"}
    rng = random.Random(cfg.seed)
    done_tests: list[Option] = []
    spent: dict[str, int] = {}          # probe -> steps it has used
    empty: set[str] = set()             # places with nothing within reach: a walk there met nothing
    spread: list[str] = []
    sees = {e["place"]: e["sees"] for e in rt.survey_log if e.get("sees")}

    def run_actions(names: list[str], steps: int) -> int:
        for a in names:
            if a not in actions_ok:
                continue
            rt.step_and_handle(a)
            steps += 1 + rt.extra_steps
            rt.extra_steps = 0
            if steps >= cfg.max_steps:
                break
        return steps

    def walk_on(walk: Walk, steps: int) -> tuple[list[str], int, str | None]:
        """Walk forward until something happens (probes.Walk) and check what was in the way.
        Returns the actions, the step count and what ended the walk."""
        did, still, inside = [], 0, 0
        while len(did) < walk.most and steps < cfg.max_steps:
            before, resets = rt.obs.state, rt.resets
            did.append("forward")
            steps = run_actions(["forward"], steps)
            if rt.resets != resets:
                return did, steps, "reset"
            why = interrupted(before, rt.obs.state, walk.until)
            still = still + 1 if why == "still" else 0
            inside = inside + 1 if rt.obs.state.get("inside_geometry") else 0
            if why == "touch" or still == 2:     # two in a row: the first step from standing can be a short one
                checks, steps = check_obstacle(steps)
                return did + checks, steps, "touch" if why == "touch" else "blocked"
            if why and why != "still":
                return did, steps, why
            if inside == 3:
                return did, steps, "inside"
        return did, steps, None

    def check_obstacle(steps: int) -> tuple[list[str], int]:
        """What a tester does with whatever stopped them: press "use" twice, then make sure there is a way back."""
        resets = rt.resets
        did = ["interact", "interact"]
        steps = run_actions(did, steps)
        if rt.resets == resets and steps < cfg.max_steps:
            before = rt.obs.state
            did = did + ["back"]
            steps = run_actions(["back"], steps)
            if rt.resets == resets and interrupted(before, rt.obs.state, "blocked") == "still":
                did = did + WAYS_OUT
                steps = run_actions(WAYS_OUT, steps)
        return did, steps

    def run_test(parts: list, steps: int, spot: str | None) -> tuple[list[str], int]:
        """Run a probe's actions and walks. The test is over when the game had to be restarted."""
        did, resets = [], rt.resets
        for part in parts:
            if isinstance(part, Walk):
                walked, steps, why = walk_on(part, steps)
                did += walked
                if why is None and spot and len(walked) >= REACH:
                    empty.add(spot)
                if part.needed and why != part.until:
                    break
            else:
                did.append(part)
                steps = run_actions([part], steps)
            if rt.resets != resets or steps >= cfg.max_steps:
                break
        return did, steps

    def look_around(steps: int) -> tuple[list[str], int, list]:
        """Four views 90 degrees apart, each shown to the vision model on its own. (A 2x2 mosaic saved three calls,
        but shrunk each view so far that the 4B model no longer saw the missing-texture checker.)"""
        did, answers = [], []
        for i in range(4):
            if i and "turn_right" in actions_ok:
                did += ["turn_right", "turn_right"]
                steps = run_actions(["turn_right", "turn_right"], steps)
            if rt.obs.frame is None or rt.llm is None:
                continue
            answers += inspect_view(rt, i + 1)
        return did, steps, answers

    def decide(st: AgentState) -> AgentState:
        count = {"decisions": st.get("decisions", 0) + 1}
        no_model = not cfg.use_llm or rt.llm is None
        if no_model and cfg.policy != "tests":
            return {"pending": {"tool": {"name": "explore", "steps": cfg.actions_per_decision}}, **count}
        log = st.get("log", [])
        menu = build_menu(teleports, rt.survey, rt.areas, done_tests, cfg.max_steps, rng,
                          explore_ok=not log or log[-1].get("tool") != "explore", best=rt.best, spent=spent, empty=empty)
        fallback = menu[0]
        rng.shuffle(menu)      # a small model may favour the first line: do not let the order choose for it
        answer: dict[str, Any] = {}
        t_call = time.time()
        if len(menu) == 1:
            picked, by = menu[0], "only option"
        elif cfg.choice == "random" or no_model:
            picked, by = rng.choice(menu), "random"
        else:
            tested: dict[str, int] = {}
            for o in done_tests:
                where = rt.areas.get(o.at or "", "normal start")
                tested[where] = tested.get(where, 0) + 1
            tested = {**{a: 0 for a in rt.areas.values()}, **tested}
            user = prompts.CHOOSE.format(
                mission=cfg.mission, step=st.get("step", 0), max_steps=cfg.max_steps,
                areas=", ".join(f"{a} {n}" for a, n in tested.items()) or "none",
                recent="; ".join(e.get("result", "") for e in log[-4:]) or "none",
                bugs=[b["title"] for b in rt.bugs.bugs.values()], reflections=st.get("reflections", [])[-2:],
                options="\n".join(f"{i}. {describe(o, rt.areas, sees)}" for i, o in enumerate(menu, 1)))
            try:
                reply = rt.llm.json_chat(prompts.SYSTEM, user)
                answer = reply if isinstance(reply, dict) else {}
            except Exception as err:
                answer = {"error": str(err)[:200]}
            i = read_choice(answer, len(menu))
            picked, by = (fallback, "fallback") if i is None else (menu[i], "model")
        done_tests.append(picked)
        name = f"{picked.test or 'explore'}@{picked.at}"
        print(f"[step {st.get('step', 0)}/{cfg.max_steps}] {time.time() - t_call:4.1f}s  {by:<9} {name:<48} "
              f"| bugs so far: {len(rt.bugs.bugs)}", flush=True)
        return {"pending": {"tool": picked.tool, "chosen_by": by, "reasoning": str(answer.get("why") or "")[:300],
                            "error": answer.get("error"), "menu": [f"{o.test or 'explore'}@{o.at}" for o in menu],
                            "picked": menu.index(picked) + 1}, **count}

    def act(st: AgentState) -> AgentState:
        plan = st["pending"]
        tool = plan["tool"]
        before_cells, before_bugs = rt.coverage.size, len(rt.bugs.bugs)
        steps, did, inspected = st.get("step", 0), [], []
        probes_done, probe_spots = list(st.get("probes_done", [])), list(st.get("probe_spots", []))
        name, spot = tool["name"], tool.get("at")
        if name == "probe":
            rt.reset(checkpoint=spot)
            steps += 1
            if tool["test"] == "look_around":
                did, steps, inspected = look_around(steps)
            else:
                did, steps = run_test(PROBES3D[tool["test"]]["actions"], steps, spot)
            spent[tool["test"]] = spent.get(tool["test"], 0) + steps - st.get("step", 0)
            if tool["test"] not in probes_done:
                probes_done.append(tool["test"])
            probe_spots.append(f"{tool['test']}@{spot}")
        else:
            if "at" in tool:          # a chosen place; without one the explorer walks on from where it is
                rt.reset(checkpoint=spot)
                steps += 1
            elif cfg.policy == "explorer_spread" and teleports and steps >= SPREAD_EVERY * (len(done_tests) + 1):
                if not spread:
                    spread.extend(rng.sample(teleports, len(teleports)))
                rt.reset(checkpoint=spread[len(done_tests) % len(spread)])
                done_tests.append(Option("explore", at=spread[len(done_tests) % len(spread)]))
                steps += 1
            for _ in range(tool["steps"]):
                if steps >= cfg.max_steps:
                    break
                a = rt.explorer.act(rt.obs.state, rt.coverage)
                did.append(a)
                steps = run_actions([a], steps)
        cells, bugs = rt.coverage.size - before_cells, len(rt.bugs.bugs) - before_bugs
        label = f"{tool.get('test') or 'explore'}@{spot or 'normal start'}"
        entry = {"step": steps, "tool": name, "actions": did[:20], "new_cells": cells, "new_bugs": bugs,
                 "result": f"{label}: {bugs} new bugs, {cells} new cells",
                 **{k: plan[k] for k in ("chosen_by", "reasoning", "menu", "picked") if k in plan}}
        if plan.get("error"):
            entry["error"] = plan["error"]
        if name == "probe":
            entry["probe"] = f"{tool['test']}@{spot}"
            entry["new_probe"] = probe_spots[-1] not in probe_spots[:-1]
            if tool["test"] == "look_around":
                entry["inspected"] = inspected   # the model's raw answers, kept for the report
        return {"step": steps, "log": (st.get("log", []) + [entry])[-500:], "probes_done": probes_done,
                "probe_spots": probe_spots}

    def assess(st: AgentState) -> AgentState:
        last = st["log"][-1]
        progress = last["new_cells"] > 0 or last["new_bugs"] > 0 or bool(last.get("new_probe"))
        return {"stall": 0 if progress else st.get("stall", 0) + 1, "done": st["step"] >= cfg.max_steps}

    def reflect(st: AgentState) -> AgentState:
        text = "No progress lately; try other places."
        if cfg.use_llm and rt.llm is not None:
            try:
                out = rt.llm.json_chat(prompts.SYSTEM, prompts.REFLECT.format(
                    stall=st.get("stall", 0), mission=cfg.mission,
                    recent="; ".join(e.get("result", "") for e in st.get("log", [])[-5:])))
                text = str(out.get("reflection") or text)[:300]
            except Exception:
                pass
        return {"reflections": st.get("reflections", []) + [text], "stall": 0}

    def route(st: AgentState) -> str:
        if st.get("done"):
            return "end"
        return "reflect" if st.get("stall", 0) >= cfg.stall_steps else "decide"

    g = StateGraph(AgentState)
    for n, fn in (("decide", decide), ("act", act), ("assess", assess), ("reflect", reflect)):
        g.add_node(n, fn)
    g.set_entry_point("decide")
    g.add_edge("decide", "act")
    g.add_edge("act", "assess")
    g.add_conditional_edges("assess", route, {"decide": "decide", "reflect": "reflect", "end": END})
    g.add_edge("reflect", "decide")
    return g.compile()


def run_playtest3d(cfg: RunConfig, env: Any, llm: Any = None) -> dict[str, Any]:
    """Run one 3D playtest against a protocol env and write its outputs. Returns the run summary."""
    from ..reporting.report import write_run

    if llm is None and cfg.use_llm:
        from ..llm import make_client

        llm = make_client(cfg.llm_provider, cfg.llm_model, cfg.llm_api_key)
    explorer = (RandomPolicy3D(seed=cfg.seed) if cfg.policy == "random" and not cfg.use_llm
                else FrontierExplorer(seed=cfg.seed))
    if cfg.mission == RunConfig.mission:   # the default mission is the 2D one
        cfg.mission = prompts.MISSION
    rt = Runtime3D(cfg=cfg, env=env, llm=llm, explorer=explorer)
    rt.reset()
    try:
        first = survey_places(rt) if cfg.use_llm else 0
        final = build_graph(rt).invoke({"step": first, "goals": [], "reflections": [], "log": []},
                                       {"recursion_limit": cfg.max_steps * 4 + 50})
        summary = write_run(rt, final)
        if rt.survey_log:
            Path(summary["dir"], "survey.json").write_text(json.dumps(rt.survey_log, indent=1))
    finally:
        env.close()
    return summary
