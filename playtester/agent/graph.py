"""The playtesting agent as a LangGraph state machine.

    decide -> act -> assess -> (decide | reflect -> decide | report -> END)

`decide` asks the vision LLM for a plan or a tool call (or uses the explorer when
running without an LLM). `act` executes it one environment step at a time while the
oracles watch every frame. `assess` measures progress and triggers `reflect` when the
agent stalls. `report` verifies each bug by replaying its inputs and writes the outputs.
"""
from __future__ import annotations

import json
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from PIL import Image

from ..config import RunConfig
from ..env.base import ACTIONS, GameEnv, Observation, make_env
from ..oracles.rules import Finding, OracleSuite
from . import prompts
from .probes import PROBES, untried
from .explorer import HeuristicExplorer
from .memory import BugMemory, CoverageMap


class AgentState(TypedDict, total=False):
    step: int
    decisions: int
    stall: int
    goals: list[str]
    reflections: list[str]
    pending: dict[str, Any]
    log: list[dict[str, Any]]
    probes_done: list[str]
    done: bool


@dataclass
class Runtime:
    """Live objects the graph nodes share (kept out of the serialisable graph state)."""
    cfg: RunConfig
    env: GameEnv
    llm: Any = None
    oracles: OracleSuite = field(default_factory=OracleSuite)
    coverage: CoverageMap = field(default_factory=CoverageMap)
    bugs: BugMemory = field(default_factory=BugMemory)
    explorer: HeuristicExplorer = field(default_factory=HeuristicExplorer)
    obs: Observation | None = None
    replay: dict[str, Any] = field(default_factory=lambda: {"checkpoint": None, "actions": []})
    frames: deque = field(default_factory=lambda: deque(maxlen=45))
    clips: dict[str, list[Image.Image]] = field(default_factory=dict)
    bug_times: dict[str, float] = field(default_factory=dict)
    levels_completed: int = 0
    t0: float = field(default_factory=time.time)

    # -- helpers -------------------------------------------------------------
    def reset(self, checkpoint: str | None = None) -> None:
        self.obs = self.env.reset(checkpoint=checkpoint)
        self.replay = {"checkpoint": checkpoint, "actions": []}
        self.oracles.reset()

    def env_step(self, action: int) -> list[Finding]:
        self.obs = self.env.step(action)
        self.replay["actions"].append(action)
        s = self.obs.state
        self.coverage.add(*self.obs.pos, ACTIONS[action])
        small = self.obs.frame.copy()
        small.thumbnail((528, 528))
        self.frames.append(small)
        if any(ev.get("type") == "level_complete" for ev in s.get("events", [])):
            self.levels_completed += 1
        new = []
        for f in self.oracles.check(self.obs.step, action, s):
            replay = {"checkpoint": self.replay["checkpoint"], "actions": list(self.replay["actions"])}
            if self.bugs.add(f, replay["actions"]):
                self.bugs.bugs[f.signature]["replay"] = replay
                self.clips[f.signature] = list(self.frames)
                self.bug_times[f.signature] = time.time() - self.t0
                new.append(f)
        return new


def _summary(state: dict[str, Any]) -> str:
    keep = ["x", "y", "on_ground", "coins", "has_key", "deaths", "paused", "fps", "zone", "level_complete"]
    return json.dumps({k: state.get(k) for k in keep})


def build_graph(rt: Runtime):
    cfg = rt.cfg

    def decide(st: AgentState) -> AgentState:
        s = rt.obs.state
        if not cfg.use_llm or rt.llm is None:
            return {"pending": {"tool": {"name": "run_explorer", "steps": cfg.actions_per_decision}},
                    "decisions": st.get("decisions", 0) + 1}
        user = prompts.DECIDE.format(
            mission=cfg.mission, step=st.get("step", 0), max_steps=cfg.max_steps, state=_summary(s),
            coverage=rt.coverage.size, goals=st.get("goals", [])[-3:],
            minimap=rt.coverage.minimap(*rt.obs.pos), frontier=rt.coverage.frontier_direction(*rt.obs.pos),
            stall=st.get("stall", 0), probes_todo=untried(st.get("probes_done", [])),
            recent=[e.get("subgoal") for e in st.get("log", [])[-4:]],
            reflections=st.get("reflections", [])[-2:],
            bugs=[b["title"] for b in rt.bugs.bugs.values()], max_actions=cfg.actions_per_decision * 2,
        )
        t_call = time.time()
        try:
            plan = rt.llm.json_chat(prompts.SYSTEM, user, [rt.obs.frame])
        except Exception as err:  # model offline or unparseable: fall back, but record it
            plan = {"tool": {"name": "run_explorer", "steps": cfg.actions_per_decision},
                    "reasoning": f"LLM error, using explorer: {err}"[:200]}
        tool = plan.get("tool") if isinstance(plan.get("tool"), dict) else {}
        tool_name = tool.get("name") or f"plan x{len(plan.get('plan') or [])}"
        print(f"[step {st.get('step', 0)}/{cfg.max_steps}] {time.time() - t_call:4.1f}s  {tool_name:<16} "
              f"{(plan.get('subgoal') or plan.get('reasoning') or '')[:70]}  | bugs so far: {len(rt.bugs.bugs)}",
              flush=True)
        goals = list(st.get("goals", []))
        if plan.get("subgoal") and (not goals or goals[-1] != plan["subgoal"]):
            goals.append(plan["subgoal"])
        # vision-reported anomalies become suspected (unconfirmed) bugs
        for a in (plan.get("anomalies") or [])[:2]:
            if isinstance(a, str) and len(a) > 8:
                f = Finding("visual", a[:100], rt.obs.step, rt.obs.pos, s.get("zone", "main"), source="llm")
                if rt.bugs.add(f, rt.replay["actions"]):
                    rt.clips[f.signature] = list(rt.frames)
                    rt.bug_times[f.signature] = time.time() - rt.t0
        return {"pending": plan, "goals": goals[-10:], "decisions": st.get("decisions", 0) + 1}

    def act(st: AgentState) -> AgentState:
        plan = st.get("pending") or {}
        tool = plan.get("tool") if isinstance(plan.get("tool"), dict) else {}  # models sometimes send a string
        before_cells, before_bugs = rt.coverage.size, len(rt.bugs.bugs)
        steps = st.get("step", 0)
        budget = cfg.actions_per_decision * 2
        actions: list[int] = []
        probes_done = list(st.get("probes_done", []))
        if tool.get("name") == "probe" and tool.get("test") in PROBES:
            spec = PROBES[tool["test"]]
            if spec["teleport"]:
                rt.reset(checkpoint=spec["teleport"])
                steps += 1
            for name in spec["actions"]:
                _step_and_handle(rt, ACTIONS.index(name))
                steps += 1
                if steps >= cfg.max_steps:
                    break
            if tool["test"] not in probes_done:
                probes_done.append(tool["test"])
        elif tool.get("name") in ("reset_level", "load_checkpoint"):
            # A reset costs a step and is followed by a short exploration, so the agent cannot
            # loop on resets without spending its budget.
            rt.reset(checkpoint=tool.get("checkpoint", "key") if tool["name"] == "load_checkpoint" else None)
            steps += 1
            actions = [rt.explorer.act(rt.obs.state, rt.coverage) for _ in range(cfg.actions_per_decision)]
        elif tool.get("name") == "run_explorer":
            n = min(int(tool.get("steps", cfg.actions_per_decision)), 60)
            for _ in range(n):
                actions.append(rt.explorer.act(rt.obs.state, rt.coverage))
                _step_and_handle(rt, actions[-1])
                steps += 1
                if steps >= cfg.max_steps:
                    break
            actions = []
        else:
            for item in plan.get("plan") or []:
                name = item.get("action") if isinstance(item, dict) else None
                if name in ACTIONS:
                    actions += [ACTIONS.index(name)] * max(1, min(int(item.get("repeat", 1)), 10))
            actions = actions[:budget] or [rt.explorer.act(rt.obs.state, rt.coverage)]
        for a in actions:
            _step_and_handle(rt, a)
            steps += 1
            if steps >= cfg.max_steps:
                break
        entry = {"step": steps, "subgoal": plan.get("subgoal"), "reasoning": plan.get("reasoning"),
                 "tool": tool.get("name"), "actions": [ACTIONS[a] for a in actions][:20],
                 "new_cells": rt.coverage.size - before_cells, "new_bugs": len(rt.bugs.bugs) - before_bugs}
        if tool.get("name") == "probe":
            entry["probe"] = tool.get("test")
        return {"step": steps, "log": (st.get("log", []) + [entry])[-500:], "probes_done": probes_done}

    def assess(st: AgentState) -> AgentState:
        last = st["log"][-1]
        progress = last["new_cells"] > 0 or last["new_bugs"] > 0 or bool(last.get("probe"))
        return {"stall": 0 if progress else st.get("stall", 0) + 1,
                "done": st["step"] >= cfg.max_steps}

    def reflect(st: AgentState) -> AgentState:
        text, tool = "No progress; switching to a different route.", {"name": "run_explorer", "steps": 30}
        if cfg.use_llm and rt.llm is not None:
            try:
                out = rt.llm.json_chat(prompts.SYSTEM, prompts.REFLECT.format(
                    stall=st.get("stall", 0), probes_todo=untried(st.get("probes_done", [])), mission=cfg.mission, state=_summary(rt.obs.state),
                    recent=[e.get("subgoal") for e in st.get("log", [])[-5:]]))
                text = out.get("reflection") or text
                tool = out["tool"] if isinstance(out.get("tool"), dict) else tool
                goals = st.get("goals", []) + ([out["new_subgoal"]] if out.get("new_subgoal") else [])
            except Exception:
                goals = st.get("goals", [])
        else:
            goals = st.get("goals", [])
            if st.get("stall", 0) > cfg.stall_steps * 2:
                tool = {"name": "reset_level"}
        # Consult the test plan: when stuck, run the next targeted probe nobody has tried yet.
        todo = untried(st.get("probes_done", []))
        if cfg.use_llm and todo and not (isinstance(tool, dict) and tool.get("name") == "probe"
                                         and tool.get("test") in todo):
            tool = {"name": "probe", "test": todo[0]}
        return {"reflections": st.get("reflections", []) + [text], "stall": 0, "goals": goals,
                "pending": {"tool": tool, "subgoal": "recover from stall"}}

    def route(st: AgentState) -> str:
        if st.get("done"):
            return "end"
        if st.get("stall", 0) >= cfg.stall_steps:
            return "reflect"
        return "decide"

    g = StateGraph(AgentState)
    g.add_node("decide", decide)
    g.add_node("act", act)
    g.add_node("assess", assess)
    g.add_node("reflect", reflect)
    g.set_entry_point("decide")
    g.add_edge("decide", "act")
    g.add_edge("act", "assess")
    g.add_conditional_edges("assess", route, {"decide": "decide", "reflect": "reflect", "end": END})
    g.add_edge("reflect", "act")
    return g.compile()


def _step_and_handle(rt: Runtime, action: int) -> None:
    found = rt.env_step(action)
    s = rt.obs.state
    b = s.get("bounds") or {}
    out_of_bounds = b and not (b["xmin"] <= s.get("x", 0) <= b["xmax"] and b["ymin"] <= s.get("y", 0) <= b["ymax"])
    if s.get("crashed") or out_of_bounds or any(f.kind == "softlock" for f in found):
        rt.reset()  # a tester restarts after a crash, a fall out of the world or a softlock
    elif rt.obs.state.get("level_complete"):
        rt.reset()


def run_playtest(cfg: RunConfig, env: GameEnv | None = None, llm: Any = None) -> dict[str, Any]:
    """Run one playtest and write its outputs. Returns the run summary."""
    from ..reporting.report import write_run

    env = env or make_env(cfg.unity_build_path, cfg.bug_seed, cfg.seed)
    if llm is None and cfg.use_llm:
        from ..llm import make_client

        llm = make_client(cfg.llm_provider, cfg.llm_model, cfg.llm_api_key)
    # Movement policy: "random", "explorer" (heuristic) or "rl" (trained PPO model). With the LLM on,
    # it is the policy behind the run_explorer tool: "rl" if a trained model exists, else heuristic.
    explorer = HeuristicExplorer(seed=cfg.seed)
    if cfg.policy == "random" and not cfg.use_llm:
        from .random_policy import RandomPolicy

        explorer = RandomPolicy(seed=cfg.seed)
    elif cfg.policy == "rl" or (cfg.use_llm and cfg.unity_build_path and cfg.policy != "heuristic"):
        from .rl_explorer import RLExplorer

        if RLExplorer.available():
            explorer = RLExplorer()
        elif cfg.policy == "rl":
            raise SystemExit("No trained model at models/explorer.onnx: run scripts/train_explorer.ps1 first")
    rt = Runtime(cfg=cfg, env=env, llm=llm, explorer=explorer)
    rt.reset()
    graph = build_graph(rt)
    try:  # always release the game process, or a crash here leaves Unity and Python waiting forever
        final = graph.invoke({"step": 0, "goals": [], "reflections": [], "log": []},
                             {"recursion_limit": cfg.max_steps * 4 + 50})
        summary = write_run(rt, final)
    finally:
        env.close()
    return summary
