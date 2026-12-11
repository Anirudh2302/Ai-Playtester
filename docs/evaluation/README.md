# Benchmark results (Unity build, 2026-12-11)

12 seeded bugs on, 3 runs x 1000 steps per setup, scored with `playtester/eval/ground_truth.py`.
Raw per-run rows: `benchmark_unity_v2.csv` (run on the author's PC: RTX 4070 Laptop, Qwen3-VL 4B instruct on Ollama).

| Setup | Recall | Precision | Tiles covered | Seconds/run | Bugs found (any run) |
|---|---|---|---|---|---|
| Random | 0.083 | 1.00 | 6.7 | 67 | 4 |
| Heuristic explorer | 0.222 | 1.00 | 60.7 | 67 | 1, 2, 4 |
| RL explorer (PPO) | 0.222 | 1.00 | 130.3 | 67 | 1, 6, 8 |
| LLM agent (Qwen + RL tool + probes) | 0.583 | 0.93 | 159.0 | 474 | 1-7, 10 |
| LLM agent, heuristic explorer (ablation) | 0.611 | 1.00 | 117.7 | 411 | 1-7, 9, 10 |

Never found: 11 (respawn death loop), 12 (HUD overlap). Bug 8 (particle FPS drop) only by the RL explorer.

Before targeted probes (same day, re-scored with the current ground truth): LLM agent 0.167 recall / 0.78 precision,
ablation 0.250 / 1.00.

Notes and threats to validity
- The QA probes and debug teleports were written by the same person who seeded the bugs; they encode generic tester
  heuristics (pause mid-air, double pickup, approach locks from both sides, die repeatedly, ride moving platforms) but
  their teleport targets are the level's interactive objects. A held-out level with unseen bugs is the fair next test.
- One run was re-scored by hand after tightening the bug 9 matcher: "white block appears to be a placeholder texture"
  described the particle overdraw (bug 8's visual symptom), not the missing texture.
- n = 3 runs per setup; differences between the two LLM setups are within run-to-run noise.
