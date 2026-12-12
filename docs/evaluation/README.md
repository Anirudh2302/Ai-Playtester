# Benchmark results (Unity build, 2026-12-11)

12 seeded bugs on, 3 runs x 1000 steps per setup, scored with `playtester/eval/ground_truth.py`.
Per-run rows: `benchmark_unity_v2.csv`, produced by `python scripts/rescore.py sample_runs/benchmark_v2 --out docs/evaluation/benchmark_unity_v2.csv`
from the saved run folders in `sample_runs/benchmark_v2/` (bug lists, reports, GIF clips, decision logs).
`benchmark_unity_v2_raw.csv` is the benchmark script's own output before the bug 9 matcher was tightened.
Hardware: RTX 4070 Laptop (8 GB), Qwen3-VL 4B instruct on Ollama.

| Setup | Recall | Precision | Tiles covered | Levels completed / run | Seconds/run | Bugs found (any run) |
|---|---|---|---|---|---|---|
| Random | 0.083 | 1.00 | 6.7 | 0.00 | 67 | 4 |
| Heuristic explorer | 0.222 | 1.00 | 60.7 | 0.00 | 67 | 1, 2, 4 |
| RL explorer (PPO) | 0.222 | 1.00 | 130.3 | 2.67 | 67 | 1, 6, 8 |
| LLM agent (Qwen + RL tool + probes) | 0.583 | 0.90 | 159.0 | 1.67 | 474 | 1-7, 10 |
| LLM agent, heuristic explorer (ablation) | 0.611 | 1.00 | 117.7 | 1.33 | 411 | 1-7, 9, 10 |

Never found: 11 (respawn death loop), 12 (HUD overlap). Bug 8 (particle FPS drop) only by the RL explorer.

Before targeted probes (same day, re-scored with the current ground truth): LLM agent 0.167 recall / 0.78 precision,
ablation 0.250 / 1.00.

Notes and threats to validity
- The QA probes and debug teleports were written by the same person who seeded the bugs; they encode generic tester
  heuristics (pause mid-air, double pickup, approach locks from both sides, die repeatedly, ride moving platforms) but
  their teleport targets are the level's interactive objects. The held-out level below tests this.
- After the runs, the bug 9 matcher was tightened (it accepted any title containing "texture"): "white block appears to be a placeholder texture"
  described the particle overdraw (bug 8's visual symptom), not the missing texture.
- n = 3 runs per setup; differences between the two LLM setups are within run-to-run noise.


## Held-out level 2 (2026-12-11)

Level 2 (`unity/Assets/Playtester/Resources/level2.txt`) has a new layout with the same 12 seeded bug types. The RL
explorer was never trained on it and the prompts and probes were not changed for it; the level file supplies its own
named zones and debug teleports. Same protocol: 3 runs x 1000 steps per setup. Per-run rows: `benchmark_unity_level2.csv`.

| Setup | Recall | Precision | Tiles covered | Levels completed / run | Reports | Replay-confirmed | Seconds/run |
|---|---|---|---|---|---|---|---|
| Random | 0.083 | 1.00 | 6.7 | 0.00 | 3 | 3 (100%) | 76 |
| Heuristic explorer | 0.278 | 1.00 | 82.7 | 0.00 | 13 | 10 (77%) | 94 |
| RL explorer (PPO, trained on level 1) | 0.195 | 1.00 | 147.0 | 4.67 | 8 | 4 (50%) | 84 |
| **LLM agent (Qwen + RL tool + probes)** | **0.667** | 1.00 | 163.7 | 2.67 | 45 | 18 (40%) | 506 |
| LLM agent, heuristic explorer (ablation) | 0.639 | 1.00 | 148.3 | 2.00 | 34 | 15 (44%) | 478 |

The LLM agent's recall on the unseen level (0.667, 8 of 12 in every run) is at least as high as on level 1 (0.583), and
the RL explorer's own policy transfers: it clears level 2 about 4.7 times per 1000 steps. Bugs 11 and 12 were again
never found; bug 1 (wall collider gap, approached from the right on level 2) only once.

## Replay check (level 1 rerun, 2026-12-11)

Every rule-oracle finding is replayed at report time on the same game process: reset to the finding's start point
(spawn or debug teleport), feed the recorded actions, and confirm if the same oracle fires again
(`playtester/reporting/report.py::verify_repro`). Vision-only findings are left unconfirmed. Per-run rows:
`benchmark_unity_v3_level1.csv`.

| Setup | Recall | Precision | Reports | Replay-confirmed |
|---|---|---|---|---|
| RL explorer | 0.167 | 1.00 | 6 | 2 (33%) |
| LLM agent | 0.584 | 1.00 | 22 | 16 (73%) |

Why some real bugs do not replay: the patrolling enemy and the moving platform are driven by game time, which a level
reset does not rewind, so a long input sequence can meet them at different moments; frame-rate findings depend on
timing. Deterministic replay (resetting game time and the RNG with the level) is the main fix to make next. Reports per
run are also higher than unique bugs on level 2 (45 reports for 24 bug finds): the same bug reached from different
zones is reported more than once, so deduplication across zones is the other improvement.
