"""Seeded-bug ground truth for the 3D test maps (Python mock and Unity city share bug ids).

The 12 bug types are the same on every map; where a bug must be reported in a particular area, the area name comes
from the map's layout file ("bug_zones"), so map 2 (held out, new place names) is scored the same way as map 1.
"""
from __future__ import annotations

import json
from functools import lru_cache

from ..env.mock3d import layout_path

NAMES = {
    1: "Hole in the floor collider", 2: "Invisible wall", 3: "Building without colliders", 4: "Corner trap",
    5: "Physics launch from a crate", 6: "Pause while sprinting locks input", 7: "Vending machine crash on second use",
    8: "Frame rate drop in one area", 9: "Missing texture on the billboard", 10: "Locked door opens without the key",
    11: "Respawn point under the map: death loop", 12: "Coin not counted",
}


@lru_cache(maxsize=None)
def seeded_3d(level: int = 1) -> dict:
    z = {int(k): v for k, v in json.loads(layout_path(level).read_text())["bug_zones"].items()}
    t = lambda b: b["title"].lower()
    checks = {
        1: lambda b: b["kind"] == "out_of_bounds" and "fell" in t(b) and b["zone"] == z[1],
        2: lambda b: b["kind"] == "collision" and "invisible" in t(b),
        3: lambda b: b["kind"] == "clipping" and b["zone"] == z[3],
        4: lambda b: b["kind"] in ("stuck", "softlock") and b["zone"] == z[4],
        5: lambda b: b["kind"] == "physics" or (b["kind"] == "out_of_bounds" and "left the playable area" in t(b)),
        6: lambda b: b["kind"] == "softlock" and "paus" in t(b),
        7: lambda b: b["kind"] == "crash" and "vending" in str(b["evidence"]).lower(),
        8: lambda b: b["kind"] == "performance" and b["zone"] == z[8],
        9: lambda b: b["kind"] == "visual" and any(w in t(b) for w in ("magenta", "pink", "missing texture", "checker")),
        10: lambda b: b["kind"] == "logic" and "door" in t(b),
        11: lambda b: (b["kind"] == "softlock" and "death" in t(b))
                      or (b["kind"] == "out_of_bounds" and "fell" in t(b) and b["zone"] == z[11]),
        12: lambda b: b["kind"] == "logic" and "coin" in t(b),
    }
    return {i: (NAMES[i], checks[i]) for i in NAMES}


SEEDED_3D = seeded_3d(1)
