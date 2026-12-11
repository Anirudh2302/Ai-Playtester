"""Targeted QA probes: short scripted tests a human tester would try on purpose.

Exploration alone rarely triggers bugs that need a specific action (pausing in mid-air,
touching a pickup twice, approaching a door from the wrong side). Each probe optionally
teleports to a debug location, then plays a fixed input sequence while the oracles watch.
The LLM decides which probes to run and when; on a stall the agent runs the next untried one.
"""
from __future__ import annotations

R, L, J, RJ, LJ, N, I, P = "right", "left", "jump", "right_jump", "left_jump", "noop", "interact", "pause"

# both directions + jumps, long enough for the unresponsive-input oracle (30-step window)
_WIGGLE = [R, R, L, L, RJ, LJ] * 6

PROBES: dict[str, dict] = {
    "pause_midair": {
        "teleport": None,
        "actions": [J, N, P, N, N, P] + _WIGGLE,
        "about": "jump, pause in mid-air, unpause, then try to move (pause/input bugs)",
    },
    "double_pickup": {
        "teleport": "key",
        "actions": [R, R, R, R] + [L, L, L, R, R, R] * 3,
        "about": "walk onto the key, step off and back on (duplicate pickup bugs)",
    },
    "door_from_right": {
        "teleport": "door_right",
        "actions": [L] * 8 + [I, L, L],
        "about": "approach the locked door from the far side without the key",
    },
    "cursed_coin": {
        "teleport": "cursed_coin",
        "actions": [R] * 6 + [N] * 2,
        "about": "collect the X coin and check the coin counter",
    },
    "death_loop": {
        "teleport": "enemy",
        "actions": [R] * 10 + [N] * 4 + [R] * 20 + [N] * 40,  # enemy, respawn, walk into the pit, watch
        "about": "die twice in a row and watch where the player respawns",
    },
    "corner_trap": {
        "teleport": "trap",
        "actions": [N, N] + _WIGGLE,
        "about": "drop into the one-tile hole and try to climb out",
    },
    "ride_platform": {
        "teleport": "moving_platform",
        "actions": [N] * 40,
        "about": "stand on the moving platform for a full cycle (crushing/clipping bugs)",
    },
    "inspect_enemy": {
        "teleport": "enemy",
        "actions": [N] * 3,
        "about": "look closely at the enemy sprite (missing textures)",
    },
}


def untried(done: list[str]) -> list[str]:
    return [p for p in PROBES if p not in done]
