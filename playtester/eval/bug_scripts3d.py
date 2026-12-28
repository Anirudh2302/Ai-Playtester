"""Short scripted plays that trigger each seeded 3D bug, used to check a game against the oracles.

The same scripts run against the Python mock (tests/test_protocol3d.py) and against a real build
(scripts/check_game3d.py), so they double as a parity check: Unity and the mock must agree.
"""
from __future__ import annotations

from ..oracles.rules3d import OracleSuite3D

# bug id -> (teleport to start from, actions). Map 2 (held out) has the same bug types at new places; its scripts
# are the map-1 scripts moved to the matching teleports (the geometry around each teleport is the same distance away).
SCRIPTS: dict[int, tuple[str | None, list[str]]] = {
    1: ("alley", ["forward"] * 40),
    2: ("park", ["forward"] * 30 + ["turn_left", "forward", "forward", "turn_right", "turn_right", "forward", "forward"] + ["forward"] * 6),
    3: ("market", ["forward"] * 12),
    4: ("corner", ["forward"] * 8 + ["back"] * 4 + ["left"] * 4 + ["right"] * 4),
    5: ("crate", ["forward"] * 3),
    6: (None, ["sprint", "pause", "pause"] + ["forward", "back", "left", "right"] * 3),
    7: ("vending", ["interact", "interact"]),
    8: ("market", ["noop"] * 4),
    10: ("garage", ["forward"] * 11 + ["interact"]),
    11: ("canal", ["forward"] * 6 + ["noop"] * 40),
    12: ("coin", ["forward"] * 10),
}

# map-1 teleport -> map-2 / map-3 teleport, for the bug scripts and the checker's fixed spots
MAP2_TELEPORTS = {"alley": "pier", "park": "garden", "market": "warehouse", "corner": "loading_bay", "crate": "pallets",
                  "vending": "kiosk", "garage": "depot", "canal": "harbor", "coin": "fountain", "plaza": "square",
                  "billboard": "poster"}


MAP3_TELEPORTS = {"alley": "boardwalk", "park": "lawn", "market": "library", "corner": "stairwell", "crate": "bins",
                  "vending": "cashpoint", "garage": "boiler_room", "canal": "river", "coin": "statue", "plaza": "quad",
                  "billboard": "noticeboard"}
# Maps 4 and 5 are one farm: map 4 has new distances from start point to target, map 5 the distances of maps 1-3.
MAP4_TELEPORTS = {"alley": "sheep_pen", "park": "orchard", "market": "barn", "corner": "woodshed", "crate": "hay_bales",
                  "vending": "fuel_pump", "garage": "tractor_shed", "canal": "lake", "coin": "well", "plaza": "farmyard",
                  "billboard": "farm_sign"}
# Maps 6 and 7 are one airfield, with 15 and 30 start points at distances drawn at random (scripts/make_map6.py).
MAP6_TELEPORTS = {"alley": "runway", "park": "glider_meadow", "market": "cafe", "corner": "fuel_store", "crate": "cargo",
                  "vending": "ticket_counter", "garage": "hangar", "canal": "reservoir", "coin": "windsock", "plaza": "forecourt",
                  "billboard": "flight_board"}
AIRFIELD_ACTIONS = {
    2: ["forward"] * 36, 3: ["forward"] * 26, 4: ["forward"] * 16 + ["back"] * 4 + ["left"] * 4 + ["right"] * 4,
    7: ["forward"] * 24 + ["interact", "interact"], 8: ["forward"] * 12, 10: ["forward"] * 16 + ["interact"],
    11: ["forward"] * 32 + ["noop"] * 40, 12: ["forward"] * 14}
FARM_ACTIONS = {   # longer walks, so that the same script reaches the bug from both sets of start points
    2: ["forward"] * 42, 3: ["forward"] * 22, 4: ["forward"] * 13 + ["back"] * 4 + ["left"] * 4 + ["right"] * 4,
    5: ["forward"] * 7, 11: ["forward"] * 13 + ["noop"] * 40}
BUG8_TELEPORT = {3: "gym", 4: "greenhouse", 5: "greenhouse", 6: "radar", 7: "radar"}   # map 3 puts the frame-rate drop in its own building (maps 1 and 2: the same as bug 3)


def teleport_for(name: str | None, level: int = 1) -> str | None:
    table = {2: MAP2_TELEPORTS, 3: MAP3_TELEPORTS, 4: MAP4_TELEPORTS, 5: MAP4_TELEPORTS, 6: MAP6_TELEPORTS,
             7: MAP6_TELEPORTS}.get(level, {})
    return table.get(name, name) if name else name


def scripts_for(level: int = 1) -> dict[int, tuple[str | None, list[str]]]:
    longer = {4: FARM_ACTIONS, 5: FARM_ACTIONS, 6: AIRFIELD_ACTIONS, 7: AIRFIELD_ACTIONS}.get(level, {})
    out = {i: (teleport_for(tp, level), longer.get(i, acts)) for i, (tp, acts) in SCRIPTS.items()}
    if level in BUG8_TELEPORT:
        out[8] = (BUG8_TELEPORT[level], longer.get(8, SCRIPTS[8][1]))
    return out


def play_script(env, script, checkpoint=None, on_step=None):
    """Play a list of actions; return the last observation and every finding as a bug dict (as reports store them)."""
    oracles, found = OracleSuite3D(), []
    obs = env.reset(checkpoint=checkpoint)
    for i, a in enumerate(script):
        obs = env.step(a)
        if on_step:
            on_step(i, a, obs)
        for f in oracles.check(obs.step, a, obs.state):
            found.append({"kind": f.kind, "title": f.title, "zone": f.zone, "evidence": f.evidence})
    return obs, found
