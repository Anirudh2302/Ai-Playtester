"""Rule oracles for 3D games over the playtester protocol.

They read the protocol's debug state on every step: position (x, y, z with y up), velocity, grounded, zone,
inside_geometry, fps, events and errors. Positions in findings are (x, z), the ground plane.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any

from .rules import Finding

MOVES = {"forward", "back", "left", "right", "sprint", "forward_jump"}


def error_title(error: str) -> str:
    """Name an error by where it happens. A real game can throw the same exception type from many places, and the
    message alone ("Object reference not set to an instance of an object") cannot tell those bugs apart."""
    message, _, where = str(error).partition(" (at ")
    place = where.split("(")[0].split("[")[0].strip(" )")   # drop the argument list and the file offset
    return f"Game error: {place + ': ' if place else ''}{message}"[:140]


class OracleSuite3D:
    def __init__(self, fps_threshold: float = 30.0, fps_frames: int = 3, stuck_steps: int = 8,
                 max_speed: float = 25.0, death_window: int = 40):
        self.fps_threshold, self.fps_frames = fps_threshold, fps_frames
        self.stuck_steps, self.max_speed, self.death_window = stuck_steps, max_speed, death_window
        self.reset()

    def reset(self) -> None:
        self.hist: deque[tuple[str, dict[str, Any]]] = deque(maxlen=self.stuck_steps + 1)
        self.low_fps = 0
        self.inside = 0
        self.unpaused_at: int | None = None
        self.pauses = 0
        self.death_steps: list[int] = []
        self.fast = False
        self.invisible = 0

    def check(self, step: int, action: str, s: dict[str, Any]) -> list[Finding]:
        out: list[Finding] = []
        x, y, z = float(s.get("x", 0)), float(s.get("y", 0)), float(s.get("z", 0))
        pos, zone = (x, z), s.get("zone", "main")
        self.hist.append((action, s))

        if s.get("crashed") or s.get("errors"):
            errors = s.get("errors") or ["game stopped responding"]
            for title in dict.fromkeys(error_title(e) for e in errors):   # one report per distinct error
                out.append(Finding("crash", title, step, pos, zone,
                                   {"errors": [e for e in errors if error_title(e) == title][:3],
                                    "game_stopped": bool(s.get("crashed"))}))

        b = s.get("bounds")
        if b and not all(lo <= v <= hi for v, lo, hi in zip((x, y, z), b["min"], b["max"])):
            below = y < b["min"][1]
            out.append(Finding("out_of_bounds", "Player fell through the world" if below else
                               "Player left the playable area", step, pos, zone, {"y": y, "bounds": b}))

        self.inside = self.inside + 1 if s.get("inside_geometry") else 0
        if self.inside == 2:
            out.append(Finding("clipping", "Player is inside solid geometry (missing or broken collider)",
                               step, pos, zone, {"y": y}))

        hidden = [c.get("name", "?") for c in s.get("contacts", []) if c.get("visible") is False]
        self.invisible = self.invisible + 1 if hidden else 0
        if self.invisible == 2:
            out.append(Finding("collision", f"Player blocked by an invisible collider ({hidden[0]})", step, pos, zone,
                               {"contacts": s.get("contacts")}))

        vel = s.get("vel") or [0, 0, 0]
        vx, vy, vz = (float(v) for v in vel)
        speed = math.sqrt(vx ** 2 + max(vy, 0.0) ** 2 + vz ** 2)   # falling fast is gravity, not a launch
        launched, self.fast = speed > self.max_speed and not self.fast, speed > self.max_speed
        if launched:  # report the launch, not every step of the flight
            out.append(Finding("physics", f"Physics launched the player at {speed:.0f} m/s", step, pos, zone,
                               {"vel": vel}))

        self.low_fps = self.low_fps + 1 if float(s.get("fps", 60)) < self.fps_threshold else 0
        if self.low_fps == self.fps_frames:
            out.append(Finding("performance", f"Frame rate dropped to {s.get('fps'):.0f} FPS", step, pos, zone,
                               {"fps": s.get("fps"), "frame_ms": s.get("frame_ms")}))

        for ev in s.get("events", []):
            t = ev.get("type")
            if t == "coin_collected" and ev.get("counted") is False:
                out.append(Finding("logic", "Collected coin did not increase the coin counter", step, pos, zone, ev))
            if t == "door_opened" and ev.get("had_key") is False:
                out.append(Finding("logic", "Locked door opened without the key", step, pos, zone, ev))
            if t == "pause_toggled":
                self.pauses += 1
                self.unpaused_at = step if not ev.get("paused") else None
            if t == "death":
                self.death_steps = [d for d in self.death_steps if step - d <= self.death_window] + [step]
                if len(self.death_steps) == 3:
                    out.append(Finding("softlock", "Death loop: player died 3 times right after respawning",
                                       step, pos, zone, {"deaths": s.get("deaths")}))

        # a dead player lies still until the respawn, and is somewhere else after it: neither is being stuck
        if s.get("dead") or any(ev.get("type") == "death" for ev in s.get("events", [])):
            self.hist.clear()

        # stuck / softlock: several move inputs in a row, at least two headings, and no displacement
        if len(self.hist) == self.hist.maxlen and not s.get("paused") and all(st.get("grounded", True) for _, st in self.hist):
            acts = [a for a, _ in self.hist]
            states = [st for _, st in self.hist]
            moved = max(math.dist((float(states[0].get("x", 0)), float(states[0].get("z", 0))),
                                  (float(st.get("x", 0)), float(st.get("z", 0)))) for st in states)
            # world directions the player tried to move in (90-degree buckets): against a wall you can still
            # move away from it or along it, so failing in 3 or more directions means truly stuck
            offset = {"forward": 0, "sprint": 0, "forward_jump": 0, "right": 90, "back": 180, "left": 270}
            dirs = {int(((float(st.get("yaw", 0)) + offset[a]) % 360 + 45) // 90) % 4
                    for a, st in zip(acts[1:], states[:-1]) if a in offset}
            tried_moves = sum(a in MOVES for a in acts) >= self.stuck_steps - 2
            if tried_moves and moved < 0.3 and len(dirs) >= 3:
                recent_pause = self.unpaused_at is not None  # paused and unpaused since the last reset
                title = ("Player stops responding to input after pausing" if recent_pause
                         else "Player is stuck: moving in several directions does nothing")
                out.append(Finding("softlock" if recent_pause else "stuck", title, step, pos, zone,
                                   {"tried": acts}))
                self.hist.clear()
        return out
