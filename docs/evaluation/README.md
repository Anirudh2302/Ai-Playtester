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

## 3D: Glitch City (Unity 6.7, URP, 2026-12-12)

A second, separate game: a 120 x 120 m town with 12 seeded 3D bugs (`unity3d/`), driven over the engine-agnostic
playtester protocol through the Unity SDK (`sdk/unity/com.aiplaytester.sdk`), not ML-Agents. Bugs are real engine
faults where possible: a floor slab without a collider (1), a collider without a renderer (2), a building without
colliders (3), a corner that holds the player (4), a crate that launches the player (5), input locked after pausing
mid-sprint (6), a genuine `NullReferenceException` in `VendingMachine.Dispense` (7), a busy loop that drops the frame
rate in the market (8), a missing-texture checker on a billboard (9), a door that opens without its key (10), a respawn
point under the map (11), a coin that is not counted (12). 3 runs x 600 steps per setup, local `qwen3-vl:4b-instruct`.
"Clean" runs use the same build with no bugs switched on, so every report there is a false positive.

### Final results (v6 for the LLM agent, v5 for the baselines; the baselines are deterministic)

| Setup | Recall | Precision | Reports / run | Replay-confirmed | False reports on the clean build | Coverage (2 m cells) | Seconds / run |
|---|---|---|---|---|---|---|---|
| Random | 0.083 | 1.00 | 1 | 100% | – | 20 | 56 |
| Frontier explorer | 0.111 | 1.00 | 1.7 | 100% | – | 137 | 70 |
| **LLM agent (probes + look-around + replay)** | **1.000** | **1.00** | 14 | 13 of 14 (the visual one cannot replay) | **0 in 3 runs** | 123 | 200 |

### How the agent got there: six rounds on the real build

| Round | LLM recall | Precision | Clean-build reports | What the round showed | Fix |
|---|---|---|---|---|---|
| v1 | 0.167 | 0.43-0.60 | – | Repeated one probe from step ~264 (3 cells covered); reported "Coins 0 while a coin is visible" 8 times | Redirect repeated probe/spot pairs; drop HUD readings; one visual report per area |
| v2 | 0.833 | 1.00 | – | Never probed the alley (bug 1); vision went quiet, missing the billboard (bug 9) | `look_around` vision probe; street sweeps; `--clean` mode |
| v3 | 0.917 | 1.00 | 0 / 2 runs | Reached the billboard but missed it: a 2x2 mosaic shrank each view to ~384x216 (0/3 seen); one view alone: 3/3 | One vision call per view |
| v4 | 1.000 | 0.93-1.00 | 1 / 2 runs | The player capsule in shade called "blue object floating in air" | Ask the model to look again |
| v5 | 1.000 | 0.93-1.00 | 2 / 3 runs | Looking again confirmed 5/5 claims, 2 of them wrong; a decide-step path filed one unchecked | Counterfactual check: grey out the player's screen area and re-inspect; decide-step anomalies logged only |
| v6 | 1.000 | 1.00 | 0 / 3 runs | The mask kept all 3 true billboard sightings and removed the one player hallucination | – |

Per-run rows: `benchmark3d_unity_v1.csv` to `benchmark3d_unity_v6.csv`. Evidence clips: `clips3d/`.

**Read with care.** These six rounds were tuned on this one city with these 12 bugs, so recall 1.0 is a tuned-on
number, like level 1 of the 2D game, not a generalisation result. Most fixes are generic (stop loops, check vision
claims counterfactually, inspect one view at a time), but a held-out 3D layout with different bugs is the test that
would show it; it is the next step. The model's own self-check was useless (it confirmed its own false claims), while a
cheap counterfactual test worked: a finding for the report and for anyone building on small local VLMs.
