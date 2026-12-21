"""Cheap, deterministic bug oracles that run on every environment step.

They read the engine's debug state (not the pixels), so they are fast and have no
LLM cost. The vision LLM adds a second opinion for visual and logic bugs that the
state cannot show.
"""
from __future__ import annotations

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from ..env.base import ACTIONS

FORBIDDEN_ZONES = {
    "sealed_room": "Player entered an area that should be unreachable (collision gap)",
    "inside_geometry": "Player is inside solid level geometry (clipping)",
}
MOVE_ACTIONS = {"left", "right", "left_jump", "right_jump", "jump"}


@dataclass
class Finding:
    kind: str            # crash | out_of_bounds | clipping | stuck | softlock | performance | logic | visual
    title: str
    step: int
    position: tuple[float, float]
    zone: str = "main"
    evidence: dict[str, Any] = field(default_factory=dict)
    source: str = "rule"  # rule | llm

    @property
    def signature(self) -> str:
        """Used to deduplicate: same kind of bug in the same area is the same bug."""
        if self.kind == "crash":     # one error is one bug wherever it shows up; numbers in it may change
            return "crash:" + re.sub(r"\d+", "#", self.title)
        if self.kind == "softlock":  # so is one softlock
            return f"{self.kind}:{self.title[:48]}"
        zone_only = self.kind in {"performance", "out_of_bounds", "physics", "collision"} or (
            self.kind == "clipping" and self.zone != "inside_geometry")  # a named forbidden room is one bug
        if zone_only:
            return f"{self.kind}:{self.zone}"
        if self.kind == "visual":  # one LLM observation seen from many positions is one report
            words = "".join(ch if ch.isalnum() else " " for ch in self.title.lower()).split()
            return f"visual:{self.zone}:{' '.join(sorted(set(words)))}"
        cell = (int(self.position[0] // 4), int(self.position[1] // 4))
        return f"{self.kind}:{self.zone}:{cell}"


class OracleSuite:
    def __init__(self, window: int = 30, fps_threshold: float = 30.0, fps_frames: int = 5):
        self.window = window
        self.fps_threshold = fps_threshold
        self.fps_frames = fps_frames
        self.reset()

    def reset(self) -> None:
        self.hist: deque[tuple[int, dict[str, Any]]] = deque(maxlen=self.window)
        self.low_fps = 0
        self.last_pause_step = -10_000
        self.seen_errors = 0
        self.death_steps: list[int] = []

    def check(self, step: int, action: int, state: dict[str, Any]) -> list[Finding]:
        out: list[Finding] = []
        pos = (float(state.get("x", 0)), float(state.get("y", 0)))
        zone = state.get("zone", "main")
        self.hist.append((action, state))
        if ACTIONS[action] == "pause":
            self.last_pause_step = step

        # crash / script errors
        errors = state.get("errors", [])
        if state.get("crashed") or len(errors) > self.seen_errors:
            msg = errors[-1] if errors else "game process stopped responding"
            out.append(Finding("crash", f"Crash: {msg[:80]}", step, pos, zone, {"error": msg}))
            self.seen_errors = len(errors)

        # out of bounds
        b = state.get("bounds")
        if b and not (b["xmin"] <= pos[0] <= b["xmax"] and b["ymin"] <= pos[1] <= b["ymax"]):
            out.append(Finding("out_of_bounds", "Player left the level bounds without dying", step, pos, zone,
                               {"bounds": b}))

        # clipping into unreachable space
        if zone in FORBIDDEN_ZONES:
            out.append(Finding("clipping", FORBIDDEN_ZONES[zone], step, pos, zone))

        # performance
        fps = float(state.get("fps", 60))
        self.low_fps = self.low_fps + 1 if fps < self.fps_threshold else 0
        if self.low_fps == self.fps_frames:
            out.append(Finding("performance", f"Frame rate dropped to {fps:.0f} FPS", step, pos, zone, {"fps": fps}))

        # logic: a coin was collected but the counter did not change
        for ev in state.get("events", []):
            if ev.get("type") == "coin_collected" and ev.get("counter_after") == ev.get("counter_before"):
                out.append(Finding("logic", "Collected coin did not increase the coin counter", step, pos, zone, ev))
            if ev.get("type") == "door_opened" and ev.get("had_key") is False:
                out.append(Finding("logic", "Locked door opened without the key", step, pos, zone, ev))
            if ev.get("type") == "death":
                # Death loop: three deaths in a row, each within a few steps of respawning. Normal
                # deaths need the player to walk somewhere dangerous first, which takes longer.
                self.death_steps.append(step)
                d = self.death_steps[-3:]
                if len(d) == 3 and d[1] - d[0] <= 20 and d[2] - d[1] <= 20:
                    out.append(Finding("softlock", "Player dies repeatedly right after respawning (death loop)",
                                       step, pos, zone, {"death_steps": d}))

        # unresponsive player: lots of movement input, no movement, not paused
        if len(self.hist) == self.window and not state.get("paused") and not state.get("crashed"):
            names = [ACTIONS[a] for a, _ in self.hist]
            xs = [s.get("x", 0) for _, s in self.hist]
            ys = [s.get("y", 0) for _, s in self.hist]
            moves = sum(n in MOVE_ACTIONS for n in names)
            jumps = sum("jump" in n for n in names)
            still = (max(xs) - min(xs)) < 0.05 and (max(ys) - min(ys)) < 0.05
            # Truly stuck means every direction failed: pushing into one wall is not a bug.
            both_ways = any(n.startswith("left") for n in names) and any(n.startswith("right") for n in names)
            if still and both_ways and moves >= self.window * 0.6 and jumps >= 3:
                recent_pause = step - self.last_pause_step < 200
                kind = "softlock" if recent_pause else "stuck"
                title = ("Player stops responding to input after pausing" if recent_pause
                         else "Player is stuck and cannot move or jump")
                out.append(Finding(kind, title, step, pos, zone, {"window": self.window, "moves": moves}))
                self.hist.clear()
        return out
