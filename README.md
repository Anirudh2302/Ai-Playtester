# AI Playtester

An autonomous QA agent that **plays a Unity game build on its own, finds bugs, records a clip of
each one, verifies it by replaying the inputs, and files a bug report**. It runs on a local vision
LLM (no paid API key), uses an ML-Agents reinforcement-learning explorer as a tool, and publishes
every run to a public dashboard.

**Live links**

- Play the demo game in your browser: https://glitch-garden-playtester.vercel.app
- Dashboard with real agent runs, clips and the benchmark: https://ai-playtester-kcfrgs2xwgfujxwwgbqsez.streamlit.app/

> Status: the agent runs end to end on the Unity build (Windows, local Qwen3-VL 4B on Ollama,
> ML-Agents PPO explorer trained for 2M steps). The web demo is the playable game only; the agent
> itself runs locally, so unreleased builds never leave the machine.

## How it works

### System

```mermaid
flowchart LR
  subgraph PC["Developer PC (everything runs locally)"]
    direction LR
    Build["Unity build<br/>Glitch Garden<br/>12 seeded bugs behind flags"]
    Bridge["ML-Agents bridge<br/>camera frame, vector obs,<br/>JSON debug state (side channel)"]
    Agent["LangGraph agent<br/>decide / act / assess / reflect"]
    LLM["Qwen3-VL 4B<br/>on Ollama"]
    RL["RL explorer<br/>PPO + curiosity (ONNX)"]
    Probes["QA probes<br/>pause mid-air, double pickup,<br/>door from the wrong side ..."]
    Oracles["Rule oracles<br/>crash, OOB, clipping, stuck,<br/>softlock, FPS, logic"]
    Report["Reporter<br/>dedupe, clips, report.md,<br/>bugs.json, GitHub issues"]
    Build <--> Bridge <--> Agent
    Agent -- screenshot + state --> LLM
    LLM -- plan or tool call --> Agent
    Agent -- tool --> RL
    Agent -- tool --> Probes
    Agent -- every step --> Oracles
    Oracles --> Report
  end
  Report -- sample runs + benchmark CSV --> Repo["GitHub repo"]
  Repo --> Dash["Streamlit dashboard<br/>(public, read-only)"]
  Repo --> Web["Vercel: playable<br/>WebGL demo"]
```

### Agent loop

```mermaid
flowchart LR
  D["decide<br/>LLM reads screenshot, minimap,<br/>frontier, untried probes"] --> A["act<br/>move, RL explorer,<br/>probe, reset"]
  A --> S["assess<br/>oracles + coverage<br/>+ progress check"]
  S -- progress --> D
  S -- "stalled 4 decisions" --> R["reflect<br/>write a lesson,<br/>run next untried probe"] --> A
  S -- "budget spent" --> E["report"]
```

Every environment step runs the rule oracles, updates the coverage map and keeps a rolling clip
buffer, so a finding comes with a GIF and the input sequence that led to it. At report time each
rule finding is replayed on the game from its start point and marked confirmed only if the same
oracle fires again; only confirmed bugs are filed as GitHub issues.

| Part | What it does |
| --- | --- |
| `unity/` | "Glitch Garden", an original 2D platformer in Unity 6 with **12 seeded bugs** behind flags, plus the ML-Agents bridge (camera frame, vector obs, JSON debug state over a side channel) |
| `playtester/agent` | LangGraph agent: plan, act, assess, reflect. Memory = goal stack, coverage map, bug memory |
| `playtester/llm` | One OpenAI-compatible client: **Ollama (Qwen3-VL) by default**, Groq, Gemini or Claude optional |
| `playtester/oracles` | Cheap per-step detectors: crash, out of bounds, clipping, stuck, softlock, FPS drop, logic errors |
| `playtester/reporting` | Replay verification, GIF clips, Markdown report, GitHub issues, Supabase upload |
| `scripts/benchmark.py` | Recall and precision against the seeded bugs, per setup (random, explorer, RL, LLM) |
| `dashboard/` | Streamlit dashboard: runs, bug board, clips, agent decisions, benchmark |

## Quick start (no Unity, no GPU)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: conda create -n playtester python=3.10
pip install -e ".[dev]"
pytest -q
playtest --no-llm --bugs 1,2,3,4,5,6,8 --steps 1500     # explorer + oracles on the mock game
streamlit run dashboard/app.py
```

With the local LLM (install [Ollama](https://ollama.com/download), then `ollama pull qwen3-vl:4b-instruct`):

```bash
playtest --bugs 1,2,4,5,8 --steps 600
```

Unity: see [docs/unity-setup.md](docs/unity-setup.md).

## Seeded bugs

| # | Bug | Type |
| --- | --- | --- |
| 1 | Gap in a wall collider | Clipping |
| 2 | No kill plane under a pit | Out of bounds |
| 3 | Notch traps the player | Stuck |
| 4 | Pause mid-jump locks input | Softlock |
| 5 | Picking up the key twice throws | Crash |
| 6 | One coin does not count | Logic |
| 7 | Door opens without the key from one side | Logic |
| 8 | Particle spam drops FPS | Performance |
| 9 | Enemy has the missing-texture checkerboard | Visual |
| 10 | Moving platform pushes the player into the ceiling | Clipping |
| 11 | Respawn over the pit causes a death loop | Softlock |
| 12 | Score label overlaps the timer at 3+ coins | Visual |

## Evaluation

Unity build, 12 seeded bugs, 3 runs x 1000 steps per setup. Level 1 is the level the RL explorer was trained on and
the prompts were tuned on; level 2 is held out (new layout, same bug types, never trained or tuned on). Full tables
and analysis: [docs/evaluation](docs/evaluation/README.md).

| Setup | Recall, level 1 | Recall, level 2 (held out) | Precision (both) |
| --- | --- | --- | --- |
| random | 0.08 | 0.08 | 1.00 |
| scripted explorer | 0.22 | 0.28 | 1.00 |
| RL explorer (PPO + curiosity) | 0.22 | 0.19 | 1.00 |
| **LLM agent (Qwen3-VL + RL tool + QA probes)** | **0.58** | **0.67** | 0.90 / 1.00 |
| LLM agent, heuristic movement (ablation) | 0.61 | 0.64 | 1.00 |

The LLM agent finds about three times as many bugs as RL exploration alone, and holds up on the level it never saw,
because most seeded bugs need a deliberate interaction (pausing mid-air, picking up twice, opening a door from the
wrong side) rather than just coverage. Every rule finding is replayed on the game before it is filed: 73% of the LLM
agent's level 1 reports reproduce exactly (timing-driven ones, like a patrolling enemy, do not yet). Bugs 11 and 12
were never found. Reproduce with
`python scripts/benchmark.py --build Builds/Windows/GlitchGarden.exe --level 2 --setups random,explorer,rl,llm,llm-heuristic --runs 3`.

## 3D: Glitch City and the engine SDK

The same agent also tests a 3D game it reaches through a small engine-agnostic protocol (JSON lines over TCP,
lockstep time, [spec](docs/sdk/protocol.md)) instead of ML-Agents. A drop-in Unity package
([`sdk/unity/com.aiplaytester.sdk`](sdk/unity/com.aiplaytester.sdk)) implements it for any Unity game: one interface,
one call, and the SDK adds frame capture, measured FPS, and every logged error and exception by itself. The test game,
**Glitch City** ([`unity3d/`](unity3d)), is a URP town built from code with free CC0 Poly Haven textures and 12 seeded
3D bugs, most of them real engine faults (a floor slab with no collider, a collider with nothing drawn, a genuine
`NullReferenceException`, a missing texture). A Python twin of the town reads the same layout file, so the agent and
its oracles are developed and tested in CI without Unity.

| Setup (3 runs x 600 steps, local Qwen3-VL 4B) | Recall | Precision | False reports, bug-free build |
| --- | --- | --- | --- |
| random | 0.08 | 1.00 | – |
| frontier explorer | 0.11 | 1.00 | – |
| **LLM agent** (QA probes, look-around vision checks, replay) | **1.00** | **1.00** | **0 in 3 runs** |
| LLM agent v6 on **held-out map 2** (frozen code, new layout and place names) | 0.28 | 1.00 | 0 in 3 runs |
| **LLM agent v7.2 on held-out map 3** (surveys each place first; frozen before map 3 existed) | **0.83** | **1.00** | **0 in 3 runs** |

Recall rose from 0.17 to 1.00 over six rounds on the real build, each fixing what the previous one showed (a looping
model, HUD misreadings, views shrunk too small to see, the player mistaken for a floating object). The last fix is a
counterfactual check: grey out the player and ask again; asking the model to "look again" did not work. These numbers
are tuned on this city. On a held-out second map (the harbour district, agent frozen first), recall fell to 0.28
while precision stayed at 1.00 with no false reports. The vision checks transferred; choosing *where* to run each
test did not, because it leaned on map-1 place names ("garage", "crate", "vending") that map 2 does not use. Agent v7
fixes that: it first visits every point of interest and asks the vision model which tests fit there. Frozen, it then
scored 0.83 on a third map built afterwards (random 0.08, explorer 0.14), with no false reports. Details: [docs/evaluation](docs/evaluation/README.md#3d-glitch-city-unity-67-urp-2026-12-12).
Check any 3D build with `python scripts/check_game3d.py --game path/to/Game.exe` (protocol conformance, determinism,
seeded-bug parity) and benchmark it with `python scripts/benchmark3d.py --game path/to/Game.exe --setups random,explorer,llm`.

## Ethics

The agent supports QA testers rather than replacing them: it handles repetitive regression runs and
leaves judgement, feel and fun to people. It runs locally, so unreleased builds never leave the
machine. False positives cost developer time, so only replay-verified bugs are filed automatically.
