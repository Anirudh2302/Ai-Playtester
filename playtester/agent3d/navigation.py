"""Steering and frontier exploration on the ground plane (x, z), shared by the 3D tools."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field

MOVE_TURN = 45.0  # degrees per turn action (protocol default)


def heading_to(x: float, z: float, tx: float, tz: float) -> float:
    return math.degrees(math.atan2(tx - x, tz - z)) % 360  # yaw 0 faces +z, 90 faces +x


def steer(state: dict, tx: float, tz: float) -> str:
    """One action that moves the player toward (tx, tz): turn until roughly facing it, then walk."""
    diff = (heading_to(state["x"], state["z"], tx, tz) - float(state.get("yaw", 0)) + 540) % 360 - 180
    if abs(diff) > MOVE_TURN * 0.6:
        return "turn_right" if diff > 0 else "turn_left"
    return "forward"


@dataclass
class Coverage3D:
    """Visited 2 m cells on the ground plane, plus which ones the player could not get into."""
    cell: float = 2.0
    visits: dict[tuple[int, int], int] = field(default_factory=lambda: defaultdict(int))
    blocked: set[tuple[int, int]] = field(default_factory=set)

    def key(self, x: float, z: float) -> tuple[int, int]:
        return int(math.floor(x / self.cell)), int(math.floor(z / self.cell))

    def add(self, x: float, z: float, action: str = "") -> bool:
        k = self.key(x, z)
        new = k not in self.visits
        self.visits[k] += 1
        return new

    @property
    def size(self) -> int:
        return len(self.visits)

    def minimap(self, x: float, z: float, radius: int = 14) -> str:
        """Top-down ASCII map around the player, north (+z) up: @ player, + visited, # blocked, . unknown."""
        px, pz = self.key(x, z)
        rows = []
        for dz in range(radius, -radius - 1, -1):
            row = []
            for dx in range(-radius * 2, radius * 2 + 1):
                k = (px + dx, pz + dz)
                row.append("@" if (dx, dz) == (0, 0) else "#" if k in self.blocked else "+" if k in self.visits else ".")
            rows.append("".join(row))
        return "\n".join(rows)

    def frontier(self, x: float, z: float) -> str:
        """Compass direction with the fewest visited cells nearby."""
        px, pz = self.key(x, z)
        counts = {"north": 0, "south": 0, "east": 0, "west": 0}
        for (kx, kz) in self.visits:
            if abs(kx - px) <= 10 and abs(kz - pz) <= 10:
                if kz > pz: counts["north"] += 1
                if kz < pz: counts["south"] += 1
                if kx > px: counts["east"] += 1
                if kx < px: counts["west"] += 1
        return min(counts, key=counts.get)


class FrontierExplorer:
    """Heads for the nearest unvisited cell in one of 8 directions; marks targets it cannot reach."""

    def __init__(self, seed: int = 0, reach: float = 12.0):
        self.rng = random.Random(seed)
        self.reach = reach
        self.target: tuple[float, float] | None = None
        self.last_pos: tuple[float, float] | None = None
        self.no_progress = 0

    def _pick(self, s: dict, cov: Coverage3D) -> tuple[float, float]:
        options = []
        for i in range(8):
            a = math.radians(i * 45 + self.rng.uniform(-15, 15))
            for r in (self.reach, self.reach * 2):
                tx, tz = s["x"] + math.sin(a) * r, s["z"] + math.cos(a) * r
                k = cov.key(tx, tz)
                if k not in cov.blocked:
                    options.append((cov.visits.get(k, 0), r, self.rng.random(), (tx, tz)))
        return min(options)[3] if options else (s["x"], s["z"])

    def act(self, s: dict, cov: Coverage3D) -> str:
        pos = (float(s.get("x", 0)), float(s.get("z", 0)))
        if self.last_pos is not None and math.dist(pos, self.last_pos) < 0.05:
            self.no_progress += 1
        else:
            self.no_progress = 0
        self.last_pos = pos
        if self.target is None or math.dist(pos, self.target) < 1.5:
            self.target = self._pick(s, cov)
        if self.no_progress >= 3:
            cov.blocked.add(cov.key(*self.target))
            self.target, self.no_progress = self._pick(s, cov), 0
            return self.rng.choice(["forward_jump", "back", "left", "right"])
        return steer(s, *self.target)


class RandomPolicy3D:
    def __init__(self, seed: int = 0, actions: list[str] | None = None):
        self.rng = random.Random(seed)
        self.actions = actions or ["forward", "back", "left", "right", "turn_left", "turn_right", "jump",
                                   "forward_jump", "sprint", "interact", "pause"]

    def act(self, s: dict, cov: Coverage3D) -> str:
        return self.rng.choice(self.actions)
