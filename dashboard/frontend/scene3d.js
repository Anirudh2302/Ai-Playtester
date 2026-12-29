/* The 3D look of the hero game: the same level, drawn with WebGL (three.js) as a lit diorama.
 *
 * Drawing only. The rules live in core.js and this file never changes a Game, it only reads one.
 * The game plane is z = 0 and the camera looks straight at it, so a tile here covers the same place on screen as in the pixel version.
 * World units are tiles: x to the right, y up, so tile row r has its top at y = -r.
 * Every texture is painted in code. No image files.
 */
(function (root) {
  "use strict";
  const PW = 0.8, PH = 0.9, BACK = -3.2, FRONT = 0.4, X0 = -8, Y0 = -10, R = 32; // R: texture pixels per tile
  const rnd = (x, y = 0) => { const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return n - Math.floor(n); };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

  function create(canvas, level, { light = false } = {}) {
    const T = root.THREE;
    if (!T) throw new Error("three.js is missing");
    const renderer = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
    renderer.toneMapping = T.NeutralToneMapping;
    renderer.toneMappingExposure = 1.02;
    renderer.shadowMap.enabled = !light;
    renderer.shadowMap.type = T.PCFShadowMap;
    const scene = new T.Scene(), camera = new T.PerspectiveCamera();
    const HAZE = "#c4e2ee";
    scene.fog = new T.Fog(HAZE, 30, 96);

    const at = (x, y) => (x < 0 || x >= level.w || y < 0 ? "#" : level.rows[Math.min(y, level.h - 1)][x]);
    const solid = (x, y) => { const c = at(x, y); return c === "#" || c === "W"; };
    const room = level.zones.sealed_room;
    const inRoom = (x, y) => !!room && x >= room[0] && x <= room[2] && y >= room[1] && y <= room[3];
    // The hut is stone. The wall without a collider (W) gets exactly the same stone as its neighbours.
    const stone = (x, y) => !!room && x >= room[0] - 1 && x <= room[2] + 1 && y >= room[1] - 1 && y <= room[3] && solid(x, y);
    const bottomless = (x) => !solid(x, level.h - 1);

    /* ---------- lights ---------- */
    scene.add(new T.HemisphereLight("#d3ebff", "#7d6a52", light ? 2.1 : 1.75));
    const sun = new T.DirectionalLight("#ffeccb", light ? 2.2 : 2.9), SUN = new T.Vector3(-9, 17, 13);
    scene.add(sun, sun.target);
    if (!light) {
      sun.castShadow = true;
      sun.shadow.mapSize.set(2048, 2048);
      Object.assign(sun.shadow.camera, { left: -17, right: 17, top: 13, bottom: -13, near: 1, far: 60 });
      sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03; sun.shadow.radius = 3;
    }

    /* ---------- helpers ---------- */
    const col = (c) => new T.Color(c);
    /** Many coloured boxes [x, y, z, w, h, d, colour] (centre and size) in one mesh. */
    function boxes(list) {
      const pos = [], nor = [], colr = [], idx = [];
      const F = [[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]];
      for (const [x, y, z, w, h, d, c] of list) {
        const k = col(c);
        for (const n of F) {
          const u = n[0] ? [0, 0, -n[0]] : [n[2] || 1, 0, 0];
          const up = n[1] ? [0, 0, -n[1]] : [0, 1, 0], b = pos.length / 3;
          for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
            pos.push(x + (n[0] + u[0] * i + up[0] * j) * w / 2, y + (n[1] + u[1] * i + up[1] * j) * h / 2, z + (n[2] + u[2] * i + up[2] * j) * d / 2);
            nor.push(...n); colr.push(k.r, k.g, k.b);
          }
          idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
        }
      }
      const g = new T.BufferGeometry();
      g.setAttribute("position", new T.BufferAttribute(new Float32Array(pos), 3));
      g.setAttribute("normal", new T.BufferAttribute(new Float32Array(nor), 3));
      g.setAttribute("color", new T.BufferAttribute(new Float32Array(colr), 3));
      g.setIndex(idx);
      return g;
    }
    /** Things that matter for play are always drawn in front of the scenery, as in the pixel version. */
    function onTop(m) {
      m.onBeforeCompile = (s) => {
        s.vertexShader = s.vertexShader.replace("#include <project_vertex>", "#include <project_vertex>\n gl_Position.z = gl_Position.z * 0.5 - 0.5 * gl_Position.w;");
      };
      m.fog = false;
      return m;
    }
    const lit = (o = {}) => new T.MeshLambertMaterial({ vertexColors: true, ...o });
    const mesh = (geo, mat, cast, get) => { const m = new T.Mesh(geo, mat); m.castShadow = !!cast; m.receiveShadow = !!get; return m; };
    function texture(cv, srgb = true, repeat = false) {
      const t = new T.CanvasTexture(cv);
      t.magFilter = T.NearestFilter; t.minFilter = T.LinearMipmapLinearFilter; t.anisotropy = 4;
      if (srgb) t.colorSpace = T.SRGBColorSpace;
      if (repeat) t.wrapS = t.wrapT = T.RepeatWrapping;
      return t;
    }
    function instances(geo, mat, list, get, cast) { // list: [x, y, z, sx, sy, sz, colour, turn]
      const m = new T.InstancedMesh(geo, mat, Math.max(1, list.length)), M = new T.Matrix4(), q = new T.Quaternion(), e = new T.Euler();
      list.forEach((v, i) => {
        q.setFromEuler(e.set(0, v[7] || 0, 0));
        m.setMatrixAt(i, M.compose(new T.Vector3(v[0], v[1], v[2]), q, new T.Vector3(v[3], v[4], v[5])));
        m.setColorAt(i, col(v[6]));
      });
      m.count = list.length; m.receiveShadow = !!get; m.castShadow = !!cast; m.frustumCulled = false;
      return m;
    }
    const glowTex = (() => {
      const cv = document.createElement("canvas"); cv.width = cv.height = 64;
      const c = cv.getContext("2d"), g = c.createRadialGradient(32, 32, 0, 32, 32, 32);
      g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(0.35, "rgba(255,255,255,.35)"); g.addColorStop(1, "rgba(255,255,255,0)");
      c.fillStyle = g; c.fillRect(0, 0, 64, 64);
      return new T.CanvasTexture(cv);
    })();
    function glow(color, size, opacity) {
      const s = new T.Sprite(new T.SpriteMaterial({ map: glowTex, color, opacity, blending: T.AdditiveBlending, depthWrite: false, fog: false, toneMapped: false }));
      s.scale.set(size, size, 1); return s;
    }

    /* ---------- ground: painted soil and stone, with the bumps in a normal map ---------- */
    function painter(w, h) {
      const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
      const c = cv.getContext("2d"), img = c.createImageData(w, h), height = new Float32Array(w * h);
      return {
        w, h,
        put(x, y, rgb, k, z) {
          if (x < 0 || y < 0 || x >= w || y >= h) return;
          const i = y * w + x; for (let j = 0; j < 3; j++) img.data[i * 4 + j] = rgb[j] * k; img.data[i * 4 + 3] = 255; height[i] = z;
        },
        done(repeat) {
          c.putImageData(img, 0, 0);
          const map = texture(cv, true, repeat);
          if (light) return { map };
          const nv = document.createElement("canvas"); nv.width = w; nv.height = h;
          const n = nv.getContext("2d"), o = n.createImageData(w, h);
          for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
            const i = y * w + x, a = height[y * w + Math.min(w - 1, x + 1)] - height[y * w + Math.max(0, x - 1)];
            const b = height[Math.min(h - 1, y + 1) * w + x] - height[Math.max(0, y - 1) * w + x], l = Math.hypot(a, b, 1);
            o.data[i * 4] = 128 - 127 * a / l; o.data[i * 4 + 1] = 128 + 127 * b / l; o.data[i * 4 + 2] = 128 + 127 / l; o.data[i * 4 + 3] = 255;
          }
          n.putImageData(o, 0, 0);
          return { map, normalMap: texture(nv, false, repeat) };
        },
      };
    }
    const SOIL = [128, 90, 68], ROCK = [156, 138, 120], BRICK = [150, 158, 176];
    function soilPixel(p, px, py, wx, wy, k) { // wx, wy: where the pixel is in the world, in pixels
      const bx = wx >> 1, by = wy >> 1, n = rnd(bx, by), big = rnd(wx >> 4, (wy + 3) >> 3);
      const band = Math.sin(wy / 29 + Math.sin(wx / 47) * 0.8) > 0.86 ? 0.84 : 1;
      p.put(px, py, SOIL, k * band * (0.9 + big * 0.12 + (n > 0.9 ? 0.12 : n < 0.12 ? -0.1 : n * 0.05)), n > 0.9 ? 0.35 : n < 0.12 ? -0.25 : 0);
    }
    function rocks(p, x, y, tx, ty, k) { // up to two stones set in a soil tile
      for (let i = 0; i < 2; i++) {
        if (rnd(tx * 3 + i, ty * 7 + 1) > 0.38) continue;
        const rx = 3 + rnd(tx + i, ty * 3) * 4, ry = 2 + rnd(tx * 5, ty + i) * 3, cx = x + 8 + rnd(tx, ty + i * 9) * 16, cy = y + 12 + rnd(tx + 4, ty + i * 5) * 12;
        for (let b = -7; b <= 7; b++) for (let a = -8; a <= 8; a++) {
          const d = (a / rx) ** 2 + (b / ry) ** 2;
          if (d < 1.35) p.put(Math.round(cx + a), Math.round(cy + b), d > 1 ? SOIL : ROCK, k * (d > 1 ? 0.6 : 0.82 + 0.22 * -b / ry + rnd(a >> 1, b >> 1) * 0.08), (1 - Math.min(1, d)) * 3);
        }
      }
    }
    function brickPixel(p, px, py, wx, wy, k) {
      const row = Math.floor(wy / 8), off = row % 2 ? 8 : 0, b = Math.floor((wx + off) / 16), ix = (((wx + off) % 16) + 16) % 16, iy = ((wy % 8) + 8) % 8;
      const mortar = ix === 0 || iy === 0, tone = 0.78 + rnd(b, row) * 0.26, moss = rnd(b * 3, row * 5) > 0.84 && rnd(wx >> 1, wy >> 1) > 0.45;
      p.put(px, py, mortar ? [74, 74, 88] : moss ? [104, 142, 92] : BRICK, k * (mortar ? 0.9 : tone + rnd(wx >> 1, wy >> 1) * 0.07), mortar ? 0 : 1.1);
    }

    const cols = level.w - 2 * X0, rowsAll = level.h - Y0 + 16;
    function frontTexture() {
      const p = painter(cols * R, rowsAll * R);
      const each = (fn) => { for (let ty = 0; ty < rowsAll; ty++) for (let tx = 0; tx < cols; tx++) if (solid(tx + X0, ty + Y0)) fn(tx, ty, tx + X0, ty + Y0); };
      const shade = (x, y, j) => {
        const under = !solid(x, y - 1) ? clamp(0.62 + j / R * 0.9, 0, 1) : 1;                 // darker under the grass
        return under * clamp(1.04 - Math.max(0, y - 12) * 0.05 - Math.max(0, -y) * 0.06, 0.45, 1.04); // darker far down and far up
      };
      each((tx, ty, x, y) => {
        const st = stone(x, y);
        for (let j = 0; j < R; j++) { const k = shade(x, y, j); for (let i = 0; i < R; i++) (st ? brickPixel : soilPixel)(p, tx * R + i, ty * R + j, tx * R + i, ty * R + j, k); }
      });
      each((tx, ty, x, y) => { if (!stone(x, y)) rocks(p, tx * R, ty * R, x, y, shade(x, y, R)); });
      return p.done(false);
    }
    function tileTexture(kind) {
      const p = painter(4 * R, 4 * R);
      for (let j = 0; j < p.h; j++) for (let i = 0; i < p.w; i++) kind(p, i, j, i, j, 1);
      return p.done(true);
    }
    function quads() {
      const pos = [], nor = [], uv = [], colr = [], idx = [];
      return {
        add(pts, n, uvs, shade) {
          const b = pos.length / 3; pts.forEach((q, i) => { pos.push(...q); nor.push(...n); uv.push(...uvs[i]); const k = shade ? shade[i] : 1; colr.push(k, k, k); });
          idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
        },
        geo() {
          const g = new T.BufferGeometry();
          [["position", pos, 3], ["normal", nor, 3], ["uv", uv, 2], ["color", colr, 3]].forEach(([n, a, s]) => g.setAttribute(n, new T.BufferAttribute(new Float32Array(a), s)));
          g.setIndex(idx); return g;
        },
      };
    }
    const grassCaps = [], fringe = [], blades = [], GREENS = ["#62b84a", "#6cc14c", "#56a845", "#8fd35a"];
    (function terrain() {
      const front = quads(), side = { soil: quads(), stone: quads() }, dark = quads();
      const U = (x) => (x - X0) / cols, V = (y) => 1 - (y - Y0) / rowsAll;
      for (let y = Y0; y < level.h + 16; y++) for (let x = X0; x < level.w - X0; x++) {
        const open = bottomless(x), dim = (yy) => (open ? clamp(1 - (yy - 11.9) / 2.3, 0, 1) : 1);
        if (!solid(x, y)) {
          if (y >= level.h - 2) dark.add([[x, -y - 1, BACK], [x + 1, -y - 1, BACK], [x + 1, -y, BACK], [x, -y, BACK]], [0, 0, 1],
            [[x / 4, -(y + 1) / 4], [(x + 1) / 4, -(y + 1) / 4], [(x + 1) / 4, -y / 4], [x / 4, -y / 4]], [y + 1, y + 1, y, y].map((v) => dim(v) * 0.6));
          continue;
        }
        const s = side[stone(x, y) ? "stone" : "soil"];
        front.add([[x, -y - 1, FRONT], [x + 1, -y - 1, FRONT], [x + 1, -y, FRONT], [x, -y, FRONT]], [0, 0, 1], [[U(x), V(y + 1)], [U(x + 1), V(y + 1)], [U(x + 1), V(y)], [U(x), V(y)]]);
        const z = [BACK / 4, FRONT / 4], v = [-(y + 1) / 4, -y / 4];
        if (!solid(x - 1, y)) { const o = bottomless(x - 1), q = [y + 1, y + 1, y, y].map((t) => (o ? clamp(1 - (t - 11.9) / 2.3, 0, 1) : 1));
          s.add([[x, -y - 1, BACK], [x, -y - 1, FRONT], [x, -y, FRONT], [x, -y, BACK]], [-1, 0, 0], [[z[0], v[0]], [z[1], v[0]], [z[1], v[1]], [z[0], v[1]]], q); }
        if (!solid(x + 1, y)) { const o = bottomless(x + 1), q = [y + 1, y + 1, y, y].map((t) => (o ? clamp(1 - (t - 11.9) / 2.3, 0, 1) : 1));
          s.add([[x + 1, -y - 1, FRONT], [x + 1, -y - 1, BACK], [x + 1, -y, BACK], [x + 1, -y, FRONT]], [1, 0, 0], [[z[1], v[0]], [z[0], v[0]], [z[0], v[1]], [z[1], v[1]]], q); }
        if (!solid(x, y + 1)) s.add([[x, -y - 1, BACK], [x + 1, -y - 1, BACK], [x + 1, -y - 1, FRONT], [x, -y - 1, FRONT]], [0, -1, 0], [[x / 4, z[0]], [(x + 1) / 4, z[0]], [(x + 1) / 4, z[1]], [x / 4, z[1]]], [0.8, 0.8, 0.8, 0.8]);
        if (!solid(x, y - 1)) {
          if (inRoom(x, y - 1)) s.add([[x, -y, FRONT], [x + 1, -y, FRONT], [x + 1, -y, BACK], [x, -y, BACK]], [0, 1, 0], [[x / 4, z[1]], [(x + 1) / 4, z[1]], [(x + 1) / 4, z[0]], [x / 4, z[0]]]);
          else grow(x, y);
        }
        if (y === 0 && !solid(x, 1)) hang(x);
      }
      const frontMat = new T.MeshLambertMaterial(frontTexture());
      scene.add(mesh(front.geo(), frontMat, false, true));
      const ts = { soil: tileTexture(soilPixel), stone: tileTexture(brickPixel) };
      for (const k of ["soil", "stone"]) scene.add(mesh(side[k].geo(), new T.MeshLambertMaterial({ ...ts[k], vertexColors: true }), false, true));
      scene.add(mesh(dark.geo(), new T.MeshLambertMaterial({ map: ts.soil.map, vertexColors: true, fog: false }), false, true));
      const behind = mesh(new T.PlaneGeometry(cols, 20), new T.MeshBasicMaterial({ color: "#160d09", fog: false })); // no grass shows through the seams
      behind.position.set(level.w / 2, -22.15, BACK - 0.02); scene.add(behind);
      // simple boxes stand in for the ground when it throws shadows
      const cast = [];
      for (let y = 1; y < level.h; y++) for (let x = 0; x < level.w; x++) if (solid(x, y)) cast.push([x + 0.5, -y - 0.5, (BACK + FRONT) / 2, 1, 1, FRONT - BACK, "#000"]);
      if (!light) { const c = mesh(boxes(cast), new T.MeshBasicMaterial({ colorWrite: false, depthWrite: false }), true); scene.add(c); }
      if (room) { // back wall of the sealed room, with a lamp
        const p = painter(4 * R, 2 * R);
        for (let j = 0; j < p.h; j++) for (let i = 0; i < p.w; i++) brickPixel(p, i, j, i, j, clamp(1.05 - Math.hypot(i - 64, (j - 14) * 1.4) / 95, 0.3, 1));
        const m = mesh(new T.PlaneGeometry(room[2] - room[0] + 1, room[3] - room[1] + 1), new T.MeshBasicMaterial({ map: p.done().map, color: "#8a6a9c", fog: false }));
        const cx = (room[0] + room[2] + 1) / 2, cy = -(room[1] + room[3] + 1) / 2;
        m.position.set(cx, cy, -2.2); scene.add(m);
        const lamp = mesh(boxes([[0, 0.24, 0, 0.04, 0.3, 0.04, "#2a1a14"], [0, 0.06, 0, 0.26, 0.06, 0.26, "#2a1a14"], [0, -0.1, 0, 0.2, 0.26, 0.2, "#ffd98a"], [0, -0.25, 0, 0.26, 0.05, 0.26, "#2a1a14"]]), new T.MeshBasicMaterial({ vertexColors: true, fog: false }));
        lamp.position.set(cx, -room[1] - 0.38, -1.7); scene.add(lamp);
        const g = glow("#ffb765", 3, 0.5); g.position.set(cx, -room[1] - 0.45, -1.6); scene.add(g);
      }
    })();
    function grow(x, y) {
      const top = -y;
      grassCaps.push([x + 0.5, top - 0.1, (BACK + FRONT) / 2 + 0.03, 1, 0.2, FRONT - BACK + 0.1, GREENS[Math.floor(rnd(x, y) * 2)]]);
      for (let i = 0; i < 8; i++) { const l = 0.06 + rnd(x * 8 + i, y) * 0.24; fringe.push([x + (i + 0.5) / 8, top - 0.19 - l / 2, FRONT + 0.04, 0.125, l, 0.08, GREENS[Math.floor(rnd(x + i * 3, y) * 3)]]); }
      const n = light ? 7 : 26;
      for (let i = 0; i < n; i++) {
        const z = BACK + 0.1 + rnd(x * 5 + i, y * 3) * (FRONT - BACK - 0.7), h = 0.1 + rnd(i, x + y) * 0.2;
        blades.push([x + rnd(i * 7, x), top, z, 0.05, h, 0.05, GREENS[Math.floor(rnd(i, x * 3) * 4)], rnd(i, 2) * 3]);
      }
    }
    function hang(x) {
      for (let i = 0; i < 8; i++) {
        const a = rnd(x * 9 + i, 2), l = 0.1 + a * a * 0.75;
        fringe.push([x + (i + 0.5) / 8, -1 - l / 2, FRONT - 0.05 - rnd(x, i) * 0.6, 0.11, l, 0.1, ["#3f9a43", "#358a3d", "#4fae45"][i % 3]]);
      }
    }
    const boxGeo = new T.BoxGeometry(1, 1, 1), bladeGeo = new T.BoxGeometry(1, 1, 1); bladeGeo.translate(0, 0.5, 0);
    const wind = { value: 0 };
    const sway = (m) => { m.onBeforeCompile = (s) => { s.uniforms.uT = wind; s.vertexShader = "uniform float uT;\n" + s.vertexShader.replace("#include <begin_vertex>",
      "#include <begin_vertex>\n transformed.x += sin(uT * 1.8 + instanceMatrix[3].x * 1.1 + instanceMatrix[3].z) * position.y * 1.1;"); }; return m; };
    scene.add(mesh(boxes(grassCaps), lit(), false, true));
    scene.add(instances(boxGeo, new T.MeshLambertMaterial(), fringe, true));
    scene.add(instances(bladeGeo, sway(new T.MeshLambertMaterial()), blades, true));

    /* flowers */
    (function flowers() {
      const stems = [], heads = [], petals = ["#ffffff", "#ffd1e8", "#fff0a3"], garden = level.zones.particle_garden;
      const put = (x, y, z, c, h) => { stems.push([x, y, z, 0.04, h, 0.04, "#3b8f3c"]); heads.push([x, y + h, z, 0.17, 0.1, 0.17, c], [x, y + h + 0.05, z, 0.07, 0.1, 0.07, "#f2a71b"]); };
      for (let y = 8; y < level.h; y++) for (let x = 1; x < level.w - 1; x++) {
        if (!solid(x, y) || solid(x, y - 1) || inRoom(x, y - 1)) continue;
        const inG = garden && x >= garden[0] && x <= garden[2] && y === garden[3] + 1, n = inG ? (light ? 8 : 16) : rnd(x, y * 3) > 0.62 ? 2 : 0;
        for (let i = 0; i < n; i++) put(x + rnd(x + i, 4), -y, BACK + 0.3 + rnd(i * 3, x) * 2.5, petals[(x + i) % 3], 0.22 + rnd(x, i) * 0.24);
      }
      scene.add(instances(bladeGeo, new T.MeshLambertMaterial(), stems), instances(bladeGeo, new T.MeshLambertMaterial(), heads));
    })();

    /* ---------- scenery behind the level: hills, trees, clouds, sky ---------- */
    const clouds = new T.Group();
    (function scenery() {
      const step = light ? 2 : 1, ground = [], trunks = [], leaves = [];
      const hill = (x, z) => {
        const t = clamp((-z - 5) / 26, 0, 1), far = clamp((-z - 26) / 20, 0, 1);
        const h = t * (3.2 + 2.6 * Math.sin(x / 7.3 + z / 11) + 1.6 * Math.sin(x / 3.1 - z / 6)) + far * (3 + 3.4 * Math.sin(x / 10.5 + 2));
        return -12.1 + Math.round(Math.max(0, h) * 2) / 2;
      };
      for (let z = BACK - 0.05 - step / 2; z > -52; z -= step) for (let x = -34; x < level.w + 34; x += step) {
        if (Math.abs(x - level.w / 2) > level.w / 2 + 4 - z * 0.7) continue;
        const top = hill(x, z), n = rnd(x, z);
        ground.push([x, (top - 12.2) / 2, z, step, top + 12.2, step, n > 0.8 ? "#86c582" : n > 0.4 ? "#7dbd7c" : "#76b677"]);
        if (z < -14 && z > -46 && rnd(x * 1.7, z * 2.3) > (light ? 0.89 : 0.95)) {
          const s = 0.9 + rnd(z, x) * 0.7, c = ["#5a9f76", "#66a978", "#549575"][Math.floor(n * 3)];
          trunks.push([x, top + 0.4 * s, z, 0.28 * s, 0.9 * s, 0.28 * s, "#8a5c3c"]);
          leaves.push([x, top + 1.25 * s, z, 1.7 * s, 0.95 * s, 1.7 * s, c], [x, top + 2.05 * s, z, 1.15 * s, 0.8 * s, 1.15 * s, c], [x, top + 2.65 * s, z, 0.6 * s, 0.6 * s, 0.6 * s, c]);
        }
      }
      const M = () => new T.MeshLambertMaterial();
      scene.add(instances(boxGeo, M(), ground, true), instances(boxGeo, M(), trunks), instances(boxGeo, M(), leaves));
      const puffs = [], white = "#ffffff";
      for (let i = 0; i < (light ? 9 : 15); i++) {
        const x = i * 9.5 + rnd(i, 1) * 5, y = 0.5 + rnd(i, 2) * 8, z = -46 - rnd(i, 3) * 14, s = 1 + rnd(i, 4) * 0.8;
        puffs.push([x, y, z, 6.2 * s, 1 * s, 2.4 * s, white], [x - 0.6 * s, y + 0.9 * s, z, 3.8 * s, 1 * s, 2 * s, white], [x + 0.5 * s, y + 1.6 * s, z, 1.8 * s, 0.8 * s, 1.4 * s, white]);
      }
      const cm = new T.MeshLambertMaterial({ emissive: "#9fb9cc", emissiveIntensity: 0.55, fog: false });
      const a = instances(boxGeo, cm, puffs), b = instances(boxGeo, cm, puffs); b.position.x = 142.5;
      clouds.add(a, b); scene.add(clouds);
      const sky = new T.Mesh(new T.PlaneGeometry(2, 2), new T.ShaderMaterial({
        depthWrite: false, depthTest: false, toneMapped: false,
        vertexShader: "varying vec2 p; void main() { p = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 1.0, 1.0); }",
        fragmentShader: `varying vec2 p; void main() {
          vec3 c = mix(vec3(1.0, 0.93, 0.80), vec3(0.66, 0.87, 0.97), smoothstep(0.38, 0.66, p.y));
          c = mix(c, vec3(0.27, 0.62, 0.92), smoothstep(0.55, 1.05, p.y));
          float d = distance(p, vec2(0.80, 0.74));
          c = mix(c, vec3(1.0, 0.95, 0.80), clamp(0.55 * exp(-d * 4.5) + 0.75 * exp(-d * 20.0), 0.0, 1.0));
          gl_FragColor = vec4(c, 1.0);
        }` }));
      sky.renderOrder = -10; sky.frustumCulled = false; scene.add(sky);
    })();

    /* ---------- things in the level ---------- */
    const px = 1 / 16, things = [], INK = "#2a1a14";
    const thing = (x, y, c, obj, tick) => { scene.add(obj); things.push({ x, y, c, obj, tick }); };
    const gold = onTop(lit({ emissive: "#ffd000", emissiveIntensity: 0.55 }));
    const coinGeo = (() => {
      const l = [], W = [4, 8, 10, 10, 10, 10, 10, 10, 8, 4];
      W.forEach((w, i) => { l.push([0, (4.5 - i) * px, 0, w * px, px, 3 * px, "#e39a14"]); if (w > 4) l.push([0, (4.5 - i) * px, 0, (w - 2) * px, px, 3.6 * px, "#ffcf33"]); });
      l.push([-1.6 * px, 0, 0, px, 5 * px, 4.2 * px, "#fff0a3"]);
      return boxes(l);
    })();
    const coinRim = boxes([[0, 0, 0, 0.74, 0.5, 0.13, "#000"], [0, 0, 0, 0.62, 0.62, 0.13, "#000"], [0, 0, 0, 0.36, 0.74, 0.13, "#000"]]);
    const keyGeo = boxes([[-3, 0.5, 0, 6, 1.6, 2.6, "#ffcf33"], [-3, -4, 0, 6, 1.6, 2.6, "#ffcf33"], [-5.4, -1.8, 0, 1.6, 6, 2.6, "#ffdf6a"], [-0.8, -1.8, 0, 1.6, 6, 2.6, "#ffcf33"],
      [3.4, -1.8, 0, 7.6, 2, 2.2, "#ffcf33"], [4, -3.6, 0, 1.4, 2.4, 2.2, "#e39a14"], [6.5, -3.6, 0, 1.4, 2.4, 2.2, "#e39a14"]].map((b) => b.map((v, i) => (i < 6 ? v * px : v))));
    const keyRim = boxes([[-3, -1.8, -1.8, 8, 8.4, 0.5, INK], [3.6, -1.8, -1.8, 9.2, 3.6, 0.5, INK], [5.2, -3.6, -1.8, 5.4, 4, 0.5, INK]].map((b) => b.map((v, i) => (i < 6 ? v * px : v))));
    const inkMat = onTop(new T.MeshBasicMaterial({ color: "#2a1a14", side: T.BackSide }));
    for (let y = 0; y < level.h; y++) for (let x = 0; x < level.w; x++) {
      const c = level.rows[y][x], g = new T.Group(); g.position.set(x + 0.5, -y - 0.5, 0);
      if (c === "C" || c === "X") { // the coin that does not count looks like every other coin
        const m = mesh(coinGeo, gold, true), k = glow("#ffc04a", 1.7, 0.42);
        g.add(m, k); k.position.z = -0.4; m.add(new T.Mesh(coinRim, inkMat));
        thing(x, y, c, g, (t) => { m.rotation.y = t * 2.6 + x; m.position.y = Math.sin(t * 3 + x) * 0.06; });
      } else if (c === "K") {
        const m = mesh(keyGeo, gold, true), k = glow("#ffd76a", 2.7, 0.6); m.scale.setScalar(1.3); k.position.z = -0.4; m.add(new T.Mesh(keyRim, onTop(new T.MeshBasicMaterial({ vertexColors: true })))); g.add(m, k);
        thing(x, y, c, g, (t) => { m.rotation.y = Math.sin(t * 1.6) * 0.45; m.position.y = 0.1 + Math.sin(t * 3) * 0.09; k.material.opacity = 0.5 + Math.sin(t * 3) * 0.12; });
      } else if (c === "D") {
        const l = [[0, 0, -0.35, 1, 1, 1.1, "#7d4a1a"], [-0.24, 0, 0.21, 0.42, 1, 0.06, "#b9783a"], [0.24, 0, 0.21, 0.42, 1, 0.06, "#ad6c30"]];
        if (at(x, y - 1) !== "D") l.push([0, 0.42, 0.25, 1, 0.16, 0.1, "#5a6478"]);
        else if (at(x, y + 1) !== "D") l.push([0, -0.42, 0.25, 1, 0.16, 0.1, "#5a6478"]);
        else l.push([0, 0, 0.27, 0.42, 0.42, 0.1, "#ffcf33"], [0, 0.04, 0.33, 0.12, 0.12, 0.04, "#2a1a14"], [0, -0.07, 0.33, 0.06, 0.14, 0.04, "#2a1a14"]);
        g.add(mesh(boxes(l), lit(), true, true)); thing(x, y, c, g);
      } else if (c === "R") {
        g.add(mesh(boxes([[-0.19, 0.1, 0, 0.1, 1.2, 0.1, "#e9e2d0"], [-0.19, 0.74, 0, 0.16, 0.12, 0.16, "#ffcf33"]]), lit(), true));
        const strips = [0, 1, 2, 3].map((i) => { const s = mesh(boxes([[0, 0, 0, 0.17, 0.42, 0.05, i % 2 ? "#3472dd" : "#4a8af0"]]), lit(), true); s.position.set(-0.06 + i * 0.165, 0.45, 0); g.add(s); return s; });
        thing(x, y, c, g, (t) => strips.forEach((s, i) => { s.position.z = Math.sin(t * 4 - i * 0.9) * 0.045 * (i + 1); s.position.y = 0.45 + Math.sin(t * 4 - i * 0.9) * 0.015 * i; }));
      } else if (c === "E") {
        g.add(mesh(boxes([[-0.44, 0.19, 0, 0.13, 1.38, 0.4, "#1d7a45"], [0.44, 0.19, 0, 0.13, 1.38, 0.4, "#1d7a45"], [0, 0.88, 0, 1.01, 0.14, 0.4, "#1d7a45"]]), lit(), true));
        const m = new T.Mesh(new T.PlaneGeometry(0.76, 1.32), new T.ShaderMaterial({ uniforms: { uT: wind }, toneMapped: false,
          vertexShader: "varying vec2 p; void main() { p = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
          fragmentShader: "uniform float uT; varying vec2 p; void main() { vec2 q = floor(p * vec2(10.0, 17.0)) / vec2(10.0, 17.0); float w = sin(q.x * 9.0 + sin(q.y * 7.0 + uT * 2.0) * 1.6 + uT * 3.0); gl_FragColor = vec4(mix(vec3(0.10, 0.70, 0.42), vec3(0.78, 1.0, 0.88), smoothstep(0.1, 1.0, w)), 1.0); }" }));
        m.position.y = 0.16; const k = glow("#3fe08a", 3.4, 0.5); k.position.set(0, 0.2, 0.25); g.add(m, k);
        thing(x, y, c, g);
      }
    }

    // the lift
    const lift = new T.Group();
    lift.add(mesh(boxes([[0, -0.19, 0, 3, 0.38, 1.5, "#66718a"], [0, -0.05, 0, 3.04, 0.12, 1.56, "#a9b6cf"], [-1.3, -0.24, 0.76, 0.14, 0.14, 0.06, "#2a1a14"], [1.3, -0.24, 0.76, 0.14, 0.14, 0.06, "#2a1a14"], [0, -0.24, 0.76, 1.7, 0.08, 0.05, "#ffcf33"]]),
      onTop(lit()), true));
    lift.visible = false; scene.add(lift);

    // Bug 9: unlit magenta and black squares, the way an engine draws a missing texture.
    const enemy = (() => {
      const l = [], n = 4, s = 14 * px / n;
      for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) for (let k = 0; k < n; k++) l.push([(i - 1.5) * s, (j - 1.5) * s, (k - 1.5) * s, s, s, s, (i + (n - 1 - j) + (n - 1 - k)) % 2 ? "#000000" : "#ff00dc"]);
      return mesh(boxes(l), onTop(new T.MeshBasicMaterial({ vertexColors: true, toneMapped: false })), true);
    })();
    enemy.visible = false; scene.add(enemy);

    // the tester: the pixel robot, as blocks
    const hero = new T.Group(), body = new T.Group(), RED = "#ff4a4a", DARK = "#a81f2d";
    const B = (l) => boxes(l.map((b) => b.map((v, i) => (i < 6 ? v * px : v))));
    const heroMat = onTop(lit({ emissive: "#ff3030", emissiveIntensity: 0.22 }));
    body.add(mesh(B([[0, 3.5, 0, 11, 1, 7, RED], [0, 0, 0, 13, 6, 9, RED], [0, -3.5, 0, 13, 1, 9, DARK], [0, -4.5, 0, 12.4, 1, 8, DARK], [0, 4.6, 0, 1, 1.4, 1, RED], [-6.7, -0.5, 0, 0.8, 3, 4, DARK], [6.7, -0.5, 0, 0.8, 3, 4, DARK]]), heroMat, true));
    const lens = new T.Mesh(B([[0, 0.4, 4.6, 11, 5.8, 0.8, INK], [0, 0.4, 4.8, 10.2, 5, 0.8, "#eef8ff"]]), onTop(new T.MeshBasicMaterial({ vertexColors: true, toneMapped: false })));
    const eyes = new T.Mesh(B([[-2.5, 0, 5.4, 2.3, 2.8, 0.5, INK], [2.5, 0, 5.4, 2.3, 2.8, 0.5, INK], [-2.1, 0.5, 5.7, 0.7, 0.7, 0.2, "#ffffff"], [2.9, 0.5, 5.7, 0.7, 0.7, 0.2, "#ffffff"]]), onTop(new T.MeshBasicMaterial({ vertexColors: true, toneMapped: false })));
    const bulb = new T.Mesh(B([[0, 5.9, 0, 1.6, 1.6, 1.6, "#ffcf33"]]), onTop(new T.MeshBasicMaterial({ vertexColors: true, toneMapped: false })));
    const rim = new T.Mesh(B([[0, 0, 0, 14.1, 9.4, 9.2, INK]]), inkMat); rim.position.y = -0.5 * px;
    body.add(lens, eyes, bulb, rim);
    const legs = [-3.5, 3.5].map((x) => { const l = new T.Group(), m = mesh(B([[0, -1.6, 0, 3, 3.2, 4, INK], [0, -2.7, 0.8, 3.2, 1, 5, "#4a332a"]]), onTop(lit()), true); l.add(m); l.position.set(x * px, -3.3 * px, 0); hero.add(l); return l; });
    hero.add(body); scene.add(hero);
    const blob = new T.Mesh(new T.PlaneGeometry(1, 1), new T.MeshBasicMaterial({ map: glowTex, color: "#000", transparent: true, opacity: 0.5, depthWrite: false, fog: false }));
    blob.rotation.x = -Math.PI / 2; scene.add(blob);

    // petals in the garden: a few normally, a storm while bug 8 is on
    const garden = level.zones.particle_garden, PETALS = light ? 200 : 460, FEW = light ? 18 : 40;
    const petal = instances(boxGeo, new T.MeshBasicMaterial({ fog: false }), Array.from({ length: PETALS }, (_, i) => [0, 0, 0, 1, 1, 1, ["#ffffff", "#fff0a3", "#ffd1e8"][i % 3]]));
    scene.add(petal);
    // the burst when a bug is found, and the cut between two replays
    const checks = (n) => { const m = instances(boxGeo, onTop(new T.MeshBasicMaterial({ toneMapped: false })), Array.from({ length: n }, (_, i) => [0, 0, 0, 1, 1, 1, i % 2 ? "#000000" : "#ff00dc"])); m.count = 0; scene.add(m); return m; };
    const shards = checks(28), cut = checks(400);

    const M4 = new T.Matrix4(), Q = new T.Quaternion(), E3 = new T.Euler(), P = new T.Vector3(), S = new T.Vector3();
    const place = (m, i, x, y, z, s, r) => m.setMatrixAt(i, M4.compose(P.set(x, y, z), Q.setFromEuler(E3.set(r * 0.7, r, 0)), S.set(s, s, s)));
    let W = 1, H = 1, cam = null, turn = 0.4, squash = 0, wasAir = false, stepAt = 0;

    function resize(w, h, dpr) {
      W = w; H = h; renderer.setPixelRatio(Math.min(dpr, light ? 1.5 : 2)); renderer.setSize(w, h, false);
    }

    /** v: { g, alpha, clock, dt, playing, burst, wipe, shake, coarse, jump } */
    function render(v) {
      const { g, clock: t, dt } = v, x = g.px + (g.x - g.px) * v.alpha, y = g.py + (g.y - g.py) * v.alpha;
      wind.value = t;
      // the view: same part of the level as the pixel version shows
      const tile = v.playing ? Math.min(H / level.h, W / 12) : H / level.h, vw = W / tile, vh = H / tile;
      const spare = Math.max(0, vh - level.h), lift0 = v.playing && v.coarse ? Math.max(0, spare - 150 / tile) : 0; // on phones, keep the level above the buttons
      const max = level.w - vw, want = max < 0 ? max / 2 : clamp(x - vw * (v.playing ? 0.42 : W > 860 ? 0.6 : 0.5), 0, max);
      cam = cam === null || v.jump ? want : cam + (want - cam) * (1 - Math.pow(0.86, dt * 60));
      const cx = cam + (v.shake > 0 ? (Math.random() - 0.5) * 0.35 : 0), top = lift0, D = 26 * Math.max(1, vh / 17), near = 1, k = near / D, eyeX = cx + vw / 2, eyeY = -4;
      camera.position.set(eyeX, eyeY, D);
      camera.projectionMatrix.makePerspective(-vw / 2 * k, vw / 2 * k, (top - eyeY) * k, (top - vh - eyeY) * k, near, 220);
      camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
      scene.fog.near = D + 1; scene.fog.far = D + 50;
      const sx = Math.round(eyeX * 4) / 4; // move in small steps so shadow edges do not crawl
      sun.target.position.set(sx, -8, -1); sun.position.copy(sun.target.position).add(SUN);
      clouds.position.x = -60 - ((t * 0.35) % 142.5);

      for (const o of things) { o.obj.visible = g.grid[o.y][o.x] === o.c; if (o.tick && o.obj.visible) o.tick(t); }
      if ((lift.visible = !!g.platform)) lift.position.set(g.platform.x + g.platform.w / 2, -g.platform.y, 0);
      if ((enemy.visible = !!g.enemy)) enemy.position.set(g.enemy.x + 7 * px, -g.enemy.y - 7 * px, 0);

      // the tester
      const air = !g.ground && Math.abs(g.vy) > 1, run = Math.abs(g.x - g.px) > 0.001;
      if (wasAir && !air) squash = 1; wasAir = air; squash = Math.max(0, squash - dt * 6);
      turn += ((g.face < 0 ? -0.34 : 0.34) - turn) * (1 - Math.pow(0.75, dt * 60));
      hero.position.set(x + PW / 2, -y - PH + 6.6 * px, 0); hero.rotation.y = turn;
      if (run && !air) stepAt += dt * 17;
      const st = air ? clamp(-g.vy / 90, -0.12, 0.16) : -squash * 0.14;
      body.scale.set(1 - st * 0.6, 1 + st, 1); body.position.y = 1.4 * px + (run && !air ? Math.abs(Math.sin(stepAt)) * 0.045 : Math.sin(t * 2.4) * 0.008);
      legs.forEach((l, i) => { l.rotation.x = air ? 0.7 : run ? Math.sin(stepAt + i * Math.PI) * 0.8 : 0; });
      const blink = t % 3.7 < 0.11 ? 0.15 : 1; eyes.scale.y = blink; eyes.position.y = (air ? 1.2 * px : 0);
      // soft shadow on whatever is under the feet
      let fy = Math.floor(y + PH + 0.01); const mx = Math.floor(x + PW / 2);
      while (fy < level.h && !solid(mx, fy)) fy++;
      let floor = fy; const p = g.platform;
      if (p && x + PW > p.x && x < p.x + p.w && p.y >= y + PH - 0.1) floor = Math.min(floor, p.y);
      const gap = floor - y - PH; blob.visible = floor < level.h && !inRoom(mx, fy - 1);
      blob.position.set(x + PW / 2, -floor + 0.03, 0); const bs = clamp(1.25 - gap * 0.09, 0.5, 1.25); blob.scale.set(bs, bs * 0.8, 1); blob.material.opacity = clamp(0.6 - gap * 0.07, 0.12, 0.6);

      const n = g.lagging && g.lagging() ? PETALS : garden ? FEW : 0; petal.count = n;
      if (garden) for (let i = 0; i < n; i++) {
        const w = garden[2] - garden[0] + 1, hh = garden[3] - garden[1] + 1.4, a = rnd(i, 1), b = rnd(i, 2), f = (b * hh + t * (0.35 + (i % 5) * 0.12)) % hh;
        place(petal, i, garden[0] + a * w + Math.sin(t * 1.3 + i) * 0.18, -garden[3] - 1 + f, 0.5 - rnd(i, 3) * 2.8, 0.05 + (i % 3) * 0.025, t * 2 + i);
      }
      petal.instanceMatrix.needsUpdate = true;

      shards.count = v.burst ? 28 : 0;
      if (v.burst) {
        const q = v.burst.t / 0.6;
        for (let i = 0; i < 28; i++) { const a = i * 2.4, d = 0.5 + q * (1.4 + (i * 7 % 26) / 14); place(shards, i, v.burst.x + Math.cos(a) * d, -v.burst.y - Math.sin(a) * d + 0.3 * q, 0.6, Math.max(0.02, (1 - q) * 0.52), q * 5 + i); }
        shards.instanceMatrix.needsUpdate = true;
      }
      let c = 0;
      if (v.wipe > 0) {
        for (let i = 0; i * 2 < vw + 2; i++) for (let j = 0; j * 2 < vh + 2; j++) if (Math.abs(Math.sin(i * 12.9 + j * 78.2) * 43758.5 % 1) < v.wipe * 3) {
          const want2 = (i + j) % 2; if (c % 2 !== want2) { if (c < 400) place(cut, c++, 0, -999, 0, 0.01, 0); }
          if (c < 400) place(cut, c++, cx + i * 2 + 1, top - j * 2 - 1, 0, 2, 0);
        }
        cut.instanceMatrix.needsUpdate = true;
      }
      cut.count = c;
      renderer.render(scene, camera);
    }
    function dispose() { scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) { ["map", "normalMap"].forEach((k) => o.material[k] && o.material[k].dispose()); o.material.dispose(); } }); renderer.dispose(); }
    return { render, resize, dispose, light, info: renderer.info };
  }

  root.Scene3D = { create };
})(window);
