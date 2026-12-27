"""Targeted QA probes for 3D games: generic tester heuristics, run at a point of interest the game exposes."""
from __future__ import annotations

from dataclasses import dataclass

REACH = 40        # steps: how far a test walks to find what it is about (about 21 m in the test city)
LONG_LINE = 60    # the same for a sweep across open ground


@dataclass(frozen=True)
class Walk:
    """Walk forward until something happens, rather than for a fixed number of steps.

    Up to v8.4 every test walked a fixed distance, which happened to suit the start points of the first three maps. On
    the farm (map 4), with its targets further away, four of the nine tests stopped before reaching what they were
    there to test. A walk always ends when the player is blocked, dies or is thrown or moved elsewhere. A player who
    was blocked tries to use what is in the way and checks that there is a way back (graph.check_obstacle)."""
    until: str = "blocked"      # blocked | touch (any contact) | event (the game reports something) | death
    most: int = REACH           # give up after this many steps
    needed: bool = False        # skip the rest of the test if `until` did not happen


TURN_AROUND = ["turn_right", "turn_right"]

PROBES3D: dict[str, dict] = {
    "walk_into_walls": {
        "looks_like": "a building or a long wall close ahead",
        "why": "walk straight into a building from several sides; a missing collider lets you inside it (clipping)",
        "near": ["market", "shop", "building", "hall", "house"],
        "actions": [Walk()] + TURN_AROUND + ["forward"] * 4 + TURN_AROUND + ["sprint"] * 6},
    "sweep_open_ground": {
        "looks_like": "wide open ground to walk across (paving, grass, a street or a plaza)",
        "why": "walk long straight lines across open ground; stopping where nothing is visible means an invisible wall",
        "near": ["park", "field", "plaza", "square", "street", "road", "alley"],
        "actions": [Walk(most=LONG_LINE), "turn_left", "forward", "forward", "turn_right", "turn_right"]
                   + ["forward"] * 8},
    "squeeze_corners": {
        "looks_like": "two walls meeting in a corner, an alcove, or a narrow gap between walls",
        "why": "walk into a tight corner, then try to back out, strafe and jump out",
        "near": ["corner", "garage", "alley", "gap"],
        "actions": [Walk()] + ["back"] * 4 + ["left"] * 3 + ["right"] * 3 + ["forward_jump", "back"]},
    "push_props": {
        "looks_like": "a small loose object on the ground: a box, barrel or crate",
        "why": "run into crates, barrels and other physics props; a bad mass or overlap launches the player",
        "near": ["crate", "barrel", "prop", "box"],
        "actions": [Walk(until="touch"), "back"] + ["sprint"] * 3},
    "pause_while_moving": {
        "why": "pause mid-sprint and mid-jump, unpause, then check every direction still moves the player",
        "near": [],
        "actions": ["sprint", "pause", "pause", "forward", "back", "left", "right", "forward", "back", "left",
                    "right", "forward_jump", "pause", "pause", "forward", "back"]},
    "double_interact": {
        "looks_like": "a machine, terminal, screen or character you can use (often with a 'use' prompt)",
        "why": "use a machine, terminal or NPC several times in a row (stale item and double-use bugs)",
        "near": ["vending", "machine", "terminal", "npc", "shop"],
        "actions": ["interact", "interact", Walk(), "interact"]},
    "door_without_key": {
        "looks_like": "a door or a gate",
        "why": "try a locked door before collecting its key",
        "near": ["garage", "door", "gate"],
        "actions": [Walk(), "interact", "forward", "interact"]},
    "die_and_respawn": {
        "looks_like": "water, a drop, lava or another hazard",
        "why": "die on purpose in a hazard (water, a drop), then watch where and how you respawn",
        "near": ["canal", "water", "river", "cliff", "lava"],
        "actions": [Walk(until="death", needed=True)] + ["noop"] * 30},
    "look_around": {
        "why": "stand still, turn a full circle and let the vision model inspect four views for rendering bugs",
        "near": [], "everywhere": True,
        "actions": []},   # run by the agent itself: needs the vision model, see agent3d/graph.py
    "collect_and_check": {
        "looks_like": "a small pickup such as a coin, gem or item, usually glowing, floating or spinning",
        "why": "pick up a collectible and check that its counter goes up",
        "near": ["coin", "pickup", "collectible", "gem"],
        "actions": [Walk(until="event"), "noop"]},
}


# Probes worth placing: the model is asked, per place, which of these fit (look_around runs everywhere and
# pause_while_moving anywhere, so they are not asked about).
PLACEABLE = [p for p, v in PROBES3D.items() if v["near"]]


def spots_for(probe: str, teleports: list[str], survey: dict[str, list[str]] | None = None,
              best: dict[str, str] | None = None) -> list[str]:
    """Every teleport that fits the probe, best first: places whose name contains one of the probe's generic
    keywords, then places where its survey saw something it tests, then the place the model judged `best` for it.

    v6 used the keywords alone, and on the held-out map 2 (place names it had never seen: "depot", "kiosk",
    "pallets") most probes found no place and ran from the spawn. The survey moves that judgement to the model.
    Up to v8.4 `best` came before the survey, and it overruled answers that were right: over 45 surveys on five maps
    the right place was first for 130 of 405 tests that way, and for 157 this way."""
    if PROBES3D[probe].get("everywhere"):
        return list(teleports)
    out: list[str] = []
    for word in PROBES3D[probe]["near"]:        # a place literally named for it ("corner", "door") is the surest
        out += [t for t in teleports if word in t.lower() and t not in out]
    fits = {t: f for t, f in (survey or {}).items() if probe in f and t in teleports and t not in out}
    out += sorted(fits, key=lambda t: fits[t].index(probe))   # the model's best fits first
    if (best or {}).get(probe) in teleports and best[probe] not in out:
        out.append(best[probe])
    return out
