# AI Playtester

[![ci](https://github.com/Anirudh2302/Ai-Playtester/actions/workflows/ci.yml/badge.svg)](https://github.com/Anirudh2302/Ai-Playtester/actions/workflows/ci.yml)
![Python 3.10](https://img.shields.io/badge/python-3.10-blue)
![Unity 6.7](https://img.shields.io/badge/Unity-6.7-black)
![Licence MIT](https://img.shields.io/badge/licence-MIT-green)

An autonomous QA agent that **plays a game build on its own, finds bugs, records a clip of each one, checks it by
replaying the inputs, and writes a bug report**. The decision maker is a small vision-language model
(Qwen3-VL 4B) that runs **locally** on a laptop GPU through Ollama, so there is no paid API key and no unreleased
build ever leaves the machine.

It is tested on two original Unity games with 12 seeded bugs each: a 2D platformer and a 3D world with several maps.
**Frozen before the map existed, the agent found 85% of the seeded bugs on an unseen 3D map with zero false
reports**, against 8% for random play and 15% for the best explorer. The same tests run without the model found 88%: the
tests and checks do most of the work, and the model adds the visual bug that no rule can see.

| | |
| --- | --- |
| **Play the 2D test game** | https://glitch-garden-playtester.vercel.app |
| **Dashboard** (real runs, clips, agent decisions, benchmarks) | https://ai-playtester-kcfrgs2xwgfujxwwgbqsez.streamlit.app/ |
| **Project report** (design, evaluation, ethics) | [docs/report](docs/report/README.md) |
| **Full evaluation** (every table, per-run CSVs) | [docs/evaluation](docs/evaluation/README.md) |
| **Engine protocol spec** | [docs/sdk/protocol.md](docs/sdk/protocol.md) |

## Contents

1. [Results at a glance](#results-at-a-glance)
2. [How it works](#how-it-works)
3. [Tools and technologies](#tools-and-technologies)
4. [Repository layout](#repository-layout)
5. [Getting started](#getting-started)
6. [The test games and seeded bugs](#the-test-games-and-seeded-bugs)
7. [Evaluation](#evaluation)
8. [Project history](#project-history)
9. [Ethics](#ethics)
10. [Licence and credits](#licence-and-credits)

## Results at a glance

Recall = share of the 12 seeded bugs found per run (mean of 3 runs, 5 on the farm and the airfield). "Held out" = a map or level built after the
agent's code was frozen, with a new layout and new place names. Precision was 1.00 on every held-out test.

| Test | Random | Coverage explorer | RL explorer | **LLM agent** |
| --- | --- | --- | --- | --- |
| 2D level 1 (tuned on) | 0.08 | 0.22 | 0.22 | **0.58** |
| 2D level 2 (held out) | 0.08 | 0.28 | 0.19 | **0.67** |
| 3D map 1 (tuned on, agent v6) | 0.08 | 0.11 | – | **1.00** |
| 3D map 2 (held out, agent v6) | 0.08 | 0.08 | – | **0.28** |
| 3D map 3 (held out, agent v7.2, familiar distances) | 0.08 | 0.14 | – | **0.83** |
| 3D map 4, farm (held out, agent v7.2) | 0.08 | 0.08 | – | **0.58** |
| 3D map 4, farm (held out, agent v8.4) | 0.08 | 0.08 | – | **0.77** |
| 3D map 6, airfield (held out, agent v8.4) | 0.08 | 0.15 | – | **0.68** |
| **3D map 6, airfield (held out, agent v9)** | 0.08 | 0.15 | – | **0.85** |

![Recall on the unseen airfield by setup](docs/evaluation/airfield_recall.png)

The drop to 0.28 on the first held-out 3D map showed that hand-written place names had been choosing where each test
ran. Agent v7.2 fixes that by asking the vision model which tests fit each place, and it scored 0.83 on a third map
built after it was frozen. That score had help: maps 1 to 3 share the same distances from start point to target, and the
agent's tests are fixed walks. On the farm, with new distances, v7.2 fell to 0.58. No clean run (a build with every bug switched off) of v6 or v7.2 filed a single report
(15 clean runs across the three maps).

**On a real game it did not write:** the playtester was also run on Unity's open-source
[Chop Chop](https://github.com/UnityTechnologies/open-project-1), with no planted bugs. It reported real problems with
3 separate causes, including a place where the player falls out of the world forever. The rule checks found them, not
the vision model, and 5 of the LLM agent's 17 reports were false. Details:
[docs/evaluation](docs/evaluation/README.md#a-real-third-party-game-chop-chop-2026-12-21).

**Agent v8.4** was built from those runs. The model picks each test from a menu, and "stuck" is checked before it is
reported. On Chop Chop, 0 of its 9 reports were false. It scored 0.77 on the unseen farm, where some tests stopped
walking before they reached their target
([the farm test](docs/evaluation/README.md#held-out-test-of-v84-the-farm-planned-2026-12-22-before-any-run)).

**Agent v9 (current)** walks until something stops it and visits every place before going back to one. On the unseen
airfield it scored 0.85, against 0.68 for v8.4, with no reports in 10 clean runs. On Chop Chop its 9 reports were all
real.

**What the model is worth.** On the airfield, random picks from the same menu scored 0.93 and the same tests without any
model 0.88, so the model's choice of test does not help. Its eyes do: it found the missing texture in 10 of 10 runs, and
nothing without it can. With twice as many places to check (map 7) every setup fell to 0.55 to 0.63. Details:
[the airfield test](docs/evaluation/README.md#held-out-test-of-v9-maps-6-and-7-planned-2026-12-27-before-the-maps-were-drawn).

## How it works

![System architecture](docs/report/architecture.png)

```mermaid
flowchart LR
  D["decide<br/>VLM picks the next test<br/>from a short menu"] --> A["act<br/>move, explore, probe,<br/>look around, reset"]
  A --> S["assess<br/>oracles every step,<br/>coverage, bug memory"]
  S -- progress --> D
  S -- "4 stalled decisions" --> R["reflect<br/>write a lesson"] --> D
  S -- "budget spent" --> E["report<br/>replay, clips, bugs.json"]
```

1. **Decide.** In 3D, code offers a short menu of tests (a QA probe at a place, or exploring from a place) and the VLM
   picks one. In 2D, the VLM sees the frame and a state summary and answers in JSON: move, explore, probe or reset.
2. **Act.** Tools turn the choice into game steps: 10 QA probes (pause while moving, walk into walls, squeeze into
   corners, push props, interact twice, try a door without its key, die and respawn, collect and check the counter,
   sweep open ground, look around), an RL explorer (2D) or a frontier explorer (3D).
3. **Assess.** Rule oracles run on every step: crash or exception, out of bounds, clipping, invisible collider,
   physics launch, stuck, softlock, death loop, frame-rate drop, and logic (uncounted coin, door without key).
4. **Check vision claims counterfactually.** A visual bug (such as a missing texture) is kept only if the model still
   reports it after the player is painted out of the frame, or if the engine's magenta error colour is visible.
   Asking the model to "look again" did not work.
5. **Survey first (3D).** Before testing, the agent visits every point of interest once and asks the model which
   probes fit there, then which place suits each probe best. Every probe runs once before any repeats.
6. **Report.** Each rule finding is replayed from its start point and marked confirmed only if the same oracle fires
   again. Each report has a GIF clip, the input log, and a Markdown and JSON write-up; confirmed bugs can be filed as
   GitHub issues.

The 2D game connects through Unity ML-Agents. The 3D game connects through this project's own **engine-agnostic
protocol** (JSON lines over TCP, lockstep) and a drop-in **Unity SDK package**: a game implements one interface
(`IPlaytesterGame`), makes one call (`PlaytesterHost.Attach`), and gets frame capture, measured FPS and exception
reporting for free.

## Tools and technologies

| Area | Tool | Used for |
| --- | --- | --- |
| **Languages** | Python 3.10 | Agent, oracles, evaluation, dashboard, scripts |
| | C# | Both Unity games and the Unity SDK |
| **AI model** | [Qwen3-VL 4B instruct](https://ollama.com/library/qwen3-vl) | The vision-language model that decides, surveys and checks frames |
| | [Ollama](https://ollama.com) | Runs the model locally on the GPU |
| | OpenAI Python SDK | One OpenAI-compatible client; Groq, Gemini, Anthropic or OpenAI can be swapped in by config |
| **Agent framework** | [LangGraph](https://github.com/langchain-ai/langgraph) | The decide, act, assess, reflect state machine |
| | Pydantic | Config and data models |
| **Reinforcement learning** | Unity ML-Agents 4.2 (Unity) and `mlagents` / `mlagents-envs` 1.1.0 (Python) | 2D game bridge and explorer training |
| | PPO with curiosity | The 2D explorer policy (2M steps, about 38 minutes on the laptop GPU) |
| | PyTorch 2.2.2 | Training backend for ML-Agents |
| | ONNX and ONNX Runtime | Running the trained explorer (`models/explorer.onnx`) from Python and in Unity |
| **Game engine** | Unity 6.7 (6000.7.0f1) | Glitch Garden (2D) and Glitch City (3D) |
| | Universal Render Pipeline 17.7 | 3D rendering |
| | Unity Input System | Player input in the 3D game |
| | Unity WebGL | Browser build of the 2D game |
| **Vision and images** | OpenCV, Pillow, NumPy | Frame handling, player mask, GIF clips, minimap |
| **Art** | [Poly Haven](https://polyhaven.com) (CC0) | Textures and sky for the 3D town, fetched by `scripts/fetch_city_assets.py` |
| **Reporting** | Markdown and JSON reports, GIF clips | Evidence for every finding |
| | GitHub Issues API | Optional: file confirmed bugs as issues (`--file-issues`) |
| | Supabase | Optional: upload runs (`--upload`, schema in `docs/supabase_schema.sql`) |
| **Dashboard** | Streamlit, pandas | Runs, bug board, clips, decisions, benchmark charts |
| | Streamlit Community Cloud | Public hosting of the dashboard |
| **Web demo** | Vercel | Static hosting of the WebGL build in `web/`, deployed on every push to `main` |
| **Testing and CI** | pytest (131 tests) | Agent, oracles, protocol, replay and 3D agent tests on the mock games |
| | GitHub Actions | Tests plus a no-LLM smoke playtest on every push |
| | `scripts/check_game3d.py` | 31 conformance, determinism and seeded-bug checks for any 3D build |
| **Video** | ffmpeg (or imageio-ffmpeg), Pillow | Editing the demo video from a recorded run |
| **Dev environment** | Windows, Anaconda, PowerShell | Local setup (`scripts/setup_windows.ps1`) and training (`scripts/train_explorer.ps1`) |
| | NVIDIA RTX 4070 Laptop GPU (8 GB) | Model inference and RL training |

## Repository layout

```
playtester/            Python package (the agent)
  agent/               2D agent: LangGraph graph, prompts, QA probes, explorers, memory
  agent3d/             3D agent: graph, survey, test planner, probes, prompts, navigation
  env/                 Game connections: Unity (ML-Agents), protocol (3D), mock 2D and 3D games
  oracles/             Rule oracles (rules.py for 2D, rules3d.py for 3D)
  llm/                 OpenAI-compatible client (Ollama by default)
  reporting/           Replay check, clips, reports, GitHub issues, Supabase upload
  eval/                Seeded-bug ground truth and 3D bug scripts
  sdk/                 Python side of the playtester protocol
  cli.py               The `playtest` command
sdk/unity/             Unity SDK package (com.aiplaytester.sdk)
unity/                 Glitch Garden, the 2D Unity project
unity3d/               Glitch City, the 3D Unity project (3 map layouts in Assets/City/Resources)
models/                Trained RL explorer (explorer.onnx)
config/                ML-Agents training config (PPO + curiosity)
scripts/               Benchmarks, conformance check, asset fetch, training, demo recording and editing
dashboard/             Streamlit dashboard
web/                   WebGL build of Glitch Garden (deployed to Vercel)
sample_runs/           Saved agent runs shown on the dashboard
docs/
  report/              Project report with figures
  evaluation/          Benchmark write-up, per-run CSVs, evidence clips
  sdk/protocol.md      Protocol v1 specification
  unity-setup.md       Unity setup for the 2D game
tests/                 pytest suite
```

## Getting started

### 1. Quick start, no Unity and no GPU

Runs on the built-in Python copies of the games. Tested on Windows and Linux with Python 3.10 to 3.13; macOS has not
been tried.

```bash
git clone https://github.com/Anirudh2302/Ai-Playtester && cd Ai-Playtester
python -m venv .venv && source .venv/bin/activate     # Windows: conda create -n playtester python=3.10, then conda activate playtester
pip install -e ".[dev]"
pytest -q                                             # about a minute
playtest --no-llm --bugs 1,2,3,4,5,6,8 --steps 1500   # 2D level
playtest --game3d mock --level 6 --no-llm --policy tests --bugs 1,2,3,4,5,6,7,8,9,10,11,12 --steps 600   # 3D airfield
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

Each run prints a summary and writes its bug reports to the `runs/` folder.

### 2. With the local model

Install [Ollama](https://ollama.com/download), then:

```bash
ollama pull qwen3-vl:4b-instruct
playtest --bugs 1,2,4,5,8 --steps 600                  # 2D mock level with the LLM agent
```

All results here come from a laptop graphics card with 8 GB of memory. Use the `-instruct` tag: the plain `qwen3-vl:4b`
tag is the slower thinking variant. If the log says `LLM error, using explorer`, Ollama is not running or the model is
missing, and the run goes on without the model. Copy `.env.example` to `.env` to change provider or model.

### 3. The 2D Unity game (Glitch Garden)

On Windows: `powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1` sets up Python 3.10.12 with
ML-Agents. Open `unity/` in Unity 6.7, build with **Playtester > Build Windows (for the agent)**, then:

```bash
pip install -e ".[unity]"
playtest --build Builds/Windows/GlitchGarden.exe --bugs 1,2,3,4,5 --steps 1000
```

Details: [docs/unity-setup.md](docs/unity-setup.md). Retrain the explorer with `scripts\train_explorer.ps1`.

### 4. The 3D Unity game (Glitch City)

```bash
python scripts/fetch_city_assets.py                   # CC0 textures from Poly Haven (not stored in the repo)
```

Open `unity3d/` in Unity 6.7, run **Playtester 3D > Build Windows**, then check and test the build:

```bash
python scripts/check_game3d.py --game unity3d/Builds/Windows/GlitchCity.exe --level 3
playtest --game3d unity3d/Builds/Windows/GlitchCity.exe --steps 600
```

### 5. Reproduce the benchmarks

```bash
# 2D, held-out level 2
python scripts/benchmark.py --build Builds/Windows/GlitchGarden.exe --level 2 --setups random,explorer,rl,llm,llm-heuristic --runs 3
# 3D, held-out airfield (map 6), then the clean build (every report is a false positive)
python scripts/benchmark3d.py --game unity3d/Builds/Windows/GlitchCity.exe --level 6 --setups random,explorer,tests,llm --runs 5 --steps 600
python scripts/benchmark3d.py --game unity3d/Builds/Windows/GlitchCity.exe --level 6 --setups llm --runs 5 --steps 600 --clean
```

### 6. Add the SDK to your own Unity game

Add `"com.aiplaytester.sdk": "file:<path>/sdk/unity/com.aiplaytester.sdk"` to `Packages/manifest.json`, implement
`IPlaytesterGame`, and call `PlaytesterHost.Attach(yourGame)`. Start the build with `-playtester-port 7777`.
See [the SDK readme](sdk/unity/com.aiplaytester.sdk/README.md) and [the protocol](docs/sdk/protocol.md).

## The test games and seeded bugs

Both games are original. Every bug sits behind a flag, so the same build runs with any set of bugs on, or none.
Where possible the 3D bugs are real engine faults, not faked symptoms.

| # | Glitch Garden (2D platformer) | Glitch City (3D town, 120 x 120 m, 3 maps) |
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

The 3D maps are JSON layouts that both Unity and the Python mock read: map 1 town centre (`city_layout.json`), map 2
harbour (`city_layout2.json`), map 3 campus (`city_layout3.json`), maps 4 and 5 farm (`city_layout4.json`,
`city_layout5.json`: the same farm with other start points), maps 6 and 7 airfield (`city_layout6.json`,
`city_layout7.json`: the same airfield with 15 more start points, both written by `scripts/make_map6.py`), chosen with `-level N` / `--level N`.

## Evaluation

3 runs per setup (5 on the farm and the airfield), 1,000 steps (2D) or 600 steps (3D), on one RTX 4070 Laptop GPU. Every per-run row is in
`docs/evaluation/*.csv`, and the dashboard shows them all.

![3D recall by agent version](docs/report/recall_by_round.png)

- **2D:** the LLM agent found about three times as many bugs as RL exploration alone and did as well on the held-out
  level. 73% of its level-1 reports reproduced exactly on replay. Bugs 11 and 12 were never found.
- **3D tuning:** recall rose from 0.17 to 1.00 over six rounds on map 1, each fixing what the last run showed (probe
  loops, HUD misreadings, views too small to see, the player mistaken for a floating object).
- **3D held out:** frozen v6 fell to 0.28 on map 2 because probes were placed by map-1 place names. The survey-first
  v7.2, frozen at commit `96271d5`, scored 0.83 (0.83, 0.75, 0.92) on map 3, built afterwards.
- **3D held out, new distances:** v8.4, frozen at `71fb6df`, scored 0.77 on the farm, built afterwards with new distances
  from start point to target. v7.2 scored 0.58 there, and 0.83 again when the farm used the old distances.
- **3D held out, longer walks:** v9, frozen at `86a2713`, scored 0.85 on the airfield, built afterwards with distances
  drawn at random. v8.4 scored 0.68 there. In none of v9's 31 misses on the two airfield maps did a test stop short:
  the right test had not been run at that place.
- **Main weakness:** choosing. A run has time for 14 to 16 tests, and the model's picks are no better than random ones.
- **Also weak:** spatial judgement from one view. The survey reads the map-3 stairwell as "a paved street".
  v7.2 never found the corner trap there; v8.4 finds it in 2 of 3 runs by also trying quick tests at unlikely places.

Full analysis and threats to validity: [docs/evaluation](docs/evaluation/README.md) and
[the report](docs/report/README.md).

## Project history

| Date | Milestone |
| --- | --- |
| 2026-12-11 | Scaffold: agent, oracles, 2D Unity game, dashboard, CI |
| 2026-12-11 | RL explorer trained (PPO + curiosity); found a level-design fault (an impassable wall) along the way |
| 2026-12-11 | Targeted QA probes; benchmark v2 (LLM recall 0.17 to 0.58) |
| 2026-12-11 | WebGL demo live on Vercel; dashboard live on Streamlit |
| 2026-12-11 | Replay check on Unity; held-out level 2 (LLM recall 0.67) |
| 2026-12-12 | 3D phase: engine-agnostic protocol, Unity SDK, Glitch City; first build passed 31/31 checks |
| 2026-12-12 | Six 3D tuning rounds; counterfactual player mask; map 1 recall 1.00 |
| 2026-12-16 | Held-out map 2: recall 0.28; failure traced to keyword-based probe placement |
| 2026-12-16 | Agent v7 to v7.2: survey each place first; frozen at `96271d5` |
| 2026-12-16 | Held-out map 3: recall 0.83, precision 1.00, no false reports |
| 2026-12-17 | SDK recording mode and demo video tooling; project report |
| 2026-12-21 | First third-party game, Chop Chop: 4 real errors from 3 causes, 5 false reports |
| 2026-12-22 | Agent v8 to v8.4: the model picks its tests, "stuck" is checked; no false reports in the last 24 runs |
| 2026-12-22 | Held-out farm map, plan published first: v8.4 recall 0.77, v7.2 0.58, no false reports in 10 clean runs |
| 2026-12-27 | Agent v9: tests walk until they reach something, every place is visited once; frozen at `86a2713` |
| 2026-12-27 | Held-out airfield map: v9 recall 0.85, v8.4 0.68, the same tests without a model 0.88 |

The commit log on `main` follows the same order.

## Ethics

The agent is built to support QA testers, not replace them: it takes the repetitive regression runs and leaves feel,
fun, difficulty and judgement to people. Its reports are written for a tester to triage. It runs locally, so
unreleased builds and frames never leave the machine; cloud model providers are opt-in. False reports waste
developer time, so precision and clean-build runs are part of every evaluation, vision claims must survive a
counterfactual check, and only replay-confirmed bugs are filed automatically. Both games are original, the 3D art is
CC0, and Asset Store packs and Unity Starter Assets were avoided so the repository can stay public. More in
[the report](docs/report/README.md#8-ethics-and-responsible-ai).

## Licence and credits

MIT, see [LICENSE](LICENSE). Textures and sky by [Poly Haven](https://polyhaven.com) (CC0), credited in
`unity3d/Assets/City/Textures/CREDITS.md`. Qwen3-VL is by the Qwen team (Apache 2.0). Unity ML-Agents is by Unity
Technologies (Apache 2.0).
