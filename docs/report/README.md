# AI Playtester: a local LLM agent for game QA

Anirudh · 27 December 2026

> **What changed in this version.** The first version (17 December 2026) described agent v7.2 and gave 83% as the score on
> an unseen map. That score was too favourable, for a reason given in Section 6.3. This version describes agent v9 and
> replaces it. Every earlier score is still in the tables.

## Abstract

A small vision-language model running on a laptop, wrapped in the right tools and checks, found 85% of the seeded bugs on a 3D game map built after its code was frozen, with no false reports. Random play found 8% and the best explorer 15%. Most of that score belongs to the tests and checks: the same tests run without the model found 88%. What the model adds is sight. It found the missing texture in every run, which no rule can see.

AI Playtester is an autonomous QA agent. It plays a game build on its own, detects bugs with cheap rule oracles and vision checks, records a clip of each finding, replays the inputs to confirm it, and files a bug report. The model is Qwen3-VL 4B (instruct) running on Ollama on a laptop GPU, so no paid API is used and no unreleased build leaves the machine.

The agent was evaluated on two original Unity games, each with 12 seeded bugs, and on Unity’s open-source game Chop Chop, where no bug was planted. On the 2D platformer Glitch Garden it reached 0.58 recall on the level it was tuned on and 0.67 on a held-out level. On the 3D game Glitch City, recall reached 1.00 on the map it was tuned on and then 0.28 on the first held-out map, because the agent had leaned on place names. A second version scored 0.83 on the next one, but that map had the same start distances as the old ones; with new distances the same agent scored 0.58. Two further versions scored 0.77 and 0.85 on maps built after each was frozen. On Chop Chop the first runs filed 5 false reports out of 17, and the latest filed none in 18.

The main lessons are that small models need guardrails around tool choice, that a counterfactual vision check (grey out the player, ask again) removes hallucinated bugs where asking the model to look again does not, that a held-out map only tests the ways in which it really differs, and that an agent should always be compared with its own tools run without the model.

## 1. Introduction

### 1.1 Motivation

Game QA is expensive and repetitive. Testers replay the same levels after every build to catch regressions: a wall that lost its collider, a door that opens without its key, a pause menu that locks input. Scripted bots catch only what they were scripted for, and coverage explorers wander without knowing what a bug looks like. Vision-language models (VLMs) can look at a frame and reason about what a tester would try next. But large hosted models are costly, and studios rarely allow unreleased builds to leave their network.

This project asks whether a small model that runs on a developer laptop can do useful QA work when it is wrapped in the right tools, checks and memory.

### 1.2 Aim and objectives

Aim: build and evaluate an autonomous, fully local AI playtester that finds, evidences and reports bugs in real game builds.

1. Build an agent that plays a game through screenshots and debug state, and chooses actions and QA probes with a local VLM.
2. Detect bugs with per-step rule oracles plus vision checks, and keep false reports near zero.
3. Back every report with evidence: a clip, the input sequence, and a replay check.
4. Connect to games through an engine-agnostic protocol so the agent is not tied to one game.
5. Measure recall and precision against seeded bugs, compare with baselines, and test generalisation on held-out maps.
6. Deploy the public parts: a playable web demo, a results dashboard and the open repository.
7. Discuss the ethical impact on testers, studios and players.

### 1.3 Contributions

- Two original Unity test games with 12 seeded bugs each: Glitch Garden (2D, two levels) and Glitch City (3D, five places on seven maps).
- An agent loop (decide, act, assess, reflect) with QA probes, an RL explorer as a tool, rule oracles and replay verification.
- A small JSON-over-TCP protocol and a drop-in Unity SDK package that adds frame capture, FPS and exception logging to any Unity game.
- A player-mask counterfactual check that removed vision hallucinations where self-verification failed.
- A planner that looks at every place first and then offers the model a short menu of concrete tests, and tests that walk until they reach something.
- A trial on a real third-party game, Unity’s open-source Chop Chop, where the tool found faults nobody had planted.
- A held-out evaluation protocol with frozen code, test plans written before the runs, clean-build runs and published per-run CSVs. It caught two of the project’s own scores being too good.

### 1.4 Report structure

Section 2 reviews related work. Sections 3 and 4 describe the design and implementation. Section 5 sets out the evaluation method and Section 6 the results. Section 7 discusses what generalised and what did not, Section 8 covers ethics, and Section 9 concludes.

## 2. Background and related work

Prior work splits into agents that explore well but do not know what a bug is, and models that can recognise a bug in a picture but do not play. This project combines the two and adds checks for when the model is wrong.

### 2.1 Automated game testing

Politowski et al. (2021) survey video game testing and find that developers rely almost entirely on manual play-testing and the testers’ own knowledge. Scripted bots are cheap and repeatable but break when a level changes, and they only find what their author expected.

### 2.2 Reinforcement-learning explorers

RL agents have been used to reach more of a game than scripts can. Zheng et al. (2019, Wuji) combine evolutionary search with deep RL to find bugs in a simple game and two commercial ones. Bergdahl et al. (2020) at EA SEED use RL agents in first-person shooter maps to raise test coverage and find exploits. Gordillo et al. (2021) add curiosity (Pathak et al., 2017) so agents seek novel states and raise coverage. These agents need a reward per game, and coverage is not the same as finding bugs: many bugs need a deliberate action, such as pausing in mid-air. This project uses a PPO explorer (Schulman et al., 2017) trained with Unity ML-Agents (Juliani et al., 2018) as one tool among several, not as the whole tester.

### 2.3 LLM and VLM agents

ReAct (Yao et al., 2023) interleaves reasoning with tool calls, Reflexion (Shinn et al., 2023) adds written lessons after failures, and Voyager (Wang et al., 2024) shows an LLM building and reusing skills in Minecraft. These designs inform the decide, act, assess and reflect loop here. Most such work uses large hosted models. This project deliberately uses a 4B open model on a laptop GPU (Bai et al., 2025) to test whether the approach works under the constraints a studio would impose.

### 2.4 Vision for bug detection

Taesiri et al. (2022) retrieve gameplay videos showing physics bugs with CLIP, and GlitchBench (Taesiri et al., 2024) shows that large multimodal models still miss many visual glitches: the best model tested, GPT-4V, scored 43.4%. VLMs also hallucinate objects that are not there (Li et al., 2023), and LLMs often fail to correct themselves when asked to re-check (Huang et al., 2024). This project met both problems directly and answered them with a counterfactual check rather than self-verification.

### 2.5 Test oracles

The oracle problem, knowing whether an observed behaviour is wrong, is central in software testing. Here most oracles are cheap rules over debug state (out of bounds, stuck, collider without a renderer, exceptions in the log, frame time), and the VLM is used only where no rule can see the bug, such as a missing texture.

## 3. System design

The system is a loop around a small model: the model chooses what to try, and deterministic code does everything that can be checked without it. Everything runs on one Windows laptop (RTX 4070 Laptop, 8 GB). Only results, never builds, go to the public repository, dashboard and web demo.

![System architecture: everything that touches the build runs on one PC; only results are published](architecture.png)

The game sends frames and debug state and receives actions; the model only chooses, while tools act, oracles judge and the reporter verifies.

### 3.1 Agent loop

The agent is a LangGraph state machine with four nodes.

1. **Decide.** Code builds a short menu of concrete tests, such as “try the locked door at the tractor shed”, each with what the model saw at that place. The VLM answers in JSON with the number of the test to run and one sentence on why. (The 2D agent and 3D versions up to v7.2 answered with a free choice of tool instead.)
2. **Act.** The tool layer turns that choice into game steps. A probe is a short scripted QA routine; the RL explorer (2D) or a frontier explorer (3D) handles plain coverage.
3. **Assess.** Every single step runs the rule oracles, updates the coverage map and the bug memory, and keeps a rolling clip buffer.
4. **Reflect.** After four decisions without progress, the agent writes a one-line lesson that is shown with the next menu.

When the step budget is spent, the reporter replays each finding and writes the report.

### 3.2 QA probes

Probes encode generic tester habits rather than knowledge of specific bugs. Examples: pause while moving or in mid-air, walk into walls, squeeze into corners, push props, interact twice in a row, try a door without its key, die and respawn repeatedly, collect an item and check the counter, sweep open ground, and look around. Each probe needs a place to run and a way to get to its target. Both turned out to be critical design decisions of the 3D phase (Sections 6 and 7).

Since v9, a probe approaches its target by walking until something happens: the player is blocked, touches something, dies, or the game reports an event, with a limit of 40 steps. Whatever stopped the walk is then checked the way a tester would: press “use” twice, and make sure there is a way back. Up to v8.4 each probe walked a fixed number of steps.

### 3.3 Survey and menu

Before testing, the agent visits each point of interest once, using at most a tenth of the step budget. At each one it asks the VLM two questions about the view: which probes fit here, given a short “what you would see” hint per probe; and whether anything looks visually broken.

The scheduler then offers up to six tests at a time. Every probe runs once before any repeats, no probe may use more than 30% of a run and exploring no more than 20%, a place nobody has tested yet comes before a second test elsewhere, and quick tests are also offered where the survey pointed to nothing. The order is shuffled so that a small model cannot simply favour the first line, and every decision records whether the model or a fallback made it.

### 3.4 Oracles

Rule oracles read the game’s debug state every step and need no model:

| Oracle | Fires when |
| --- | --- |
| Crash | an exception or error appears in the game log, or the game stops responding |
| Out of bounds | the player leaves the play volume or falls below the world |
| Clipping | the player is inside solid geometry for several steps |
| Invisible collision | the player touches a collider that has no visible renderer |
| Physics | the player’s speed jumps far above anything movement can produce |
| Stuck or softlock | the player tries to move in three or more directions and stays within 0.3 m, input stays locked after unpausing, or the player dies three times right after respawning |
| Performance | frame rate stays below 30 FPS for three frames |
| Logic | a coin is collected but not counted, or a locked door opens without its key |

The VLM is used only for what rules cannot see, such as a missing texture.

### 3.5 Checks before reporting

**Counterfactual vision check.** A vision claim is accepted only if it survives a counterfactual test. The agent paints out the player with the scenery beside them and asks the same question again. A claim that disappears was about the player, not the world, and is dropped. Asking the model to “look again” was tried first and failed: it confirmed 5 of 5 of its own claims, 2 of them wrong. Magenta pixels, the colour engines draw for a missing texture, also count as evidence.

**Stuck check.** Before reporting that the player is stuck, the agent tries to walk away in every direction and ignores a dead player. This was added after all five false reports on the first third-party game turned out to be a drowned player or one held for a moment by an enemy.

### 3.6 Evidence and replay

Each finding carries a GIF clip, the step, position, zone and the input sequence since the last reset point. At report time each rule finding is replayed from that reset point (spawn or debug teleport) on the same game process. It is marked confirmed only if the same oracle fires again, and only confirmed bugs are filed automatically.

### 3.7 Engine SDK and protocol

The 2D game is reached through Unity ML-Agents. The 3D game uses a new engine-agnostic protocol: JSON lines over TCP on port 7777, in lockstep, so the game advances only when the agent sends an action. The commands are `hello`, `reset`, `step`, `nav_path`, `quit`, and `set_bugs` for benchmarking only. Each observation carries a frame, position, velocity, contacts, FPS, events and logged errors. A Unity package implements it: a game implements one interface (`IPlaytesterGame`) and makes one call (`PlaytesterHost.Attach`). The SDK then adds frame capture, measured FPS and every logged exception by itself. A conformance script (`check_game3d.py`, 31 checks) tests any build for protocol correctness, determinism and seeded-bug parity.

## 4. Implementation

The project ships two playable Unity games, a Python agent package, a Unity SDK and three public deployments, all in one open repository ([github.com/Anirudh2302/Ai-Playtester](https://github.com/Anirudh2302/Ai-Playtester)).

### 4.1 Glitch Garden (2D)

An original 2D platformer in Unity 6 with coins, a key, a locked door, a patrolling enemy, moving platforms and pits. Levels are data files (`level1.txt`, `level2.txt`) that also list named zones and debug teleports. The agent connects through ML-Agents: a camera frame, a vector observation and a JSON debug state over a side channel.

### 4.2 Glitch City (3D)

A set of small places, 120 to 140 m across, in Unity 6.7 with the Universal Render Pipeline, built from code at load time. Surfaces use free CC0 textures from Poly Haven; no Asset Store packs are used, so the repository can stay public. The third-person controller was written for the project rather than taken from Unity’s Starter Assets, whose licence restricts competing products. Each map is a JSON layout (`city_layout.json` to `city_layout7.json`) that names the buildings, props, start points and the zone of each seeded bug, selected with `-level N`: a town centre, a harbour district, a campus, a farm in two versions, and an airfield in two versions. A Python twin reads the same layout files, so the agent and oracles are developed and unit-tested in CI without Unity.

### 4.3 Seeded bugs

Each game has 12 bugs behind flags, so the same build runs with any subset on, or all off for clean runs. Where possible the 3D bugs are real engine faults rather than flags that fake a symptom.

| # | Glitch Garden (2D) | Glitch City (3D) |
| --- | --- | --- |
| 1 | Gap in a wall collider | Floor slab with no collider (hole) |
| 2 | No kill plane under a pit | Collider with nothing drawn (invisible wall) |
| 3 | Notch traps the player | Building with no colliders |
| 4 | Pause mid-jump locks input | Corner that holds the player |
| 5 | Picking up the key twice throws | Crate that launches the player |
| 6 | One coin does not count | Input locked after pausing mid-sprint |
| 7 | Door opens without the key from one side | Real `NullReferenceException` in a vending machine |
| 8 | Particle spam drops FPS | Busy loop that drops the frame rate |
| 9 | Enemy has the missing-texture checkerboard | Missing-texture checker on a billboard |
| 10 | Moving platform pushes the player into the ceiling | Door that opens without its key |
| 11 | Respawn over the pit causes a death loop | Respawn point under the map |
| 12 | Score label overlaps the timer at 3+ coins | Coin that is not counted |

### 4.4 Model and agent stack

The model is `qwen3-vl:4b-instruct` on Ollama, behind one OpenAI-compatible client that can also point at Groq, Gemini or Claude. The instruct variant was chosen over the default thinking variant because it answers in about 2.3 seconds per call on the laptop GPU. The agent is a LangGraph graph (Section 3.1). The 2D RL explorer is PPO with curiosity, trained with ML-Agents for 2M steps in about 38 minutes and exported to ONNX.

Training the explorer also found a real level-design fault. The second training run plateaued at exactly x = 11 tiles: a three-tile wall at x = 12 was impassable at the game’s physics rate, because the jump peaked at 3.07 tiles. Raising the jump speed from 17 to 18.5 fixed it, and the third run reached x = 39.


### 4.5 Chop Chop (third-party game)

[Chop Chop](https://github.com/UnityTechnologies/open-project-1) is Unity’s open-source 3D action-adventure (Apache 2.0, Unity 2020.3). A connector in `integrations/chop-chop` implements the SDK interface for it, with 42 start points in 9 areas. No bug was planted and no game script was changed. The game itself is not copied into the repository.

### 4.6 Tooling and deployment

| Part | Where | What it does |
| --- | --- | --- |
| Web demo | [Vercel](https://glitch-garden-playtester.vercel.app) | Playable WebGL build of Glitch Garden (the agent itself runs locally only) |
| Dashboard | [Streamlit Community Cloud](https://ai-playtester-kcfrgs2xwgfujxwwgbqsez.streamlit.app/) | Read-only view of sample runs, bug boards, clips, agent decisions and benchmark tables |
| Repository and CI | [GitHub](https://github.com/Anirudh2302/Ai-Playtester) | Code, per-run CSVs, evaluation write-up; the test suite runs in CI against the mock games |
| Benchmarks | `scripts/benchmark.py`, `scripts/benchmark3d.py` | Run each setup N times and score recall and precision against the seeded bugs |
| Conformance | `scripts/check_game3d.py` | 31 checks of protocol, determinism and bug parity for any 3D build |
| Demo video | `scripts/record_demo.py`, `scripts/make_demo_video.py` | Records a full-resolution run through the SDK and edits a 2:13, 1080p demo |

## 5. Evaluation method

The agent was scored against known seeded bugs, compared with non-LLM baselines, and tested on maps it had never seen, with its code frozen before each held-out map was built.

### 5.1 Metrics

- **Recall:** the share of the 12 seeded bugs found in a run, matched by `ground_truth.py` (and ground\_truth3d.py) per bug on the oracle kind, plus the zone or title words where a kind alone is ambiguous. This is the main metric.
- **Precision:** the share of reports that match a seeded bug. Duplicate reports of the same bug count as correct.
- **False reports on a clean build:** reports filed when no bug is switched on. Every one is a false positive, so this tests precision without the seeded bugs to hide behind.
- **Replay-confirmed:** the share of reports that reproduce when their inputs are replayed.
- **Third-party game:** Chop Chop has no list of true bugs, so recall cannot be measured. Each report was judged real or false by Claude from the clip, the log and the game’s source, and the project’s author has not independently reviewed those verdicts.
- **Coverage and time:** tiles (2D) or 2 m cells (3D) visited, and seconds per run.

### 5.2 Baselines and setups

| Setup | Game | What it is |
| --- | --- | --- |
| Random | both | Uniformly random actions with the same oracles |
| Heuristic or frontier explorer | both | Scripted coverage: head for the nearest unvisited area |
| RL explorer | 2D | PPO with curiosity, trained on level 1 |
| LLM agent | both | The full system |
| LLM agent, heuristic movement | 2D | Ablation: the RL tool replaced by the scripted explorer |
| Spread explorer | 3D | The explorer, moved to a new start point every 100 steps; no model |
| Random picks | 3D | Ablation: the same survey and menu of tests, but the pick is random instead of the model’s |
| Tests without a model | 3D, v9 | Ablation: the same tests at the places the game lists, in random order; no survey, no model |

All setups share the same oracles and reporter, so differences come from what each one chooses to do.

### 5.3 Protocol

- **Runs:** 3 runs per setup up to map 3 and 5 from map 4 on; 1,000 steps per run in 2D and on Chop Chop, 600 on Glitch City.
- **Hardware:** one RTX 4070 Laptop GPU (8 GB), `qwen3-vl:4b-instruct` on Ollama.
- **Held-out maps:** each held-out map was built after the agent that plays it was frozen at a recorded commit. Nothing in the agent, probes, prompts or oracles was changed until its runs were done. A map that has been used this way becomes a development map for the next version.

| Map | Place | Held out for | Afterwards used to develop |
| --- | --- | --- | --- |
| 1 | Town centre | – | v1 to v6 |
| 2 | Harbour district | v6 | v7 |
| 3 | Campus | v7.2 | v8 |
| 4 and 5 | Farm, two sets of start points | v8.4 (and v7.2) | v9 |
| 6 and 7 | Airfield, 15 and 30 start points | v9 (and v8.4 on map 6) | – |

- **Plans written first:** from map 4 on, the setups, number of runs, seeds, exclusions and expected result were committed to the repository before the first run.
- **Clean runs:** the LLM agent also plays every held-out map with no bug switched on.
- **Validity of the maps:** every 3D map passes all 31 checks of `check_game3d.py` on the Unity build, so each seeded bug is present and reachable, and absent when switched off.
- **Data:** every per-run row is published as a CSV under `docs/evaluation/` and shown on the dashboard.

## 6. Results

On every held-out map the LLM agent found several times more bugs than random play or an explorer, with precision 1.00 and no false reports in clean runs. The last test also ran the agent’s own tests without the model, and they did as well on everything except what has to be seen.

### 6.1 Glitch Garden (2D)

| Setup | Recall, level 1 (tuned) | Recall, level 2 (held out) | Precision, level 1 / 2 | Tiles covered, level 2 | Seconds per run, level 2 |
| --- | --- | --- | --- | --- | --- |
| Random | 0.083 | 0.083 | 1.00 / 1.00 | 6.7 | 76 |
| Heuristic explorer | 0.222 | 0.278 | 1.00 / 1.00 | 82.7 | 94 |
| RL explorer (PPO, trained on level 1) | 0.222 | 0.195 | 1.00 / 1.00 | 147.0 | 84 |
| **LLM agent** | **0.583** | **0.667** | 0.90 / 1.00 | 163.7 | 506 |
| LLM agent, heuristic movement (ablation) | 0.611 | 0.639 | 1.00 / 1.00 | 148.3 | 478 |

The LLM agent found 8 of 12 bugs in every level-2 run, at least as many as on the level it was tuned on. Coverage alone did not find bugs: the RL explorer covered nearly as many tiles but found a third as many, because most bugs need a deliberate act such as pausing in mid-air or picking up the key twice. The ablation scored within run-to-run noise of the full agent, so the RL tool helped coverage and level completion more than bug finding. Before targeted probes were added, the same agent scored only 0.167 on level 1. Bugs 11 (respawn death loop) and 12 (HUD overlap) were never found.

On a level-1 rerun with replay checks, 16 of the LLM agent’s 22 reports (73%) reproduced exactly. The ones that did not involved the patrolling enemy or the moving platform, which run on game time that a level reset does not rewind.

### 6.2 Glitch City (3D): six tuning rounds on map 1

![LLM agent recall by version on maps 1 and 2](recall_by_round.png)

*Source: `docs/evaluation/benchmark3d_unity_v1..v6`, `v7_map1`, `v7_map2`, `v71_dev`, `v72_dev` CSVs, LLM agent, 3 runs per point.*

Each round fixed what the previous run showed. The v7.1 dip came from one prompt change that made the model choose “explore” almost every time.

| Round | What the run showed | Fix |
| --- | --- | --- |
| v1 | Repeated one probe from step \~264; reported a HUD reading 8 times | Redirect repeated probe and place pairs; ignore HUD text |
| v2 | Never probed the alley; vision went quiet and missed the billboard | `look_around` vision probe, street sweeps, clean-build mode |
| v3 | A 2x2 mosaic shrank each view to about 384 x 216, and the billboard was seen 0 of 3 times | One vision call per view (3 of 3 seen) |
| v4 | The player capsule in shade was called “blue object floating in air” | Ask the model to look again |
| v5 | Looking again confirmed 5 of 5 claims, 2 of them wrong | Counterfactual player mask |
| v6 | The mask kept all 3 true billboard sightings and removed the one hallucination | Frozen for map 2 |

By v6 the agent found all 12 bugs in every run on map 1, with precision 1.00, 13 of 14 reports replay-confirmed (the visual one cannot replay) and no false reports in 3 clean runs. Random play scored 0.083 and the frontier explorer 0.111.

### 6.3 Held-out maps

![Recall of each agent version on the map it had never seen](heldout_recall.png)

*Source: `benchmark3d_unity_map2.csv`, `_map3.csv`, `_farm.csv` and `benchmark3d_unity_airfield.csv` in `docs/evaluation/`.*

| Held-out map | Agent | Recall | Best explorer | False reports, clean runs |
| --- | --- | --- | --- | --- |
| 2, harbour | v6 | 0.28 | 0.08 | 0 in 3 runs |
| 3, campus | v7.2 | 0.83 (too favourable, see below) | 0.14 | 0 in 3 runs |
| 4, farm | v7.2 | 0.58 | 0.17 | not run |
| 4, farm | v8.4 | 0.77 | 0.17 | 0 in 5 runs |
| 6, airfield | v8.4 | 0.68 | 0.15 | not run |
| **6, airfield** | **v9** | **0.85** | **0.15** | **0 in 5 runs** |

**Map 2** showed that v6 had leaned on place names. Every missed bug sat behind a probe whose keywords came from map 1’s vocabulary, such as “crate” for the pallets or “vending” for the kiosk (Section 7.1).

**Map 3** seemed to show that asking the model to look at each place had fixed this. It had only partly done so. While drawing the farm, I measured how far each start point stands from the thing it faces. On maps 1, 2 and 3 all nine distances measured are identical, and the agent’s fixed-length walks had been written on map 1. Map 3 was new in layout, names and headings, but not in distance.

**Map 4** tested that. The farm comes in two versions that differ only in their start points. With the old distances (map 5) v7.2 scored 0.83 again. With new ones (map 4) it scored 0.58. Its successor v8.4 scored 0.77 on map 4 and 0.73 on map 5. Four of the nine placed tests stopped walking before they reached what they were meant to test.

**Map 6** was the test of v9, whose tests walk until something stops them and which visits every place before going back to one. It found 51 of 60 bugs against 41 for v8.4 on the same map (0.85 against 0.68; an exact permutation test on the five runs gives p = 0.06). The change did what it was meant to: in none of v9’s nine misses did a test fail at the right place. The right test had not been run there before the steps ran out. That was also true of 17 of v8.4’s 19 misses, so more of the gain comes from visiting every place than from the longer walks.

### 6.4 What the model’s choices are worth

The model does not choose better than chance. From v8 on, the same menu was also played with random picks, which isolates the model’s choice. From v9 on, the same tests were also played at random places with no model at all, which isolates everything the model does.

| Map | Model picks | Random picks | Tests without a model |
| --- | --- | --- | --- |
| 3 (v8.4, 3 runs each) | 0.94 | 0.89 | – |
| 4 (v8.4, 5 runs each) | 0.77 | 0.75 | – |
| 5 (v8.4, 5 runs each) | 0.73 | 0.80 | – |
| 6 (v9, 5 runs each) | 0.85 | 0.93 | 0.88 |
| 7 (v9, 5 runs each) | 0.63 | 0.63 | 0.55 |

Random picks did about as well or better on four maps in a row. On map 6 the plain tests also found more of the bugs that a rule can check: 53 of 55, against 46 of 55 for the full agent. The model’s choices left some places untested, and in four of its nine misses there it had been offered the right test and passed it over.

Map 7 was built to give the model its best chance. It is the same airfield with 30 start points instead of 15, so a run has time for only about half of them, and knowing where to look should pay off. The full agent did score higher than the tests alone (0.63 against 0.55), but only because it saw the missing texture. Of the other bugs both found 33 of 55, and so did random picks. The plan written before the runs said what this would mean: the model’s choice of test has no measured value in this project.

Part of the reason is the survey. At two places, the ticket machine and the coin, the model saw nothing but open ground in all ten runs, so on map 7 the tests that would have found those bugs were never on the menu.

What the model does add is sight. It found the missing texture in all ten runs on the airfield, and no setup without it found it once.

### 6.5 A real game: Chop Chop

On Chop Chop no bug was planted. Reports are counted once per bug and run.

| Setup | Runs | Reports | Real | False |
| --- | --- | --- | --- | --- |
| LLM agent v7.2 | 4 | 17 | 12 | 5 |
| LLM agent v8.4 | 3 | 9 | 9 | 0 |
| LLM agent v9 | 3 | 9 | 9 | 0 |
| v9 tests, no model | 3 | 9 | 9 | 0 |
| Spread explorer, no model | 3 | 9 | 9 | 0 |

The real reports come from a few distinct faults in the game:

- The list of alerted enemies is never created, so the game throws an error when an enemy notices the player and never reaches its combat state.
- A movement component is stopped before it is on the navigation mesh, which raises an error as one town loads.
- The object that catches a falling player exists in only one area, so walking off the seabed at the Beach or in the Forest is an endless fall.

The first two came from every model run, but they had already appeared in the logs while the connector was being tested. The endless falls were found by explorers without the model. None of the three matches a title among the game’s open issues; closed issues were not checked, and nothing has been reported to the game’s makers.

## 7. Discussion

The checks generalised from the start. Getting the right test to the right place took three attempts, and each failure only showed on a map the agent had never seen.

### 7.1 Why map 2 failed

The 4B model seldom named a place when it chose a probe. The tool layer then picked one by keyword, and with no match the probe ran from the spawn, where there was nothing to find.

| Probe | Map 1 keywords | Map 2 place it needed | Bug lost |
| --- | --- | --- | --- |
| `squeeze_corners` | corner, garage | loading bay | 4 |
| `push_props` | crate | pallets | 5 |
| `double_interact` | vending, machine | kiosk | 7 |
| `door_without_key` | garage, door | depot | 10 |
| `die_and_respawn` | canal, water | harbour | 11 |
| `collect_and_check` | coin | fountain | 12 |
| `sweep_open_ground` | park, alley, square | garden, pier | 1, 2 |

The probes that transferred did not depend on names: `pause_while_moving` runs anywhere, `look_around` runs everywhere, and `walk_into_walls` matched “warehouse” through “house” by luck. On map 1 the place names were doing work that should have been the model’s. The tuned score of 1.0 measured the keyword list as much as the agent.

### 7.2 What generalised

- **Oracles.** Rule oracles over debug state fired correctly on every map with no tuning, and found real faults in a game the project did not write.
- **The counterfactual check.** It found the missing texture on a new object in a new place on every held-out map.
- **Precision.** It stayed at 1.00 on every held-out map, and no clean run on Glitch City since v6 has filed a report.

The third-party game was harder. Its first runs gave five false “stuck” reports out of 17, which led to the stuck check. Four of those five had also passed the replay check: replay confirms that something repeats, not that it is a bug.

### 7.3 What the distance error taught

The 0.83 on map 3 was reported in good faith and was still wrong as a general claim. The maps were made by one author from the same mental template, and the template leaked the one number the tests depended on. Three things helped to catch it: drawing a map that looked different, measuring it before running anything, and making two versions that differ in only that respect.

The fix in v9 is ordinary: walk until something is there. The lesson is that a held-out map only tests the ways in which it really differs.

### 7.4 Lessons about small models

- **Self-verification does not work; counterfactuals do.** Asking the model to look again confirmed its own wrong claims. Changing the input (masking the player) and asking again removed them. This agrees with work showing LLMs rarely correct themselves without outside feedback (Huang et al., 2024).
- **Offer a menu, not a blank page.** Asked for a free-form action, the model answered “explore” in 173 of 173 decisions on Chop Chop. Given a numbered menu, it picked nearly every test itself.
- **Picking is not the same as judging.** Its picks were never measurably better than random ones, and the same tests without it did as well on every bug a rule can check (Section 6.4). Its clear contribution is seeing what no rule can see, such as the missing texture.
- **One view per call.** Tiling four views into one image made objects too small to see; the billboard went from 0 of 3 to 3 of 3 when each view was sent alone.

### 7.5 Limitations and threats to validity

- **Same author.** The bugs, probes, maps and agent were written by one person, so probes may suit these bug types more than real-world bugs. Held-out maps limit layout bias but not bug-type bias.
- **Small samples.** Three to five runs per setup give wide error bars; differences under about 0.1 recall are within noise.
- **Seeded bugs.** All bugs in the recall figures are known types planted on purpose. Chop Chop shows that the tool finds unplanted faults, but not what share of them.
- **The maps come from the same hands.** Agent and maps were written by the same author with the same AI assistant. Maps were built after the freeze, but by someone who knew how the agent works. Start points still face their target.
- **Timing.** Replay fails for time-driven hazards in 2D because game time and RNG are not reset with the level.
- **Scale.** The project’s own games are small (short 2D levels, places of 120 to 140 m). Large open worlds would need better navigation and a longer budget.

## 8. Ethics and responsible AI

The system is designed to support QA testers rather than replace them, to keep unreleased work private, and to report only what it can back with evidence.

### 8.1 Impact on testers

Game QA is often low-paid, contract work, and automation could be used to cut it. The agent targets the repetitive part of the job: regression runs after every build, checking that known bug types have not come back. It cannot judge feel, fun, difficulty, accessibility or narrative, and its recall of 0.85 on an unseen map means it misses bugs a person would catch. It is positioned as a tool that frees testers for exploratory and judgement-based testing. Its reports, clips and replay scripts are written for a tester to triage, not to be filed straight to developers without review.

### 8.2 Privacy and confidentiality

Unreleased builds are among a studio’s most sensitive assets. The model runs on the developer’s own GPU through Ollama, and no frame, log or build leaves the machine. Only results the developer chooses to publish go to the repository and dashboard. The client can point at hosted models (Groq, Gemini, Claude), but that is opt-in, and doing so would send frames of the build to a third party. No personal data is collected: the agent sees only the game.

### 8.3 Reliability and false reports

A false bug report costs developer time and erodes trust in the tool. Precision was therefore treated as a first-class metric, clean-build runs were part of every evaluation, and vision claims must survive the counterfactual check. Only replay-confirmed findings are filed automatically; vision-only findings are marked unconfirmed. The report states recall honestly, including the drop to 0.28 on the first held-out map and the corrected 0.83, so that users do not over-trust a tuned score.

### 8.4 Transparency and accountability

Every decision the model makes is logged with its reason, and every report links to a clip and the inputs that produced it, so a person can see why the agent acted and check its claim. All per-run results are public CSVs, and the failed version (v7.1) is kept in the record.

### 8.5 Licences and intellectual property

Both games are original. Textures are CC0 from Poly Haven. Unity Asset Store packs and Unity Starter Assets were avoided because their licences do not allow redistribution in a public repository or use in a competing product. The model, Qwen3-VL, is released under the Apache 2.0 licence.

### 8.6 Environmental cost

A local 4B model on a laptop GPU uses far less energy per run than a large hosted model, at the price of lower accuracy. A 600-step 3D run takes a few minutes; an RL explorer training run took about 38 minutes.

## 9. Conclusion and future work

A 4B vision-language model running on a laptop can do useful QA on real Unity builds when deterministic code checks its work. It found 85% of the seeded bugs on a map built after its code was frozen, against 8% for random play and 15% for an explorer, without a false report. Most of the credit goes to the tests and the checks: run without the model, the same tests found 88%. The model earned its place as a pair of eyes, not as a planner.

Against the objectives in Section 1.2:

| Objective | Outcome |
| --- | --- |
| 1. Local agent that plays and chooses tests | Done: Qwen3-VL 4B on Ollama, LangGraph loop, 10 QA probes, a menu of concrete tests, RL and frontier explorers |
| 2. Detection with near-zero false reports | Done on the test games: precision 1.00 on every held-out map and no reports in clean 3D runs since v6. On the third-party game, 5 of 17 reports were false at first and none of the latest 18 |
| 3. Evidence for every report | Done: clip and inputs for each finding; 73% of 2D and nearly all 3D rule findings replay |
| 4. Engine-agnostic connection | Done for Unity, including a game the project did not write: JSON-over-TCP protocol, SDK package and 31-check conformance script; other engines not yet built |
| 5. Metrics, baselines, held-out tests | Done: 2D level 2 and 3D maps 2, 3, 4 and 6, all with frozen code, per-run CSVs public |
| 6. Public deployment | Done: web demo on Vercel, dashboard on Streamlit, open repository, demo video |
| 7. Ethics | Section 8 |

The most useful findings are negative ones. The model’s choices, which the design was built around, turned out to add nothing measurable. A tuned score of 1.0 fell to 0.28 on the first unseen map, because hand-written place names had been doing the model’s job. The 0.83 that followed fell to 0.58 once distances changed. Held-out maps with frozen code should be standard for any game-testing agent, and it is worth measuring how a held-out map differs before trusting it.

### Future work

1. **Use the model where it helps.** Let a plain schedule choose the tests and keep the model for looking, or test whether a larger model reads places well enough to choose. Either needs another unseen map.
2. **Deterministic replay.** Reset game time and the random seed with the level so time-driven bugs reproduce.
3. **Deduplication.** Merge reports of the same bug reached from different places.
4. **More engines.** Implement the protocol for Godot and Unreal to test the SDK’s portability.
5. **More real games.** Further third-party games, with reports judged by human testers rather than by the project.
6. **Model comparison.** Repeat the held-out benchmark with the 8B model and a hosted model to measure what model size buys.
7. **Studio pilot.** Run the agent in a CI pipeline on nightly builds and measure tester time saved.

## References

Each entry was checked against its publisher’s, conference’s or arXiv page on 27 December 2026.

- Bai, S. et al. (2025) ‘Qwen3-VL technical report’, arXiv:2511.21631.
- Bergdahl, J., Gordillo, C., Tollmar, K. and Gisslén, L. (2020) ‘Augmenting automated game testing with deep reinforcement learning’, *2020 IEEE Conference on Games (CoG)*, pp. 600–603. doi:10.1109/CoG47356.2020.9231552.
- Gordillo, C., Bergdahl, J., Tollmar, K. and Gisslén, L. (2021) ‘Improving playtesting coverage via curiosity driven reinforcement learning agents’, *2021 IEEE Conference on Games (CoG)*, pp. 1–8. doi:10.1109/CoG52621.2021.9619048.
- Huang, J., Chen, X., Mishra, S., Zheng, H.S., Yu, A.W., Song, X. and Zhou, D. (2024) ‘Large language models cannot self-correct reasoning yet’, *International Conference on Learning Representations (ICLR 2024)*. arXiv:2310.01798.
- Juliani, A. et al. (2018) ‘Unity: a general platform for intelligent agents’, arXiv:1809.02627.
- Li, Y., Du, Y., Zhou, K., Wang, J., Zhao, W.X. and Wen, J.-R. (2023) ‘Evaluating object hallucination in large vision-language models’, *Proceedings of EMNLP 2023*, pp. 292–305. doi:10.18653/v1/2023.emnlp-main.20.
- Pathak, D., Agrawal, P., Efros, A.A. and Darrell, T. (2017) ‘Curiosity-driven exploration by self-supervised prediction’, *Proceedings of the 34th International Conference on Machine Learning (ICML)*, PMLR 70, pp. 2778–2787.
- Politowski, C., Petrillo, F. and Guéhéneuc, Y.-G. (2021) ‘A survey of video game testing’, *2nd IEEE/ACM International Conference on Automation of Software Test (AST)*, pp. 90–99. arXiv:2103.06431.
- Schulman, J., Wolski, F., Dhariwal, P., Radford, A. and Klimov, O. (2017) ‘Proximal policy optimization algorithms’, arXiv:1707.06347.
- Shinn, N., Cassano, F., Gopinath, A., Narasimhan, K. and Yao, S. (2023) ‘Reflexion: language agents with verbal reinforcement learning’, *Advances in Neural Information Processing Systems 36 (NeurIPS 2023)*.
- Taesiri, M.R., Macklon, F. and Bezemer, C.-P. (2022) ‘CLIP meets GamePhysics: towards bug identification in gameplay videos using zero-shot transfer learning’, *19th International Conference on Mining Software Repositories (MSR)*, pp. 270–281. doi:10.1145/3524842.3528438.
- Taesiri, M.R., Feng, T., Bezemer, C.-P. and Nguyen, A. (2024) ‘GlitchBench: can large multimodal models detect video game glitches?’, *Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)*, pp. 22444–22455.
- Wang, G., Xie, Y., Jiang, Y., Mandlekar, A., Xiao, C., Zhu, Y., Fan, L. and Anandkumar, A. (2024) ‘Voyager: an open-ended embodied agent with large language models’, *Transactions on Machine Learning Research*. arXiv:2305.16291.
- Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K. and Cao, Y. (2023) ‘ReAct: synergizing reasoning and acting in language models’, *International Conference on Learning Representations (ICLR 2023)*. arXiv:2210.03629.
- Zheng, Y., Xie, X., Su, T., Ma, L., Hao, J., Meng, Z., Liu, Y., Shen, R., Chen, Y. and Fan, C. (2019) ‘Wuji: automatic online combat game testing using evolutionary deep reinforcement learning’, *34th IEEE/ACM International Conference on Automated Software Engineering (ASE)*. doi:10.1109/ASE.2019.00077.

## Appendix: reproducibility

| Item | Where |
| --- | --- |
| Code, games, SDK | [github.com/Anirudh2302/Ai-Playtester](https://github.com/Anirudh2302/Ai-Playtester) |
| Per-run results | `docs/evaluation/*.csv`, analysis in `docs/evaluation/README.md` |
| Frozen agents | v7.2 `96271d5`, v8.4 `71fb6df`, v9 `86a2713` |
| Dashboard | [Streamlit app](https://ai-playtester-kcfrgs2xwgfujxwwgbqsez.streamlit.app/) |
| Web demo | [glitch-garden-playtester.vercel.app](https://glitch-garden-playtester.vercel.app) |
| Protocol spec | `docs/sdk/protocol.md` |

To reproduce the map-6 benchmark on a Windows PC with Ollama and the Glitch City build:

```
ollama pull qwen3-vl:4b-instruct
python scripts/check_game3d.py --game unity3d/Builds/Windows/GlitchCity.exe --level 6
python scripts/benchmark3d.py --game unity3d/Builds/Windows/GlitchCity.exe --level 6 --setups random,explorer,explorer_spread,tests,llm,llm_random --runs 5 --steps 600
python scripts/benchmark3d.py --game unity3d/Builds/Windows/GlitchCity.exe --level 6 --setups llm --runs 5 --steps 600 --clean
```
