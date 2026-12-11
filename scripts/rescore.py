"""Re-score saved benchmark runs with the current ground truth (no new game runs).

  python scripts/rescore.py sample_runs/benchmark_v2 --out docs/evaluation/benchmark_unity_v2.csv

LLM visual findings are de-duplicated by title the same way the live agent now does it.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playtester.eval.ground_truth import SEEDED, score  # noqa: E402
from playtester.oracles.rules import Finding  # noqa: E402


def dedupe(bugs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for b in bugs:
        sig = Finding(b["kind"], b["title"], b["step"], tuple(b["position"]), b["zone"]).signature
        if sig not in seen:
            seen.add(sig)
            out.append(b)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("root")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    seeded = list(SEEDED)
    rows = []
    for setup_dir in sorted(Path(a.root).iterdir()):
        for i, run in enumerate(sorted(d for d in setup_dir.iterdir() if (d / "bugs.json").exists())):
            bugs = dedupe(json.loads((run / "bugs.json").read_text()))
            m = json.loads((run / "metrics.json").read_text())
            s = score(bugs, seeded)
            rows.append({"setup": setup_dir.name, "run": i, "run_id": run.name, "found_ids": " ".join(map(str, s["found_ids"])),
                         "recall": s["recall"], "reported": s["reported"], "precision": s["precision"],
                         "coverage_tiles": m.get("coverage_tiles"), "levels_completed": m.get("levels_completed"),
                         "llm_calls": (m.get("llm_usage") or {}).get("calls", 0), "seconds": m.get("wall_seconds")})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    by = {}
    for r in rows:
        by.setdefault(r["setup"], []).append(r)
    for s, rs in by.items():
        avg = lambda k: sum(float(x[k] or 0) for x in rs) / len(rs)  # noqa: E731
        print(f"{s:14} recall {avg('recall'):.3f}  precision {avg('precision'):.3f}  tiles {avg('coverage_tiles'):.1f}  "
              f"levels {avg('levels_completed'):.2f}  ids {sorted({i for x in rs for i in x['found_ids'].split()}, key=int)}")


if __name__ == "__main__":
    main()
