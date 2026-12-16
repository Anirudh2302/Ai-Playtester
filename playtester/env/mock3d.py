"""A small deterministic 3D town written in Python, served over the playtester protocol.

It mirrors the Unity 3D test city's layout and its 12 seeded bugs closely enough to develop and test the 3D agent,
oracles and reports without Unity (and in CI). Units are metres, y is up, yaw 0 faces +z.
Bug ids match playtester/eval/ground_truth3d.py.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from ..sdk import ACTIONS_3D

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
    kind: str = "building"

    def contains(self, x: float, z: float, r: float = 0.0) -> bool:
        return self.x0 - r < x < self.x1 + r and self.z0 - r < z < self.z1 + r


# The town layout is one JSON file per map, shared with the Unity city, so the mock and the real game cannot drift
# apart. Map 1 (Resources/city_layout.json) is the city the agent was developed on; map 2 (city_layout2.json, the
# harbor district) is held out: same 12 bug types, new layout and new place names.
LAYOUT_DIR = Path(__file__).resolve().parents[2] / "unity3d" / "Assets" / "City" / "Resources"


def layout_path(level: int = 1) -> Path:
    return LAYOUT_DIR / ("city_layout.json" if level == 1 else f"city_layout{level}.json")


class CityMap:
    """One map's layout, read from its JSON file."""

    def __init__(self, level: int = 1):
        L = json.loads(layout_path(level).read_text())
        self.level = level
        self.boxes = [Box(b["name"], b["x0"], b["z0"], b["x1"], b["z1"], b["h"], b.get("solid", True), b.get("bug", 0),
                          b["kind"]) for b in L["boxes"]]
        self.door = next(b for b in self.boxes if b.kind == "door")
        self.crate = next(b for b in self.boxes if b.kind == "crate")
        self.hall = next(b for b in self.boxes if b.bug == 3)          # the building that loses its colliders
        self.hole = Box(L["hole"]["name"], *L["hole"]["rect"], 0)      # bug 1: missing floor collider
        self.canal = tuple(L["canal"])                                 # water: drowning kills and respawns
        self.roads = [tuple(s["rect"]) for s in L["surfaces"] if s["mat"] == "asphalt"]   # drawn in the top-down view
        self.zones = {z["name"]: tuple(z["rect"]) for z in L["zones"]}
        self.teleports = {t["name"]: (t["x"], t["y"], t["z"], t["yaw"]) for t in L["teleports"]}
        self.coin, self.key, self.billboard = tuple(L["coin"]), tuple(L["key"]), tuple(L["billboard"])
        self.vending_use, self.door_use = tuple(L["vending_use"]), tuple(L["door_use"])
        self.spawn, self.bad_respawn = tuple(L["spawn"]), tuple(L["bad_respawn"])
        self.bounds, self.kill_y = L["bounds"], L["kill_y"]           # below bounds min y = fallen through the world
        self.bug_zones = {int(k): v for k, v in L["bug_zones"].items()}
        self.corner = self.zones[self.bug_zones[4]]                    # bug 4: the corner that holds the player


_P = json.loads(layout_path(1).read_text())["player"]   # the player is the same on every map
DT, GRAVITY, WALK, SPRINT, JUMP_V, TURN = 1 / 30, _P["gravity"], _P["walk"], _P["sprint"], _P["jump"], _P["turn"]
RADIUS, HEIGHT = _P["radius"], _P["height"]
_MAP1 = CityMap(1)
BOXES, TELEPORTS, ZONES = _MAP1.boxes, _MAP1.teleports, _MAP1.zones   # map 1, for older imports


class MockTown3D:
    """Implements the reference-server game interface (see playtester/sdk/server.py)."""

    name = "mock-town-3d"

    def __init__(self, bug_seed: list[int] | None = None, render_size: tuple[int, int] = (480, 270), level: int = 1):
        self.m = CityMap(level)
        self.bugs = set(bug_seed or [])
        self.size = render_size
        self.reset(None, 0)

    # ---------------------------------------------------------------- protocol game interface
    def hello(self) -> dict:
        return {"game": self.name, "engine": "python-mock", "actions": ACTIONS_3D, "teleports": sorted(self.m.teleports),
                "zones": sorted(self.m.zones), "bugs": list(range(1, 13)), "frame": {"w": self.size[0], "h": self.size[1]}}

    def set_bugs(self, ids: list[int]) -> None:
        self.bugs = set(ids)

    def reset(self, checkpoint: str | None, seed: int):
        x, y, z, yaw = self.m.teleports.get(checkpoint or "", self.m.spawn)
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
        tx, tz = (self.m.teleports[to][0], self.m.teleports[to][2]) if isinstance(to, str) else (to[0], to[2])
        pts, x, z = [], self.x, self.z
        for i in range(1, 9):  # straight line, nudged around solid boxes: enough for tests
            px, pz = x + (tx - x) * i / 8, z + (tz - z) * i / 8
            if any(b.contains(px, pz, RADIUS) for b in self._solids()):
                pz += 3.0
            pts.append([round(px, 2), 0.0, round(pz, 2)])
        return {"reachable": True, "points": pts}

    # ---------------------------------------------------------------- simulation
    def _solids(self):
        for b in self.m.boxes:
            if b is self.m.door and self.door_open:
                continue
            if b.bug == 2:             # the invisible fence only exists with bug 2
                if 2 in self.bugs:
                    yield b
                continue
            if b.bug == 3 and 3 in self.bugs:
                continue               # market walls lose their colliders
            yield b

    def _interact(self) -> None:
        if math.hypot(self.x - self.m.vending_use[0], self.z - self.m.vending_use[1]) < self.m.vending_use[2]:
            self.vending_uses += 1
            if self.vending_uses >= 2 and 7 in self.bugs:   # bug 7: second use dereferences a used item
                self.errors.append("NullReferenceException: VendingMachine.Dispense item was null")
                self.crashed = True
            else:
                self.events.append({"type": "item_dispensed"})
        if math.hypot(self.x - self.m.door_use[0], self.z - self.m.door_use[1]) < self.m.door_use[2] and not self.door_open:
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
        cx0, cz0, cx1, cz1 = self.m.corner
        if 4 in self.bugs and cx0 < self.x < cx1 and cz0 < self.z < cz1:
            self.vx = self.vz = 0.0                           # bug 4: the corner's colliders hold the player
        nx, nz = self.x + self.vx * DT, self.z + self.vz * DT
        hit = [b for b in self._solids() if self.y < b.h and (b.contains(nx, self.z, RADIUS) or b.contains(self.x, nz, RADIUS))]
        for b in hit:
            if b.name not in [c["name"] for c in self.contacts]:
                self.contacts.append({"name": b.name, "visible": b.kind != "collider_only"})
        blocked_x = any(b.contains(nx, self.z, RADIUS) and self.y < b.h for b in self._solids())
        blocked_z = any(b.contains(self.x, nz, RADIUS) and self.y < b.h for b in self._solids())
        if not blocked_x:
            self.x = nx
        if not blocked_z:
            self.z = nz
        prev_y = self.y
        self.y += self.vy * DT
        over_hole = self.m.hole.contains(self.x, self.z) and 1 in self.bugs
        if self.y <= 0 and prev_y > -0.5 and not over_hole:  # landed this frame; below the floor = no way back
            self.y, self.vy, self.grounded = 0.0, 0.0, True
        else:
            self.grounded = False
        crate = self.m.crate
        if crate.contains(self.x, self.z, RADIUS + 0.15) and 5 in self.bugs:   # bug 5: physics launch
            self.vy, self.vx = 45.0, 30.0
            self.grounded = False
            self.events.append({"type": "physics_impulse", "speed": 54.1})
        if not self.coin_taken and math.hypot(self.x - self.m.coin[0], self.z - self.m.coin[1]) < 1.0:
            self.coin_taken = True
            counted = 12 not in self.bugs                     # bug 12: coin not counted
            self.coins += int(counted)
            self.events.append({"type": "coin_collected", "counted": counted, "coins": self.coins})
        if not self.key_taken and math.hypot(self.x - self.m.key[0], self.z - self.m.key[1]) < 1.0:
            self.key_taken = self.has_key = True
            self.events.append({"type": "key_collected"})
        in_canal = self.m.canal[0] <= self.x <= self.m.canal[2] and self.m.canal[1] <= self.z <= self.m.canal[3] and self.y <= 0.1
        if self.y < self.m.kill_y or in_canal:                          # fell out of the world or drowned: respawn
            self.deaths += 1
            self.events.append({"type": "death", "cause": "drowned" if in_canal else "fell"})
            if 11 in self.bugs:                               # bug 11: the respawn point sits under the map
                self.x, self.y, self.z = map(float, self.m.bad_respawn)
            else:
                self.x, self.y, self.z = float(self.m.spawn[0]), float(self.m.spawn[1]), float(self.m.spawn[2])
            self.vx = self.vy = self.vz = 0.0
            self.grounded = False
            self.respawned = True
        self.t_frames += 1

    # ---------------------------------------------------------------- observation
    def _zone(self) -> str:
        for name, (x0, z0, x1, z1) in self.m.zones.items():
            if x0 <= self.x <= x1 and z0 <= self.z <= z1:
                return name
        return "street"

    def _inside_geometry(self) -> bool:
        hall = self.m.hall  # a closed building: inside it = inside its mesh
        inside_hall = 3 in self.bugs and hall.contains(self.x, self.z) and self.y < hall.h
        return inside_hall or any(b.contains(self.x, self.z) and self.y < b.h - 0.1 for b in self._solids())

    def _fps(self) -> float:
        return 14.0 if 8 in self.bugs and self._zone() == self.m.bug_zones[8] else 60.0

    def _state(self) -> dict:
        fps = self._fps()
        return {"x": round(self.x, 3), "y": round(self.y, 3), "z": round(self.z, 3), "yaw": self.yaw,
                "vel": [round(self.vx, 2), round(self.vy, 2), round(self.vz, 2)], "grounded": self.grounded,
                "zone": self._zone(), "inside_geometry": self._inside_geometry(), "bounds": self.m.bounds,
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
        for x0, z0, x1, z1 in self.m.roads:
            d.rectangle([tx(x0), tz(z1), tx(x1), tz(z0)], fill=(120, 120, 125))
        for b in self.m.boxes:
            if b.kind == "collider_only":
                continue
            col = (150, 120, 100)
            if b is self.m.door and self.door_open:
                continue
            d.rectangle([tx(b.x0), tz(b.z1), tx(b.x1), tz(b.z0)], fill=col)
        d.rectangle([tx(self.m.hole.x0), tz(self.m.hole.z1), tx(self.m.hole.x1), tz(self.m.hole.z0)], fill=(110, 110, 115))
        bb = (255, 0, 255) if 9 in self.bugs else (60, 90, 160)  # bug 9: missing texture on the billboard
        d.rectangle([tx(self.m.billboard[0] - 2), tz(self.m.billboard[1] + 0.5), tx(self.m.billboard[0] + 2), tz(self.m.billboard[1] - 0.5)], fill=bb)
        if not self.coin_taken:
            d.ellipse([tx(self.m.coin[0]) - 3, tz(self.m.coin[1]) - 3, tx(self.m.coin[0]) + 3, tz(self.m.coin[1]) + 3], fill=(250, 210, 40))
        if not self.key_taken:
            d.rectangle([tx(self.m.key[0]) - 3, tz(self.m.key[1]) - 3, tx(self.m.key[0]) + 3, tz(self.m.key[1]) + 3], fill=(240, 240, 120))
        px, pz = tx(self.x), tz(self.z)
        d.ellipse([px - 4, pz - 4, px + 4, pz + 4], fill=(220, 40, 50))
        yaw = math.radians(self.yaw)
        d.line([px, pz, px + 9 * math.sin(yaw), pz - 9 * math.cos(yaw)], fill=(20, 20, 20), width=2)
        d.text((6, 4), f"coins {self.coins}  key {'yes' if self.has_key else 'no'}  {self._zone()}", fill=(255, 255, 255))
        if self.paused:
            d.text((w / 2 - 25, h / 2 - 6), "PAUSED", fill=(255, 255, 255))
        return img
