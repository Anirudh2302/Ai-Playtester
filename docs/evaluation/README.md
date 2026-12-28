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

## 3D held-out map: the harbour district (2026-12-16)

The agent code was frozen at tag `agent3d-frozen-v6` (the version that scored 1.0 above) before map 2 was designed.
Map 2 (`unity3d/Assets/City/Resources/city_layout2.json`, launch flag `-level 2`) is a new layout with new place names:
square, warehouse, shops, garden, pier, depot, loading bay, pallets, kiosk, fountain, poster and harbour. It has the
same 12 bug types, each in a different spot. Nothing in the agent, probes, prompts or oracles was changed after
seeing map 2. Both maps pass all 31 checks of `check_game3d.py` on the Unity build, so the bugs are there and
reachable. The setup is the same as before: 3 runs x 600 steps per setup, local `qwen3-vl:4b-instruct`.

| Setup | Recall, map 1 (tuned on) | Recall, map 2 (held out) | Precision, map 2 | False reports, clean map 2 |
|---|---|---|---|---|
| Random | 0.083 | 0.083 | 1.00 | – |
| Frontier explorer | 0.111 | 0.083 (0.00-0.17) | 1.00 | – |
| **LLM agent** | **1.000** | **0.278** (0.17, 0.33, 0.33) | **1.00** | **0 in 3 runs** |

Per-run rows: `benchmark3d_unity_map2.csv`.

**Found on map 2:**
- Bug 3 (warehouse without colliders) and bug 8 (frame drop in the warehouse) in every run.
- Bug 6 (input locked after pausing) and bug 9 (missing texture on the poster) in 2 of 3 runs.

**Never found:** 1 (pier hole), 2 (invisible garden fence), 4 (loading-bay corner), 5 (pallets), 7 (kiosk),
10 (depot door), 11 (respawn under the map) and 12 (coin).

**Why recall fell.** The probes that did transfer do not depend on place names:
- `pause_while_moving` runs anywhere.
- `look_around` runs everywhere.
- `walk_into_walls` matched "warehouse" through its keyword "house".

Every missed bug sits behind a probe whose place keywords were written in map 1's vocabulary:

| Probe | Map 1 keywords | Map 2 place it needed | Bug lost |
|---|---|---|---|
| `squeeze_corners` | "corner", "garage" | loading_bay | 4 |
| `push_props` | "crate" | pallets | 5 |
| `double_interact` | "vending", "machine" | kiosk | 7 |
| `door_without_key` | "garage", "door" | depot | 10 |
| `die_and_respawn` | "canal", "water" | harbor | 11 |
| `collect_and_check` | "coin" | fountain | 12 |
| `sweep_open_ground` | "park", "alley", "square" | garden, pier | 2, 1 |

The 4B model seldom names a place for a probe. The tool layer then picks one by keyword (`default_spot`,
`spots_for`), and with no match the probe runs from the spawn, where there is nothing to find.

**What this means.** The map-1 score of 1.0 rested heavily on place names that happened to match hand-written keywords.

The parts that did generalise:
- the oracles;
- the counterfactual vision check, which found bug 9 on a new object in a new place with zero false reports;
- precision, which held at 1.00 on map 2.

The part that did not is the spatial step: choosing where to run which test. On map 1 the place names were doing
work that should have been the model's. This is the main generalisation finding of the 3D phase. It matches the 2D
result (level 2: 0.667, down from tuned-on level 1), but the 3D drop is much steeper because more of the 3D agent's
success came from keyword routing.

## Closing the gap: agent v7, and a third held-out map (2026-12-16)

**The fix (v7).** Before testing, the agent visits every point of interest once. It asks the vision model two
things about the view there:
- which probes fit, given a short "what you would see" hint per probe;
- whether there is a rendering bug, checked with the same player-mask counterfactual as `look_around`.

The answers decide where each probe runs. A place literally named for a probe still comes first. No map-2 or map-3
words were added anywhere.

**Development rounds on maps 1 and 2.** Map 2 is no longer held out from here on. Each round has 3 seeded runs
and 3 clean runs per map.

| Round | Map 1 recall | Map 2 recall | Clean reports | What the round showed | Fix |
|---|---|---|---|---|---|
| v6 | 1.000 | 0.278 | 0 | Probes placed by map-1 keywords | Survey each place with the model |
| v7 | 0.722 (0.92, 0.58, 0.67) | 0.917 | 0 | The survey called the player capsule "a blue pill-shaped collectible", so collect_and_check fitted everywhere and used up the budget. The billboard was seen in the survey but never inspected. | Mask the player in the survey; inspect each surveyed view; every probe once before any repeat |
| v7.1 | 0.528 | 0.167 | 0 | The model chose "explore" at nearly every decision (0 probes in two runs). The mask hid the very object each teleport faces. | Survey the real frame (the prompt names the player); a test plan first, then exploring alternates with untried probe/place pairs; ignore masked rechecks that describe the grey mask |
| **v7.2** | **0.944** | **0.861** | **0 in 6 runs** | Corner and door placement still depend on how the model reads one view | **frozen** (commit `96271d5`) |

Per-run rows:
- v7: `benchmark3d_unity_v7_map1.csv` and `benchmark3d_unity_v7_map2.csv`;
- v7.1: `benchmark3d_unity_v71_dev.csv`;
- v7.2: `benchmark3d_unity_v72_dev.csv`.

v7.1 is kept on purpose. It shows how sensitive a 4B model's tool choice is to small prompt changes, and why the
probe schedule needs a guardrail.

**Map 3, the campus: the real held-out test.** It was designed after v7.2 was frozen. It has a new layout and new
names: quad, library, lawn, boardwalk, boiler room, bins, cashpoint, stairwell, statue, noticeboard, river and gym.
The spawn faces east, the frame-rate drop sits in its own building (the gym) and not beside the clipping bug, and
the teleports have different headings. All three maps pass 31/31 game checks on the Unity build.

| Setup (3 x 600 steps) | Map 1 (developed on) | Map 2 (dev from v7) | **Map 3 (held out)** | Precision, map 3 | False reports, clean map 3 |
|---|---|---|---|---|---|
| Random | 0.083 | 0.083 | 0.083 | 1.00 | – |
| Frontier explorer | 0.111 | 0.083 | 0.139 | 1.00 | – |
| LLM agent v6 | 1.000 | 0.278 (held out) | – | – | – |
| **LLM agent v7.2** | 0.944 | 0.861 | **0.833** (0.83, 0.75, 0.92) | **1.00** | **0 in 3 runs** |

Per-run rows: `benchmark3d_unity_map3.csv`.

**Found on map 3:**
- In every run: the hole, the invisible wall, the building with no colliders, the physics launch, the input lock,
  the cashpoint crash, the door, the respawn death loop and the coin.
- The noticeboard texture in 2 of 3 runs, and the gym frame drop in 1 of 3.

**Never found:** the stairwell corner trap. The survey described the stairwell as "a paved street" every time, so
`squeeze_corners` never ran there. The same weakness showed on map 2.

**Caveat.** In one run, the masked recheck that kept the noticeboard report said "missing texture on central
object". That may describe the grey mask rather than the sign. The report was correct, but the check was weak there.

**Correction (2026-12-22).** Maps 2 and 3 kept map 1's distances from start point to target, which helped this score. On
an unseen map with new distances the same agent found 0.58. See the farm test at the end.

**Reading.** The honest generalisation number for the frozen agent is about **0.83 recall on an unseen map, with
no false reports**. It is about 6 to 10 times the baselines, below the 1.0 that was tuned on map 1, and well above
v6's 0.28 on its first unseen map.

What still limits it is spatial judgement from a single view by a 4B model:
- telling a corner from a street;
- telling a gate from a wall;
- deciding which building is worth walking into.

What carried over cleanly:
- the oracles;
- the replay check (all but one or two reports per run replay);
- the counterfactual vision check.

## A real third-party game: Chop Chop (2026-12-21)

Every test above uses games written for this project, with bugs planted on purpose. This one does not.
[Chop Chop](https://github.com/UnityTechnologies/open-project-1) is Unity's open-source 3D action-adventure
(Apache 2.0, Unity 2020.3, commit `608eac9`). No bug was planted and no game script was changed. The connector is in
[`integrations/chop-chop`](../../integrations/chop-chop/README.md).

**Setup.** Agent v7.2, with its decision-making unchanged, on 42 start points in 9 locations. Four LLM runs (one first
run, then three) and three runs of the coverage explorer, 1,000 steps each. Before the first LLM run, the rule checks
were changed in two ways after seeing this game: falling no longer counts as a physics launch, and errors are named by
where they happen.

There is no list of true bugs, so **recall cannot be measured**. Each report was judged by Claude from the clip, the
log, the game's source and, for some, extra replays. The project's author has not independently reviewed the verdicts.

| Setup | Runs | Reports | Real | False | Real reports confirmed by automatic replay | Seconds per run |
|---|---|---|---|---|---|---|
| LLM agent v7.2 | 4 | 17 | 12 | 5 | 11 of 12 | 413-534 |
| Coverage explorer | 3 | 2 | 2 | 0 | 1 of 2 | 74-127 |

Per-run rows: `chop_chop_runs.csv`. The same bug is counted once per run, so the 14 real reports are
**4 different errors from 3 causes**:

| Problem | Found by | Cause |
|---|---|---|
| `NullReferenceException` when an enemy notices the player, and another when it loses them | LLM agent, 4 of 4 runs | `GameStateSO` creates its enemy list in `Start()`, which Unity does not call on a ScriptableObject. The error comes before the switch to the Combat state, so that switch is never reached |
| "Stop can only be called on an active agent that has been placed on a NavMesh" as Town Market loads | LLM agent, 4 of 4 runs | `StopAgentSO` does not check `isOnNavMesh`, although the game's other movement actions do. No visible effect was seen |
| The player walks along the seabed off the Beach and falls forever, with no respawn | Explorer, 2 of 3 runs | The game's `FallCatcher` is placed only in Town Market. Only the Beach fall was seen in these runs; the Forest one came later, with v8 |

**What this shows**
- The connector and the rule checks carry over to a game the project did not write, and they find real faults.
- **The vision model did not find any of them.** It answered "explore" in all 173 decisions, so the redirect code
  chose every probe. Its contribution was the survey of start points.
- The first two problems had already appeared in the logs while the connector was being checked, so the LLM runs
  rediscovered them. The endless fall was the only new find, and it came from the explorer without the model.
- The LLM setup reached the enemy and Town Market errors because it starts at many places. The explorer always starts
  on the Beach. The comparison is therefore of whole setups, not of the model alone.
- All 5 false reports were "player is stuck": 2 were a drowned player waiting to respawn, and 3 were a player held
  against a tree or rock by an attacking enemy. Four of the 5 also passed the replay check, so **replay confirms that
  something repeats, not that it is a bug**.
- `walk_into_walls` used about 40% of the steps, and no probe ran in the Forest.

**Limits.** Few runs, one game, and combat, dialogue, cooking and quests were barely exercised. None of the three
problems matches a title in the game's 31 open issues, but its closed issues were not checked, so they may have been
reported before. Nothing has been reported to the game's makers.

The next section covers what was changed because of these runs.

## Agent v8: the model picks its tests, and "stuck" is checked (2026-12-22)

The Chop Chop runs showed two problems: the model never chose a test, and every false report said "player is stuck".

**What changed from v7.2 to v8.4**
- **A menu instead of a free answer.** Code builds a short, shuffled list of concrete tests (a probe and a place, with
  what the survey saw there), and the model answers with a number. The test it names is the test that runs, and every
  decision records who chose it.
- **"Stuck" is checked before it is reported.** The agent tries to walk away first and ignores a dead player. A spot
  that only jumping gets out of is reported as that, with low severity.
- **Tests are spread out.** Every probe runs once, no probe may use more than 30% of a run, exploring is capped at 20%,
  less-tested areas come first, and quick tests are also offered where the survey pointed to nothing.
- **A new picture check.** The player is painted out with the scene beside it. The old grey block drew attention to
  itself: on map 3 the model saw the broken sign in every v8.3 run and then described the block instead. Magenta
  pixels, the engine's colour for a missing texture, now also count as evidence.
- **Two comparison setups.** `llm_random` uses the same menu with a random pick. `explorer_spread` is the explorer
  with a new start point every 100 steps and no model.

### Glitch City (planted bugs, 3 runs x 600 steps per map)

| Setup | Map 1 | Map 2 | Map 3 | All 9 runs | False reports, clean map 3 |
|---|---|---|---|---|---|
| LLM agent v7.2 | 0.944 | 0.861 | **0.833 (held out)** | 0.880 | 0 in 3 runs |
| LLM agent v8.0 | 0.861 | 0.750 | 0.667 | 0.759 | 0 in 3 runs |
| LLM agent v8.3 | 0.889 | 0.833 | 0.778 | 0.833 | 0 in 3 runs |
| **LLM agent v8.4** | 0.972 | 0.833 | 0.944 | **0.917** | 0 in 3 runs |
| v8.4 menu, random picks | – | – | 0.889 | – | – |

Every report on a seeded map matched a planted bug, in every version. Per-run rows: `benchmark3d_unity_v80.csv`,
`benchmark3d_unity_v83.csv` and `benchmark3d_unity_v84.csv`. v8.1 was stopped before a run finished, and v8.2 was
replaced before it was run.

**Read with care.**
- **v8.4 has no held-out result.** v8.1 to v8.4 were changed after looking at what was missed on these three maps, so
  its scores are tuned-on numbers. The fair generalisation number is still v7.2's 0.833 on map 3.
- v8.4 found 99 of 108 bugs over nine runs and v7.2 found 95. With three runs per map, that gap can be chance.
- v8.0 was worse than v7.2 because its menu left out any probe the survey had placed nowhere.

### Chop Chop (no planted bugs, 1,000 steps per run)

| Setup | Runs | Reports | Real | False |
|---|---|---|---|---|
| LLM agent v7.2 | 4 | 17 | 12 | 5 |
| LLM agent v8.0 | 4 | 12 | 12 | 0 |
| LLM agent v8.3 | 3 | 10 | 9 | 1 |
| **LLM agent v8.4** | 3 | 9 | 9 | 0 |
| v8.4 menu, random picks | 3 | 9 | 9 | 0 |
| v8.4 `explorer_spread`, no model | 3 | 9 | 9 | 0 |

Per-run rows, with the other setups of v8.0 and v8.3: `chop_chop_v8_runs.csv`. The verdicts were made the same way as
before, by Claude and not independently reviewed. The v8.3 false report called the game's own dotted silhouette of a
hidden player a missing texture.

**Found since v7.2**, both by `explorer_spread`, which uses no model:
- **A second endless fall, in the Forest.** Holding forward from one villager for about 90 steps leads into the sea and
  off the edge of the seabed. The cause is the same missing `FallCatcher`. It turned up once per round, always in the
  run with the same random seed, so that is one find and not three.
- **A pocket between rocks in Town Market's water** that the player can only jump out of. Minor.

**What the model adds.** It now picks nearly every test (116 of 119 decisions in the v8.4 Chop Chop runs), but its
picks are not clearly better than random ones: 0.944 against 0.889 on map 3, which is 2 bugs over 3 runs, and the same
errors on Chop Chop. The gain over v7.2 comes from the menu, the wider spread and the checks. The model's clear
contribution is seeing the missing texture, found in 11 of 12 seeded v8.4 runs. No rule check covers that bug.

**Still weak**
- Placing a test from one view. On map 2 the door test went to the wrong place in 2 of 3 runs.
- Falls that need a long walk. No setup with the model found either endless fall.
- The replay check does not look at errors raised while a place is loading, so some real errors stay unconfirmed.

**Next.** Freeze v8.4 and test it on a map or game it has never seen: done in the next section.

## Held-out test of v8.4: the farm (planned 2026-12-22, before any run)

This plan was committed before the agent played the new map. Results go below it.

**A weakness in the earlier maps.** While drawing this map I measured how far each start point stands from the thing
it faces. On maps 1, 2 and 3 the nine distances measured are identical: 12 m to the hole, 1.5 m to the building without
colliders, 3 m to the corner, 3 m to the water, 13 m to the invisible wall, 1.5 m to the crate, 2 m to the machine,
6.5 m to the door and 4 m to the coin. The agent's tests are fixed walks whose lengths were written on map 1. So maps 2
and 3 were new in layout, names and headings, but **not in distance**, and v7.2's 0.833 on map 3 had that help.

**The new map.** A farm of 140 x 140 m, designed after v8.4 was merged (`71fb6df`): fields instead of streets, 15 start
points instead of 12, five of them facing their target diagonally, and three places with nothing wrong (a stable, a log pile
and compost bays). It has the same 12 bug types. It comes in two versions that differ only in their start points:

| Version | Start points | What it tests |
|---|---|---|
| **Map 4** (`-level 4`) | The distances as first drawn, before they were compared with the agent's walks: 2 to 18 m | A new place with new distances. **This is the main result** |
| Map 5 (`-level 5`) | Moved along their own heading to the distances of maps 1-3 | A new place only, comparable with map 3 |

**Rules**
- The agent is v8.4 as merged. No change to the agent, probes, prompts or rule checks until every run below is done.
- 600 steps per run, `qwen3-vl:4b-instruct`, random seeds 0 to 4, 12 bugs on.
- Five runs on each version for v8.4, for the v8.4 menu with random picks, and for v7.2 (commit `96271d5`).
- Five runs on map 4 for the random player, the explorer and `explorer_spread`.
- Five runs of v8.4 on each version with no bugs, where every report is false.
- Every run counts. A run that crashes for a technical reason is repeated with the same seed, and that is reported.
- The map may only change if `check_game3d.py` shows that a planted bug cannot be triggered, before any agent run.

**Expected.** Map 4 should score clearly below map 5, because several targets are further away than the matching test
walks (for example 8.5 m to the barn, and `walk_into_walls` starts with about 5 m).

**Limits known in advance.** The map was designed by Claude, which also wrote the agent, and the start points still
face their target. The bug types are the ones the agent was built around.

### Results (2026-12-22)

All 55 planned runs finished. None failed, none was repeated, and nothing in the agent or the maps was changed.
Both farm maps passed 31 of 31 game checks on the Unity build first.

![Recall on the farm by setup](farm_recall.png)

| Setup (5 runs each) | **Map 4, new distances** | Map 5, distances of maps 1-3 | Range, map 4 | Range, map 5 |
|---|---|---|---|---|
| Random | 0.083 | – | 0.08-0.08 | – |
| Explorer | 0.083 | – | 0.00-0.17 | – |
| `explorer_spread` | 0.167 | – | 0.08-0.25 | – |
| LLM agent v7.2 | 0.583 | 0.833 | 0.50-0.67 | 0.75-0.92 |
| v8.4 menu, random picks | 0.750 | 0.800 | 0.67-0.83 | 0.67-0.92 |
| **LLM agent v8.4** | **0.767** | 0.733 | 0.67-0.83 | 0.58-0.83 |

Every report in the seeded runs matched a planted bug, and replay confirmed 280 of the 310 filed by the model setups.
The 10 clean runs of v8.4 filed **no reports**. Per-run rows: `benchmark3d_unity_farm.csv`.

**The number to quote is 0.77 recall on an unseen map, with no false reports.** Three things go with it:

1. **The old 0.833 depended on distance.** v7.2 scores 0.833 again on a new place when the start points stand where
   they did on maps 1-3, and 0.583 when they do not.
2. **v8.4 beats v7.2 on map 4 only.** There it found 46 of 60 bugs against 35, and an exact
   permutation test on the five runs gives p = 0.016. On map 5 it found 44 against 50 (p = 0.21). Its 0.917 on the
   three maps it was tuned on fell to 0.75 over the two farm maps.
3. **The model's picks add nothing measurable.** Random picks from the same menu found 93 of 120 bugs over both maps,
   and the model's picks 90.

**The prediction was half right.** v7.2 did score clearly lower on map 4. v8.4 did not.

### Why bugs were missed (worked out after the runs)

**Fixed walks are too short.** Each test was replayed from its own start point in the Python mock. On maps 1, 2, 3 and
5 all nine reach their bug. On map 4 four of them cannot: the orchard sweep, the barn wall test, the woodshed corner
test and the lake death test. The Unity runs agree. On map 4 the first three ran at the right place 32 times across the
three model setups and found nothing. The barn is 8.5 m away, 16 to 18 steps, and `walk_into_walls` turns around after 10.

Bugs 2, 3 and 4 show the cost for every version. Out of 15 chances, v7.2 found them 14 times on map 5 and never on map
4, v8.4 9 times and 3 times, and random picks 9 times and once. v8.4 made up for it on map 4 with the machine and door
bugs (9 of 10, against 2 of 10 on map 5), which distance does not explain. So its two totals look alike partly by luck.

**What v8.4 finds by breadth.** It tries many tests at many places, so bugs turn up in tests that were not meant for
them. On map 4 the sweep found the barn in 2 of 5 runs, other walks at the well found the coin in 4 of 5, and the
respawn bug always came from some other death. This is probably why v8.4 and random picks hold up better on map 4 than
v7.2, which repeats a few tests.

**Where the model chose badly.** On map 5 it never tried the double-use test at the fuel pump, so it missed that crash
in 5 of 5 runs. Random picks and v7.2 found it every time. Why it skipped the pump there and not on map 4 is not known.

| Bug (finds in 5 runs) | v8.4, map 4 | Random picks, map 4 | v7.2, map 4 | v8.4, map 5 | Random picks, map 5 | v7.2, map 5 |
|---|---|---|---|---|---|---|
| 1 hole | 4 | 5 | 5 | 5 | 4 | 5 |
| 2 invisible wall | 1 | 1 | 0 | 3 | 2 | 5 |
| 3 building without colliders | 2 | 0 | 0 | 5 | 5 | 5 |
| 4 corner trap | 0 | 0 | 0 | 1 | 2 | 4 |
| 5 physics launch | 5 | 5 | 4 | 4 | 4 | 5 |
| 6 input lock | 5 | 5 | 5 | 5 | 5 | 5 |
| 7 machine crash | 4 | 5 | 5 | 0 | 5 | 5 |
| 8 frame drop | 5 | 5 | 5 | 5 | 5 | 5 |
| 9 missing texture | 5 | 5 | 5 | 5 | 5 | 5 |
| 10 door without key | 5 | 4 | 1 | 2 | 2 | 0 |
| 11 respawn under the map | 5 | 5 | 5 | 5 | 5 | 5 |
| 12 coin not counted | 5 | 5 | 0 | 4 | 4 | 1 |

**Small print.** Six runs ended slightly over 600 steps (601 to 638) because the last test was allowed to finish, and
two of the v8.4 decisions fell back to the scheduler. The limits listed in the plan still apply: Claude wrote both the
agent and the map, the start points face their targets, and the bug types are the ones the agent was built around.

**Next.** Make the tests walk until they reach what they are looking at, instead of a fixed number of steps. The farm
then becomes a development map, so the change needs another unseen map or game to be scored fairly.

## Agent v9: tests that walk until they reach something (2026-12-27)

The farm showed two faults in v8.4: four of the nine placed tests stopped walking before they reached what they were
meant to test, and many places were never visited. Development used the farm (maps 4 and 5), so its scores below are
**tuned, not held out**. All runs use 600 steps and 3 seeds per map.

| Version | What changed | Map 4 | Map 5 |
|---|---|---|---|
| v8.4 | The farm test above (5 runs) | 0.767 | 0.733 |
| v9.0 | A test walks until it is blocked, touches something, dies or an event happens, up to about 21 m | 0.806 | – |
| v9.1 | Whatever stopped the walk is checked: use it twice, then step back | 0.833 | 0.722 |
| v9.2 | What the model saw in a place counts before its later guess of the best place | 0.861 | 0.917 |
| v9.3 | A run visits every place before it goes back to one | **0.972** | **0.972** |

After v9.1 no test failed at the right place any more. In all 23 misses that were left the right place was never
visited, or the right test was not picked there. That is what v9.2 and v9.3 change.

On maps 1, 2 and 3, which earlier versions were tuned on, v9.3 found all 12 bugs in all 6 runs. On Chop Chop (3 runs with
the model and 3 with `tests`, 1,000 steps) every run reported the same three errors that v8.4 found, none of the 18 reports
was false, and nothing new turned up. Per-run rows: `chop_chop_v9_runs.csv`. The verdicts were made by Claude, as before.

No version filed a report that did not match a planted bug, and the clean runs filed none. Per-run rows of v9.3:
`benchmark3d_unity_v93_dev.csv`.

**The same tests without a model.** v9 adds a setup called `tests`. It runs the same ten tests at the places the game
lists, in random order, and never calls the model. On the farm it found every bug that a rule can detect in 6 of 6 runs
(66 of 66). The agent with the model found 64 of those 66, plus the missing texture in 6 of 6 runs, and took 150 seconds
per run instead of 86. So on a map this size the model adds the bug that only a picture shows, and **choosing where to
test adds nothing measurable**. `tests` still depends on the hand-written tests and on the game's list of places.

## Held-out test of v9: maps 6 and 7 (planned 2026-12-27, before the maps were drawn)

This plan was committed before the maps existed. The maps and then the results go below it.

**The agent.** v9 (v9.3) as committed in `86a2713`. No change to the agent, probes, prompts or rule checks until every run
below is done.

**What changed since v8.4.** A test now walks until something stops it instead of a fixed distance, and checks what
stopped it. What the model saw in a place counts before its later guess of the best place. A run visits every place
before it goes back to one.

**The maps.** One new place with the same 12 bug types, in two versions:

| Version | Start points | What it tests |
|---|---|---|
| **Map 6** (`-level 6`) | 15, as on the farm: 12 with something to find and 3 ordinary ones | A new place. **This is the main result** |
| Map 7 (`-level 7`) | The same 15 and 15 more ordinary ones, so there are more places than a run has time to test | Whether the model's choice of place and test is worth anything |

The distance from each start point to the thing it faces is drawn at random between 1.5 and 18 m with the seed `6`, in a
script that is committed with the map. If a drawn spot is inside a wall or its line to the target is blocked, the next
draw is used.

**Runs.** 600 steps, `qwen3-vl:4b-instruct`, random seeds 0 to 4, 12 bugs on.

| Setup | Map 6 | Map 7 |
|---|---|---|
| v9 | 5 | 5 |
| v9 menu, random picks (the model still looks at every place) | 5 | 5 |
| v9 tests at random places, no model at all (`tests`) | 5 | 5 |
| v8.4 (`71fb6df`) | 5 | – |
| Random player, explorer, `explorer_spread` | 5 each | – |
| v9, no bugs switched on (every report is false) | 5 | 5 |

- Every run counts. A run that crashes for a technical reason is repeated with the same seed, and that is reported.
- The maps may only change if `check_game3d.py` shows that a planted bug cannot be triggered, before any agent run.

**Expected.**
1. v9 scores above v8.4 on map 6.
2. On map 6 the setups `tests` and v9 score about the same, apart from the missing texture (bug 9), which only the
   model can see. On the older maps the Python mock already showed this.
3. On map 7 v9 scores above `tests`, because it can skip places where the model saw nothing to test. If it does not,
   the model's choice of test has no measured value in this project.

**Limits known in advance.** The maps are designed by Claude, which also wrote the agent, and the start points still
face their target. The bug types are the ones the agent was built around.

### The maps, drawn after the plan

An airfield of 140 x 140 m, laid out by hand and written by `scripts/make_map6.py`. The place names avoid every keyword
the agent's tests look for ("door", "vending", "corner" and so on). The distances came out of the draw like this:

| Start point | Faces | Distance | Start point | Faces | Distance |
|---|---|---|---|---|---|
| runway | hole (bug 1) | 14.6 m | flight_board | missing texture (bug 9) | 14.0 m |
| glider_meadow | invisible wall (bug 2) | 15.1 m | hangar | locked door (bug 10) | 7.7 m |
| cafe | building without colliders (bug 3) | 9.5 m | reservoir | water, respawn (bug 11) | 14.2 m |
| fuel_store | corner trap (bug 4) | 5.8 m | windsock | coin (bug 12) | 6.0 m |
| cargo | launching crate (bug 5) | 1.5 m | control_tower | nothing wrong | 14.7 m |
| ticket_counter | crashing machine (bug 7) | 12.4 m | bus_stop | nothing wrong | 13.5 m |
| radar | frame-rate drop (bug 8) | 9.3 m | generator | nothing wrong | 8.3 m |

The 15th start point is the forecourt, where every run begins. The 15 extra start points of map 7 were drawn as well:
any clear spot at least 8 m from the others, looking in a random direction (seed `7`). One of them, `cafe_south`, happens
to look at the cafe. Both maps pass 31 of 31 game checks in the Python mock. The agent has not been tried on them there.

### Results (2026-12-27)

All 60 planned runs finished. None failed, none was repeated, and nothing in the agent or the maps was changed.
Both maps passed 31 of 31 game checks on the Unity build first.

![Recall on the airfield by setup](airfield_recall.png)

| Setup (5 runs each) | **Map 6, 15 start points** | Map 7, 30 start points | Range, map 6 | Range, map 7 |
|---|---|---|---|---|
| Random | 0.083 | – | 0.08-0.08 | – |
| Explorer | 0.150 | – | 0.00-0.33 | – |
| `explorer_spread` | 0.083 | – | 0.00-0.17 | – |
| LLM agent v8.4 | 0.683 | – | 0.50-0.83 | – |
| v9 tests, no model (`tests`) | 0.883 | 0.550 | 0.83-0.92 | 0.42-0.75 |
| v9 menu, random picks | 0.933 | 0.633 | 0.92-1.00 | 0.50-0.67 |
| **LLM agent v9** | **0.850** | 0.633 | 0.75-0.92 | 0.50-0.75 |

Every report in the seeded runs matched a planted bug. The 10 clean runs of v9 filed **no reports**. Per-run rows:
`benchmark3d_unity_airfield.csv`.

**The number to quote is 0.85 recall on an unseen map, with no false reports, and it should be quoted together with the
0.88 of the same tests without a model.**

**The three predictions**

1. **v9 above v8.4 on map 6: yes.** 51 of 60 bugs against 41. With five runs each this is suggestive, not certain (exact
   permutation test, p = 0.06).
2. **`tests` and v9 about the same apart from bug 9: not quite.** Without bug 9, `tests` found 53 of 55 and v9 46 of 55
   (p = 0.05). The model's choices cost a few bugs, because it left some places untested.
3. **v9 above `tests` on map 7: only through bug 9.** The means are 0.633 and 0.550 (p = 0.37). Without the missing
   texture both found 33 of 55, and random picks from v9's menu found 33 as well.

So, as the plan said it would be judged: **the model's choice of test has no measured value in this project.** On four
maps in a row (4 to 7) random picks from the same menu did about as well or better. What the model does add is sight:
it found the missing texture in 10 of 10 runs, and no setup without it can. It costs about 60 to 90 seconds more per run.

| Bug (finds in 5 runs) | v9, map 6 | Random picks, map 6 | `tests`, map 6 | v8.4, map 6 | v9, map 7 | Random picks, map 7 | `tests`, map 7 |
|---|---|---|---|---|---|---|---|
| 1 hole | 5 | 5 | 5 | 3 | 5 | 4 | 3 |
| 2 invisible wall | 5 | 4 | 4 | 4 | 4 | 4 | 2 |
| 3 building without colliders | 5 | 5 | 5 | 1 | 4 | 5 | 4 |
| 4 corner trap | 3 | 5 | 4 | 0 | 3 | 1 | 4 |
| 5 physics launch | 2 | 5 | 5 | 5 | 1 | 0 | 3 |
| 6 input lock | 5 | 5 | 5 | 5 | 5 | 5 | 5 |
| 7 machine crash | 4 | 5 | 5 | 0 | 0 | 0 | 2 |
| 8 frame drop | 4 | 5 | 5 | 5 | 1 | 4 | 3 |
| 9 missing texture | 5 | 5 | 0 | 5 | 5 | 5 | 0 |
| 10 door without key | 5 | 5 | 5 | 5 | 5 | 5 | 3 |
| 11 respawn under the map | 5 | 5 | 5 | 4 | 5 | 5 | 3 |
| 12 coin not counted | 3 | 2 | 5 | 4 | 0 | 0 | 1 |

### Why bugs were missed (worked out after the runs)

**The walks are fixed.** In all 31 misses of v9 (9 on map 6, 22 on map 7) no test had run at the bug's place. So no test
got there and stopped short, which is what this version set out to fix. The same is true of 17 of v8.4's 19 misses on
map 6, so visiting every place once probably helped more than the longer walks did.

**What is left is choice and time.** A run has room for 14 to 16 tests. On map 6 that nearly covers the 15 places, and
4 of the 9 misses were tests the model was offered and passed over, three of them the crate at `cargo`. On map 7 it
covers half the places, so everything depends on picking the right ones.

**The survey misreads two places.** The model saw nothing but open ground at the ticket machine and at the coin, in
all 10 runs over both maps. On map 7 the tests for them were never offered there, so v9 and random picks missed both bugs in
every run. Looking first is meant to point the tests at the right places, and here it pointed away from two of them.

**The mock was too optimistic.** On a crowded farm in the Python mock, looking first raised the share of the other 11
bugs found from 0.59 to 0.69, even with random picks. On the real map 7 it was 0.60 with and without looking.

**Small print.** Two v9 runs ended over 600 steps (630 and 641) and one `explorer_spread` run too (607), because the last test was
allowed to finish. The limits listed in the plan still apply: Claude wrote both the agent and the maps, the start points
face their targets, and the bug types are the ones the agent was built around.

**Next.** Two options follow from this. Use the model only for what it is good at, looking, and let a plain schedule
choose the tests. Or test whether a larger model reads the places better. Either needs another unseen map to be scored fairly.
