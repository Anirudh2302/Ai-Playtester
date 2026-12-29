/* Glitch Garden rules in the browser. No drawing and no DOM in here, so Node can test it.
 *
 * Two modes share one body of physics:
 *   replay  15 Hz, same constants as playtester/env/mock_game.py: recorded agent inputs play back as they were logged
 *   human   60 Hz, with the enemy, moving platform and checkpoint from the Unity build, and all 12 seeded bugs
 */
(function (root) {
  "use strict";
  const PW = 0.8, PH = 0.9, GRAVITY = 40, RUN = 6;
  const PIT_LIMIT = 2; // tiles below the map before "out of bounds"
  const ACTIONS = ["noop", "left", "right", "jump", "left_jump", "right_jump", "interact", "pause"];

  function parseLevel(text) {
    const rows = [], zones = {}, tp = {};
    for (const raw of text.replace(/\r/g, "").split("\n")) {
      const line = raw.trim();
      if (!line) continue;
      const f = line.split(" ");
      if (f[0] === "zone") zones[f[1]] = f.slice(2).map(Number);
      else if (f[0] === "tp") tp[f[1]] = [Number(f[2]), Number(f[3])];
      else rows.push(line);
    }
    return { rows, zones, tp, w: rows[0].length, h: rows.length };
  }

  class Game {
    constructor(level, { human = false, onBug = () => {}, onEvent = () => {} } = {}) {
      this.level = level;
      this.human = human;
      this.dt = human ? 1 / 60 : 1 / 15;
      this.jumpV = human ? -17.4 : -17;
      this.onBug = onBug;
      this.onEvent = onEvent;
      this.found = new Set(); // bugs already reported; some are then patched so play can go on
      this.reset();
    }

    reset(checkpoint) {
      const L = this.level;
      this.grid = L.rows.map((r) => r.split(""));
      this.enemy = this.platform = null;
      for (let y = 0; y < L.h; y++) for (let x = 0; x < L.w; x++) {
        const c = this.grid[y][x];
        if (c === "@") { this.spawn = [x + 0.1, y + 0.1]; this.grid[y][x] = "."; }
        if (c === "N") { this.enemy = { ox: x + 0.1, x: x + 0.1, y: y + 0.1 }; this.grid[y][x] = "."; }
        if (c === "M") { this.platform = { x: x - 1, w: 3, oy: y + 0.3, y: y + 0.3 }; this.grid[y][x] = "."; }
      }
      const at = checkpoint && L.tp[checkpoint];
      [this.x, this.y] = at ? [at[0] + 0.1, at[1] + 0.1] : this.spawn;
      this.px = this.x; this.py = this.y;
      this.vx = this.vy = 0;
      this.face = 1;
      this.ground = this.hasKey = this.paused = this.locked = this.crashed = this.complete = false;
      this.coins = this.keys = this.deaths = this.t = this.time = 0;
      this.touchKey = this.riding = false;
      this.coyote = this.buffer = this.lowFps = this.lockTries = this.trapTries = this.inside = 0;
      this.loopDeaths = 0;
    }

    tile(x, y) {
      if (y < 0 || y >= this.level.h) return ".";
      if (x < 0 || x >= this.level.w) return "#";
      return this.grid[y][x];
    }
    solid(x, y) { const c = this.tile(x, y); return c === "#" || c === "D"; } // bug 1: the W wall has no collider
    cells(x, y) {
      const out = [];
      for (let ty = Math.trunc(y); ty <= Math.trunc(y + PH - 1e-6); ty++)
        for (let tx = Math.trunc(x); tx <= Math.trunc(x + PW - 1e-6); tx++) out.push([tx, ty]);
      return out;
    }
    hits(x, y) { return this.cells(x, y).some(([a, b]) => this.solid(a, b)); }
    inZone(name, margin = 0) {
      const z = this.level.zones[name];
      if (!z) return false;
      const cx = this.x + PW / 2, cy = this.y + PH / 2;
      return cx >= z[0] - margin && cx <= z[2] + 1 + margin && cy >= z[1] - margin && cy <= z[3] + 1 + margin;
    }
    inTrap() {
      const z = this.level.zones.trap;
      return !!z && Math.trunc(this.x + PW / 2) >= z[0] && Math.trunc(this.x + PW / 2) <= z[2] && this.y > z[1] - 0.5;
    }
    zone() {
      if (this.inZone("sealed_room")) return "sealed_room";
      if (this.inTrap()) return "trap";
      if (this.inZone("particle_garden")) return "particle_garden";
      return "main";
    }
    lagging() { return this.human && !this.found.has(8) && this.inZone("particle_garden", 0.5); }
    scoreOverlaps() { return this.coins >= 3 && !this.found.has(12); }
    enemyNear() { return !!this.enemy && Math.abs(this.enemy.x - this.x) < 6 && Math.abs(this.enemy.y - this.y) < 5; }

    bug(id) {
      if (this.found.has(id)) return false;
      this.found.add(id);
      this.onBug(id, this.x + PW / 2, this.y + PH / 2);
      return true;
    }

    /** One logged action, exactly as the agent sent it. */
    act(index) {
      const n = ACTIONS[index];
      if (n === "pause") { this.px = this.x; this.py = this.y; this.pause(); this.t++; return; }
      this.step({ left: n.includes("left"), right: n.includes("right"), jump: n.includes("jump") });
    }

    pause() {
      if (this.crashed) return;
      if (!this.paused && !this.ground && !(this.human && this.found.has(4))) this.locked = true; // bug 4
      this.paused = !this.paused;
      this.onEvent("pause", this.paused);
    }

    /** What the rules cannot see: someone has to look at the picture and say so. */
    reportVisual() {
      if (this.enemyNear() && !this.found.has(9)) return this.bug(9);
      if (this.scoreOverlaps()) return this.bug(12);
      return false;
    }

    step(input) {
      this.px = this.x; this.py = this.y;
      if (this.crashed || this.paused) return;
      const dt = this.dt;
      this.t++; this.time += dt;
      let move = (input.right ? 1 : 0) - (input.left ? 1 : 0), jump = !!input.jump;
      const wants = move !== 0 || jump;

      if (this.locked) {
        move = 0; jump = false;
        if (this.human && wants && ++this.lockTries > 40) { this.bug(4); this.locked = false; this.lockTries = 0; }
      }
      if (this.inTrap() && !(this.human && this.found.has(3))) { // bug 3
        move = 0; jump = false;
        if (this.human && wants && ++this.trapTries > 45) { this.bug(3); this.trapTries = 0; }
      }
      if (move) this.face = move;
      this.vx = move * RUN;

      if (this.human) {
        this.coyote = this.ground ? 6 : Math.max(0, this.coyote - 1);
        this.buffer = input.jumpPressed ? 7 : Math.max(0, this.buffer - 1);
        if (this.buffer && this.coyote && jump) {
          this.vy = this.jumpV; this.buffer = this.coyote = 0; this.riding = false; this.onEvent("jump");
        }
        if (!input.jump && this.vy < -7) this.vy = -7; // short hop on early release
      } else if (jump && this.ground) this.vy = this.jumpV;
      this.vy = Math.min(this.vy + GRAVITY * dt, 25);

      const nx = this.x + this.vx * dt;
      if (!this.hits(nx, this.y) || (this.riding && this.inside > 0)) this.x = nx;
      const ny = this.y + this.vy * dt;
      this.ground = false;
      if (this.hits(this.x, ny)) {
        if (this.vy > 0) { this.y = Math.trunc(ny + PH) - PH - 1e-4; this.ground = true; }
        else this.y = Math.trunc(ny) + 1 + 1e-4;
        this.vy = 0;
      } else this.y = ny;

      if (this.human) this.world(dt);
      const limit = this.level.h + PIT_LIMIT;
      if (this.y > limit) {
        if (this.human) { this.bug(2); this.die(); } // bug 2: nothing kills the player down there
        else this.bug(2);
      }
      if (this.zone() === "sealed_room") this.bug(1);
      this.pickups();
    }

    world(dt) {
      const p = this.platform, e = this.enemy;
      if (p) { // bug 10: the lift travels 1.3 tiles too far and carries the player into the ceiling
        const old = p.y, phase = (this.time * 0.42) % 2;
        const travel = this.found.has(10) ? 2.5 : 3.8;
        p.y = p.oy - (phase < 1 ? phase : 2 - phase) * travel;
        const over = this.x + PW > p.x && this.x < p.x + p.w;
        const feet = this.y + PH, prev = this.py + PH;
        if (over && this.vy >= 0 && (this.riding || (prev <= old + 0.12 && feet >= p.y - 0.02))) {
          this.y = p.y - PH; this.vy = 0; this.ground = this.riding = true;
        } else this.riding = false;
        this.inside = this.riding && this.y < 0.75 ? this.inside + 1 : 0;
        if (this.inside > 6) this.bug(10);
      }
      if (e) {
        e.x = e.ox + Math.sin(this.time * 2) * 1.5;
        if (Math.abs(e.x - this.x) < 0.7 && Math.abs(e.y - this.y) < 0.75) this.die();
      }
      if (this.lagging()) { if ((this.lowFps += dt) > 0.7) this.bug(8); } else this.lowFps = 0;
    }

    die() {
      this.deaths++;
      this.onEvent("death");
      let to = this.spawn;
      if (this.deaths > 1 && !this.found.has(11) && this.level.tp.pit) { // bug 11: respawn point over the pit
        const [c, r] = this.level.tp.pit;
        to = [c + 0.6, r + 0.1];
        if (++this.loopDeaths >= 3) { this.bug(11); to = this.spawn; }
      }
      [this.x, this.y] = to; this.px = this.x; this.py = this.y;
      this.vx = this.vy = 0; this.riding = false;
    }

    pickups() {
      let onKey = false;
      for (const [x, y] of this.cells(this.x, this.y)) {
        const c = this.tile(x, y);
        if (c === "C" || c === "X") {
          this.grid[y][x] = ".";
          if (c === "X" && !(this.human && this.found.has(6))) this.bug(6); else this.coins++; // bug 6
          this.onEvent("coin");
        } else if (c === "K") {
          onKey = true;
          if (this.touchKey) continue;
          if (++this.keys > 1) { // bug 5: the key is never removed, so a second pickup throws
            this.crashed = true; this.onEvent("crash"); this.bug(5); return;
          }
          this.hasKey = true; this.onEvent("key");
          if (this.human && this.found.has(5)) this.grid[y][x] = ".";
        } else if (c === "E" && !this.complete) { this.complete = true; this.onEvent("complete"); }
        else if (c === "R" && this.human) this.spawn = [x + 0.1, y + 0.1];
      }
      this.touchKey = onKey;
      const row = Math.trunc(this.y + PH / 2);
      const L = Math.trunc(this.x - 0.15), R = Math.trunc(this.x + PW + 0.15);
      for (const tx of [L, R]) {
        if (this.tile(tx, row) !== "D") continue;
        const fromRight = tx === L && tx < this.x;
        if (!this.hasKey && !(fromRight && !(this.human && this.found.has(7)))) continue;
        for (const r of this.grid) if (r[tx] === "D") r[tx] = ".";
        this.onEvent("door");
        if (!this.hasKey) this.bug(7); // bug 7: opens without the key from the right
      }
    }
  }

  root.Glitch = { Game, parseLevel, PW, PH, ACTIONS };
})(typeof window === "undefined" ? globalThis : window);
