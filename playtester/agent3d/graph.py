"""The 3D playtesting agent: the same decide -> act -> assess -> reflect loop as the 2D agent, over the protocol.

Tools: `explore` (frontier explorer), `probe` (targeted QA probes at a point of interest), `go_to` (debug teleport),
or a short action plan. Rule oracles watch every step; the vision model adds visual findings.
"""
from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any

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
from .probes import PLACEABLE, PROBES3D, default_spot, spots_for, untried3d

# words that mean the model is reading the HUD rather than seeing a rendering bug (rule oracles own game logic)
HUD_WORDS = ("hud", " ui ", "counter", "coins 0", "score", "coin count")

# words that describe the grey player mask, not the game
MASK_WORDS = ("grey", "gray", "placeholder", "mask")

STATE_KEYS = ["x", "y", "z", "yaw", "grounded", "zone", "fps", "deaths", "coins", "has_key", "paused", "inside_geometry"]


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
    out_steps: int = 0
    t0: float = field(default_factory=time.time)

    def reset(self, checkpoint: str | None = None) -> None:
        self.out_steps = 0
        self.obs = self.env.reset(checkpoint=checkpoint)
        self.replay = {"checkpoint": checkpoint, "actions": []}
        self.oracles.reset()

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
            if self.bugs.add(f, replay):
                self.clips[f.signature] = list(self.frames)
                self.bug_times[f.signature] = time.time() - self.t0
                new.append(f)
        return new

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
        oracles = OracleSuite3D()
        try:
            self.env.reset(checkpoint=bug["replay"]["checkpoint"])
            for a in actions:
                obs = self.env.step(a)
                if any(f.kind == bug["kind"] for f in oracles.check(obs.step, a, obs.state)):
                    return True
        except Exception:
            return False
        return False


def mask_player(frame: Image.Image) -> Image.Image:
    """The frame with the third-person player's screen area (centre, lower middle) painted neutral grey."""
    from PIL import ImageDraw

    img = frame.copy()
    w, h = img.size
    ImageDraw.Draw(img).rectangle([int(w * 0.38), int(h * 0.30), int(w * 0.62), int(h * 0.95)], fill=(128, 128, 128))
    return img


def _summary(s: dict[str, Any]) -> str:
    return json.dumps({k: s.get(k) for k in STATE_KEYS if k in s})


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
        # Counterfactual check: blank out where the player stands and ask again. A claim that disappears
        # was about the player (the 4B model called the player "a blue object floating in air" and then
        # confirmed it when simply asked to look again).
        try:
            again = rt.llm.json_chat(prompts.SYSTEM, prompts.INSPECT.format(view=view, zone=zone),
                                     [mask_player(rt.obs.frame)])
        except Exception:
            again = {}
        # a claim about the grey mask itself ("a large grey placeholder object") does not count
        still = [x for x in (again.get("bugs") or []) if isinstance(x, dict) and isinstance(again, dict)
                 and str(x.get("category") or "").replace("_", " ") == category
                 and not any(w_ in str(x.get("what") or "").lower() for w_ in MASK_WORDS)
                 and isinstance(x.get("confidence"), (int, float)) and x["confidence"] >= 0.6]
        answers.append({"view": view, "masked_recheck": again, "kept": bool(still)})
        if not still:
            continue
        title = f"{category}: {what}"[:100]
        f = Finding("visual", title, rt.obs.step, (float(s.get("x", 0)), float(s.get("z", 0))), zone,
                    {"view": view, "confidence": conf, "survives_player_mask": True}, source="llm")
        if rt.bugs.add(f, rt.replay):
            rt.clips[f.signature] = list(rt.frames)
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
    rt.reset()
    return steps


def build_graph(rt: Runtime3D):
    cfg = rt.cfg
    teleports = list(getattr(rt.env, "teleports", []))
    actions_ok = set(getattr(rt.env, "actions", [])) or {"forward"}

    def run_actions(names: list[str], steps: int) -> int:
        for a in names:
            if a not in actions_ok:
                continue
            rt.step_and_handle(a)
            steps += 1
            if steps >= cfg.max_steps:
                break
        return steps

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
        s = rt.obs.state
        if not cfg.use_llm or rt.llm is None:
            return {"pending": {"tool": {"name": "explore", "steps": cfg.actions_per_decision}},
                    "decisions": st.get("decisions", 0) + 1}
        user = prompts.DECIDE.format(
            mission=cfg.mission, step=st.get("step", 0), max_steps=cfg.max_steps, state=_summary(s),
            teleports=teleports, survey="; ".join(f"{t}: {', '.join(p) or '-'}" for t, p in rt.survey.items()) or "none",
            minimap=rt.coverage.minimap(float(s.get("x", 0)), float(s.get("z", 0))),
            frontier=rt.coverage.frontier(float(s.get("x", 0)), float(s.get("z", 0))), stall=st.get("stall", 0),
            probes_todo=untried3d(st.get("probes_done", [])), recent=[e.get("subgoal") for e in st.get("log", [])[-4:]],
            reflections=st.get("reflections", [])[-2:], bugs=[b["title"] for b in rt.bugs.bugs.values()],
            max_actions=cfg.actions_per_decision * 2,
            probe_help="; ".join(f"{k}: {v['why']}" for k, v in PROBES3D.items()))
        t_call = time.time()
        try:
            plan = rt.llm.json_chat(prompts.SYSTEM, user, [rt.obs.frame])
        except Exception as err:
            plan = {"tool": {"name": "explore", "steps": cfg.actions_per_decision},
                    "reasoning": f"LLM error, exploring: {err}"[:200]}
        tool = plan.get("tool") if isinstance(plan.get("tool"), dict) else {}
        print(f"[step {st.get('step', 0)}/{cfg.max_steps}] {time.time() - t_call:4.1f}s  "
              f"{(tool.get('name') or 'plan') + (':' + str(tool.get('test') or tool.get('at') or '') if tool else ''):<28} "
              f"{(plan.get('subgoal') or '')[:60]}  | bugs so far: {len(rt.bugs.bugs)}", flush=True)
        goals = list(st.get("goals", []))
        if plan.get("subgoal") and (not goals or goals[-1] != plan["subgoal"]):
            goals.append(plan["subgoal"])
        # Visual bugs are filed only by look_around, which checks every claim; the decide step's "anomalies" are
        # kept in the decision log but never filed (they had no check, and the model repeated earlier titles).
        return {"pending": plan, "goals": goals[-10:], "decisions": st.get("decisions", 0) + 1}

    def act(st: AgentState) -> AgentState:
        plan = st.get("pending") or {}
        tool = plan.get("tool") if isinstance(plan.get("tool"), dict) else {}
        before_cells, before_bugs = rt.coverage.size, len(rt.bugs.bugs)
        steps, probes_done, did = st.get("step", 0), list(st.get("probes_done", [])), []
        probe_spots = list(st.get("probe_spots", []))
        inspected: list = []
        name = tool.get("name")
        repeated = False
        if cfg.use_llm and (name == "explore" or (not tool and not plan.get("plan"))):
            # Test plan first: a small model can choose "explore" over and over (v7.1: 0 probes in some runs), so
            # while a probe has never run, explore means "run the next untried probe"; afterwards the model may
            # explore every other decision, and the decisions between revisit probe/place pairs not tried yet.
            todo = untried3d(probes_done)
            last = (st.get("log") or [{}])[-1]
            pairs = [(p, t) for p in PROBES3D for t in spots_for(p, teleports, rt.survey)
                     if f"{p}@{t}" not in probe_spots and not PROBES3D[p].get("everywhere")]
            if todo:
                tool, name, repeated = {"name": "probe", "test": todo[0]}, "probe", True
            elif last.get("tool") == "explore" and pairs:
                used = {ps.split("@", 1)[1] for ps in probe_spots}
                pairs.sort(key=lambda pt: pt[1] in used)   # places no probe has visited yet come first
                tool, name, repeated = {"name": "probe", "test": pairs[0][0], "at": pairs[0][1]}, "probe", True
        if name == "probe" and tool.get("test") in PROBES3D:
            test = tool["test"]
            spot = tool.get("at") if tool.get("at") in teleports else default_spot(test, teleports, rt.survey)
            todo = untried3d(probes_done)
            if test in probes_done and todo:
                # Breadth first: every probe once before any probe runs again. With the survey a probe can fit
                # many places, and v7 spent most of a run on collect_and_check at place after place.
                repeated = True
                test, spot = todo[0], default_spot(todo[0], teleports, rt.survey)
            if f"{test}@{spot}" in probe_spots:
                # The same probe in the same place teaches nothing new (a small model easily loops on one idea):
                # try it somewhere else that fits, else the next untried probe, else explore.
                repeated = True
                others = [t for t in spots_for(test, teleports, rt.survey) if f"{test}@{t}" not in probe_spots]
                todo = untried3d(probes_done)
                # every probe has been tried: run one again where it fits but has not been run yet
                elsewhere = [(p, t) for p in PROBES3D for t in spots_for(p, teleports, rt.survey)
                             if f"{p}@{t}" not in probe_spots]
                used = {ps.split("@", 1)[1] for ps in probe_spots}
                elsewhere.sort(key=lambda pt: pt[1] in used)   # places no probe has visited yet come first
                if others:
                    spot = others[0]
                elif todo:
                    test, spot = todo[0], default_spot(todo[0], teleports, rt.survey)
                elif elsewhere:
                    test, spot = elsewhere[0]
                else:
                    name = "explore"
                    tool = {"name": "explore", "steps": cfg.actions_per_decision * 3}
        if name == "probe" and tool.get("test") in PROBES3D:
            rt.reset(checkpoint=spot)  # no matching spot: start from the spawn, on calm ground
            steps += 1
            if test == "look_around":
                did, steps, inspected = look_around(steps)
            else:
                did = PROBES3D[test]["actions"]
                steps = run_actions(did, steps)
            if test not in probes_done:
                probes_done.append(test)
            probe_spots.append(f"{test}@{spot}")
            tool = {**tool, "test": test, "at": spot}
        elif name == "go_to" and tool.get("at") in teleports:
            rt.reset(checkpoint=tool["at"])
            steps += 1
            did = [rt.explorer.act(rt.obs.state, rt.coverage) for _ in range(cfg.actions_per_decision)]
            steps = run_actions(did, steps)
        elif name == "explore" or not plan.get("plan"):
            n = min(int(tool.get("steps", cfg.actions_per_decision) or cfg.actions_per_decision), 40)
            for _ in range(n):
                a = rt.explorer.act(rt.obs.state, rt.coverage)
                did.append(a)
                steps = run_actions([a], steps)
                if steps >= cfg.max_steps:
                    break
        else:
            for item in plan.get("plan") or []:
                a = item.get("action") if isinstance(item, dict) else None
                if a in actions_ok:
                    did += [a] * max(1, min(int(item.get("repeat", 1) or 1), 8))
            did = did[:cfg.actions_per_decision * 2] or [rt.explorer.act(rt.obs.state, rt.coverage)]
            steps = run_actions(did, steps)
        entry = {"step": steps, "subgoal": plan.get("subgoal"), "reasoning": plan.get("reasoning"),
                 "anomalies": plan.get("anomalies") or [],
                 "tool": name, "actions": did[:20], "new_cells": rt.coverage.size - before_cells,
                 "new_bugs": len(rt.bugs.bugs) - before_bugs}
        if name == "probe":
            entry["probe"] = f"{tool.get('test')}@{tool.get('at')}"
            if tool.get("test") == "look_around":
                entry["inspected"] = inspected   # the model's raw answers, kept for the report
            entry["new_probe"] = len(probe_spots) > len(st.get("probe_spots", []))
        if repeated:
            entry["redirected"] = True
        return {"step": steps, "log": (st.get("log", []) + [entry])[-500:], "probes_done": probes_done,
                "probe_spots": probe_spots}

    def assess(st: AgentState) -> AgentState:
        last = st["log"][-1]
        progress = last["new_cells"] > 0 or last["new_bugs"] > 0 or bool(last.get("new_probe"))
        return {"stall": 0 if progress else st.get("stall", 0) + 1, "done": st["step"] >= cfg.max_steps}

    def reflect(st: AgentState) -> AgentState:
        text, tool, goals = "No progress; trying somewhere else.", {"name": "explore", "steps": 30}, st.get("goals", [])
        if cfg.use_llm and rt.llm is not None:
            try:
                out = rt.llm.json_chat(prompts.SYSTEM, prompts.REFLECT.format(
                    stall=st.get("stall", 0), mission=cfg.mission, state=_summary(rt.obs.state),
                    recent=[e.get("subgoal") for e in st.get("log", [])[-5:]],
                    probes_todo=untried3d(st.get("probes_done", []))))
                text = out.get("reflection") or text
                tool = out["tool"] if isinstance(out.get("tool"), dict) else tool
                goals = goals + ([out["new_subgoal"]] if out.get("new_subgoal") else [])
            except Exception:
                pass
            todo = untried3d(st.get("probes_done", []))
            if todo and not (tool.get("name") == "probe" and tool.get("test") in todo):
                tool = {"name": "probe", "test": todo[0]}   # when stuck, run the next untried probe
        return {"reflections": st.get("reflections", []) + [text], "stall": 0, "goals": goals,
                "pending": {"tool": tool, "subgoal": "recover from stall"}}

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
    g.add_edge("reflect", "act")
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
