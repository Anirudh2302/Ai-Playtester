/* Pixel art, drawn in code at 16 px per tile. No image files. */
(function (root) {
  "use strict";
  const T = 16;
  const C = {
    skyTop: "#6fbdf0", skyMid: "#93d0f5", skyLow: "#c3e8f8", cloud: "#f4fbff", hillFar: "#8cc9a8", hillNear: "#5fae78",
    soil: "#6b4630", soilDark: "#543525", soilLight: "#85593d", grass: "#5cbf4a", grassLight: "#8fdc5c", grassDark: "#3b8f3c",
    room: "#3a2a3f", roomDot: "#4a3650", ink: "#2a1a14", coin: "#ffcf33", coinLight: "#fff0a3", coinDark: "#d18f12",
    wood: "#b0702c", woodDark: "#7d4a1a", stone: "#5a6478", stoneLight: "#8591a8", magenta: "#ff00dc", black: "#000000",
    void: "#120c14",
  };

  const SPRITES = {
    // The tester: a red box on legs with one big lens, because it plays by looking at the screen.
    stand: ["......Y......", "......R......", ".RRRRRRRRRRR.", "RRRRRRRRRRRRR", "RRWWWWWWWWWRR", "RRWKKWWWKKWRR", "RRWKKWWWKKWRR",
      "RRWWWWWWWWWRR", "RRRRRRRRRRRRR", "DRRRRRRRRRRRD", "DDDDDDDDDDDDD", "..KKK...KKK..", "..KKK...KKK..", "..KKK...KKK.."],
    run1: ["......Y......", "......R......", ".RRRRRRRRRRR.", "RRRRRRRRRRRRR", "RRWWWWWWWWWRR", "RRWWKKWWWKKRR", "RRWWKKWWWKKRR",
      "RRWWWWWWWWWRR", "RRRRRRRRRRRRR", "DRRRRRRRRRRRD", "DDDDDDDDDDDDD", ".KKK.....KKK.", "KKK.......KKK", "............."],
    run2: ["......Y......", "......R......", ".RRRRRRRRRRR.", "RRRRRRRRRRRRR", "RRWWWWWWWWWRR", "RRWWKKWWWKKRR", "RRWWKKWWWKKRR",
      "RRWWWWWWWWWRR", "RRRRRRRRRRRRR", "DRRRRRRRRRRRD", "DDDDDDDDDDDDD", "....KKKKK....", "....KKKKK....", ".....KKK....."],
    jump: ["......Y......", "......R......", ".RRRRRRRRRRR.", "RRRRRRRRRRRRR", "RRWKKWWWKKWRR", "RRWKKWWWKKWRR", "RRWWWWWWWWWRR",
      "RRWWWWWWWWWRR", "RRRRRRRRRRRRR", "DRRRRRRRRRRRD", "DDDDDDDDDDDDD", ".KKKK...KKKK.", "............", "............."],
  };
  const PAL = { R: "#e5383b", D: "#a11d2b", W: "#eaf6ff", K: "#2a1a14", Y: "#ffcf33" };

  const noise = (x, y) => { const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return n - Math.floor(n); };

  function sprite(ctx, name, x, y, flip) {
    const s = SPRITES[name];
    for (let r = 0; r < s.length; r++) for (let c = 0; c < s[r].length; c++) {
      const k = s[r][flip ? s[r].length - 1 - c : c];
      if (k && k !== ".") { ctx.fillStyle = PAL[k]; ctx.fillRect(x + c, y + r, 1, 1); }
    }
  }

  function checker(ctx, x, y, w, h, cell) {
    for (let j = 0; j * cell < h; j++) for (let i = 0; i * cell < w; i++) {
      ctx.fillStyle = (i + j) % 2 ? C.black : C.magenta;
      ctx.fillRect(x + i * cell, y + j * cell, Math.min(cell, w - i * cell), Math.min(cell, h - j * cell));
    }
  }

  function soilTile(ctx, x, y, gx, gy) {
    ctx.fillStyle = C.soil; ctx.fillRect(x, y, T, T);
    for (let i = 0; i < 5; i++) {
      const a = noise(gx * 7 + i, gy * 13 + i * 3), b = noise(gx * 3 + i * 5, gy * 5 + i);
      ctx.fillStyle = i % 2 ? C.soilLight : C.soilDark;
      ctx.fillRect(x + Math.floor(a * 14), y + Math.floor(b * 14), i === 0 ? 3 : 2, i === 0 ? 2 : 1);
    }
  }

  /** Everything that does not move, for a level plus `extra` rows of ground below it. */
  function paintLevel(level, extra) {
    const cv = document.createElement("canvas");
    cv.width = level.w * T; cv.height = (level.h + extra) * T;
    const ctx = cv.getContext("2d"), at = (x, y) => (level.rows[Math.min(y, level.h - 1)] || "")[x] || "#";
    const room = level.zones.sealed_room;
    if (room) for (let y = room[1]; y <= room[3]; y++) for (let x = room[0]; x <= room[2]; x++) {
      ctx.fillStyle = C.room; ctx.fillRect(x * T, y * T, T, T);
      ctx.fillStyle = C.roomDot; ctx.fillRect(x * T + 3, y * T + 4, 5, 2); ctx.fillRect(x * T + 9, y * T + 11, 5, 2);
    }
    for (let y = 0; y < level.h + extra; y++) for (let x = 0; x < level.w; x++) {
      const c = at(x, y), px = x * T, py = y * T;
      if (c === "#" || c === "W") {
        soilTile(ctx, px, py, x, y);
        const up = y === 0 ? "#" : at(x, y - 1), dn = at(x, y + 1);
        if (up !== "#" && up !== "W") {
          const inside = room && y > room[3] && x >= room[0] - 1 && x <= room[2];
          if (!inside) {
            ctx.fillStyle = C.grass; ctx.fillRect(px, py, T, 4);
            ctx.fillStyle = C.grassLight; ctx.fillRect(px, py, T, 1);
            ctx.fillStyle = C.grassDark;
            for (let i = 0; i < 4; i++) ctx.fillRect(px + i * 4, py + 4, 2, 1 + Math.floor(noise(x * 4 + i, y) * 3));
            if (noise(x, y * 3) > 0.62 && y > 9) { // a flower or a tuft
              const fx = px + 4 + Math.floor(noise(x, 9) * 7);
              ctx.fillStyle = C.grassDark; ctx.fillRect(fx, py - 4, 1, 4);
              ctx.fillStyle = noise(x, 5) > 0.5 ? "#ffffff" : C.coin; ctx.fillRect(fx - 1, py - 6, 3, 2);
            }
          }
        }
        if (y < level.h - 1 && dn !== "#" && dn !== "W") {
          ctx.fillStyle = C.soilDark; ctx.fillRect(px, py + T - 3, T, 3);
          if (y === 0) { ctx.fillStyle = C.grassDark; for (let i = 0; i < 4; i++) ctx.fillRect(px + i * 4 + 1, py + T, 2, 1 + Math.floor(noise(x * 9 + i, 2) * 6)); }
        }
      } else if (y >= level.h - 2) { // the pit goes down for ever
        const d = Math.min(1, (y - level.h + 2.5) / 3);
        ctx.fillStyle = C.void; ctx.globalAlpha = d; ctx.fillRect(px, py, T, T); ctx.globalAlpha = 1;
      }
    }
    return cv;
  }

  function paintSky(ctx, w, h, camX, time) {
    const bands = [C.skyTop, "#81c7f3", C.skyMid, "#abddf7", C.skyLow];
    bands.forEach((c, i) => { ctx.fillStyle = c; ctx.fillRect(0, Math.floor(h * i / 5), w, Math.ceil(h / 5) + 1); });
    ctx.fillStyle = C.cloud;
    for (let i = 0; i < 7; i++) {
      const span = w + 120, x = Math.round((((i * 137 - camX * 0.15 + time * 1.6) % span) + span) % span - 60), y = 30 + (i * 53) % 84;
      ctx.fillRect(x, y + 6, 46, 7); ctx.fillRect(x + 7, y + 2, 26, 5); ctx.fillRect(x + 13, y - 2, 13, 5);
    }
    [[0.25, C.hillFar, 118, 26, 61], [0.45, C.hillNear, 146, 18, 37]].forEach(([p, col, base, amp, len]) => {
      ctx.fillStyle = col;
      for (let x = 0; x < w; x += 4) {
        const u = x + Math.floor(camX * p / 4) * 4;
        const y = Math.round((base - amp * Math.sin(u / len) - amp * 0.5 * Math.sin(u / (len * 0.37))) / 4) * 4;
        ctx.fillRect(x, y, 4, h - y);
      }
    });
  }

  function paintThings(ctx, g, ox, time) {
    const L = g.level;
    for (let y = 0; y < L.h; y++) for (let x = 0; x < L.w; x++) {
      const c = g.grid[y][x], px = x * T - ox, py = y * T;
      if (px < -T * 2 || c === "." || c === "#" || c === "W") continue;
      if (c === "C" || c === "X") {
        const w = [10, 8, 4, 8][Math.floor(time * 6 + x) % 4], b = Math.round(Math.sin(time * 3 + x));
        const cut = w > 4 ? 2 : 1; // corners off, so it reads as round
        ctx.fillStyle = C.coinDark; ctx.fillRect(px + 8 - w / 2, py + 3 + b + cut, w, 10 - cut * 2); ctx.fillRect(px + 8 - w / 2 + cut, py + 3 + b, w - cut * 2, 10);
        ctx.fillStyle = C.coin; ctx.fillRect(px + 8 - w / 2, py + 3 + b + cut, w - 1, 9 - cut * 2); ctx.fillRect(px + 8 - w / 2 + cut, py + 3 + b, w - cut * 2, 9);
        ctx.fillStyle = C.coinLight; ctx.fillRect(px + 8 - w / 2 + 1, py + 5 + b, 1, 5);
      } else if (c === "K") {
        const b = Math.round(Math.sin(time * 3) * 1.5);
        ctx.fillStyle = C.coin; ctx.fillRect(px + 2, py + 4 + b, 6, 6); ctx.fillRect(px + 8, py + 6 + b, 7, 2);
        ctx.fillRect(px + 11, py + 8 + b, 1, 2); ctx.fillRect(px + 14, py + 8 + b, 1, 2);
        ctx.fillStyle = C.ink; ctx.fillRect(px + 4, py + 6 + b, 2, 2);
      } else if (c === "D") {
        ctx.fillStyle = C.woodDark; ctx.fillRect(px, py, T, T);
        ctx.fillStyle = C.wood; ctx.fillRect(px + 1, py, 6, T); ctx.fillRect(px + 9, py, 6, T);
        if (y === 10) { ctx.fillStyle = C.coin; ctx.fillRect(px + 5, py + 5, 6, 6); ctx.fillStyle = C.ink; ctx.fillRect(px + 7, py + 7, 2, 3); }
      } else if (c === "R") {
        ctx.fillStyle = C.ink; ctx.fillRect(px + 4, py, 2, T);
        ctx.fillStyle = "#3d7be0"; ctx.fillRect(px + 6, py + 1 + (Math.floor(time * 4) % 2), 8, 6);
      } else if (c === "E") {
        ctx.fillStyle = "#1d7a45"; ctx.fillRect(px + 1, py - 6, 14, 22);
        ctx.fillStyle = "#3fe08a"; ctx.fillRect(px + 3, py - 4, 10, 20);
        ctx.fillStyle = "#c8ffdf"; ctx.fillRect(px + 4 + Math.floor(time * 5) % 8, py - 4, 1, 20);
      } else if (c === "F") {
        const n = g.lagging && g.lagging() ? 26 : 5;
        for (let i = 0; i < n; i++) {
          ctx.fillStyle = ["#ffffff", "#fff0a3", "#ffd1e8"][i % 3];
          ctx.fillRect(px + Math.floor(noise(x + i, y) * 16), py + Math.floor((noise(y + i, x) * 16 + 32 - time * (6 + i % 5)) % 16), 1 + (i % 2), 1 + (i % 2));
        }
      }
    }
    if (g.platform) {
      const p = g.platform, x = Math.round(p.x * T - ox), y = Math.round(p.y * T);
      ctx.fillStyle = C.stone; ctx.fillRect(x, y, p.w * T, 6);
      ctx.fillStyle = C.stoneLight; ctx.fillRect(x, y, p.w * T, 2);
      ctx.fillStyle = C.ink; ctx.fillRect(x + 4, y + 3, 2, 2); ctx.fillRect(x + p.w * T - 6, y + 3, 2, 2);
    }
    if (g.enemy) checker(ctx, Math.round(g.enemy.x * T - ox), Math.round(g.enemy.y * T), 14, 14, 3.5);
  }

  /** A repeating texture for a page layer, as a CSS url(). */
  function texture(base, dark, light, size, count, scale) {
    const cv = document.createElement("canvas"); cv.width = cv.height = size * scale;
    const c = cv.getContext("2d"); c.fillStyle = base; c.fillRect(0, 0, cv.width, cv.height);
    for (let i = 0; i < count; i++) {
      c.fillStyle = i % 2 ? dark : light;
      const w = 2 + Math.floor(noise(i, 1) * 4), h = 1 + Math.floor(noise(i, 2) * 2);
      c.fillRect(Math.floor(noise(i, 3) * (size - w)) * scale, Math.floor(noise(i, 4) * (size - h)) * scale, w * scale, h * scale);
    }
    return `url(${cv.toDataURL()})`;
  }
  /** A ragged pixel edge in the colour of the layer above. */
  function edge(color, scale) {
    const cv = document.createElement("canvas"); cv.width = 96 * scale; cv.height = 10 * scale;
    const c = cv.getContext("2d"); c.fillStyle = color;
    for (let i = 0; i < 24; i++) c.fillRect(i * 4 * scale, 0, 4 * scale, (2 + Math.floor(noise(i, 8) * 8)) * scale);
    return `url(${cv.toDataURL()})`;
  }

  root.Art = { T, C, sprite, checker, paintLevel, paintSky, paintThings, texture, edge };
})(window);
