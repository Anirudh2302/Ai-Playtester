"""Agent memory: coverage (episodic), goals and reflections (working), and bug memory."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from ..oracles.rules import Finding


@dataclass
class CoverageMap:
    """Which tiles the player has visited and which actions were tried there."""
    cell: float = 1.0
    visits: dict[tuple[int, int], int] = field(default_factory=lambda: defaultdict(int))
    tried: dict[tuple[int, int], set[str]] = field(default_factory=lambda: defaultdict(set))

    def key(self, x: float, y: float) -> tuple[int, int]:
        return int(x // self.cell), int(y // self.cell)

    def add(self, x: float, y: float, action: str) -> bool:
        k = self.key(x, y)
        new = k not in self.visits
        self.visits[k] += 1
        self.tried[k].add(action)
        return new

    @property
    def size(self) -> int:
        return len(self.visits)

    def minimap(self, x: float, y: float, width: int = 44, height: int = 16) -> str:
        """ASCII map of where the player has been: @ = player, + = visited, . = not yet visited."""
        px, py = self.key(x, y)
        rows = []
        for r in range(height):
            rows.append("".join("@" if (c, r) == (px, py) else "+" if (c, r) in self.visits else "."
                                for c in range(width)))
        return "\n".join(rows)

    def frontier_direction(self, x: float, y: float) -> str:
        """Point toward the side with fewer visited cells nearby."""
        cx, cy = self.key(x, y)
        left = sum(1 for (kx, ky) in self.visits if kx < cx and abs(ky - cy) <= 3)
        right = sum(1 for (kx, ky) in self.visits if kx > cx and abs(ky - cy) <= 3)
        return "left" if left < right * 0.5 else "right"


@dataclass
class BugMemory:
    """Deduplicates findings within a run (and across runs when loaded from history)."""
    bugs: dict[str, dict] = field(default_factory=dict)

    def add(self, f: Finding, replay: dict | list[int]) -> bool:
        """replay: {"checkpoint": ..., "actions": [...]} (a bare action list means from the spawn)."""
        if not isinstance(replay, dict):
            replay = {"checkpoint": None, "actions": list(replay)}
        if f.signature in self.bugs:
            self.bugs[f.signature]["occurrences"] += 1
            return False
        self.bugs[f.signature] = {
            "signature": f.signature, "kind": f.kind, "title": f.title, "step": f.step,
            "position": [round(f.position[0], 2), round(f.position[1], 2)], "zone": f.zone,
            "evidence": f.evidence, "source": f.source, "occurrences": 1,
            "replay": {"checkpoint": replay.get("checkpoint"), "actions": list(replay.get("actions", []))},
        }
        return True
