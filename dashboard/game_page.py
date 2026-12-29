"""Builds the game front page: one HTML string with the level, the saved runs and the benchmark results inside.

Every number on the page is computed here from sample_runs/ and docs/evaluation/*.csv; nothing is typed in by hand.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

import pandas as pd

from playtester.eval.ground_truth import SEEDED

ROOT = Path(__file__).resolve().parents[1]
FRONT = Path(__file__).resolve().parent / "frontend"
TEXTURES = FRONT / "textures"
EVAL = ROOT / "docs" / "evaluation"
RAW = "https://raw.githubusercontent.com/Anirudh2302/Ai-Playtester/main/"

WHAT = {
    1: "The left wall of the stone hut has no collider, so the player walks straight through it.",
    2: "Fall into the pit and nothing kills the player. The fall never ends.",
    3: "A one-tile notch in the ground holds the player and ignores every input.",
    4: "Pause in mid-air and the controls stay dead after resuming.",
    5: "The key stays in the level after pickup. Touching it again throws a NullReferenceException.",
    6: "One coin disappears when collected but the counter does not go up.",
    7: "The locked door opens without the key when touched from the right.",
    8: "The flower garden spawns far too many particles and the frame rate collapses.",
    9: "The enemy is drawn with the magenta and black checkerboard an engine shows when a texture is missing.",
    10: "The moving platform rises too far and pushes the player into the ceiling.",
    11: "After the first death the respawn point sits over the pit, so the player keeps dying.",
    12: "With three or more coins, the score label slides on top of the timer.",
}
WHO = {"llm": "LLM agent", "llm-heuristic": "LLM agent, simple explorer", "explorer": "coverage explorer", "rl": "RL explorer",
       "random": "random player", "llm_random": "random picks from the agent's menu", "single run": "coverage explorer, Python copy"}
RUN_ORDER = ["llm", "llm-heuristic", "rl", "explorer", "single run", "random"]

# Recorded inputs that also reproduce their bug in the browser copy (tests/test_game_page.py checks them).
DEMOS = [("20261211-201424-f3a4", 2), ("20261211-193614-22d2", 5), ("20261211-012022-56c6", 1), ("20261211-193614-22d2", 3),
         ("20261211-192752-c91a", 6), ("20261211-183414-8150", 4)]


def setup_of(run: dict) -> str:
    if run.get("setup"):
        return run["setup"]
    llm = run.get("llm", "")
    return "random" if "random" in llm else "rl" if "rl policy" in llm else "explorer" if llm.startswith("none") else "llm"


def seeded_id(bug: dict) -> int | None:
    return next((i for i, (_, match) in SEEDED.items() if match(bug)), None)


def clip_url(base: str, name: str | None) -> str | None:
    if not name:
        return None
    if base.startswith("http"):
        return base + name
    path = Path(base) / name
    if not path.exists():
        return None
    if path.is_relative_to(ROOT / "sample_runs"):  # committed, so GitHub serves it and the page stays small
        return RAW + path.relative_to(ROOT).as_posix()
    return "data:image/gif;base64," + base64.b64encode(path.read_bytes()).decode()


def did(d: dict) -> str:
    out = f"Test: {str(d['probe']).replace('_', ' ')}" if d.get("probe") else f"Tool: {str(d['tool']).replace('_', ' ')}" if d.get("tool") else ""
    if not out and d.get("actions"):
        out = "Moves: " + ", ".join(str(a).replace("_", " + ") for a in d["actions"][:8])
    if d.get("new_cells"):
        out += f". New tiles: {d['new_cells']}"
    return out


def run_view(run: dict) -> dict:
    bugs = [{"step": b["step"], "x": b["position"][0], "y": b["position"][1], "title": b["title"], "severity": b["severity"],
             "clip": clip_url(run["clip_base"], b.get("clip"))} for b in sorted(run["bugs"], key=lambda b: b["step"])]
    log = [[d["step"], d.get("subgoal") or "", d.get("reasoning") or "", did(d)] for d in run.get("decisions") or []]
    if not log:  # runs from Supabase have no decision log: step through the bugs instead
        log = [[b["step"], b["title"], "", ""] for b in bugs] or [[0, "No bugs reported", "", ""]]
    game = run.get("game", "")
    return {"id": run["run_id"], "who": WHO.get(setup_of(run), setup_of(run)), "steps": run["steps"], "tiles": run.get("coverage_tiles", 0),
            "bugs": bugs, "log": log, "onMap": "glitch-garden" in game and "level" not in game}


def demos(runs: list[dict]) -> list[dict]:
    by_id = {r["run_id"]: r for r in runs}
    out = []
    for run_id, bug_id in DEMOS:
        for b in by_id.get(run_id, {}).get("bugs", []):
            if seeded_id(b) == bug_id and (b.get("replay") or {}).get("actions"):
                out.append({"who": WHO.get(setup_of(by_id[run_id]), "agent"), "bug": bug_id, "step": b["step"], "title": SEEDED[bug_id][0],
                            "checkpoint": b["replay"].get("checkpoint"), "actions": b["replay"]["actions"]})
                break
    return out


def mean_found(file: str, setup: str, **where) -> float | None:
    path = EVAL / f"{file}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path)
    df = df[df["setup"] == setup]
    for k, v in where.items():
        df = df[df[k] == v]
    return float(df["recall"].mean() * 12) if len(df) else None


def stages() -> list[dict]:
    farm = {"game": "glitch-city-map4", "agent": "v8.4"}
    table = [
        ("Glitch Garden 1", "2D, the level above. The agent was tuned on it.",
         [("llm", "benchmark_unity_v2", {}), ("rl", "benchmark_unity_v2", {}), ("explorer", "benchmark_unity_v2", {}), ("random", "benchmark_unity_v2", {})]),
        ("Glitch Garden 2", "2D, held out.",
         [("llm", "benchmark_unity_level2", {}), ("rl", "benchmark_unity_level2", {}), ("explorer", "benchmark_unity_level2", {}), ("random", "benchmark_unity_level2", {})]),
        ("Town centre", "3D, agent v6. The agent was tuned on it.",
         [("llm", "benchmark3d_unity_v6", {}), ("explorer", "benchmark3d_unity_v5", {}), ("random", "benchmark3d_unity_v5", {})]),
        ("Harbour", "3D, held out, agent v6. Its tests were placed by place names, and here the names were new.",
         [("llm", "benchmark3d_unity_map2", {}), ("explorer", "benchmark3d_unity_map2", {}), ("random", "benchmark3d_unity_map2", {})]),
        ("Campus", "3D, held out, agent v7.2. It looks at each place first, but the distances matched earlier maps.",
         [("llm", "benchmark3d_unity_map3", {}), ("explorer", "benchmark3d_unity_map3", {}), ("random", "benchmark3d_unity_map3", {})]),
        ("Farm", "3D, held out, agent v8.4, new distances. This is the main result.",
         [("llm", "benchmark3d_unity_farm", farm), ("llm_random", "benchmark3d_unity_farm", farm), ("explorer", "benchmark3d_unity_farm", farm),
          ("random", "benchmark3d_unity_farm", farm)]),
    ]
    out = []
    for name, note, rows in table:
        found = [(s, mean_found(f, s, **w)) for s, f, w in rows]
        out.append({"name": name, "note": note, "rows": [{"who": WHO[s][0].upper() + WHO[s][1:], "found": round(v, 2), "agent": s == "llm"}
                                                         for s, v in found if v is not None]})
    return out


def notes() -> list[str]:
    out = []
    llm, rnd = (mean_found("benchmark3d_unity_farm", s, game="glitch-city-map4", agent="v8.4") for s in ("llm", "llm_random"))
    if llm and rnd:
        out.append(f"On the farm, random picks from the agent's own menu of tests found {rnd:.1f} bugs against the model's {llm:.1f}. "
                   "The menu and the checks do most of the work, not the model's choice of test.")
    path = EVAL / "chop_chop_v8_runs.csv"
    if path.exists():
        df = pd.read_csv(path)
        df = df[(df["version"].astype(str) == "8.4") & (df["setup"] == "llm")]
        if len(df):
            out.append(f"On Chop Chop, an open-source Unity game with no planted bugs, agent v8.4 filed {int(df['reports'].sum())} reports in "
                       f"{len(df)} runs. {int(df['false'].sum()) or 'None'} of them were false.")
    return out


def payload(runs: list[dict]) -> dict:
    ids = pd.read_csv(EVAL / "benchmark_unity_v2.csv")
    agent = ids[ids["setup"] == "llm"]
    found = [{int(x) for x in str(v).split()} for v in agent["found_ids"]]
    ordered = sorted(runs, key=lambda r: (RUN_ORDER.index(setup_of(r)) if setup_of(r) in RUN_ORDER else 9, -len(r["bugs"]) if setup_of(r) != "llm" else 0))
    # open on an agent run with no false reports
    ordered.sort(key=lambda r: r["run_id"] != "20261211-193614-22d2")
    bugs = []
    for i, (name, _) in SEEDED.items():
        clip = next(({"clip": u, "clipWho": WHO.get(setup_of(r), "agent"), "clipStep": b["step"]} for r in ordered for b in r["bugs"]
                     if seeded_id(b) == i and (u := clip_url(r["clip_base"], b.get("clip")))), {})
        bugs.append({"id": i, "name": name, "what": WHAT[i], "hits": sum(i in f for f in found), **clip})
    clips = [("v6_physics_launch_plaza.gif", "Town centre: a crate launches the player into the air."),
             ("v6_fall_through_hole_alley.gif", "Town centre: the player falls through a hole in the alley floor.")]
    return {"level": (ROOT / "unity/Assets/Playtester/Resources/level1.txt").read_text(encoding="utf-8"),
            "bugs": bugs, "agentRuns": len(agent), "agentMean": sum(map(len, found)) / max(1, len(found)),
            "demos": demos(runs), "runs": [run_view(r) for r in ordered], "stages": stages(), "notes": notes(),
            "clips3d": [{"src": f"{RAW}docs/evaluation/clips3d/{f}", "text": t} for f, t in clips]}


def textures() -> str:
    """The Poly Haven texture sets (see fetch_textures.py), as data URLs, because the page is one file."""
    sets = json.loads((TEXTURES / "sets.json").read_text(encoding="utf-8"))
    url = lambda f: "data:image/webp;base64," + base64.b64encode((TEXTURES / f).read_bytes()).decode()
    return json.dumps({k: {"mean": v["mean"], **{m: url(f"{k}_{m}.webp") for m in ("col", "nor", "arm")}} for k, v in sets.items()})


def build(runs: list[dict]) -> str:
    read = lambda n: (FRONT / n).read_text(encoding="utf-8")
    font = lambda n: base64.b64encode((FRONT / "fonts" / n).read_bytes()).decode()
    faces = "".join(f'@font-face{{font-family:"{fam}";font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,{font(f)}) format("woff2")}}'
                    for fam, w, f in [("Jersey 10", 400, "jersey-10-latin-400-normal.woff2"),
                                      ("Atkinson Hyperlegible", 400, "atkinson-hyperlegible-latin-400-normal.woff2"),
                                      ("Atkinson Hyperlegible", 700, "atkinson-hyperlegible-latin-700-normal.woff2")])
    data = json.dumps(payload(runs), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = read("index.html")
    for mark, text in (("STYLE", read("style.css").replace("/*__FONTS__*/", faces)), ("CORE", read("core.js")), ("ART", read("art.js")),
                       ("THREE", read("vendor/three.min.js")), ("TEXTURES", textures()), ("SCENE", read("scene3d.js")), ("PAGE", read("page.js")), ("DATA", data)):
        html = html.replace(f"/*__{mark}__*/", text)
    return html
