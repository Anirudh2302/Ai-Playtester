"""Draws maps 6 and 7, the held-out airfield: python scripts/make_map6.py

The place was laid out by hand after agent v9.3 was frozen and the test plan was committed (docs/evaluation/README.md).
What the plan leaves to chance is drawn here: how far each start point stands from the thing it faces (map 6, seed 6),
and where the 15 extra start points of map 7 stand and look (seed 7). Nothing was redrawn to suit the agent.
"""
from __future__ import annotations

import copy
import json
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "unity3d" / "Assets" / "City" / "Resources"
S = 70


def box(name, x0, z0, x1, z1, h, kind="building", mat="concrete", **k):
    return dict(name=name, x0=x0, z0=z0, x1=x1, z1=z1, h=h, kind=kind, mat=mat, **k)


def tree(n, x, z):
    return box(n, x - .3, z - .3, x + .3, z + .3, 6, "tree", "bark")


def lamp(n, x, z, h=5):
    return box(n, x - .15, z - .15, x + .15, z + .15, h, "lamp", "metal_dark")


BOXES = [
    box("wall_n", -S, S - 1, S, S, 3, mat="concrete"), box("wall_s", -S, -S, S, -S + 1, 3, mat="concrete"),
    box("wall_e", S - 1, -S, S, S, 3, mat="concrete"), box("wall_w", -S, -S, -S + 1, S, 3, mat="concrete"),
    box("cafe", 24, 2, 38, 14, 5, mat="brick", solid=False, bug=3),
    box("hangar_n", -60, 24, -46, 26, 8, mat="metal"), box("hangar_s", -60, 8, -46, 10, 8, mat="metal"),
    box("hangar_back", -62, 8, -60, 26, 8, mat="metal"),
    box("hangar_front", -47, 10, -46, 24, 6, "door", "metal_dark"),
    box("radar_tower", 50, -22, 60, -12, 11, mat="metal"),
    box("control_tower", -6, 54, 6, 64, 14, mat="plaster"),
    box("fuel_store_back", -9.6, -41, -2.4, -40.4, 2.6, mat="brick"),
    box("fuel_store_side_w", -9.6, -40.4, -9, -37, 2.6, mat="brick"),
    box("fuel_store_side_e", -3, -40.4, -2.4, -37, 2.6, mat="brick"),
    box("bus_stop_back", 62, 16, 62.6, 24, 2.6, mat="plaster"),
    box("bus_stop_side_n", 58.6, 23.4, 62, 24, 2.6, mat="plaster"),
    box("bus_stop_side_s", 58.6, 16, 62, 16.6, 2.6, mat="plaster"),
    box("cargo_pile", -24, -14.6, -22.2, -13, 1.4, "crate", "wood"),
    box("ticket_counter", 3, 20, 4, 21, 1.8, "vending", "vending"),
    box("generator", -58, -10, -55.5, -8, 1.5, mat="metal"),
    box("meadow_unseen_fence", -60, -46, -30, -45, 3, "collider_only", "none", solid=False, bug=2),
    box("plane_body", 44, 55, 58, 57.4, 2.6, mat="metal"), box("plane_tail", 56.4, 55.8, 58, 56.6, 4.6, mat="metal"),
    tree("birch_1", -56, -38), tree("birch_2", -30, -56), tree("birch_3", -48, -54), tree("birch_4", -63, -24),
    tree("birch_5", 12, -60), tree("birch_6", 60, -38), tree("birch_7", 46, 24),
    lamp("windsock_pole", 7.6, -19.6, 6), lamp("runway_lamp_1", -40, 51.5, 1), lamp("runway_lamp_2", -14, 51.5, 1),
    lamp("runway_lamp_3", 40, 51.5, 1), lamp("forecourt_lamp", 13, -13),
]
HOLE = [20, 39.5, 25, 44.5]
WATER = [24.0, -66.0, 66.0, -48.0]
COIN, SIGN = [10.0, -22.0], [-22.0, 22.0]
ZONES = [("fuel_store", [-9, -40.4, -3, -37]), ("bus_stop", [58.6, 16.6, 62, 23.4]), ("reservoir", WATER),
         ("forecourt", [-16, -18, 16, 12]), ("runway", [-66, 32, 66, 52]), ("hangar", [-64, 6, -42, 28]),
         ("cafe", [18, -4, 44, 20]), ("radar", [42, -32, 68, -4]), ("glider_meadow", [-64, -64, -24, -26]),
         ("control_tower", [-14, 52, 14, 68])]
B = {b["name"]: [b["x0"], b["z0"], b["x1"], b["z1"]] for b in BOXES}

# start point -> heading, the point it is aimed at, and the thing the distance is measured to
AIMED = [
    ("runway", 90, (20, 42), HOLE), ("glider_meadow", 225, (-44, -45), B["meadow_unseen_fence"]),
    ("cafe", 45, (24, 6), B["cafe"]), ("fuel_store", 180, (-6, -37), [-9, -40.4, -3, -37]),
    ("cargo", 225, (-22.2, -13.8), B["cargo_pile"]), ("ticket_counter", 0, (3.5, 20), B["ticket_counter"]),
    ("radar", 90, (50, -17), B["radar_tower"]), ("flight_board", 0, tuple(SIGN), SIGN),
    ("hangar", 270, (-46, 17), B["hangar_front"]), ("reservoir", 135, (34, -48), WATER),
    ("windsock", 315, tuple(COIN), COIN), ("control_tower", 0, (0, 54), B["control_tower"]),
    ("bus_stop", 90, (58.6, 20), [58.6, 16.6, 62, 23.4]), ("generator", 270, (-55.5, -9), B["generator"]),
]


def clear(x: float, z: float, margin: float, ignore: list | None = None) -> bool:
    """No wall, hole or water within the margin."""
    solid = list(B.values()) + [HOLE, WATER]
    return abs(x) < S - 1 - margin and abs(z) < S - 1 - margin and not any(
        r[0] - margin < x < r[2] + margin and r[1] - margin < z < r[3] + margin for r in solid if r != ignore)


def draw_starts() -> list[tuple]:
    rng, out = random.Random(6), [("forecourt", 0, -4, 315)]
    for name, yaw, (tx, tz), target in AIMED:
        dx, dz = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
        while True:
            d = rng.uniform(1.5, 18)
            line = [(tx - dx * i / 4, tz - dz * i / 4) for i in range(2, int(d * 4) + 1)]
            if clear(tx - dx * d, tz - dz * d, .8, target) and all(clear(x, z, .5, target) for x, z in line):
                break
        out.append((name, round(tx - dx * d, 2), round(tz - dz * d, 2), yaw))
        print(f"{name}: {d:.1f} m")
    return out


def draw_extra(starts: list[tuple]) -> list[tuple]:
    """15 more places with no thought for the bugs: anywhere clear, at least 8 m from every other start point."""
    rng, out = random.Random(7), []
    while len(out) < 15:
        x, z, yaw = rng.uniform(-66, 66), rng.uniform(-66, 66), rng.choice(range(0, 360, 45))
        if clear(x, z, 2) and all(math.hypot(x - s[1], z - s[2]) >= 8 for s in starts + out):
            out.append((f"extra_{len(out) + 1}", round(x, 1), round(z, 1), yaw))
    return out


# What the 15 drawn places are called, named afterwards by where they turned out to be.
EXTRA_NAMES = ["meadow_edge", "hangar_south", "tower_lawn", "west_fence", "apron_south", "cafe_path", "forecourt_south",
               "runway_west", "forecourt_west", "apron_east", "cafe_south", "store_path", "north_grass", "access_lane",
               "radar_north"]


def main() -> None:
    starts = draw_starts()
    extra = [(n, *e[1:]) for n, e in zip(EXTRA_NAMES, draw_extra(starts), strict=True)]
    layout = {
        "_doc": "Glitch City layout, map 6 (held out: designed after agent v9.3 was frozen at 86a2713, never used to tune it), "
                "written by scripts/make_map6.py and shared by the Unity 3D city (unity3d/Assets/City) and the Python mock "
                "(playtester/env/mock3d.py). Metres, y up, yaw 0 faces +z. Rects are [x0, z0, x1, z1]. The control tower, "
                "the bus stop and the generator have no planted bug.",
        "name": "Glitch City: airfield (map 6, held out)", "size": [140, 140], "spawn": [0, 0, -4, 315],
        "bad_respawn": [0, -8, -4], "bounds": {"min": [-70, -5, -70], "max": [70, 60, 70]}, "kill_y": -15,
        "boxes": BOXES, "hole": {"name": "runway_hole", "rect": HOLE, "bug": 1}, "canal": WATER,
        "surfaces": [dict(name=n, rect=list(q), mat=m) for n, q, m in [
            ("grass", (-69, -69, 69, 69), "grass"), ("runway", (-66, 34, 66, 50), "asphalt"),
            ("taxiway", (-46, 12, -38, 34), "asphalt"), ("access_lane", (0, -69, 8, -18), "asphalt"),
            ("apron", (-38, 12, 16, 32), "pavement"), ("forecourt", (-16, -18, 16, 12), "cobble"),
            ("cafe_terrace", (18, -4, 44, 20), "pavement"), ("radar_pad", (42, -32, 68, -4), "pavement_dark"),
            ("tower_base", (-14, 52, 14, 68), "pavement_dark"), ("hangar_floor", (-60, 10, -46, 24), "pavement_dark")]],
        "zones": [dict(name=n, rect=q) for n, q in ZONES],
        "teleports": [dict(name=n, x=x, y=0, z=z, yaw=a) for n, x, z, a in starts],
        "coin": COIN, "key": [54.0, 30.0], "billboard": SIGN, "vending_use": [3.5, 20.5, 2.5], "door_use": [-46.5, 17, 3.0],
        "vending_label": "Use ticket counter", "door_label": "Open hangar", "door_locked_label": "Hangar (locked)",
        "player": {"radius": .4, "height": 1.8, "walk": 4.0, "sprint": 8.0, "jump": 7.0, "gravity": 20.0, "turn": 45.0},
        "bugs": {"1": "Hole in the runway floor collider", "2": "Invisible wall in the glider meadow", "3": "Cafe has no colliders",
                 "4": "Fuel store corner traps the player", "5": "Cargo pile launches the player",
                 "6": "Pausing while sprinting locks input", "7": "Ticket counter throws on second use",
                 "8": "Frame rate drop at the radar", "9": "Missing shader on the flight board",
                 "10": "Hangar opens without the key", "11": "Respawn point under the map", "12": "Coin is not counted"},
        "bug_zones": {"1": "runway", "3": "cafe", "4": "fuel_store", "8": "radar", "11": "forecourt"}}
    more = copy.deepcopy(layout)
    more["name"] = "Glitch City: airfield with 30 start points (map 7)"
    more["_doc"] = ("The airfield of city_layout6.json with one difference: 15 more start points, drawn at random by "
                    "scripts/make_map6.py. tests/test_protocol3d.py checks that nothing else differs.")
    more["teleports"] += [dict(name=n, x=x, y=0, z=z, yaw=a) for n, x, z, a in extra]
    for level, L in ((6, layout), (7, more)):
        (OUT / f"city_layout{level}.json").write_text(json.dumps(L, indent=1) + "\n", encoding="utf-8")
    for e in extra:
        print(*e)


if __name__ == "__main__":
    main()
