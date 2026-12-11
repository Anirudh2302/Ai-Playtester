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


def make_env(build_path: str = "", bug_seed: list[int] | None = None, seed: int = 0) -> GameEnv:
    """Unity build if a path is given, otherwise the pure-Python mock game."""
    if build_path:
        from .unity_env import UnityGameEnv

        return UnityGameEnv(build_path, bug_seed or [], seed=seed)
    from .mock_game import MockPlatformer

    return MockPlatformer(bug_seed or [], seed=seed)


# Debug teleports a QA tester would use (same tiles in the Unity level and the mock): name -> (col, row),
# row 0 at the top. Teleporting restarts the level at that spot.
TELEPORTS: dict[str, tuple[int, int]] = {
    "key": (34, 11),              # two tiles left of the key
    "door_right": (39, 11),       # the far side of the locked door
    "cursed_coin": (31, 11),      # just left of the X coin
    "enemy": (18, 11),            # two tiles left of the patrolling enemy
    "trap": (21, 11),             # above the one-tile hole in the floor
    "garden": (23, 11),           # entrance of the particle garden
    "upper_platform": (23, 6),    # on the high platform
    "moving_platform": (22, 3),   # on top of the moving platform
}

