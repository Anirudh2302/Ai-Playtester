"""Level files shared by the Unity game and the Python mock.

Each level lives in unity/Assets/Playtester/Resources/level{N}.txt: the tile map, then a footer of QA
hooks that the game and the agent both read:

    zone <name> <c0> <r0> <c1> <r1>   named area the oracles report (tiles, row 0 at the top)
    tp <name> <col> <row>             debug teleport a tester can start from

Level 1 is the level the RL explorer was trained on and the prompts were tuned on. Level 2 is held out:
same mechanics and the same 12 seeded bug types, different layout, never trained on.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

LEVEL_DIR = Path(__file__).resolve().parents[2] / "unity" / "Assets" / "Playtester" / "Resources"


@dataclass(frozen=True)
class Level:
    number: int
    rows: tuple[str, ...]
    zones: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    teleports: dict[str, tuple[int, int]] = field(default_factory=dict)


@lru_cache(maxsize=None)
def load_level(number: int = 1) -> Level:
    path = LEVEL_DIR / f"level{number}.txt"
    if not path.exists():
        raise FileNotFoundError(f"No level {number}: {path}")
    rows, zones, tps = [], {}, {}
    for line in path.read_text().replace("\r", "").splitlines():
        line = line.strip()
        if not line:
            continue
        f = line.split(" ")
        if f[0] == "zone" and len(f) == 6:
            zones[f[1]] = tuple(int(v) for v in f[2:])
        elif f[0] == "tp" and len(f) == 4:
            tps[f[1]] = (int(f[2]), int(f[3]))
        else:
            rows.append(line)
    return Level(number, tuple(rows), zones, tps)


def available_levels() -> list[int]:
    return sorted(int(p.stem[5:]) for p in LEVEL_DIR.glob("level*.txt") if p.stem[5:].isdigit())
