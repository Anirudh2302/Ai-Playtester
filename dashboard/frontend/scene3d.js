/* The 3D look of the hero game: an overgrown garden at night, just after rain, drawn with three.js.
 *
 * Drawing only. The rules live in core.js and this file never changes a Game, it only reads one.
 * One tile is one unit: x to the right, y up, and tile row r has its top at y = -r. All play happens on the flat plane z = 0.
 * Plants, stones and soil are InstancedMesh, placed from one fixed seed, so the garden is the same on every visit.
 * Shapes are made in code. Surfaces use 1K CC0 texture sets from Poly Haven (textures/CREDITS.md): colour, normal, and
 * ambient occlusion, roughness and metalness packed in one picture. Only the enemy has none, because it must look broken.
 */
(function (root) {
  "use strict";
  const SEED = 20261229, PW = 0.8, PH = 0.9, TILT = 12 * Math.PI / 180, DIST = 31;
  const BACK = -4, FRONT = 0.6, X0 = -9, PATH = -13.12; // the garden bed runs from BACK to FRONT; the path lies one step lower, in front
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), TAU = Math.PI * 2;

  /** mulberry32: a small random generator that always gives the same numbers for the same seed. */
  function random(seed) {
    let a = seed >>> 0;
    const r = () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    r.in = (lo, hi) => lo + r() * (hi - lo);
    r.pick = (list) => list[Math.floor(r() * list.length)];
    return r;
  }

  function create(canvas, level, { light = false } = {}) {
    const T = root.THREE;
    if (!T) throw new Error("three.js is missing");
    const renderer = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.25;
    renderer.shadowMap.enabled = !light;
    renderer.shadowMap.type = T.PCFShadowMap;
    const scene = new T.Scene(), camera = new T.PerspectiveCamera(28, 1, 4, 160);
    scene.fog = new T.FogExp2("#1b3350", 0.0125);
    const col = (c) => new T.Color(c), V = (x, y, z) => new T.Vector3(x, y, z);

    const at = (x, y) => (x < 0 || x >= level.w || y < 0 ? "#" : level.rows[Math.min(y, level.h - 1)][x]);
    const solid = (x, y) => { const c = at(x, y); return c === "#" || c === "W"; };
    const room = level.zones.sealed_room, garden = level.zones.particle_garden;
    const inRoom = (x, y) => !!room && x >= room[0] && x <= room[2] && y >= room[1] && y <= room[3];
    const hut = (x, y) => !!room && x >= room[0] - 1 && x <= room[2] + 1 && y >= room[1] - 1 && y <= room[3] && solid(x, y);
    const pitAt = (x) => x >= 0 && x < level.w && !solid(x, level.h - 1);

    /* ---------- shapes ---------- */
    /** Joins shapes into one mesh: [geometry, colour, [x, y, z], [rx, ry, rz], [sx, sy, sz]]. */
    function join(parts) {
      const pos = [], nor = [], colr = [], m = new T.Matrix4(), q = new T.Quaternion();
      for (const [g0, c, p = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]] of parts) {
        const g = g0.index ? g0.toNonIndexed() : g0.clone(), k = c === null ? null : col(c);
        g.applyMatrix4(m.compose(V(...p), q.setFromEuler(new T.Euler(...r)), V(...s)));
        const a = g.attributes;
        for (let i = 0; i < a.position.count; i++) {
          pos.push(a.position.getX(i), a.position.getY(i), a.position.getZ(i)); nor.push(a.normal.getX(i), a.normal.getY(i), a.normal.getZ(i));
          if (k) colr.push(k.r, k.g, k.b); else colr.push(a.color.getX(i), a.color.getY(i), a.color.getZ(i));
        }
      }
      return raw(pos, nor, colr);
    }
    /** Lays a texture on a shape from its three sides, one texture unit per tile. */
    function boxUv(g) {
      const p = g.attributes.position, u = new Float32Array(p.count * 2), a = V(), b = V(), c = V();
      for (let i = 0; i < p.count; i += 3) {
        a.fromBufferAttribute(p, i); b.fromBufferAttribute(p, i + 1).sub(a); c.fromBufferAttribute(p, i + 2).sub(a); b.cross(c);
        const x = Math.abs(b.x), y = Math.abs(b.y), z = Math.abs(b.z), [s, t] = x > y && x > z ? ["z", "y"] : y > z ? ["x", "z"] : ["x", "y"];
        for (let k = i; k < i + 3; k++) { a.fromBufferAttribute(p, k); u[k * 2] = a[s]; u[k * 2 + 1] = a[t]; }
      }
      g.setAttribute("uv", new T.BufferAttribute(u, 2)); return g;
    }
    function raw(pos, nor, colr) {
      const g = new T.BufferGeometry();
      [["position", pos], ["normal", nor], ["color", colr]].forEach(([n, a]) => g.setAttribute(n, new T.BufferAttribute(new Float32Array(a), 3)));
      return boxUv(g);
    }
    /** A box with soft edges. Its uv covers one unit per tile, so textures keep their size on long boxes. */
    function rbox(w, h, d, r = 0.06, seg = 3) {
      const g = new T.BoxGeometry(w, h, d, seg, seg, seg), p = g.attributes.position, n = g.attributes.normal, u = g.attributes.uv, v = V(), c = V();
      const half = [w / 2, h / 2, d / 2];
      for (let i = 0; i < p.count; i++) {
        const nx = Math.abs(n.getX(i)) > 0.5, ny = Math.abs(n.getY(i)) > 0.5;
        u.setXY(i, u.getX(i) * (nx ? d : w), u.getY(i) * (ny ? d : h));
        v.fromBufferAttribute(p, i);
        // move the inner rings out to where the rounding starts, so the flat part stays flat
        ["x", "y", "z"].forEach((k, j) => { const f = v[k] / half[j]; if (Math.abs(f) < 0.99 && Math.abs(f) > 0.01) v[k] = Math.sign(f) * (half[j] - r); c[k] = clamp(v[k], -half[j] + r, half[j] - r); });
        v.sub(c); if (v.lengthSq() > 1e-9) { v.normalize(); n.setXYZ(i, v.x, v.y, v.z); v.multiplyScalar(r); }
        v.add(c); p.setXYZ(i, v.x, v.y, v.z);
      }
      return g;
    }
    function rock(rng, detail = 1, rough = 0.28) {
      const g = new T.IcosahedronGeometry(0.5, detail), p = g.attributes.position, seen = {}, v = V();
      for (let i = 0; i < p.count; i++) {
        v.fromBufferAttribute(p, i); const k = [v.x, v.y, v.z].map((a) => a.toFixed(3)).join();
        const f = (seen[k] = seen[k] || 1 - rng() * rough); p.setXYZ(i, v.x * f, v.y * f, v.z * f);
      }
      return boxUv(smooth(g));
    }
    /** Averages the normals of points that share a place, so stones look rounded instead of faceted. */
    function smooth(g) {
      g.computeVertexNormals(); const p = g.attributes.position, n = g.attributes.normal, sum = {}, key = (i) => `${p.getX(i).toFixed(3)},${p.getY(i).toFixed(3)},${p.getZ(i).toFixed(3)}`, v = V();
      for (let i = 0; i < p.count; i++) (sum[key(i)] = sum[key(i)] || V()).add(v.fromBufferAttribute(n, i));
      for (let i = 0; i < p.count; i++) { v.copy(sum[key(i)]).normalize(); n.setXYZ(i, v.x, v.y, v.z); }
      return g;
    }
    /** A flat leaf or blade that bends over, as a strip of quads. */
    function leaf(w, h, bend, segs, base = "#fff", tip = "#fff", shape = (t) => 1 - t) {
      const pos = [], nor = [], colr = [], a = col(base), b = col(tip), at2 = (t) => [w * shape(t) / 2, h * Math.sin(t * bend) / bend, h * (1 - Math.cos(t * bend)) / bend];
      for (let i = 0; i < segs; i++) {
        const p = [i / segs, (i + 1) / segs].map((t) => ({ t, q: at2(t), c: a.clone().lerp(b, t) }));
        const put = (s, k) => { pos.push(s * p[k].q[0], p[k].q[1], p[k].q[2]); nor.push(s * 0.35, 0.75, 0.55); colr.push(p[k].c.r, p[k].c.g, p[k].c.b); };
        put(-1, 0); put(1, 0); put(1, 1); if (i < segs - 1) { put(-1, 0); put(1, 1); put(-1, 1); }
      }
      return raw(pos, nor, colr);
    }

    /* ---------- textures ---------- */
    const SETS = root.TEXTURES || {}, SIZE = light ? 512 : 1024, loaded = {}, waiting = [];
    /** One picture of a set: "col", "nor" or "arm". Phones get it at half size, which is a quarter of the memory. */
    function picture(slot, kind) {
      if (loaded[slot + kind]) return loaded[slot + kind];
      const cv = document.createElement("canvas"), c = cv.getContext("2d"), t = new T.CanvasTexture(cv), set = SETS[slot] || {};
      cv.width = cv.height = 1; c.fillStyle = kind === "nor" ? "#8080ff" : kind === "arm" ? "#ff9000" : "#808080"; c.fillRect(0, 0, 1, 1);
      t.wrapS = t.wrapT = T.RepeatWrapping; t.minFilter = T.LinearMipmapLinearFilter; t.anisotropy = light || slot === "leaf" ? 1 : 4; if (kind === "col") t.colorSpace = T.SRGBColorSpace;
      if (set[kind]) {
        const im = new Image(); im.src = set[kind];
        waiting.push(im.decode().then(() => { cv.width = cv.height = SIZE; c.drawImage(im, 0, 0, SIZE, SIZE); t.needsUpdate = true; }).catch(() => {}));
      }
      return (loaded[slot + kind] = t);
    }
    /** The maps of a set, for a material. `tint` takes the set's own average colour out, so that the given colour comes out as asked. */
    const pbr = (slot, { tint, tone, metal = 0, ...o } = {}) => {
      const arm = picture(slot, "arm"), out = { map: picture(slot, "col"), normalMap: picture(slot, "nor"), aoMap: arm, roughnessMap: arm, roughness: 1, metalness: metal, ...o };
      if (metal && slot === "iron") out.metalnessMap = arm; // rust is not metal; the other metals are metal all over
      if (tone) out.color = new T.Color(...tone); // a warmer or brighter version of the picture
      if (tint && ["leaf", "steel", "paint"].includes(slot)) { // green moss, blue and green paint: only the light and dark of these are used, not their colour
        const m = new T.Color().setRGB(...((SETS[slot] || {}).mean || [0.5, 0.5, 0.5]), T.SRGBColorSpace), k = 3 / (m.r + m.g + m.b);
        out.color = col(tint).multiplyScalar(k); out.grey = true;
      } else if (tint) { const m = new T.Color().setRGB(...((SETS[slot] || {}).mean || [0.5, 0.5, 0.5]), T.SRGBColorSpace), k = col(tint); out.color = new T.Color(k.r / m.r, k.g / m.g, k.b / m.b); }
      return out;
    };

    /* ---------- materials ---------- */
    const wind = { value: 0 };
    /** `bump` is the strength of the normal map. Phones use a cheaper light model for the scenery, and the full one for the things in play. */
    const surface = ({ bump = 1, full = !light, grey, ...o }) => {
      if (!full) ["roughness", "metalness", "roughnessMap", "metalnessMap", "envMapIntensity"].forEach((k) => delete o[k]);
      const m = full ? new T.MeshStandardMaterial({ metalness: 0, ...o }) : new T.MeshLambertMaterial(o);
      m.normalScale.set(bump, bump);
      return grey ? patch(m, (s) => { s.fragmentShader = s.fragmentShader.replace("#include <map_fragment>", "diffuseColor.rgb *= dot(texture2D(map, vMapUv).rgb, vec3(0.3333));\n//map_done"); }) : m;
    };
    /** Adds shader code to a material. A material can be patched more than once. */
    const patch = (m, fn, key = "") => {
      const all = (m.userData.patches = m.userData.patches || []); all.push([fn, key]);
      m.onBeforeCompile = (s) => all.forEach(([f]) => f(s)); m.customProgramCacheKey = () => all.map(([f, k]) => f.toString() + k).join("|"); return m;
    };
    const after = (code, chunk, more) => code.replace(chunk === "map_fragment" ? /#include <map_fragment>|\/\/map_done/ : `#include <${chunk}>`, (at) => `${at}\n${more}`);
    /** Sets how large the texture is on a surface. Every instance shows another part of it, so no two blocks or leaves look the same. */
    const skin = (m, scale) => patch(m, (s) => {
      s.vertexShader = after(s.vertexShader, "uv_vertex", `
        vec2 skinUv = uv;
        #ifdef USE_INSTANCING
          skinUv = uv * vec2(length(instanceMatrix[0].xyz), length(instanceMatrix[1].xyz)) + fract(instanceMatrix[3].xy * vec2(1.37, 2.61) + instanceMatrix[3].z * 0.73) / ${scale.toFixed(3)};
        #endif
        skinUv *= ${scale.toFixed(3)};
        #ifdef USE_MAP
          vMapUv = skinUv;
        #endif
        #ifdef USE_NORMALMAP
          vNormalMapUv = skinUv;
        #endif
        #ifdef USE_AOMAP
          vAoMapUv = skinUv;
        #endif
        #ifdef USE_ROUGHNESSMAP
          vRoughnessMapUv = skinUv;
        #endif
        #ifdef USE_METALNESSMAP
          vMetalnessMapUv = skinUv;
        #endif
        #ifdef USE_EMISSIVEMAP
          vEmissiveMapUv = skinUv;
        #endif`);
    }, scale);
    const NOISE = `
      float gh(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float gn(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(gh(i), gh(i + vec2(1, 0)), f.x), mix(gh(i + vec2(0, 1)), gh(i + vec2(1, 1)), f.x), f.y); }
      float gf(vec2 p) { return gn(p) * 0.6 + gn(p * 2.7 + 3.0) * 0.28 + gn(p * 6.1 + 7.0) * 0.12; }`;
    /** Soil and stone: fades to black deep in the pit, shines where rain still stands, and can carry moss. */
    const ground = (o, scale = 0.5, { wet = 0.5, moss = 0 } = {}) => patch(skin(surface(o), scale), (s) => {
      s.vertexShader = "varying vec3 vWp; varying float vUp;\n" + after(s.vertexShader, "uv_vertex", `
        vec4 wq = vec4(position, 1.0); vec3 wn = normal;
        #ifdef USE_INSTANCING
          wq = instanceMatrix * wq; wn = mat3(instanceMatrix) * wn;
        #endif
        vWp = (modelMatrix * wq).xyz; vUp = normalize(mat3(modelMatrix) * wn).y;`);
      s.fragmentShader = `varying vec3 vWp; varying float vUp;${NOISE}\n` + after(after(after(s.fragmentShader, "map_fragment", `
        vec2 gp = vWp.xy + vWp.z * vec2(0.37, 0.61);
        float mossy = ${moss.toFixed(2)} * smoothstep(0.46, 0.66, gf(gp * 1.3 + 11.0) + vUp * 0.22);
        float grain = dot(diffuseColor.rgb, vec3(0.33));
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.62, 0.95, 0.28) * (0.02 + grain * 0.75), mossy);`), "roughnessmap_fragment", `
        roughnessFactor = mix(roughnessFactor, roughnessFactor * 0.3, ${wet.toFixed(2)} * (1.0 - mossy) * smoothstep(0.42, 0.7, gf(gp * 0.9)));`),
        "fog_fragment", "gl_FragColor.rgb *= smoothstep(-16.5, -12.9, vWp.y);");
    }, `${wet},${moss}`);
    /** Plants move in the wind; `position.y` is the distance from the root. */
    const plant = (o, amount, scale = 1.6) => patch(skin(surface({ side: T.DoubleSide, vertexColors: true, ...(light ? { map: picture("leaf", "col"), color: pbr("leaf", { tint: "#fff" }).color, grey: true } : pbr("leaf", { tint: "#fff", bump: 0.45 })), ...o }), scale), (s) => {
      s.uniforms.uT = wind; s.uniforms.uA = { value: amount };
      s.vertexShader = "uniform float uT, uA;\n" + after(s.vertexShader, "begin_vertex", `
        float gust = sin(uT * 1.4 + instanceMatrix[3].x * 0.7 + instanceMatrix[3].z * 0.9) + 0.5 * sin(uT * 3.1 + instanceMatrix[3].x * 2.3);
        transformed.x += gust * uA * position.y * abs(position.y);`);
      // leaves are lit from above on both sides, or half of them would turn black
      s.fragmentShader = after(s.fragmentShader, "normal_fragment_maps", "normal = normalize(normal * faceDirection + (viewMatrix * vec4(0.0, 1.1, 0.0, 0.0)).xyz);");
    });
    /** Painted metal: the paint is gone along the edges and in chips, down to bare steel with a thin dark ring. */
    const chipped = (m, amount) => patch(m, (s) => {
      s.vertexShader = "varying vec3 vOn, vOp;\n" + after(s.vertexShader, "begin_vertex", "vOn = normal; vOp = position;");
      s.fragmentShader = `varying vec3 vOn, vOp;${NOISE}\n` + after(after(after(s.fragmentShader, "map_fragment", `
        vec3 an = abs(normalize(vOn)); float edge = 1.0 - max(an.x, max(an.y, an.z));
        vec2 cp = (an.x > 0.7 ? vOp.zy : an.y > 0.7 ? vOp.xz : vOp.xy) * 6.5;
        float chip = gf(cp) + gf(cp * 3.1) * 0.35 + edge * 1.6 - ${(1.12 - amount).toFixed(3)}, bare = smoothstep(0.0, 0.03, chip), ring = smoothstep(-0.05, 0.0, chip) * (1.0 - bare);
        diffuseColor.rgb = mix(diffuseColor.rgb * (1.0 - ring * 0.6), vec3(0.86, 0.82, 0.78) * (0.7 + 0.5 * gn(cp * 5.0)), bare);`), "roughnessmap_fragment", "roughnessFactor = mix(roughnessFactor, 0.38, bare);"),
        "metalnessmap_fragment", "metalnessFactor = mix(0.0, 0.45, bare);");
      s.fragmentShader = after(s.fragmentShader, "emissivemap_fragment", "totalEmissiveRadiance = mix(totalEmissiveRadiance, vec3(0.10, 0.10, 0.11), bare);");
    }, amount);
    /** Things that matter for play are always drawn in front of the scenery, as in the pixel version. */
    const onTop = (m) => { m.fog = false; return patch(m, (s) => {
      s.vertexShader = s.vertexShader.replace("#include <project_vertex>", "#include <project_vertex>\n gl_Position.z = gl_Position.z * 0.5 - 0.5 * gl_Position.w;"); }); };
    const flat = (o) => new T.MeshBasicMaterial({ toneMapped: false, fog: false, ...o });
    const mesh = (geo, mat, cast, get) => { const m = new T.Mesh(geo, mat); m.castShadow = !!cast; m.receiveShadow = !!get; return m; };

    /** Instances from [x, y, z, sx, sy, sz, rx, ry, rz, colour], cut into strips along x so that strips out of view are skipped. */
    function scatter(geo, mat, list, { cast = false, get = !light, strip = 11 } = {}) {
      const bins = {}, M = new T.Matrix4(), q = new T.Quaternion(), e = new T.Euler();
      for (const v of list) (bins[Math.floor(v[0] / strip)] = bins[Math.floor(v[0] / strip)] || []).push(v);
      return Object.values(bins).map((b) => {
        const m = new T.InstancedMesh(geo, mat, b.length);
        b.forEach((v, i) => { m.setMatrixAt(i, M.compose(V(v[0], v[1], v[2]), q.setFromEuler(e.set(v[6], v[7], v[8])), V(v[3], v[4], v[5]))); m.setColorAt(i, col(v[9])); });
        m.castShadow = cast; m.receiveShadow = get; m.computeBoundingSphere(); scene.add(m); return m;
      });
    }
    const glowTex = (() => {
      const cv = document.createElement("canvas"); cv.width = cv.height = 128;
      const c = cv.getContext("2d"), g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
      [[0, 1], [0.12, 0.62], [0.35, 0.2], [0.65, 0.05], [1, 0]].forEach(([p, a]) => g.addColorStop(p, `rgba(255,255,255,${a})`));
      c.fillStyle = g; c.fillRect(0, 0, 128, 128); return new T.CanvasTexture(cv);
    })();
    function glow(color, size, opacity, add = true) {
      const s = new T.Sprite(new T.SpriteMaterial({ map: glowTex, color, opacity, ...(add && { blending: T.AdditiveBlending }), depthWrite: false, fog: false, toneMapped: false }));
      s.scale.set(size, size, 1); return s;
    }

    /* ---------- night sky and light ---------- */
    const SKY = `
      float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float n(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
      float fbm(vec2 p) { return n(p) * 0.55 + n(p * 2.1 + 3.0) * 0.28 + n(p * 4.3 + 7.0) * 0.17; }`;
    const skyMat = new T.ShaderMaterial({ depthWrite: false, depthTest: false, toneMapped: false, uniforms: { uT: wind, uR: { value: 1.6 } },
      vertexShader: "varying vec2 p; void main() { p = position.xy * 0.5 + 0.5; gl_Position = vec4(position.xy, 1.0, 1.0); }",
      fragmentShader: `varying vec2 p; uniform float uT, uR; ${SKY}
        void main() {
          vec3 c = mix(vec3(0.17, 0.31, 0.44), vec3(0.055, 0.12, 0.25), smoothstep(0.45, 0.78, p.y)); c = mix(c, vec3(0.02, 0.045, 0.12), smoothstep(0.75, 1.1, p.y));
          vec2 q = vec2(p.x * uR, p.y), m = q - vec2(0.80 * uR, 0.815); float d = length(m);
          vec2 g = floor(q * 90.0), f = fract(q * 90.0) - 0.5; float s = h(g);
          float cl = smoothstep(0.42, 0.78, fbm(vec2(q.x * 2.2 + uT * 0.006, q.y * 5.5)));
          c += vec3(0.75, 0.85, 1.0) * step(0.975, s) * smoothstep(0.16, 0.0, length(f)) * (0.55 + 0.45 * sin(uT * 2.0 + s * 900.0)) * smoothstep(0.5, 0.8, p.y) * (1.0 - cl);
          float disc = smoothstep(0.047, 0.044, d); vec3 face = vec3(0.97, 0.96, 0.88) * (0.80 + 0.22 * fbm(m * 42.0 + 5.0));
          c = mix(c, face, disc);
          c += vec3(0.55, 0.68, 0.95) * (0.32 * exp(-d * 6.0) + 0.34 * exp(-d * 24.0)) * (1.0 - disc);
          c = mix(c, mix(vec3(0.09, 0.16, 0.27), vec3(0.46, 0.56, 0.74), exp(-d * 4.0)), cl * 0.55);
          gl_FragColor = vec4(c, 1.0);
        }` });
    const sky = new T.Mesh(new T.PlaneGeometry(2, 2), skyMat); sky.renderOrder = -10; sky.frustumCulled = false; scene.add(sky);
    if (!light) { // what the wet surfaces mirror: a dark sky, the moon and a pale horizon
      const env = new T.Scene(), dome = (r, c, x, y, z) => { const m = new T.Mesh(new T.SphereGeometry(r, 24, 16), new T.MeshBasicMaterial({ color: c, side: T.BackSide })); m.position.set(x, y, z); env.add(m); return m; };
      dome(60, "#1c3555", 0, 0, 0);
      const spot = (r, x, y, z, k) => { const m = new T.Mesh(new T.SphereGeometry(r, 16, 12), new T.MeshBasicMaterial({ color: new T.Color(0.75 * k, 0.88 * k, 1.1 * k) })); m.position.set(x, y, z); env.add(m); };
      spot(5, 14, 26, -32, 22); spot(9, -26, 20, 14, 2.2); spot(26, 0, -4, -50, 0.35);
      const pm = new T.PMREMGenerator(renderer); scene.environment = pm.fromScene(env, 0.03).texture; scene.environmentIntensity = 0.75; pm.dispose();
    }
    scene.add(new T.HemisphereLight("#8fb4e6", "#33402f", light ? 2.0 : 0.85));
    const moon = new T.DirectionalLight("#b9d2ff", light ? 2.4 : 2.7), MOON = V(8, 17, 9), rim = new T.DirectionalLight("#8db7ff", 1.15);
    rim.position.set(9, 12, -16); scene.add(moon, moon.target, rim);
    if (!light) {
      moon.castShadow = true; moon.shadow.mapSize.set(2048, 2048);
      Object.assign(moon.shadow.camera, { left: -17, right: 17, top: 13, bottom: -13, near: 1, far: 60 });
      moon.shadow.bias = -0.0005; moon.shadow.normalBias = 0.04; moon.shadow.radius = 4;
    }
    const lamp = (c, power, reach, x, y, z) => { const l = new T.PointLight(c, power, reach, 1.6); l.position.set(x, y, z); scene.add(l); return l; };

    /* ---------- the level: soil blocks, stone hut, pit ---------- */
    (function terrain() {
      const r = random(SEED + 100), soil = [], stones = [], D = FRONT - BACK, midZ = (FRONT + BACK) / 2, EARTH = ["#d0ae94", "#dcb897", "#b99c86", "#e2bc98", "#b1968a"];
      for (let y = light ? -7 : -4; y < level.h + 5; y++) for (let x = X0; x < level.w - X0; x++) {
        const s = solid(x, y), side = !solid(x - 1, y) || !solid(x + 1, y);
        if (!s || hut(x, y) || (y > level.h && !side)) continue;
        const k = r.in(0.985, 1.03); // sizes differ a little; the outline still says exactly where the ground is
        soil.push([x + 0.5, -y - 0.5, midZ + r.in(-0.05, 0.05), k, r.in(0.99, 1.02), 1, 0, 0, r.in(-0.012, 0.012), r.pick(EARTH)]);
      }
      const earth = ground(pbr("soil", { tone: light ? [3.1, 2.3, 1.8] : [2.7, 2.0, 1.6], envMapIntensity: 0.9 }), 0.5, { wet: 0.8, moss: 0.35 });
      scatter(rbox(1, 1, D, 0.07, 3), earth, soil, { cast: false });
      if (room) { // every hut wall, the one without a collider too, is laid by the same rule
        const T0 = [room[0] - 1, room[1] - 1], rows = (room[3] - room[1] + 2) * 3, tint = ["#8e98a8", "#a2abb8", "#7f8a9b", "#93a094", "#b0b4ba"];
        const lay = (a, b, row, odd) => {
          let x = a; const cuts = b - a <= 1.01 ? (odd ? [0.36] : [0.64]) : Array.from({ length: Math.floor((b - a) / 0.62) }, (_, i) => (i + (odd ? 0.5 : 1)) * 0.62).filter((v) => v < b - a - 0.2);
          for (const c of [...cuts, b - a]) { const w = a + c - x; stones.push([x + w / 2, -(T0[1] + (row + 0.5) / 3), midZ + r.in(0, 0.07), w - 0.025, 1 / 3 - 0.02, 1, 0, 0, r.in(-0.012, 0.012), r.pick(tint)]); x = a + c; }
        };
        for (let row = 0; row < rows; row++) {
          if (row < 3) lay(room[0] - 1, room[2] + 2, row, row % 2); else { lay(room[0] - 1, room[0], row, row % 2); lay(room[2] + 1, room[2] + 2, row, row % 2); }
        }
        const g = rbox(1, 1, D, 0.05, 3);
        const masonry = ground(pbr("stone", { tone: light ? [2.9, 2.9, 3.1] : [2.5, 2.5, 2.7] }), 0.55, { wet: 0.5, moss: 0.85 }); // one material for every hut stone, so the wall without a collider looks as solid as the rest
        scatter(g, masonry, stones);
        const inner = [], w = room[2] - room[0] + 1, h = room[3] - room[1] + 1;
        for (let j = 0; j < h * 3; j++) for (let i = -1; i < w * 1.5 + 1; i++) inner.push([room[0] + (i + (j % 2 ? 0.5 : 0)) / 1.5, -room[1] - (j + 0.5) / 3, -2.9, 0.65, 0.32, 0.08, 0, 0, 0, r.pick(["#5d5570", "#6b617e", "#52506a"])]);
        scatter(g, masonry, inner);
        const cx = room[0] + w / 2, cy = -room[1] - 0.78, iron = "#1a1614";
        const l = mesh(join([[new T.CylinderGeometry(0.015, 0.015, 0.8, 6), iron, [0, 0.38, 0]], [new T.CylinderGeometry(0.03, 0.15, 0.1, 6), iron, [0, 0.13, 0]], [new T.CylinderGeometry(0.09, 0.08, 0.22, 6), "#ffcf87", [0, -0.02, 0]], [new T.CylinderGeometry(0.11, 0.11, 0.04, 6), iron, [0, -0.15, 0]]]), flat({ vertexColors: true }));
        l.position.set(cx, cy, -1.4); const k = glow("#ff9d45", 3.4, 0.55); k.position.set(cx, cy, -1.3); scene.add(l, k);
        if (!light) lamp("#ff9a48", 9, 5.5, cx, cy - 0.1, -1.1);
        const cast = mesh(rbox(w + 2, 1, D), flat({ colorWrite: false, depthWrite: false }), true); cast.position.set(cx, -room[1] + 0.5, midZ); scene.add(cast);
      }
      if (!light) for (let y = 1; y < level.h - 2; y++) for (let x = 1; x < level.w - 1; x++) if (solid(x, y) && !hut(x, y)) { const c = mesh(rbox(1, 1, D), flat({ colorWrite: false, depthWrite: false }), true); c.position.set(x + 0.5, -y - 0.5, midZ); scene.add(c); }
      // the pit: its back wall, and the ground left and right of it that carries the path
      const wall = mesh(new T.PlaneGeometry(level.w - 2 * X0, 12), ground(pbr("soil", { tone: [0.9, 0.7, 0.55] }))); wall.geometry.attributes.uv.array.forEach((v, i, a) => { a[i] = v * (i % 2 ? 12 : level.w - 2 * X0); });
      wall.position.set(level.w / 2, -18, BACK + 0.02); scene.add(wall);
      const pits = []; for (let x = 0; x < level.w; x++) if (pitAt(x)) pits.push(x);
      const cuts = [X0 - 30, ...(pits.length ? [pits[0], pits[pits.length - 1] + 1] : []), level.w - X0 + 30];
      for (let i = 0; i < cuts.length; i += 2) { const w = cuts[i + 1] - cuts[i], b = mesh(rbox(w, 9, 16, 0.06, 3), ground(pbr("soil", { tone: [1, 0.85, 0.7] }), 0.5, { wet: 1 }), false, true); b.position.set(cuts[i] + w / 2, PATH - 0.1 - 4.5, FRONT + 8); scene.add(b); }
    })();

    /* ---------- plants and stones ---------- */
    const tops = []; // every open piece of ground: [x, y of the surface]
    for (let y = 1; y < level.h; y++) for (let x = 0; x < level.w; x++) if (solid(x, y) && !solid(x, y - 1) && !inRoom(x, y - 1)) tops.push([x, -y]);
    (function plants() {
      const r = random(SEED + 200), amount = light ? 0.3 : 1, GREEN = ["#6cbb4a", "#54a546", "#8ccb4e", "#449a4c", "#a6d459", "#5eb062"];
      const blades = [], ferns = [], stems = [], heads = [], pebbles = [[], [], []];
      const moss = tops.map(([x, y]) => [x + 0.5, y, (FRONT + BACK) / 2, 1.01, 1, 1, 0, 0, 0, r.pick(["#86c25e", "#78b356", "#92c964"])]);
      scatter(rbox(1, 0.1, FRONT - BACK + 0.06, 0.04, 3), ground(pbr("leaf", { tint: light ? "#5f7a4c" : "#809468" }), 0.6), moss);
      const blade = (x, y, z, h, w) => blades.push([x, y - 0.03, z, w, h, h, r.in(-0.25, 0.25), r() * TAU, r.in(-0.2, 0.2), r.pick(GREEN)]);
      const flower = (x, y, z, h, s, c) => { const t = r.in(-0.25, 0.25), a = r() * TAU; stems.push([x, y - 0.02, z, 1, h, 1, 0, 0, t, "#5f9150"]); heads.push([x - Math.sin(t) * h, y - 0.02 + Math.cos(t) * h, z, s, s, s, r.in(-0.35, 0.35), r.in(-0.5, 0.5), a, c]); };
      const BLOOM = ["#ffffff", "#cfd6ff", "#a9b8ff", "#e6d4ff", "#ffe9f4"];
      for (const [x, y] of tops) {
        for (let i = 0; i < 400 * amount; i++) { // short in front of the player, long behind
          const z = BACK + 0.1 + Math.pow(r(), 0.8) * (FRONT - BACK - 0.08), front = z > -0.45, tall = clamp((-z - 0.4) / 2.6, 0, 1);
          blade(x + r(), y, z, front ? r.in(0.11, 0.25) : r.in(0.16, 0.34 + tall * 0.42), r.in(0.7, 1.5) * (light ? 1.6 : 1));
        }
        for (let i = 0; i < 9 * amount + 2; i++) blades.push([x + r(), y - r.in(0, 0.06), FRONT + 0.03, r.in(0.8, 1.5), r.in(0.14, 0.42), 0.35, r.in(2.3, 2.9), r.in(-0.5, 0.5), 0, r.pick(GREEN)]); // over the edge
        if (r() < 0.62) ferns.push([x + r(), y, r.in(-3.6, -1.6), ...Array(3).fill(r.in(0.55, 1.15)), r.in(-0.1, 0.1), r() * TAU, r.in(-0.1, 0.1), r.pick(["#5c9a5a", "#477f4c", "#6fa552"])]);
        const bed = garden && x >= garden[0] && x <= garden[2] && y === -garden[3] - 1;
        for (let i = 0; i < (bed ? 26 : r() < 0.5 ? 3 : 0) * (light ? 0.5 : 1); i++) flower(x + r(), y, r.in(-3.3, -0.55), r.in(0.35, 0.8), r.in(0.9, 1.5), r.pick(BLOOM));
        for (let i = 0; i < 2; i++) if (r() < 0.5) { const s = r.in(0.12, 0.34); pebbles[i].push([x + r(), y + s * 0.12, r.in(-3.4, -0.8), s * 1.3, s, s, r(), r() * TAU, r(), r.pick(["#8d97a6", "#a1a8b0", "#757f8f"])]); }
        for (let i = 0; i < 3; i++) if (r() < 0.6 && y < -11) { const s = r.in(0.1, 0.26); pebbles[i % 3].push([x + r(), y - r.in(0.3, 0.95), FRONT - 0.02, s * 1.3, s, s * 0.8, r(), r() * TAU, r(), r.pick(["#9aa3b0", "#8a8580", "#737d8c"])]); } // set in the soil
      }
      // roots: thin, bent and forked, growing out of the soil under the grass
      const roots = [], twig = (seed) => {
        const q = random(seed), parts = [], grow = (x0, y0, a0, w0, n) => { let px = x0, py = y0, a = a0, w = w0; for (let i = 0; i < n; i++) { const L = q.in(0.09, 0.16), nx = px + Math.sin(a) * L, ny = py - Math.cos(a) * L; parts.push([new T.CylinderGeometry(w, w * 0.8, L * 1.15, 5), "#ffffff", [(px + nx) / 2, (py + ny) / 2, 0], [0, 0, a]]); if (n > 3 && q() < 0.4) grow(nx, ny, a + q.pick([-0.8, 0.8]), w * 0.6, n - 3); px = nx; py = ny; w *= 0.82; a += q.in(-0.45, 0.45); } };
        grow(0, 0, q.in(-0.5, 0.5), 0.032, 7); return join(parts);
      };
      for (const [x, y] of tops) for (let i = 0; i < (light ? 1 : 2); i++) if (!hut(x, -y) && r() < 0.6) roots.push([x + r.in(0.1, 0.9), y - 0.02, FRONT + 0.015, r.in(0.8, 1.3), r.in(0.7, 1.1), 1, 0, r.in(-0.2, 0.2), 0, r.pick(["#c8a284", "#a98a70", "#d8b898"])]);
      for (let i = 0; i < 3; i++) scatter(twig(SEED + 320 + i), skin(surface(pbr("bark", { vertexColors: true, tint: "#fff" })), 2), roots.filter((_, k) => k % 3 === i));
      const lush = plant({ envMapIntensity: 0.4 }, 0.16);
      scatter(leaf(0.062, 1, 0.9, 3, "#5d7a58", "#ffffff"), lush, blades);
      const frond = (() => { // one fern: arching fronds, each with a row of leaflets on both sides
        const parts = [], f = light ? 5 : 8, L = light ? 7 : 11;
        for (let i = 0; i < f; i++) {
          const a = i / f * TAU + r() * 0.5, len = r.in(0.75, 1.05), one = [];
          for (let k = 1; k <= L; k++) {
            const t = k / (L + 1), y = 0.75 * Math.sin(t * 1.9) * len, z = t * len, s = 0.3 * Math.sin(Math.PI * Math.pow(t, 0.7)) + 0.03;
            for (const d of [-1, 1]) one.push([leaf(0.09, s, 0.5, 2, "#8fae88", "#ffffff", (u) => Math.sin(Math.PI * (0.15 + u * 0.85))), null, [0, y, z], [1.25 - t * 0.9, 0, -d * 1.25]]);
          }
          parts.push([join(one), null, [0, 0, 0], [0, a, 0]]);
        }
        return join(parts);
      })();
      scatter(frond, plant({}, 0.07), ferns);
      const petal = leaf(0.1, 0.15, 0.9, 2, "#c9c2e8", "#ffffff", (u) => Math.sin(Math.PI * (0.2 + u * 0.72)));
      const bloom = join([...Array.from({ length: 6 }, (_, i) => [petal, null, [0, 0, 0], [0, 0, i / 6 * TAU]]), [new T.IcosahedronGeometry(0.035, 0), "#e8c47a", [0, 0, 0.02]]]);
      scatter(new T.CylinderGeometry(0.008, 0.014, 1, 4).translate(0, 0.5, 0), skin(surface(pbr("leaf", { tint: "#fff" })), 2), stems);
      scatter(bloom, plant({ emissive: "#a9b2ea", emissiveIntensity: 0.34 }, 0), heads);

      // vines: short leafy pieces, chained, hanging from every overhang
      const vines = [], overhang = [];
      for (let y = 0; y < level.h - 3; y++) for (let x = 0; x < level.w; x++) if (solid(x, y) && !solid(x, y + 1) && !inRoom(x, y + 1) && !hut(x, y)) overhang.push([x, -y - 1]);
      for (const [x, y] of overhang) for (let i = 0; i < (light ? 3 : 7); i++) {
        const z = r() < 0.55 ? r.in(-0.1, FRONT - 0.05) : r.in(-3, -0.5), n = Math.floor(1 + Math.pow(r(), 2.2) * (y > -2 ? 5 : 3)); let vx = x + r(), vy = y + 0.05;
        for (let k = 0; k < n; k++) { const a = r.in(-0.12, 0.12); vines.push([vx, vy, z, 1, 1, 1, 0, r() * TAU, a, r.pick(["#4f8a4a", "#3f7544", "#66994e", "#578f5c"])]); vx += Math.sin(a) * 0.36; vy -= Math.cos(a) * 0.36; }
      }
      const vineLeaf = leaf(0.13, 0.17, 0.8, 2, "#9dbb90", "#ffffff", (u) => Math.sin(Math.PI * (0.12 + u * 0.88)));
      const vine = join([[new T.CylinderGeometry(0.012, 0.012, 0.38, 4), "#54663f", [0, -0.19, 0]], ...Array.from({ length: 5 }, (_, i) => [vineLeaf, null, [0, -0.04 - i * 0.07, 0], [2.1, i * 2.4, 0]])]);
      scatter(vine, plant({}, -0.2), vines);
      pebbles.forEach((p, i) => scatter(rock(random(SEED + 300 + i)), skin(surface(pbr("stone", { tint: "#fff", roughness: 0.6 })), 1.4), p));

      // rain drops still sitting on the leaves
      if (!light) scatter(new T.IcosahedronGeometry(1, 0), new T.MeshStandardMaterial({ roughness: 0.02, metalness: 0.3, envMapIntensity: 3, emissive: "#9cc4ff", emissiveIntensity: 0.25 }),
        blades.filter((_, i) => i % 14 === 0).map((b) => { const s = r.in(0.008, 0.018); return [b[0], b[1] + b[4] * 0.72, b[2] + 0.02, s, s, s, 0, 0, 0, "#ffffff"]; }), { get: false });
    })();

    /* ---------- in front: the wet stone path ---------- */
    (function path() {
      const r = random(SEED + 400), kinds = [[], [], []], water = [], tufts = [], far = light ? 11 : 6.5;
      for (let row = 0, z = FRONT + 0.42; z < far; row++, z += 0.74) for (let x = X0 - 4; x < level.w - X0 + 4;) {
        const w = r.in(0.75, 1.35), cx = x + w / 2; x += w + 0.05;
        if ([cx - w * 0.42, cx, cx + w * 0.42].some((v) => pitAt(Math.floor(v)))) continue;
        kinds[Math.floor(r() * 3)].push([cx, PATH - 0.07 + r.in(-0.02, 0.03), z + r.in(-0.05, 0.05), w * 1.03, 0.34, 0.74, r.in(-0.03, 0.03), r.in(-0.12, 0.12), r.in(-0.03, 0.03), r.pick(["#3a414c", "#4a5059", "#323945", "#454b55", "#565b62"])]);
        if (r() < 0.45) for (let i = 0; i < 6; i++) tufts.push([x + r.in(-0.05, 0.05), PATH - 0.05, z + r.in(-0.3, 0.3), 1, r.in(0.08, 0.2), 0.15, 0, r() * TAU, 0, r.pick(["#5f9a4c", "#4d8a48"])]);
      }
      const wet = skin(surface(pbr("stone", { tint: "#fff", roughness: 0.42, envMapIntensity: 1.6, bump: 0.8, full: true })), 0.5);
      kinds.forEach((k, i) => { const g = rock(random(SEED + 410 + i), light ? 1 : 2, 0.1), p = g.attributes.position; for (let j = 0; j < p.count; j++) { const a = p.getX(j), b = p.getZ(j), q = 1 / Math.pow(Math.pow(Math.abs(a) * 2, 4) + Math.pow(Math.abs(b) * 2, 4) + 1e-6, 0.25), k = 1 + (q * Math.hypot(a, b) * 2 - 1) * 0.85; p.setXYZ(j, a * k, clamp(p.getY(j), -0.3, 0.3), b * k); } boxUv(smooth(g)); scatter(g, wet, k, { get: true }); });
      scatter(leaf(0.05, 1, 0.9, 2, "#6f8f68", "#ffffff"), plant({}, 0.1), tufts);
      // puddles between the stones
      const g = new T.CylinderGeometry(1, 1, 0.01, 28), puddle = patch(new T.MeshStandardMaterial({ color: "#16263c", emissive: "#1c3a60", emissiveIntensity: 0.55, roughness: 0.04, metalness: 0.7, envMapIntensity: 2.2 }), (s) => {
        s.uniforms.uT = wind; s.vertexShader = "varying vec2 vP;\n" + s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vP = (instanceMatrix * vec4(position, 1.0)).xz;");
        s.fragmentShader = "varying vec2 vP; uniform float uT;\n" + s.fragmentShader.replace("#include <normal_fragment_maps>", `
          vec2 cell = floor(vP * 0.8), c = fract(vP * 0.8) - 0.5; float k = fract(sin(dot(cell, vec2(12.9, 78.2))) * 43758.5), t = fract(uT * 0.35 + k), d = length(c);
          float ring = sin((d - t * 0.6) * 60.0) * smoothstep(0.09, 0.0, abs(d - t * 0.6)) * (1.0 - t);
          normal = normalize(normal + vec3(c.x, 0.0, c.y) * ring * 1.6);`); });
      for (let x = X0; x < level.w - X0; x += r.in(1.8, 4)) { const s = r.in(0.4, 0.95); if ([x - s, x, x + s].some((v) => pitAt(Math.floor(v)))) continue; water.push([x, PATH + 0.012, r.in(FRONT + 0.8, far - 1), s, 1, s * r.in(0.3, 0.5), 0, 0, 0, "#ffffff"]); }
      scatter(g, puddle, water);
    })();

    /* ---------- behind: hedges, trees, hills ---------- */
    const mists = [];
    (function layers() {
      const r = random(SEED + 500), base = new T.PlaneGeometry(150, 60); base.rotateX(-Math.PI / 2);
      const land = mesh(base, skin(surface(pbr("leaf", { tint: "#22382c", bump: 0.4 })), 14), false, false); land.position.set(level.w / 2, -12.06, BACK - 30); scene.add(land);
      const clump = (n, size) => { // a ball of leaves
        const l = leaf(size * 0.62, size, 0.7, 2, "#7f9c80", "#ffffff", (u) => Math.sin(Math.PI * (0.1 + u * 0.9))), parts = [];
        for (let i = 0; i < n; i++) { const y = 1 - 2 * (i + 0.5) / n, a = i * 2.39996, q = Math.sqrt(1 - y * y), d = r.in(0.72, 1); parts.push([l, null, [Math.cos(a) * q * d, y * d, Math.sin(a) * q * d], [r.in(-0.9, 0.9) + 0.5, r() * TAU, r.in(-0.7, 0.7)]]); }
        return join(parts);
      };
      const leaves = plant({ envMapIntensity: 0.3 }, 0), core = skin(surface(pbr("leaf", { tint: "#fff" })), 0.8), ball = rock(r, 1, 0.2);
      // layer 1, hedges
      const h = [], hc = [];
      for (let x = X0 - 8; x < level.w - X0 + 8; x += light ? 1.05 : 0.72) {
        const top = 1.9 + Math.sin(x * 0.55) * 0.5 + Math.sin(x * 1.7) * 0.25;
        for (let y = 0.35; y < top; y += 0.75) { const s = r.in(0.62, 0.95); h.push([x + r.in(-0.2, 0.2), -12 + y, -5.4 + r.in(-0.5, 0.5), s, s, s, r(), r() * TAU, r(), r.pick(["#3c6b4a", "#33604a", "#467552", "#2f5a48"])]); }
        hc.push([x, -12 + top / 2 - 0.1, -5.9, 1.7, top * 1.02, 1.3, 0, r() * TAU, 0, "#1f3d30"]);
      }
      scatter(clump(light ? 40 : 64, light ? 0.5 : 0.36), leaves, h); scatter(ball, core, hc);
      // undergrowth between the hedges and the hills, so the ground never looks bare
      const u = [], uc = [];
      for (let i = 0; i < (light ? 85 : 260); i++) { const z = -8 - Math.pow(r(), 1.15) * 25, s = light ? r.in(1.2, 2.3) : r.in(0.8, 1.7), p = [r.in(-24, level.w + 24), -12.1 + s * 0.12, z]; u.push([...p, s, s * 0.8, s, r(), r() * TAU, r(), r.pick(["#2c5648", "#28503f", "#35614f"])]); uc.push([...p, s * 1.3, s * 1.05, s * 1.3, 0, 0, 0, "#1f3f36"]); }
      scatter(clump(light ? 34 : 50, light ? 0.5 : 0.38), leaves, u, { get: false }); scatter(ball, core, uc, { get: false });
      // layer 2, trees
      const trunks = [], crowns = [], cores = [], bark = join([[new T.CylinderGeometry(0.1, 0.24, 1, 7), "#ffffff", [0, 0.5, 0]], [new T.CylinderGeometry(0.03, 0.07, 0.5, 5), "#ffffff", [0.2, 0.82, 0], [0, 0, -0.9]], [new T.CylinderGeometry(0.03, 0.07, 0.45, 5), "#ffffff", [-0.18, 0.72, 0.05], [0, 0, 0.9]]]);
      for (let i = 0, x = -16; x < level.w + 16; i++, x += r.in(2.4, 4.6)) {
        const z = r.in(-19, -10), hgt = r.in(4, 6.2), tone = r.pick(["#365f55", "#2f5650", "#3f6a58"]);
        trunks.push([x, -12.2, z, r.in(1.1, 1.6), hgt, r.in(1.1, 1.6), 0, r() * TAU, r.in(-0.05, 0.05), "#4a4448"]);
        for (let k = 0, n = light ? 7 : 13; k < n; k++) {
          const a = k * 2.4, q = Math.sqrt((k + 0.5) / n), s = r.in(0.95, 1.5), p = [x + Math.cos(a) * q * 2.1, -12.2 + hgt + 0.5 + (1 - q) * 1.6 + r.in(-0.6, 0.5), z + Math.sin(a) * q * 1.6];
          crowns.push([...p, s, s * 0.85, s, r(), r() * TAU, r(), tone]); cores.push([...p, s * 1.35, s * 1.1, s * 1.35, 0, 0, 0, "#25493f"]);
        }
      }
      scatter(clump(light ? 40 : 64, light ? 0.52 : 0.38), leaves, crowns, { get: false }); scatter(ball, core, cores, { get: false }); scatter(bark, skin(surface(pbr("bark", { tint: "#fff", vertexColors: true })), 0.7), trunks, { get: false });
      // layer 3, distant hills with a few far trees on the ridge
      const ridge = [];
      [[-34, 5.6, "#20405a", 0.16], [-46, 9.2, "#27496a", 0.105], [-60, 13.5, "#305579", 0.075]].forEach(([z, amp, c, f], i) => {
        const W = 170, g = new T.PlaneGeometry(W, 1, 120, 6), p = g.attributes.position, top = (x) => amp * (0.55 + 0.3 * Math.sin(x * f + i * 2.1) + 0.16 * Math.sin(x * f * 2.7 + i) + 0.05 * Math.sin(x * f * 7));
        for (let k = 0; k < p.count; k++) { const u = p.getY(k) + 0.5, x = p.getX(k); p.setXYZ(k, x, -12.5 + top(x) * Math.sin(u * Math.PI / 2), -u * 9); }
        g.computeVertexNormals(); const m = mesh(g, skin(surface(pbr("leaf", { tint: c, bump: 0.4, side: T.DoubleSide })), 9)); m.position.set(level.w / 2, 0, z); scene.add(m);
        for (let k = 0; k < (light ? 25 : 60); k++) { const x = r.in(-60, 60), s = r.in(0.45, 0.9) * (1 + i * 0.25), t = s * r.in(1.6, 2.8); ridge.push([level.w / 2 + x, -12.7 + top(x) + t / 2, z - 8.9, s, t, s, 0, r() * TAU, 0, c]); }
      });
      scatter(new T.CylinderGeometry(0, 0.5, 1, 7), core, ridge, { get: false, strip: 60 });
      // mist lying between the layers
      [[-4.6, 0.10, 15], [-8, 0.16, 22], [-22, 0.2, 40], [-31, 0.22, 55]].forEach(([z, o, w], j) => { for (let i = 0; i < (light ? 2 : 4); i++) {
        const s = glow("#7fa6cf", 1, o, false); s.scale.set(w, w * 0.16, 1); s.position.set(i * w * 0.62 - 6, -11.2 + j * 0.55, z); s.userData = { x: s.position.x, v: 0.12 + j * 0.05, k: i + j }; mists.push(s); scene.add(s); } });
    })();

    /* ---------- things in the level ---------- */
    const INK = "#1c1210", things = [], thing = (x, y, c, obj, tick) => { scene.add(obj); things.push({ x, y, c, obj, tick }); };
    // things in play use the full light model on phones too: they are small, and metal needs it
    const prop = (slot, scale, o) => skin(surface({ ...pbr(slot, { vertexColors: true, ...o }), full: true }), scale);
    const oak = prop("oak", 1, { tone: [2.1, 1.35, 0.8], emissive: "#ffffff", emissiveMap: picture("oak", "col"), emissiveIntensity: 0.22 }), rusty = prop("iron", 0.9, { tone: [2.6, 1.7, 1.3], metal: 0.6, emissive: "#ffffff", emissiveMap: picture("iron", "col"), emissiveIntensity: 0.12 });
    const back = onTop(flat({ color: INK, side: T.BackSide }));
    const gold = onTop(prop("brass", 1.3, { tint: "#ffffff", metal: 1, roughness: 0.8, emissive: "#ff9a10", emissiveMap: picture("brass", "col"), emissiveIntensity: 1 }));
    const cyl = (r, d, n = 28) => new T.CylinderGeometry(r, r, d, n).rotateX(Math.PI / 2);
    const coinGeo = join([[cyl(0.31, 0.09), "#ffc428"], [new T.TorusGeometry(0.29, 0.045, 8, 28), "#ffdc60"], [rbox(0.09, 0.3, 0.14, 0.03, 3), "#fff0a8"]]), coinRim = cyl(0.375, 0.1);
    const keyGeo = join([[new T.TorusGeometry(0.17, 0.06, 10, 24), "#ffce3a", [-0.22, 0, 0]], [rbox(0.5, 0.1, 0.1, 0.04, 3), "#ffce3a", [0.17, 0, 0]], [rbox(0.08, 0.17, 0.08, 0.03, 3), "#ffdc60", [0.24, -0.1, 0]], [rbox(0.08, 0.2, 0.08, 0.03, 3), "#ffdc60", [0.38, -0.11, 0]]]);
    const keyRim = join([[new T.TorusGeometry(0.17, 0.095, 8, 24), INK, [-0.22, 0, -0.09]], [rbox(0.56, 0.18, 0.05, 0.02, 3), INK, [0.17, 0, -0.1]], [rbox(0.3, 0.26, 0.05, 0.02, 3), INK, [0.31, -0.1, -0.1]]]);
    for (let y = 0; y < level.h; y++) for (let x = 0; x < level.w; x++) {
      const c = level.rows[y][x], g = new T.Group(); g.position.set(x + 0.5, -y - 0.5, 0);
      if (c === "C" || c === "X") { // the coin that does not count looks like every other coin
        const m = mesh(coinGeo, gold, true), k = glow("#ffb02e", 2.3, 0.6); m.add(new T.Mesh(coinRim, back)); k.position.z = -0.45; g.add(m, k);
        thing(x, y, c, g, (t) => { m.rotation.y = Math.sin(t * 1.9 + x) * 1.05; m.position.y = Math.sin(t * 2.6 + x) * 0.06; });
      } else if (c === "K") {
        const m = mesh(keyGeo, gold, true), k = glow("#ffc860", 3.6, 0.75); m.add(new T.Mesh(keyRim, onTop(flat({ vertexColors: true })))); m.scale.setScalar(1.12); k.position.z = -0.45; g.add(m, k);
        thing(x, y, c, g, (t) => { m.rotation.y = Math.sin(t * 1.6) * 0.45; m.position.y = 0.05 + Math.sin(t * 2.6) * 0.08; k.material.opacity = 0.65 + Math.sin(t * 3) * 0.12; });
      } else if (c === "D") {
        const planks = [[-0.33, "#ffffff"], [0, "#e4d8c8"], [0.33, "#f4e6d4"]].map(([dx, k]) => [rbox(0.325, 1.01, 0.9, 0.04, 3), k, [dx, 0, -0.1]]);
        const mid = at(x, y - 1) === "D" && at(x, y + 1) === "D", iron = [];
        if (mid) { // the lock: a brass plate with a keyhole
          g.add(mesh(join([[rbox(0.46, 0.46, 0.12, 0.05, 3), "#ffcf5a", [0, 0, 0.4]]]), gold, true), mesh(join([[cyl(0.07, 0.06, 14), INK, [0, 0.05, 0.45]], [rbox(0.06, 0.18, 0.05, 0.01, 3), INK, [0, -0.06, 0.455]]]), onTop(flat({ vertexColors: true }))));
          iron.push([rbox(0.56, 0.56, 0.06, 0.03, 3), "#ffffff", [0, 0, 0.36]]);
        } else iron.push([rbox(1.02, 0.17, 0.98, 0.03, 3), "#ffffff", [0, 0.12, -0.1]], ...[-0.33, 0, 0.33].map((dx) => [new T.IcosahedronGeometry(0.05, 2), "#ffffff", [dx, 0.12, 0.4]]));
        g.add(mesh(join(planks), oak, true, true), mesh(join(iron), rusty, true, true)); thing(x, y, c, g);
      } else if (c === "R") {
        g.add(mesh(join([[new T.CylinderGeometry(0.035, 0.045, 1.3, 8), "#d8d4c8", [-0.2, 0.14, 0]], [new T.IcosahedronGeometry(0.07, 1), "#ffd76a", [-0.2, 0.82, 0]]]), prop("steel", 1.2, { tint: "#fff", metal: 0.4 }), true));
        const cloth = new T.PlaneGeometry(0.62, 0.4, 10, 1); cloth.translate(0.31, 0, 0); const p = cloth.attributes.position, b = p.array.slice();
        const f = mesh(cloth, skin(surface(pbr("cloth", { tint: "#2468e0", emissive: "#1f5fd8", emissiveIntensity: 0.5, side: T.DoubleSide })), 2), true); f.position.set(-0.17, 0.54, 0); g.add(f);
        thing(x, y, c, g, (t) => { for (let i = 0; i < p.count; i++) { const u = b[i * 3]; p.setZ(i, Math.sin(t * 3.6 - u * 9) * u * 0.16); p.setY(i, b[i * 3 + 1] - u * 0.1 + Math.sin(t * 3 - u * 7) * u * 0.05); } p.needsUpdate = true; });
      } else if (c === "E") {
        const ring = []; for (let i = 0; i < 11; i++) { const a = Math.PI * i / 10; ring.push([rbox(0.2, 0.17, 0.4, 0.04, 3), i % 2 ? "#8b98a6" : "#a3aebb", [Math.cos(a) * 0.45, 0.42 + Math.sin(a) * 0.45, 0], [0, 0, a]]); }
        for (const s of [-1, 1]) for (let i = 0; i < 4; i++) ring.push([rbox(0.2, 0.22, 0.42, 0.04, 3), i % 2 ? "#a3aebb" : "#8b98a6", [s * 0.45, 0.28 - i * 0.225, 0]]);
        g.add(mesh(join(ring), prop("stone", 0.8, { tint: "#fff", roughness: 0.7, emissive: "#0d5a34", emissiveIntensity: 0.4 }), true));
        const m = new T.Mesh(new T.PlaneGeometry(0.8, 1.32), new T.ShaderMaterial({ uniforms: { uT: wind }, toneMapped: false, transparent: true,
          vertexShader: "varying vec2 p; void main() { p = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
          fragmentShader: `uniform float uT; varying vec2 p; ${SKY} void main() { vec2 q = vec2(p.x - 0.5, (p.y - 0.68) * 1.65); if (p.y > 0.68 && length(q) > 0.5) discard;
            float w = fbm(vec2(p.x * 3.0 + sin(uT * 0.7 + p.y * 5.0) * 0.4, p.y * 4.0 - uT * 0.9)); gl_FragColor = vec4(mix(vec3(0.04, 0.55, 0.32), vec3(0.80, 1.0, 0.90), smoothstep(0.42, 0.75, w)), 1.0); }` }));
        m.position.y = 0.16; const k = glow("#3fe08a", 4.4, 0.55); k.position.set(0, 0.2, 0.3); g.add(m, k); if (!light) lamp("#3fe08a", 7, 5, x + 0.5, -y - 0.2, 0.9);
        thing(x, y, c, g);
      }
    }
    const lift = new T.Group(), slab = [[rbox(3, 0.3, 1.5, 0.05, 3), "#b4bcc8", [0, -0.17, 0]], [rbox(3.04, 0.08, 1.56, 0.03, 3), "#e8eef6", [0, -0.04, 0]]];
    for (const s of [-1, 1]) slab.push([rbox(0.2, 0.36, 1.6, 0.05, 3), "#7f8794", [s * 1.36, -0.18, 0]]);
    lift.add(mesh(join(slab), onTop(prop("steel", 0.6, { tint: "#fff", metal: 0.75, emissive: "#8fa4c8", emissiveMap: picture("steel", "col"), emissiveIntensity: 0.4 })), true), mesh(join([[rbox(2.2, 0.06, 0.05, 0.02, 3), "#7fd4ff", [0, -0.2, 0.76]]]), onTop(flat({ vertexColors: true }))));
    const under = glow("#5ab8ff", 3, 0.35); under.scale.set(4.6, 1.2, 1); under.position.set(0, -0.4, 0.2); lift.add(under); lift.visible = false; scene.add(lift);

    // Bug 9: unlit magenta and black squares, the way an engine draws a missing texture. No light, fog or rain touches it.
    const enemy = (() => {
      const l = [], n = 4, s = 14 / 16 / n, cube = new T.BoxGeometry(s, s, s);
      for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) for (let k = 0; k < n; k++) l.push([cube, (i + (n - 1 - j) + (n - 1 - k)) % 2 ? "#000000" : "#ff00dc", [(i - 1.5) * s, (j - 1.5) * s, (k - 1.5) * s]]);
      return mesh(join(l), onTop(flat({ vertexColors: true })), true);
    })();
    enemy.visible = false; scene.add(enemy);

    // the tester: a small red robot with a lit screen for a face and a lamp on its antenna
    const hero = new T.Group(), body = new T.Group(), RED = "#e3232c", DARK = "#9c1b28", bright = onTop(flat({ vertexColors: true }));
    body.add(mesh(join([[rbox(0.8, 0.56, 0.6, 0.13, 5), RED], [rbox(0.76, 0.12, 0.56, 0.05, 3), DARK, [0, -0.25, 0]], [cyl(0.1, 0.1, 16).rotateY(Math.PI / 2), DARK, [-0.41, 0, 0]], [cyl(0.1, 0.1, 16).rotateY(Math.PI / 2), DARK, [0.41, 0, 0]], [new T.CylinderGeometry(0.018, 0.025, 0.12, 6), "#d9d9d9", [0, 0.33, 0]]]),
      chipped(onTop(prop("paint", 1.1, { tint: "#fff", roughness: 0.75, emissive: "#ff2020", emissiveIntensity: 0.2 })), 0.1), true));
    const lens = new T.Mesh(join([[rbox(0.64, 0.36, 0.06, 0.03, 5), INK, [0, 0.02, 0.29]], [rbox(0.57, 0.29, 0.05, 0.02, 5), "#e4f6ff", [0, 0.02, 0.31]]]), bright);
    const eyes = new T.Mesh(join([-0.13, 0.13].flatMap((x) => [[rbox(0.12, 0.17, 0.03, 0.014, 3), "#14202e", [x, 0, 0.345]], [rbox(0.04, 0.05, 0.02, 0.008, 3), "#ffffff", [x + 0.025, 0.04, 0.36]]])), bright);
    const bulb = new T.Mesh(join([[new T.IcosahedronGeometry(0.06, 2), "#fff0c0", [0, 0.41, 0]]]), bright), halo = glow("#ffc070", 1.6, 0.6); halo.position.set(0, 0.41, 0.1);
    const shell = new T.Mesh(rbox(0.88, 0.7, 0.62, 0.14, 5), back); shell.position.y = -0.02;
    body.add(lens, eyes, bulb, halo, shell);
    const boot = join([[new T.CylinderGeometry(0.06, 0.06, 0.16, 8), "#6a707c", [0, -0.06, 0]], [rbox(0.21, 0.12, 0.3, 0.05, 3), "#7d8594", [0, -0.16, 0.05]]]);
    const steel = onTop(prop("steel", 1.5, { tint: "#fff", metal: 0.6 }));
    const legs = [-0.2, 0.2].map((x) => { const l = new T.Group(); l.add(mesh(boot, steel, true)); l.position.set(x, -0.2, 0); hero.add(l); return l; });
    hero.add(body); scene.add(hero);
    const heroLamp = lamp("#ffc58a", light ? 10 : 13, 7.5, 0, 0, 1.4);
    const blob = new T.Mesh(new T.PlaneGeometry(1, 1), flat({ map: glowTex, color: "#000", transparent: true, depthWrite: false })); blob.rotation.x = -Math.PI / 2; scene.add(blob);

    /* ---------- what moves by itself: petals, fireflies, drips, the bug burst ---------- */
    const M4 = new T.Matrix4(), Q = new T.Quaternion(), E3 = new T.Euler(), P = V(), S = V(), rr = random(SEED + 600);
    const place = (m, i, x, y, z, s, r, sy = s) => m.setMatrixAt(i, M4.compose(P.set(x, y, z), Q.setFromEuler(E3.set(r * 0.7, r, 0)), S.set(s, sy, s)));
    const swarm = (geo, mat, n, color) => { const m = new T.InstancedMesh(geo, mat, n); for (let i = 0; i < n; i++) m.setColorAt(i, col(color(i))); m.frustumCulled = false; scene.add(m); return m; };
    const PETALS = light ? 200 : 460, FEW = light ? 16 : 36, seeds = Array.from({ length: PETALS }, () => [rr(), rr(), rr(), rr()]);
    const petals = swarm(leaf(1, 1.3, 1.2, 2, "#fff", "#fff", (u) => Math.sin(Math.PI * (0.15 + u * 0.8))), flat({ side: T.DoubleSide }), PETALS, (i) => ["#ffffff", "#d5dcff", "#f3dcff"][i % 3]);
    const flies = Array.from({ length: light ? 10 : 26 }, () => { const s = glow("#b8ff8a", 0.34, 0.8), a = [rr.in(0, level.w), rr.in(-11.5, -7), rr.in(-4.5, -1.2), rr() * TAU]; scene.add(s); return { s, a }; });
    const DRIPS = light ? 10 : 34, drip = swarm(new T.SphereGeometry(1, 6, 5), flat({ color: "#bcd8ff" }), DRIPS, () => "#ffffff"), drops = Array.from({ length: DRIPS }, () => [rr.in(1, level.w - 1), rr.in(-3.2, 0.4), rr(), rr.in(0.16, 0.3)]);
    const cube = new T.BoxGeometry(1, 1, 1), checks = (n) => { const m = swarm(cube, onTop(flat({})), n, (i) => (i % 2 ? "#000000" : "#ff00dc")); m.count = 0; return m; };
    const shards = checks(28), cut = checks(500);

    let ready = false; sky.layers.enable(1);
    Promise.all(waiting).then(() => { ready = true; });
    let W = 1, H = 1, cam = null, camY = 0, turn = 0.4, squash = 0, wasAir = false, stepAt = 0;
    function resize(w, h, dpr, cap = light ? 1.5 : 2) {
      W = w; H = h; renderer.setPixelRatio(Math.min(dpr, cap)); renderer.setSize(w, h, false); skyMat.uniforms.uR.value = w / h;
    }

    /** v: { g, alpha, clock, dt, playing, burst, wipe, shake, coarse, jump } */
    function render(v) {
      const { g, clock: t, dt } = v, x = g.px + (g.x - g.px) * v.alpha, y = g.py + (g.y - g.py) * v.alpha, ease = (k) => 1 - Math.pow(k, dt * 60);
      wind.value = t;
      // camera: from the side, 12 degrees down, following the player; the full height of the level stays in view
      const tile = v.playing ? Math.min(H / 14.3, W / 12) : H / 14.3, vw = W / tile, vh = H / tile;
      const raise = v.playing && v.coarse ? Math.max(0, vh - 14.3 - 118 / tile) : 0; // on phones, keep the level above the buttons
      const max = level.w - vw, wantX = max < 0 ? max / 2 : clamp(x - vw * (v.playing ? 0.42 : W > 860 ? 0.6 : 0.5), 0, max), wantY = clamp(-(y - 8) * 0.05, -0.2, 0.3);
      if (cam === null || v.jump) { cam = wantX; camY = wantY; } else { cam += (wantX - cam) * ease(0.9); camY += (wantY - camY) * ease(0.94); }
      const cx = cam + vw / 2 + (v.shake > 0 ? (Math.random() - 0.5) * 0.35 : 0), cy = raise + 0.05 - vh / 2 + camY;
      camera.fov = 2 * Math.atan(vh / 2 / DIST) * 180 / Math.PI; camera.aspect = W / H; camera.updateProjectionMatrix();
      camera.position.set(cx, cy + Math.sin(TILT) * DIST, Math.cos(TILT) * DIST); camera.rotation.set(-TILT, 0, 0);
      const sx = Math.round(cx * 4) / 4; moon.target.position.set(sx, -8, -1); moon.position.copy(moon.target.position).add(MOON); // small steps, so shadow edges do not crawl

      for (const o of things) { o.obj.visible = g.grid[o.y][o.x] === o.c; if (o.tick && o.obj.visible) o.tick(t); }
      if ((lift.visible = !!g.platform)) lift.position.set(g.platform.x + g.platform.w / 2, -g.platform.y, 0);
      if ((enemy.visible = !!g.enemy)) enemy.position.set(g.enemy.x + 7 / 16, -g.enemy.y - 7 / 16, 0);

      const air = !g.ground && Math.abs(g.vy) > 1, run = Math.abs(g.x - g.px) > 0.001;
      if (wasAir && !air) squash = 1; wasAir = air; squash = Math.max(0, squash - dt * 6);
      turn += ((g.face < 0 ? -0.4 : 0.4) - turn) * ease(0.75);
      hero.position.set(x + PW / 2, -y - PH + 0.42, 0); hero.rotation.y = turn; if (run && !air) stepAt += dt * 17;
      const st = air ? clamp(-g.vy / 90, -0.12, 0.16) : -squash * 0.14;
      body.scale.set(1 - st * 0.6, 1 + st, 1); body.position.y = 0.1 + (run && !air ? Math.abs(Math.sin(stepAt)) * 0.045 : Math.sin(t * 2.4) * 0.008);
      legs.forEach((l, i) => { l.rotation.x = air ? 0.7 : run ? Math.sin(stepAt + i * Math.PI) * 0.8 : 0; });
      eyes.scale.y = t % 3.7 < 0.11 ? 0.15 : 1; eyes.position.y = air ? 0.06 : 0.02;
      heroLamp.position.set(x + PW / 2 + g.face * 0.3, -y + 0.5, 1.5);
      let fy = Math.floor(y + PH + 0.01); const mx = Math.floor(x + PW / 2); while (fy < level.h && !solid(mx, fy)) fy++;
      let floor = fy; const p = g.platform; if (p && x + PW > p.x && x < p.x + p.w && p.y >= y + PH - 0.1) floor = Math.min(floor, p.y);
      const gap = floor - y - PH, bs = clamp(1.3 - gap * 0.09, 0.5, 1.3); blob.visible = floor < level.h && !inRoom(mx, fy - 1);
      blob.position.set(x + PW / 2, -floor + 0.04, 0); blob.scale.set(bs, bs * 0.8, 1); blob.material.opacity = clamp(0.85 - gap * 0.08, 0.2, 0.85);

      const n = garden ? (g.lagging && g.lagging() ? PETALS : FEW) : 0; petals.count = n;
      for (let i = 0; i < n; i++) {
        const [a, b, c, d] = seeds[i], w = garden[2] - garden[0] + 1, hh = garden[3] - garden[1] + 1.4, f = (b * hh + t * (0.3 + d * 0.5)) % hh;
        place(petals, i, garden[0] + a * w + Math.sin(t * 1.3 + i) * 0.2, -garden[3] - 1 + f, 0.5 - c * 2.8, 0.06 + d * 0.05, t * 1.6 + i);
      }
      petals.instanceMatrix.needsUpdate = true;
      for (const { s, a } of flies) { s.position.set(a[0] + Math.sin(t * 0.5 + a[3]) * 1.1, a[1] + Math.sin(t * 0.8 + a[3] * 3) * 0.5, a[2]); s.material.opacity = clamp(Math.sin(t * 1.3 + a[3] * 5) * 0.9, 0, 0.8); }
      drops.forEach(([dx, dz, ph, sp], i) => { const u = (t * sp + ph) % 1, fall = u < 0.55 ? 0 : (u - 0.55) / 0.45; place(drip, i, dx, -1.15 - fall * fall * 11, dz, u < 0.55 ? 0.012 + u * 0.03 : 0.02, 0, u < 0.55 ? 0.02 + u * 0.03 : 0.06); });
      drip.instanceMatrix.needsUpdate = true;
      for (const s of mists) s.position.x = s.userData.x + Math.sin(t * s.userData.v * 0.4 + s.userData.k) * 3 + (cx - level.w / 2) * 0.1;

      shards.count = v.burst ? 28 : 0;
      if (v.burst) {
        const q = v.burst.t / 0.6;
        for (let i = 0; i < 28; i++) { const a = i * 2.4, d = 0.5 + q * (1.4 + (i * 7 % 26) / 14); place(shards, i, v.burst.x + Math.cos(a) * d, -v.burst.y - Math.sin(a) * d + 0.3 * q, 0.6, Math.max(0.02, (1 - q) * 0.52), q * 5 + i); }
        shards.instanceMatrix.needsUpdate = true;
      }
      let c = 0;
      if (v.wipe > 0) {
        for (let i = -1; i * 2 < vw + 4; i++) for (let j = -1; j * 2 < vh + 4; j++) if (Math.abs(Math.sin(i * 12.9 + j * 78.2) * 43758.5 % 1) < v.wipe * 3 && c < 498) {
          if (c % 2 !== (i + j & 1)) place(cut, c++, 0, -999, 0, 0.01, 0);
          place(cut, c++, cam + i * 2 + 1, raise + 1 - j * 2 - 1, 0, 2, 0);
        }
        cut.instanceMatrix.needsUpdate = true;
      }
      cut.count = c;
      camera.layers.set(ready ? 0 : 1); // only the sky, for the moment it takes to unpack the pictures
      renderer.render(scene, camera);
    }
    function dispose() { scene.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) { o.material.dispose(); } }); Object.values(loaded).forEach((t) => t.dispose()); glowTex.dispose(); if (scene.environment) scene.environment.dispose(); renderer.dispose(); }
    return { render, resize, dispose, light, info: renderer.info, scene, get ready() { return ready; } };
  }

  root.Scene3D = { create };
})(window);
