"""Benchmark the 3D agent: recall and precision against the 12 seeded 3D bugs, per setup.

Setups: random | explorer | explorer_spread (the explorer, moved to a new start point every 100 steps) |
tests (the QA tests at random, without any model: no survey, no vision) |
llm | llm_random (ablation: same menu of tests, but the pick is random instead of the model's).

    python scripts/benchmark3d.py --game mock --setups random,explorer,llm --runs 3
    python scripts/benchmark3d.py --game mock --level 2 --setups random,explorer --runs 3   # held-out map
    python scripts/benchmark3d.py --game Builds/City3D/City3D.exe --setups random,explorer,llm --runs 3
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

from playtester.agent3d.graph import run_playtest3d
from playtester.cli import open_game3d
from playtester.config import RunConfig
from playtester.eval.ground_truth3d import seeded_3d


def score(bugs: list[dict], seeded: list[int], level: int = 1) -> dict:
    SEEDED_3D = seeded_3d(level)
    found = {i for i in seeded if any(SEEDED_3D[i][1](b) for b in bugs)}
    matched = [b for b in bugs if any(SEEDED_3D[i][1](b) for i in seeded)]
    return {"found": len(found), "found_ids": " ".join(map(str, sorted(found))),
            "recall": round(len(found) / len(seeded), 3) if seeded else None, "reported": len(bugs),
            "precision": round(len(matched) / len(bugs), 3) if bugs else None}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--game", default="mock")
    p.add_argument("--port", type=int, default=7777)
    p.add_argument("--setups", default="random,explorer")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--steps", type=int, default=1000)
    p.add_argument("--model", default="")
    p.add_argument("--out", default="results/benchmark3d.csv")
    p.add_argument("--level", type=int, default=1, help="map: 1 = town centre (tuned on), 2 = harbour district (held out)")
    p.add_argument("--clean", action="store_true", help="no seeded bugs: every report is a false positive")
    a = p.parse_args()
    seeded, rows = ([] if a.clean else list(seeded_3d(a.level))), []
    for setup in a.setups.split(","):
        for run in range(a.runs):
            cfg = RunConfig(bug_seed=seeded, max_steps=a.steps, level=a.level, seed=run, out_dir=f"runs/benchmark3d/{setup}",
                            use_llm=setup.startswith("llm"), policy=setup if setup in ("random", "explorer_spread", "tests") else "explorer",
                            choice="random" if setup == "llm_random" else "model")
            if a.model:
                cfg.llm_model = a.model
            t0 = time.time()
            try:
                summary = run_playtest3d(cfg, open_game3d(a.game, a.port, cfg))
            except Exception as err:
                print(f"RUN FAILED: {setup} run {run}: {err!r}")
                continue
            bugs = json.loads(Path(summary["dir"], "bugs.json").read_text())
            row = {"setup": setup, "game": summary["game"], "run": run, "model": summary["llm"], "level": a.level, "seeded": len(seeded),
                   **score(bugs, seeded, a.level), "reproduced": summary["bugs_confirmed"],
                   "coverage_cells": summary["coverage_tiles"], "steps": summary["steps"], "chosen_by_model": summary.get("chosen_by_model", 0),
                   "llm_calls": summary["llm_usage"].get("calls", 0), "seconds": round(time.time() - t0, 1)}
            rows.append(row)
            print(row)
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            with open(a.out, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    print("Wrote", a.out)


if __name__ == "__main__":
    main()
