"""Fast exploration policy used without the LLM.

It stands in for the trained ML-Agents RL explorer: when the trained ONNX policy is
available in the Unity build, `run_explorer` hands control to it instead. Here it is a
curiosity-style heuristic: head for the least-visited side, jump at obstacles, and
sometimes try odd inputs (pause mid-jump, interact, reverse) that testers use to break games.
"""
from __future__ import annotations

import random

from ..env.base import ACTIONS
from .memory import CoverageMap


class HeuristicExplorer:
    def __init__(self, seed: int = 0, chaos: float = 0.08):
        self.rng = random.Random(seed)
        self.chaos = chaos
        self.direction = "right"
        self.blocked = 0
        self.last_x: float | None = None

    def act(self, state: dict, coverage: CoverageMap) -> int:
        x = float(state.get("x", 0))
        if state.get("paused"):
            return ACTIONS.index("pause")
        if self.last_x is not None and abs(x - self.last_x) < 0.02:
            self.blocked += 1
        else:
            self.blocked = 0
        self.last_x = x
        if self.blocked > 12:
            self.direction = "left" if self.direction == "right" else "right"
            self.blocked = 0
        elif self.rng.random() < 0.02:
            self.direction = coverage.frontier_direction(x, float(state.get("y", 0)))
        r = self.rng.random()
        if r < self.chaos:
            return ACTIONS.index(self.rng.choice(["pause", "interact", "jump", "noop"]))
        if self.blocked > 2 or r < 0.15:
            return ACTIONS.index(f"{self.direction}_jump")
        return ACTIONS.index(self.direction)
