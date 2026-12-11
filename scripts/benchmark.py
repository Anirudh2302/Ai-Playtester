"""Benchmark setups against the seeded bugs and write results/benchmark.csv.

Examples:
  python scripts/benchmark.py --setups random,explorer --runs 5 --steps 1500          # mock game, no GPU
  python scripts/benchmark.py --setups random,explorer,rl,llm --build Builds/Windows/GlitchGarden.exe
Setups: random | explorer (heuristic) | rl (trained PPO) | llm (Qwen + RL tool) | llm-heuristic (ablation)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playtester.agent import run_playtest  # noqa: E402
from playtester.config import RunConfig  # noqa: E402
from playtester.eval.ground_truth import MOCK_SUPPORTED, SEEDED, score  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--setups", default="random,explorer")
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--seeds", default="", help="Explicit run seeds, e.g. 2 or 0,2 (overrides --runs)")
    p.add_argument("--steps", type=int, default=1500)
    p.add_argument("--build", default="")
    p.add_argument("--level", type=int, default=1, help="2 = held-out level the agent was never trained on")
    p.add_argument("--model", default="")
    p.add_argument("--out", default="results/benchmark.csv")
    a = p.parse_args()

    seeded = list(SEEDED) if a.build else MOCK_SUPPORTED
    rows = []
    for setup in a.setups.split(","):
        for run in ([int(x) for x in a.seeds.split(",")] if a.seeds else range(a.runs)):
            cfg = RunConfig(bug_seed=seeded, max_steps=a.steps, seed=run, unity_build_path=a.build, level=a.level,
                            out_dir=f"runs/benchmark/{setup}" + (f"-level{a.level}" if a.level != 1 else ""), use_llm=setup.startswith("llm"),
                            policy={"random": "random", "rl": "rl"}.get(setup, "explorer"))
            if setup == "llm-heuristic":  # ablation: LLM with the heuristic explorer instead of RL
                cfg.policy = "heuristic"
            if a.model:
                cfg.llm_model = a.model
            t0 = time.time()
            try:
                summary = run_playtest(cfg)
            except Exception as err:  # keep benchmarking; record the failure
                print(f"RUN FAILED: {setup} run {run}: {err!r}")
                continue
            bugs = json.loads(Path(summary["dir"], "bugs.json").read_text())
            s = score(bugs, seeded)
            first = min((b["step"] for b in bugs if any(SEEDED[i][1](b) for i in seeded)), default=None)
            row = {"setup": setup, "level": a.level, "run": run, "model": summary["llm"], **{k: s[k] for k in
                   ("seeded", "found", "recall", "reported", "precision")},
                   "found_ids": " ".join(map(str, s["found_ids"])), "first_bug_step": first,
                   "reproduced": summary["bugs_confirmed"],
                   "levels_completed": summary.get("levels_completed", 0),
                   "coverage_tiles": summary["coverage_tiles"], "steps": summary["steps"],
                   "llm_calls": summary["llm_usage"].get("calls", 0), "seconds": round(time.time() - t0, 1)}
            rows.append(row)
            print(row)
            _write(a.out, rows)  # after every run, so a later failure loses nothing
    print("Wrote", a.out)


def _write(out: str, rows: list[dict]) -> None:
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
