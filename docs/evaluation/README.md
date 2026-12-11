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
  their teleport targets are the level's interactive objects. A held-out level with unseen bugs is the fair next test.
- After the runs, the bug 9 matcher was tightened (it accepted any title containing "texture"): "white block appears to be a placeholder texture"
  described the particle overdraw (bug 8's visual symptom), not the missing texture.
- n = 3 runs per setup; differences between the two LLM setups are within run-to-run noise.
