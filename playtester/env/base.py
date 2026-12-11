"""Common interface for anything the agent can play: the Unity build or the mock game."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image

# Discrete action space shared with the Unity PlaytesterAgent (keep the order in sync with C#).
ACTIONS = ["noop", "left", "right", "jump", "left_jump", "right_jump", "interact", "pause"]


@dataclass
class Observation:
    frame: Image.Image
    state: dict[str, Any] = field(default_factory=dict)
    step: int = 0

    @property
    def pos(self) -> tuple[float, float]:
        return float(self.state.get("x", 0.0)), float(self.state.get("y", 0.0))


class GameEnv(Protocol):
    name: str

    def reset(self, level: int = 1, checkpoint: str | None = None) -> Observation: ...

    def step(self, action: int) -> Observation: ...

    def close(self) -> None: ...


def make_env(build_path: str = "", bug_seed: list[int] | None = None, seed: int = 0, level: int = 1) -> GameEnv:
    """Unity build if a path is given, otherwise the pure-Python mock game."""
    if build_path:
        from .unity_env import UnityGameEnv

        return UnityGameEnv(build_path, bug_seed or [], seed=seed, level=level)
    from .mock_game import MockPlatformer

    return MockPlatformer(bug_seed or [], seed=seed, level=level)


# Debug teleports for level 1 (each level file defines its own; see levels.py): name -> (col, row),
# row 0 at the top. Teleporting restarts the level at that spot.
def _level1_teleports() -> dict[str, tuple[int, int]]:
    from .levels import load_level

    return dict(load_level(1).teleports)


TELEPORTS: dict[str, tuple[int, int]] = _level1_teleports()
