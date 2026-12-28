"""Run configuration, read from environment variables and CLI flags."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _ints(value: str | None) -> list[int]:
    return [int(x) for x in (value or "").split(",") if x.strip()]


@dataclass
class RunConfig:
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "ollama"))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "qwen3-vl:4b-instruct"))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    unity_build_path: str = field(default_factory=lambda: os.getenv("UNITY_BUILD_PATH", ""))
    bug_seed: list[int] = field(default_factory=lambda: _ints(os.getenv("BUG_SEED")))
    mission: str = "Reach the level exit, collect every coin and try every platform, door and menu."
    max_steps: int = 300
    actions_per_decision: int = 6   # env steps executed per LLM decision
    stall_steps: int = 4            # decisions without progress before reflecting
    use_llm: bool = True            # False = explorer-only smoke run (CI)
    policy: str = "explorer"        # without the LLM: explorer | explorer_spread | random | tests (3D: the QA tests at random)
    out_dir: str = "runs"
    seed: int = 0
    level: int = 1                  # which level file to play; 2 is held out (never trained or tuned on)
    choice: str = "model"           # 3D: who picks the next test from the menu: model | random (ablation)
