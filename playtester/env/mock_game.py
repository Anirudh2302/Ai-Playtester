"""A small deterministic 2D platformer written in Python.

It mirrors the Unity demo game's mechanics and several of its seeded bugs, so the
agent, oracles and reports can be developed and unit-tested without Unity (and in
CI without a GPU). Bug ids match the plan's seeded-bug table.
"""
from __future__ import annotations

import random

from PIL import Image, ImageDraw

from .base import ACTIONS, TELEPORTS, Observation

LEVEL = [
    "############################################",
    "#..........................................#",
    "#..........................................#",
    "#..........................................#",
    "#..........................................#",
    "#..........................................#",
    "#.......................C..................#",
    "#.....................######...............#",
    "#..........................................#",
    "#...........######......FFFF..........D....#",
    "#...........W....#......FFFF..........D....#",
    "#@.....C....W....#......FFFF..C..X..K.D..E.#",
    "########..###########.######################",
    "########..##################################",
]
SEALED_ZONE = (13, 10, 16, 11)  # x0, y0, x1, y1 (tiles): unreachable room behind wall W
TRAP_COL = 21
DT = 1 / 15
GRAVITY, JUMP_V, RUN_V = 40.0, -17.0, 6.0
PW, PH = 0.8, 0.9
TILE = 24


class MockPlatformer:
    name = "mock-glitch-garden"

    def __init__(self, bug_seed: list[int] | None = None, seed: int = 0, render: bool = True):
        self.bugs = set(bug_seed or [])
        self.render_frames = render
        self.rng = random.Random(seed)
        self.reset()

    # ------------------------------------------------------------------ lifecycle
    def reset(self, level: int = 1, checkpoint: str | None = None) -> Observation:
        self.grid = [list(r) for r in LEVEL]
        self.h, self.w = len(self.grid), len(self.grid[0])
        sx, sy = next((x, y) for y, r in enumerate(LEVEL) for x, c in enumerate(r) if c == "@")
        self.grid[sy][sx] = "."
        self.spawn = (sx + 0.1, sy + 0.1)
        self.x, self.y = self.spawn
        if checkpoint in TELEPORTS:  # start there; deaths still respawn at the normal spawn
            c, r = TELEPORTS[checkpoint]
            self.x, self.y = (c + 0.1, r + 0.1)
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.coins = 0
        self.has_key = False
        self._touching_key = False
        self.keys_picked = 0
        self.deaths = 0
        self.paused = False
        self.input_locked = False
        self.crashed = False
        self.level_complete = False
        self.errors: list[str] = []
        self.events: list[dict] = []
        self.t = 0
        return self._obs()

    def close(self) -> None:  # nothing to release
        pass

    # ------------------------------------------------------------------ physics
    def _tile(self, tx: int, ty: int) -> str:
        if ty < 0 or ty >= self.h:
            return "."
        if tx < 0 or tx >= self.w:
            return "#"
        return self.grid[ty][tx]

    def _solid(self, tx: int, ty: int) -> bool:
        c = self._tile(tx, ty)
        if c == "#":
            return True
        if c == "W":
            return 1 not in self.bugs  # bug 1: gap in the wall collider
        if c == "D":
            return True
        return False

    def _overlapping(self, x: float, y: float):
        for ty in range(int(y), int(y + PH - 1e-6) + 1):
            for tx in range(int(x), int(x + PW - 1e-6) + 1):
                yield tx, ty

    def _collides(self, x: float, y: float) -> bool:
        return any(self._solid(tx, ty) for tx, ty in self._overlapping(x, y))

    def _in_trap(self) -> bool:
        return int(self.x + PW / 2) == TRAP_COL and self.y > 11.5

    # ------------------------------------------------------------------ step
    def step(self, action: int) -> Observation:
        self.events = []
        if self.crashed:
            return self._obs()
        name = ACTIONS[action]
        try:
            self._apply(name)
        except RuntimeError as err:  # a script exception inside the game
            self.crashed = True
            self.errors.append(str(err))
            self.events.append({"type": "crash", "message": str(err)})
        self.t += 1
        return self._obs()

    def _apply(self, name: str) -> None:
        if name == "pause":
            if not self.paused and not self.on_ground and 4 in self.bugs:
                self.input_locked = True  # bug 4: pausing mid-jump eats input forever
            self.paused = not self.paused
            self.events.append({"type": "pause_toggled", "paused": self.paused})
            return
        if self.paused:
            return

        move = 0.0
        jump = False
        if not self.input_locked:
            move = -1.0 if "left" in name else 1.0 if "right" in name else 0.0
            jump = "jump" in name
        trapped = 3 in self.bugs and self._in_trap()  # bug 3: corner trap
        if trapped:
            move, jump = 0.0, False
        self.vx = move * RUN_V
        if jump and self.on_ground:
            self.vy = JUMP_V
        self.vy = min(self.vy + GRAVITY * DT, 25.0)

        nx = self.x + self.vx * DT
        if not self._collides(nx, self.y):
            self.x = nx
        ny = self.y + self.vy * DT
        self.on_ground = False
        if self._collides(self.x, ny):
            if self.vy > 0:
                self.y = int(ny + PH) - PH - 1e-4
                self.on_ground = True
            else:
                self.y = int(ny) + 1 + 1e-4
            self.vy = 0.0
        else:
            self.y = ny

        if self.y > self.h + 1 and 2 not in self.bugs:  # bug 2 removes the kill plane
            self.deaths += 1
            self.events.append({"type": "death", "cause": "fell"})
            self.x, self.y = self.spawn
            self.vx = self.vy = 0.0
        self._pickups(name)

    def _pickups(self, name: str) -> None:
        touching_key = False
        for tx, ty in list(self._overlapping(self.x, self.y)):
            c = self._tile(tx, ty)
            if c in "CX":
                before = self.coins
                if not (c == "X" and 6 in self.bugs):  # bug 6: coin does not count
                    self.coins += 1
                self.grid[ty][tx] = "."
                self.events.append({"type": "coin_collected", "counter_before": before, "counter_after": self.coins})
            elif c == "K":
                touching_key = True
                if self._touching_key:
                    continue  # still standing on it: not a new pickup
                self.keys_picked += 1
                if self.keys_picked > 1:
                    raise RuntimeError("NullReferenceException: KeyPickup.OnTriggerEnter2D (key already consumed)")
                self.has_key = True
                if 5 not in self.bugs:  # bug 5: key is never removed, second pickup crashes
                    self.grid[ty][tx] = "."
                self.events.append({"type": "key_collected"})
            elif c == "E" and not self.level_complete:
                self.level_complete = True
                self.events.append({"type": "level_complete"})
        self._touching_key = touching_key
        # door opens when the player touches it with the key
        if self.has_key:
            for tx in (int(self.x + PW + 0.15), int(self.x - 0.15)):
                for ty in range(int(self.y), int(self.y + PH) + 1):
                    if self._tile(tx, ty) == "D":
                        for yy in range(self.h):
                            if self.grid[yy][tx] == "D":
                                self.grid[yy][tx] = "."
                        self.events.append({"type": "door_opened"})

    # ------------------------------------------------------------------ observation
    def _zone(self) -> str:
        x0, y0, x1, y1 = SEALED_ZONE
        cx, cy = self.x + PW / 2, self.y + PH / 2
        if x0 <= cx <= x1 + 1 and y0 <= cy <= y1 + 1:
            return "sealed_room"
        if self._in_trap():
            return "trap"
        if self._tile(int(cx), int(cy)) == "F" or (23 <= cx <= 28 and 8.5 <= cy <= 12):
            return "particle_garden"
        return "main"

    def _fps(self) -> float:
        if 8 in self.bugs and self._zone() == "particle_garden":
            return round(11 + self.rng.random() * 2, 1)  # bug 8: particle spam
        return round(59 + self.rng.random() * 2, 1)

    def _obs(self) -> Observation:
        state = {
            "x": round(self.x, 3), "y": round(self.y, 3), "vx": round(self.vx, 3), "vy": round(self.vy, 3),
            "on_ground": self.on_ground, "level": 1, "coins": self.coins, "has_key": self.has_key,
            "deaths": self.deaths, "paused": self.paused, "crashed": self.crashed,
            "level_complete": self.level_complete, "fps": self._fps(), "zone": self._zone(),
            "errors": list(self.errors), "events": list(self.events),
            "bounds": {"xmin": 0, "xmax": self.w, "ymin": -2, "ymax": self.h + 2},
        }
        frame = self.render() if self.render_frames else Image.new("RGB", (8, 8))
        return Observation(frame=frame, state=state, step=self.t)

    def render(self) -> Image.Image:
        img = Image.new("RGB", (self.w * TILE, self.h * TILE + 28), (135, 190, 235))
        d = ImageDraw.Draw(img)
        if self.crashed:
            d.rectangle([0, 0, img.width, img.height], fill=(10, 10, 10))
            d.text((20, 20), "Unhandled exception - game stopped", fill=(255, 80, 80))
            d.text((20, 40), self.errors[-1][:120] if self.errors else "", fill=(220, 220, 220))
            return img
        colors = {"#": (92, 64, 51), "W": (92, 64, 51), "D": (150, 90, 20), "E": (40, 200, 90)}
        for ty, row in enumerate(self.grid):
            for tx, c in enumerate(row):
                box = [tx * TILE, ty * TILE, (tx + 1) * TILE - 1, (ty + 1) * TILE - 1]
                if c in colors:
                    d.rectangle(box, fill=colors[c])
                elif c in "CX":
                    d.ellipse([box[0] + 6, box[1] + 6, box[2] - 6, box[3] - 6], fill=(250, 210, 40))
                elif c == "K":
                    d.rectangle([box[0] + 6, box[1] + 9, box[2] - 4, box[3] - 9], fill=(240, 240, 120))
                elif c == "F" and 8 in self.bugs:
                    for _ in range(6):
                        px, py = box[0] + self.rng.randint(0, TILE), box[1] + self.rng.randint(0, TILE)
                        d.point((px, py), fill=(255, 255, 255))
        px, py = self.x * TILE, self.y * TILE
        d.rectangle([px, py, px + PW * TILE, py + PH * TILE], fill=(220, 50, 60))
        hud_y = self.h * TILE + 6
        d.text((8, hud_y), f"Coins: {self.coins}   Key: {'yes' if self.has_key else 'no'}   "
                           f"Deaths: {self.deaths}   FPS: {self._fps():.0f}", fill=(20, 20, 20))
        if self.paused:
            d.rectangle([img.width // 2 - 60, 100, img.width // 2 + 60, 140], fill=(0, 0, 0))
            d.text((img.width // 2 - 25, 113), "PAUSED", fill=(255, 255, 255))
        if self.level_complete:
            d.text((img.width // 2 - 50, 60), "LEVEL COMPLETE", fill=(0, 90, 0))
        return img
