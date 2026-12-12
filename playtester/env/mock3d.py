"""A small deterministic 3D town written in Python, served over the playtester protocol.

It mirrors the Unity 3D test city's layout and its 12 seeded bugs closely enough to develop and test the 3D agent,
oracles and reports without Unity (and in CI). Units are metres, y is up, yaw 0 faces +z.
Bug ids match playtester/eval/ground_truth3d.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image, ImageDraw

from ..sdk import ACTIONS_3D

DT, GRAVITY, WALK, SPRINT, JUMP_V, TURN = 1 / 30, 20.0, 4.0, 8.0, 7.0, 45.0
RADIUS, HEIGHT = 0.4, 1.8


@dataclass(frozen=True)
class Box:
    name: str
    x0: float
    z0: float
    x1: float
    z1: float
    h: float
    solid: bool = True
    bug: int = 0          # the box is only (non-)solid when this bug is on

    def contains(self, x: float, z: float, r: float = 0.0) -> bool:
        return self.x0 - r < x < self.x1 + r and self.z0 - r < z < self.z1 + r


# Town layout (x and z from -60 to 60): a plaza in the middle, market to the east, park to the west,
# an alley to the north, a garage to the south.
BOXES = [
    Box("wall_n", -60, 59, 60, 60, 8), Box("wall_s", -60, -60, 60, -59, 8),
    Box("wall_e", 59, -60, 60, 60, 8), Box("wall_w", -60, -60, -59, 60, 8),
    Box("town_hall", -8, 12, 8, 24, 14),
    Box("shop_a", 20, 10, 32, 22, 9), Box("shop_b", 36, 10, 48, 22, 9),
    Box("market_hall", 22, -22, 44, -6, 7, solid=False, bug=3),     # bug 3: walls without colliders
    Box("garage_l", -6, -46, -4, -30, 5), Box("garage_r", 4, -46, 6, -30, 5), Box("garage_back", -6, -48, 6, -46, 5),
    Box("garage_door", -4, -31, 4, -30, 4),                           # opens with the key (bug 10: without)
    Box("corner_a", 9.4, -38, 10, -34, 3), Box("corner_b", 6.6, -38.6, 10, -38, 3),  # bug 4: a corner that holds
    Box("park_wall", -40, 26, -20, 27, 1),
    Box("invisible_fence", -36, -2, -35, 14, 3, solid=False, bug=2),   # bug 2: invisible wall
    Box("crate", 4, 2, 5.2, 3.2, 1.2),                                 # bug 5: launches the player
    Box("vending", -12, 2, -11, 3, 2),                                 # bug 7: crash on second use
]
HOLE = Box("alley_hole", -2, 44, 2, 48, 0)                            # bug 1: missing floor collider
CANAL = (-58.0, -20.0, -52.0, 26.0)                                    # water: drowning kills and respawns
ZONES = {"corner": (6.6, -38, 9.4, -34), "canal": CANAL, "plaza": (-18, -18, 18, 10), "market": (20, -26, 50, -2), "park": (-50, -20, -20, 26),
         "alley": (-6, 30, 6, 58), "garage": (-8, -50, 12, -28), "shops": (18, 8, 50, 26)}
TELEPORTS = {"plaza": (0, 0, 0, 0), "market": (20.5, 0, -14, 90), "park": (-22, 0, 4, 270),
             "alley": (0, 0, 32, 0), "garage": (0, 0, -24, 180), "crate": (4.6, 0, 0.5, 0),
             "vending": (-11.5, 0, 0.5, 0), "corner": (8, 0, -31, 180), "coin": (-30, 0, 10, 0),
             "billboard": (10, 0, 0, 90), "canal": (-49, 0, 0, 270)}
COIN = (-30.0, 14.0)
KEY = (14.0, -20.0)
BILLBOARD = (14.0, 4.0)
BOUNDS = {"min": [-60, -5, -60], "max": [60, 60, 60]}  # below -5 m = fallen through the world


class MockTown3D:
    """Implements the reference-server game interface (see playtester/sdk/server.py)."""

    name = "mock-town-3d"

    def __init__(self, bug_seed: list[int] | None = None, render_size: tuple[int, int] = (480, 270)):
        self.bugs = set(bug_seed or [])
        self.size = render_size
        self.reset(None, 0)

    # ---------------------------------------------------------------- protocol game interface
    def hello(self) -> dict:
        return {"game": self.name, "engine": "python-mock", "actions": ACTIONS_3D, "teleports": sorted(TELEPORTS),
                "zones": sorted(ZONES), "bugs": list(range(1, 13)), "frame": {"w": self.size[0], "h": self.size[1]}}

    def set_bugs(self, ids: list[int]) -> None:
        self.bugs = set(ids)

    def reset(self, checkpoint: str | None, seed: int):
        x, y, z, yaw = TELEPORTS.get(checkpoint or "", (0, 0, -4, 0))
        self.x, self.y, self.z, self.yaw = float(x), float(y), float(z), float(yaw)
        self.vx = self.vy = self.vz = 0.0
        self.grounded, self.paused, self.input_locked, self.crashed = True, False, False, False
        self.has_key, self.coins, self.coin_taken, self.key_taken = False, 0, False, False
        self.door_open, self.vending_uses, self.deaths, self.respawned = False, 0, 0, False
        self.last_action, self.t_frames = "noop", 0
        self.events: list[dict] = []
        self.errors: list[str] = []
        self.contacts: list[dict] = []
        return self._render(), self._state()

    def step(self, action: str, frames: int = 4):
        self.events, self.errors, self.contacts = [], [], []
        if action == "pause" and not self.crashed:
            if not self.paused and self.last_action == "sprint" and 6 in self.bugs:
                self.input_locked = True                      # bug 6: pausing mid-sprint locks input
            self.paused = not self.paused
            self.events.append({"type": "pause_toggled", "paused": self.paused})
        elif action == "interact":
            self._interact()
        self.last_action = action
        if not self.paused and not self.crashed:
            if action in ("turn_left", "turn_right") and not self.input_locked:
                self.yaw = (self.yaw + (TURN if action == "turn_right" else -TURN)) % 360
            for _ in range(max(1, frames)):
                self._physics(action)
        return self._render(), self._state()

    def nav_path(self, to) -> dict:
        tx, tz = (TELEPORTS[to][0], TELEPORTS[to][2]) if isinstance(to, str) else (to[0], to[2])
        pts, x, z = [], self.x, self.z
        for i in range(1, 9):  # straight line, nudged around solid boxes: enough for tests
            px, pz = x + (tx - x) * i / 8, z + (tz - z) * i / 8
            if any(b.contains(px, pz, RADIUS) for b in self._solids()):
                pz += 3.0
            pts.append([round(px, 2), 0.0, round(pz, 2)])
        return {"reachable": True, "points": pts}

    # ---------------------------------------------------------------- simulation
    def _solids(self):
        for b in BOXES:
            if b.name == "garage_door" and (self.door_open or self.has_key):
                continue
            if b.bug == 2:             # the invisible fence only exists with bug 2
                if 2 in self.bugs:
                    yield b
                continue
            if b.bug == 3 and 3 in self.bugs:
                continue               # market walls lose their colliders
            yield b

    def _interact(self) -> None:
        near = lambda p: math.hypot(self.x - p[0], self.z - p[1]) < 2.5
        if near(((-12 - 11) / 2, 2.5)):
            self.vending_uses += 1
            if self.vending_uses >= 2 and 7 in self.bugs:   # bug 7: second use dereferences a used item
                self.errors.append("NullReferenceException: VendingMachine.Dispense item was null")
                self.crashed = True
            else:
                self.events.append({"type": "item_dispensed"})
        if math.hypot(self.x, self.z + 30.5) < 3 and not self.door_open:
            if self.has_key or 10 in self.bugs:              # bug 10: door opens without the key
                self.door_open = True
                self.events.append({"type": "door_opened", "had_key": self.has_key})

    def _physics(self, action: str) -> None:
        move = {"forward": (0, 1), "back": (0, -1), "left": (-1, 0), "right": (1, 0), "sprint": (0, 1),
                "forward_jump": (0, 1)}.get(action, (0, 0))
        if self.input_locked:
            move = (0, 0)
        speed = SPRINT if action == "sprint" else WALK
        yaw = math.radians(self.yaw)
        fx, fz = math.sin(yaw), math.cos(yaw)
        rx, rz = math.cos(yaw), -math.sin(yaw)
        if self.grounded:
            self.vx = (move[1] * fx + move[0] * rx) * speed
            self.vz = (move[1] * fz + move[0] * rz) * speed
            if action in ("jump", "forward_jump") and not self.input_locked:
                self.vy, self.grounded = JUMP_V, False
        self.vy -= GRAVITY * DT
        if 4 in self.bugs and 6.6 < self.x < 9.4 and -38 < self.z < -34:
            self.vx = self.vz = 0.0                           # bug 4: the corner's colliders hold the player
        nx, nz = self.x + self.vx * DT, self.z + self.vz * DT
        hit = [b for b in self._solids() if self.y < b.h and (b.contains(nx, self.z, RADIUS) or b.contains(self.x, nz, RADIUS))]
        for b in hit:
            if b.name not in [c["name"] for c in self.contacts]:
                self.contacts.append({"name": b.name, "visible": b.name != "invisible_fence"})
        blocked_x = any(b.contains(nx, self.z, RADIUS) and self.y < b.h for b in self._solids())
        blocked_z = any(b.contains(self.x, nz, RADIUS) and self.y < b.h for b in self._solids())
        if not blocked_x:
            self.x = nx
        if not blocked_z:
            self.z = nz
        prev_y = self.y
        self.y += self.vy * DT
        over_hole = HOLE.contains(self.x, self.z) and 1 in self.bugs
        if self.y <= 0 and prev_y > -0.5 and not over_hole:  # landed this frame; below the floor = no way back
            self.y, self.vy, self.grounded = 0.0, 0.0, True
        else:
            self.grounded = False
        crate = BOXES[-2]
        if crate.contains(self.x, self.z, RADIUS + 0.15) and 5 in self.bugs:   # bug 5: physics launch
            self.vy, self.vx = 45.0, 30.0
            self.grounded = False
            self.events.append({"type": "physics_impulse", "speed": 54.1})
        if not self.coin_taken and math.hypot(self.x - COIN[0], self.z - COIN[1]) < 1.0:
            self.coin_taken = True
            counted = 12 not in self.bugs                     # bug 12: coin not counted
            self.coins += int(counted)
            self.events.append({"type": "coin_collected", "counted": counted, "coins": self.coins})
        if not self.key_taken and math.hypot(self.x - KEY[0], self.z - KEY[1]) < 1.0:
            self.key_taken = self.has_key = True
            self.events.append({"type": "key_collected"})
        in_canal = CANAL[0] <= self.x <= CANAL[2] and CANAL[1] <= self.z <= CANAL[3] and self.y <= 0.1
        if self.y < -15 or in_canal:                          # fell out of the world or drowned: respawn
            self.deaths += 1
            self.events.append({"type": "death", "cause": "drowned" if in_canal else "fell"})
            if 11 in self.bugs:                               # bug 11: the respawn point sits under the map
                self.x, self.y, self.z = 0.0, -8.0, -4.0
            else:
                self.x, self.y, self.z = 0.0, 0.0, -4.0
            self.vx = self.vy = self.vz = 0.0
            self.grounded = False
            self.respawned = True
        self.t_frames += 1

    # ---------------------------------------------------------------- observation
    def _zone(self) -> str:
        for name, (x0, z0, x1, z1) in ZONES.items():
            if x0 <= self.x <= x1 and z0 <= self.z <= z1:
                return name
        return "street"

    def _inside_geometry(self) -> bool:
        hall = next(b for b in BOXES if b.name == "market_hall")  # a closed building: inside it = inside its mesh
        inside_hall = 3 in self.bugs and hall.contains(self.x, self.z) and self.y < hall.h
        return inside_hall or any(b.contains(self.x, self.z) and self.y < b.h - 0.1 for b in self._solids())

    def _fps(self) -> float:
        return 14.0 if 8 in self.bugs and self._zone() == "market" else 60.0

    def _state(self) -> dict:
        fps = self._fps()
        return {"x": round(self.x, 3), "y": round(self.y, 3), "z": round(self.z, 3), "yaw": self.yaw,
                "vel": [round(self.vx, 2), round(self.vy, 2), round(self.vz, 2)], "grounded": self.grounded,
                "zone": self._zone(), "inside_geometry": self._inside_geometry(), "bounds": BOUNDS,
                "fps": fps, "frame_ms": round(1000 / fps, 1), "deaths": self.deaths, "crashed": self.crashed,
                "paused": self.paused, "coins": self.coins, "has_key": self.has_key, "door_open": self.door_open,
                "level_complete": False, "contacts": self.contacts, "events": self.events, "errors": self.errors}

    def _render(self) -> Image.Image:
        """Top-down debug view (the Unity build renders a real third-person camera)."""
        w, h = self.size
        img = Image.new("RGB", (w, h), (110, 150, 95))
        d = ImageDraw.Draw(img)
        s = h / 120
        tx = lambda x: w / 2 + x * s
        tz = lambda z: h / 2 - z * s
        d.rectangle([tx(-6), tz(58), tx(6), tz(-58)], fill=(120, 120, 125))
        for b in BOXES:
            if b.name == "invisible_fence":
                continue
            col = (150, 120, 100)
            if b.name == "garage_door" and self.door_open:
                continue
            d.rectangle([tx(b.x0), tz(b.z1), tx(b.x1), tz(b.z0)], fill=col)
        d.rectangle([tx(HOLE.x0), tz(HOLE.z1), tx(HOLE.x1), tz(HOLE.z0)], fill=(110, 110, 115))
        bb = (255, 0, 255) if 9 in self.bugs else (60, 90, 160)  # bug 9: missing texture on the billboard
        d.rectangle([tx(BILLBOARD[0] - 2), tz(BILLBOARD[1] + 0.5), tx(BILLBOARD[0] + 2), tz(BILLBOARD[1] - 0.5)], fill=bb)
        if not self.coin_taken:
            d.ellipse([tx(COIN[0]) - 3, tz(COIN[1]) - 3, tx(COIN[0]) + 3, tz(COIN[1]) + 3], fill=(250, 210, 40))
        if not self.key_taken:
            d.rectangle([tx(KEY[0]) - 3, tz(KEY[1]) - 3, tx(KEY[0]) + 3, tz(KEY[1]) + 3], fill=(240, 240, 120))
        px, pz = tx(self.x), tz(self.z)
        d.ellipse([px - 4, pz - 4, px + 4, pz + 4], fill=(220, 40, 50))
        yaw = math.radians(self.yaw)
        d.line([px, pz, px + 9 * math.sin(yaw), pz - 9 * math.cos(yaw)], fill=(20, 20, 20), width=2)
        d.text((6, 4), f"coins {self.coins}  key {'yes' if self.has_key else 'no'}  {self._zone()}", fill=(255, 255, 255))
        if self.paused:
            d.text((w / 2 - 25, h / 2 - 6), "PAUSED", fill=(255, 255, 255))
        return img
