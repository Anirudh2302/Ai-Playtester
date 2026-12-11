"""Runs the full LangGraph loop with a scripted fake LLM, so no model or GPU is needed."""
import json

from playtester.agent import run_playtest
from playtester.config import RunConfig
from playtester.llm.client import LLMUsage, extract_json


class FakeLLM:
    def __init__(self):
        self.usage = LLMUsage()

    def json_chat(self, system, user, images=None):
        self.usage.calls += 1
        if "Write a short reflection" in user:
            return {"reflection": "stuck at a wall", "new_subgoal": "explore left", "tool": {"name": "reset_level"}}
        if self.usage.calls % 5 == 0:
            return {"subgoal": "explore", "tool": {"name": "run_explorer", "steps": 20}}
        return {"scene": "platformer", "anomalies": [], "subgoal": "go right",
                "plan": [{"action": "right", "repeat": 4}, {"action": "right_jump", "repeat": 1}]}


def test_llm_agent_runs_and_writes_reports(tmp_path):
    cfg = RunConfig(bug_seed=[2, 8], max_steps=400, out_dir=str(tmp_path), use_llm=True)
    summary = run_playtest(cfg, llm=FakeLLM())
    assert summary["steps"] >= 400
    assert summary["llm_usage"]["calls"] > 10
    bugs = json.loads((tmp_path / summary["run_id"] / "bugs.json").read_text())
    assert any(b["kind"] == "out_of_bounds" for b in bugs)
    assert (tmp_path / summary["run_id"] / "report.md").exists()


def test_extract_json_handles_fences_and_think_tags():
    assert extract_json('<think>hm</think>Sure:\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('blah {"b": {"c": 2}} trailing') == {"b": {"c": 2}}


class ProbeLLM(FakeLLM):
    """Always asks for the next probe it has not run yet."""

    def json_chat(self, system, user, images=None):
        self.usage.calls += 1
        import re
        todo = re.search(r"Probes not run yet: \[(.*?)\]", user)
        names = [n.strip(" '\"") for n in todo.group(1).split(",")] if todo and todo.group(1) else []
        if names:
            return {"subgoal": "targeted test", "tool": {"name": "probe", "test": names[0]}}
        return {"subgoal": "explore", "tool": {"name": "run_explorer", "steps": 20}}


def test_probes_find_action_specific_bugs(tmp_path):
    from playtester.eval.ground_truth import score
    cfg = RunConfig(bug_seed=[4, 5, 6], max_steps=500, out_dir=str(tmp_path), use_llm=True)
    summary = run_playtest(cfg, llm=ProbeLLM())
    bugs = json.loads((tmp_path / summary["run_id"] / "bugs.json").read_text())
    s = score(bugs, [4, 5, 6])
    assert s["found_ids"] == [4, 5, 6], bugs


class StringToolLLM(FakeLLM):
    def json_chat(self, system, user, images=None):
        self.usage.calls += 1
        return {"subgoal": "x", "tool": "run_explorer", "plan": [{"action": "right", "repeat": 3}]}


def test_string_tool_does_not_crash(tmp_path):
    cfg = RunConfig(max_steps=120, out_dir=str(tmp_path), use_llm=True)
    assert run_playtest(cfg, llm=StringToolLLM())["steps"] >= 120


class AnomalyLLM(FakeLLM):
    def json_chat(self, system, user, images=None):
        self.usage.calls += 1
        return {"subgoal": "x", "anomalies": ["enemy has a magenta checkerboard texture"],
                "plan": [{"action": "right", "repeat": 3}]}


def test_llm_visual_findings_are_reported(tmp_path):
    cfg = RunConfig(max_steps=60, out_dir=str(tmp_path), use_llm=True)
    summary = run_playtest(cfg, llm=AnomalyLLM())
    bugs = json.loads((tmp_path / summary["run_id"] / "bugs.json").read_text())
    assert any(b["kind"] == "visual" and "checkerboard" in b["title"] for b in bugs)
