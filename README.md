# AI Playtester

An autonomous QA agent that **plays a Unity game build on its own, finds bugs, records a clip of
each one, verifies it by replaying the inputs, and files a bug report**. It runs on a local vision
LLM (no paid API key), uses an ML-Agents reinforcement-learning explorer as a tool, and publishes
every run to a public dashboard.

> Status: early build (milestone M0 to M2). The agent, oracles, reports, benchmark harness and
> dashboard run today against a Python mock of the demo game; the Unity game and ML-Agents bridge
> are in `unity/` and are being tested next.

## How it works

```
decide ──> act ──> assess ──> decide ...
  │          │        └─ no progress for N steps ──> reflect ──> act
  │          └─ every env step: rule oracles + coverage map + clip buffer
  └─ vision LLM reads the screenshot + debug state, returns a plan or a tool call
                                   ...budget spent ──> report: dedupe, replay-verify, clips, issues
```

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

`python scripts/benchmark.py --setups random,explorer,llm --runs 5` compares setups on recall,
precision, time to first bug, coverage and compute. Results and analysis will be added here.

## Ethics

The agent supports QA testers rather than replacing them: it handles repetitive regression runs and
leaves judgement, feel and fun to people. It runs locally, so unreleased builds never leave the
machine. False positives cost developer time, so only replay-verified bugs are filed automatically.
