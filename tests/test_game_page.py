"""The dashboard's game page: numbers match the benchmark files and the browser game really has the bugs."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
pytest.importorskip("pandas")

import game_page  # noqa: E402


def sample_runs():
    out = []
    for f in sorted((ROOT / "sample_runs").glob("**/metrics.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        m["bugs"] = json.loads((f.parent / "bugs.json").read_text(encoding="utf-8"))
        m["decisions"] = [json.loads(x) for x in (f.parent / "decisions.jsonl").read_text(encoding="utf-8").splitlines() if x]
        m["clip_base"] = str(f.parent / "clips") + "/"
        m["setup"] = f.parent.parent.name if "benchmark" in str(f) else "single run"
        out.append(m)
    return out


def test_payload_matches_readme_numbers():
    p = game_page.payload(sample_runs())
    agent = {s["name"]: next(r["found"] for r in s["rows"] if r["agent"]) / 12 for s in p["stages"]}
    assert {k: round(v, 2) for k, v in agent.items()} == {
        "Glitch Garden 1": 0.58, "Glitch Garden 2": 0.67, "Town centre": 1.0, "Harbour": 0.28, "Campus": 0.83, "Farm": 0.77}
    assert len(p["bugs"]) == 12 and len(p["runs"]) == 16 and len(p["demos"]) == len(game_page.DEMOS)
    assert p["agentMean"] == 7


def test_page_builds_without_runs_or_log():
    assert "/*__" not in game_page.build([])
    r = sample_runs()[0]
    r.pop("decisions"), r.pop("setup")
    assert "</script><" not in json.dumps(game_page.run_view(r))
    assert "/*__" not in game_page.build([r])


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_browser_game(tmp_path):
    demos = tmp_path / "demos.json"
    demos.write_text(json.dumps(game_page.demos(sample_runs())))
    level = ROOT / "unity/Assets/Playtester/Resources/level1.txt"
    r = subprocess.run(["node", str(ROOT / "tests/frontend_check.js"), str(level), str(demos)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
