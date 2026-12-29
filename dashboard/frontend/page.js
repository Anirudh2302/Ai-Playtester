(function () {
  "use strict";
  const D = JSON.parse(document.getElementById("data").textContent);
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
  const { Game, parseLevel, PW, PH } = window.Glitch, A = window.Art, T = A.T;
  const level = parseLevel(D.level);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const mean = (v) => (Math.round(v * 10) / 10).toString();

  const HINTS = {
    1: "One wall of the stone hut looks solid. Lean on it.", 2: "What should happen when you fall into the pit?",
    3: "There is a one-tile notch in the ground past the hut.", 4: "Pause at a bad moment. In mid-air, say.",
    5: "Pick up the key. Then pick it up again.", 6: "Watch the coin counter while you collect the last coin on the right.",
    7: "The door is locked from the left. You can jump over it.", 8: "Stand in the flower garden and watch the FPS.",
    9: "Does that enemy look finished to you? Press E when you see something wrong.",
    10: "Ride the moving platform all the way up.", 11: "Die more than once.",
    12: "Collect three coins, then look at the top right corner. Press E if it looks wrong.",
  };
  const FIXED = {
    1: "You are standing in a room that should be sealed.", 2: "You left the map and nothing stopped you. The kill plane is on now.",
    3: "No input gets you out of the notch. You are free now.", 4: "Pausing in mid-air locked the controls. They work again.",
    5: "The key was never removed, so the second pickup threw an exception.", 6: "The coin vanished and the counter did not move.",
    7: "It opened from the right, and you have no key.", 8: "Too many particles. They are thinned out now.",
    9: "Magenta and black squares mean the texture is missing.", 10: "It travels too far and pushes you into the ceiling.",
    11: "You kept respawning over the pit. The respawn point is fixed now.", 12: "The score slides on top of the timer. It is back in place now.",
  };

  /* ---------- found bugs, remembered in this browser only ---------- */
  let mine = new Set();
  try { mine = new Set(JSON.parse(localStorage.getItem("playtester-found") || "[]")); } catch (e) { /* storage blocked */ }
  const remember = () => { try { localStorage.setItem("playtester-found", JSON.stringify([...mine])); } catch (e) { /* storage blocked */ } };

  /* ---------- sound ---------- */
  let audio = null, muted = false;
  function beep(freqs, len = 0.07, type = "square", vol = 0.035) {
    if (muted || !audio) return;
    freqs.forEach((f, i) => {
      const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + i * len;
      o.type = type; o.frequency.value = f; g.gain.setValueAtTime(vol, t); g.gain.linearRampToValueAtTime(0, t + len);
      o.connect(g).connect(audio.destination); o.start(t); o.stop(t + len);
    });
  }
  const SFX = { jump: () => beep([330, 470], 0.05), coin: () => beep([880, 1320], 0.07), key: () => beep([660, 880, 1100]), death: () => beep([300, 200, 120], 0.1),
    door: () => beep([180, 240], 0.09), complete: () => beep([523, 659, 784, 1046], 0.12), pause: () => beep([500], 0.05), crash: () => beep([90, 70, 50], 0.18, "sawtooth"),
    bug: () => beep([200, 1400, 260, 1100, 700], 0.045) };

  /* ---------- stage ---------- */
  const stage = $("stage"), sctx = stage.getContext("2d"), buf = document.createElement("canvas"), ctx = buf.getContext("2d");
  let scale = 4, extra = 0, bg = null, cam = 0, shake = 0, burst = null, wipe = 0, clock = 0;

  /* ---------- the look: 3D (scene3d.js), or the pixel version as "Classic" and as the fallback ---------- */
  const coarse = matchMedia("(pointer: coarse)").matches, lookBtns = document.querySelectorAll("[data-look]");
  let view3d = null, look = "3d", jumpCam = true, slow = 0, seen = 0, seenMs = 0, soft = false, frameAt = 0;
  try { look = localStorage.getItem("playtester-look") || look; } catch (e) { /* storage blocked */ }
  function open3d(light) {
    let cv = $("stage3d");
    if (view3d) { view3d.dispose(); view3d = null; }
    if (cv.dataset.used) { const fresh = cv.cloneNode(); cv.replaceWith(fresh); cv = fresh; } // a canvas keeps its first context for ever
    cv.dataset.used = "1";
    cv.addEventListener("webglcontextlost", () => { if (cv.isConnected && view3d) no3d("the graphics driver stopped it"); });
    view3d = window.Scene3D.create(cv, level, { light });
    slow = seen = seenMs = 0; jumpCam = true;
  }
  function no3d(why) { // Classic from here on, and no switch, because there is nothing to switch to
    console.warn(`3D look off: ${why}`);
    view3d = null; look = "classic"; document.body.classList.remove("look3d"); lookBtns.forEach((b) => (b.hidden = true));
    resize();
  }
  function setLook(name) {
    look = name;
    if (look === "3d" && !view3d) { try { open3d(coarse); } catch (e) { return no3d(e.message); } }
    document.body.classList.toggle("look3d", look === "3d");
    lookBtns.forEach((b) => { b.hidden = false; b.textContent = look === "3d" ? "Classic look" : "3D look"; });
    jumpCam = true; cam = 1e9; slow = seen = seenMs = 0; resize();
  }
  lookBtns.forEach((b) => (b.onclick = () => {
    setLook(look === "3d" ? "classic" : "3d"); b.blur();
    try { localStorage.setItem("playtester-look", look); } catch (e) { /* storage blocked */ }
  }));
  /** Too slow for this device: first fewer pixels, then the light 3D version, then Classic. Bug 8's lag is ours, so it is not counted. */
  function watchSpeed(ms) {
    if (document.hidden || !view3d.ready) return; // nobody is looking, or the textures are still loading
    seen++; seenMs += ms; if (ms > (view3d.light ? 45 : 20)) slow++; // phones in low-power mode run at 30 FPS on purpose; that is fine
    if (seen < 3 || (seen < 150 && seenMs < 4000)) return;
    const bad = slow > seen / 2; slow = seen = seenMs = 0;
    if (!bad || !window.__playtester.autoQuality) return;
    if (!soft && !view3d.light && window.devicePixelRatio > 1) { soft = true; return resize(); }
    if (view3d.light) return no3d("too slow on this device");
    try { open3d(true); resize(); } catch (e) { no3d(e.message); }
  }

  document.addEventListener("visibilitychange", () => { slow = seen = seenMs = 0; });

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2), w = stage.clientWidth * dpr, h = stage.clientHeight * dpr;
    scale = Math.max(2, Math.floor(h / (level.h * T)));
    if (playing) scale = Math.max(2, Math.min(scale, Math.floor(w / (12 * T)))); // on a phone, show enough of the level to jump by
    stage.width = w; stage.height = h;
    buf.width = Math.ceil(w / scale) + 1; buf.height = Math.ceil(h / scale);
    const need = Math.max(0, Math.ceil(buf.height / T) - level.h);
    if (!bg || need !== extra) { extra = need; bg = A.paintLevel(level, extra); }
    if (view3d) view3d.resize(stage.clientWidth, stage.clientHeight, soft ? 1 : window.devicePixelRatio || 1);
  }

  // the sprite is drawn separately so that its position can include the camera
  function drawPlayer(g, alpha) {
    const x = g.px + (g.x - g.px) * alpha, y = g.py + (g.y - g.py) * alpha;
    const max = level.w * T - buf.width + 1, ox = max < 0 ? Math.round(max / 2) : Math.round(cam);
    const air = !g.ground && Math.abs(g.vy) > 1, run = Math.abs(g.x - g.px) > 0.001;
    A.sprite(ctx, air ? "jump" : run ? (Math.floor(clock * 11) % 2 ? "run1" : "run2") : "stand", Math.round(x * T) - ox, Math.round(y * T), g.face < 0);
    if (burst) {
      const k = burst.t / 0.6;
      for (let i = 0; i < 16; i++) {
        const a = i * 2.4, d = 8 + k * (22 + (i * 7) % 26), s = Math.max(2, Math.round((1 - k) * 9));
        ctx.fillStyle = i % 2 ? "#000" : A.C.magenta;
        ctx.fillRect(Math.round((burst.x * T - ox + Math.cos(a) * d) / 3) * 3, Math.round((burst.y * T + Math.sin(a) * d) / 3) * 3, s, s);
      }
    }
    if (wipe > 0) { // cut between demo clips: a few blocks of missing texture
      const n = Math.ceil(buf.width / 32);
      for (let i = 0; i < n; i++) for (let j = 0; j < Math.ceil(buf.height / 32); j++)
        if (Math.abs(Math.sin(i * 12.9 + j * 78.2) * 43758.5 % 1) < wipe * 3) { ctx.fillStyle = (i + j) % 2 ? "#000" : A.C.magenta; ctx.fillRect(i * 32, j * 32, 32, 32); }
    }
  }
  function present() {
    const sx = shake > 0 ? Math.round((Math.random() - 0.5) * 6) * scale / 2 : 0;
    sctx.imageSmoothingEnabled = false;
    sctx.drawImage(buf, sx, 0, buf.width * scale, buf.height * scale);
  }

  /* ---------- title screen: the agent's own recorded inputs ---------- */
  let playing = false, demo = null, demoAt = -1;
  function nextDemo() {
    if (!D.demos.length) { demo = null; return; }
    demoAt = (demoAt + 1) % D.demos.length;
    const d = D.demos[demoAt], g = new Game(level, { onBug: (id) => { if (id === d.bug) hit(g); } });
    g.reset(d.checkpoint);
    if (demo) { wipe = 0.25; cam = 1e9; jumpCam = true; }
    demo = { d, g, i: 0, wait: 0.7, acc: 0, done: false };
    $("demo").textContent = `Replay of real inputs from the ${d.who}, step ${d.step}. ${d.title}.`;
    function hit(game) { if (demo.done) return; demo.done = true; demo.wait = 1.7; burst = { x: game.x + PW / 2, y: Math.min(game.y + PH / 2, level.h - 1), t: 0 }; }
    demo.hit = hit;
  }
  function tickDemo(dt) {
    if (!demo) return 1;
    if ((demo.wait -= dt) > 0) { demo.g.px = demo.g.x; demo.g.py = demo.g.y; return 1; }
    if (demo.done) { nextDemo(); return 1; }
    demo.acc += dt;
    while (demo.acc >= 1 / 15) {
      demo.acc -= 1 / 15;
      if (demo.i < demo.d.actions.length) demo.g.act(demo.d.actions[demo.i++]);
      if (demo.i >= demo.d.actions.length && !demo.done) demo.hit(demo.g);
      if (demo.done) return 1;
    }
    return demo.acc * 15;
  }

  /* ---------- the hunt ---------- */
  const keys = { left: false, right: false, jump: false };
  let game = null, jumpPressed = false, acc = 0, hunt = 0, budgetShown = false, crashTimer = 0, wonShown = false, lagSkip = 0;

  function bugFound(id, x, y) {
    burst = { x, y: Math.min(y, level.h - 0.5), t: 0 };
    shake = calm ? 0 : 0.25; SFX.bug();
    mine.add(id); remember();
    toast(`Bug ${id}: ${D.bugs[id - 1].name}`, FIXED[id], true);
    slots(); renderDex();
    if (game.found.size === 12 && !wonShown) { wonShown = true; setTimeout(win, id === 5 ? 3000 : 1600); }
  }
  function start() {
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); } catch (e) { /* no audio */ }
    window.scrollTo({ top: 0, behavior: "auto" });
    playing = true; document.body.classList.add("playing"); resize();
    $("hud").hidden = false; $("overlay").hidden = true; $("toasts").textContent = "";
    hunt = 0; budgetShown = wonShown = false; burst = null; wipe = 0; crashTimer = 0;
    game = new Game(level, { human: true, onBug: bugFound, onEvent: event });
    cam = 0; jumpCam = true; slots(); window.focus(); $("play").blur();
  }
  function stop() {
    playing = false; document.body.classList.remove("playing"); resize();
    $("hud").hidden = true; $("overlay").hidden = true; $("toasts").textContent = "";
    Object.keys(keys).forEach((k) => (keys[k] = false));
    cam = 1e9; demo = null; nextDemo(); $("play").focus({ preventScroll: true });
  }
  function event(name, v) {
    if (SFX[name]) SFX[name]();
    if (name === "pause") {
      const o = $("overlay"); o.className = "overlay"; o.textContent = ""; o.hidden = !v;
      if (v) { o.append(el("h2", "", "Paused")); const b = el("button", "btn gold", "Resume"); b.onclick = () => game.pause(); o.append(b); }
    }
    if (name === "crash") {
      crashTimer = 2.6;
      const o = $("overlay"); o.className = "overlay crash"; o.textContent = ""; o.hidden = false;
      o.append(el("h2", "", "Game stopped"), el("p", "", "NullReferenceException: KeyPickup.OnTriggerEnter2D: key already consumed"), el("p", "", "Restarting the level. Your bugs are saved."));
    }
    if (name === "complete") toast("Exit reached", game.found.size < 12 ? `The level is done, the hunt is not: ${12 - game.found.size} bugs left. Press R to restart the level.` : "");
  }
  function win() {
    if (!playing) return;
    const o = $("overlay"); o.className = "overlay"; o.textContent = ""; o.hidden = false;
    SFX.complete();
    o.append(el("h2", "", "All 12 found"), el("p", "", `It took you ${Math.round(hunt)} seconds. The agent averages ${mean(D.agentMean)} in its 1,000 steps, about 67 seconds of play.`));
    const row = el("div", "row"), a = el("button", "btn gold", "Hunt again"), b = el("button", "btn", "Back to the page");
    a.onclick = start; b.onclick = stop; row.append(a, b); o.append(row); a.focus();
  }
  function toast(title, text, bug) {
    const t = el("div", "toast" + (bug ? "" : " plain"));
    if (bug) t.append(el("i", "check"));
    const d = el("div"); d.append(el("strong", "", title)); if (text) d.append(el("p", "", text)); t.append(d);
    const box = $("toasts"); while (box.children.length > 1) box.firstChild.remove();
    box.append(t); setTimeout(() => t.remove(), 5200);
  }
  function slots() {
    const n = game ? game.found.size : 0; $("slots").textContent = "";
    for (let i = 1; i <= 12; i++) $("slots").append(el("i", game && game.found.has(i) ? "on" : ""));
    $("h-count").textContent = `You ${n}, agent ${mean(D.agentMean)}`;
  }
  function report() {
    if (!playing || game.crashed || game.paused) return;
    if (!game.reportVisual()) toast("Nothing to report here", "E is for things that look wrong on screen. The rest is caught when it happens.");
  }
  function restart() { if (playing) { game.reset(); $("overlay").hidden = true; crashTimer = 0; } }

  function hud(fps) {
    $("h-coins").textContent = `Coins ${game.coins}   Key ${game.hasKey ? "yes" : "no"}`;
    $("h-fps").textContent = `${fps} FPS`;
    $("h-score").textContent = `Score ${String(game.coins * 100).padStart(5, "0")}`;
    $("h-time").textContent = `Time ${hunt.toFixed(1)}`;
    $("hud").classList.toggle("overlap", game.scoreOverlaps());
  }

  /* ---------- main loop ---------- */
  let last = 0, hudAt = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
    if (!playing && (window.scrollY > stage.clientHeight || document.hidden)) return;
    clock += dt; shake -= dt; wipe -= dt;
    if (burst && (burst.t += dt) > 0.6) burst = null;
    if (playing) {
      if (game.crashed && (crashTimer -= dt) <= 0) { game.reset(); $("overlay").hidden = true; }
      const frozen = game.paused || game.crashed || wonShown && !$("overlay").hidden;
      if (!frozen) hunt += dt;
      acc += dt;
      while (acc >= 1 / 60) {
        acc -= 1 / 60;
        if (!frozen) game.step({ left: keys.left, right: keys.right, jump: keys.jump, jumpPressed });
        jumpPressed = false;
      }
      if (hunt > 1000 / 15 && !budgetShown) {
        budgetShown = true;
        if (game.found.size < 12) toast("1,000 steps used", `The agent stops here, with ${mean(D.agentMean)} bugs on average. You have ${game.found.size}. Keep going.`);
      }
      const lag = game.lagging();
      if (now - hudAt > (lag ? 300 : 120)) { hudAt = now; hud(lag ? 11 + Math.floor(Math.random() * 3) : 60); }
      if (lag && ++lagSkip % 5) return; // bug 8, felt as well as read
      paint(game, acc * 60);
    } else if (demo) paint(demo.g, calm ? 1 : tickDemo(dt));
  }
  function paint(g, alpha) {
    if (look === "3d") {
      const now = performance.now(), ms = now - frameAt; frameAt = now;
      try { view3d.render({ g, alpha, clock: calm ? 0 : clock, dt: Math.min(0.1, ms / 1000), playing, burst, wipe, shake, coarse, jump: jumpCam || wipe > 0 }); } catch (e) { return no3d(e.message); }
      jumpCam = false; if (!(playing && g.lagging())) watchSpeed(ms);
      return;
    }
    drawScene(g, alpha); drawPlayer(g, alpha); present();
  }
  function drawScene(g, alpha) {
    const vw = buf.width, max = level.w * T - vw + 1, x = g.px + (g.x - g.px) * alpha;
    const want = Math.max(0, Math.min(Math.max(0, max), x * T - vw * (playing ? 0.42 : vw > 220 ? 0.6 : 0.5)));
    cam = cam > 1e8 || wipe > 0 ? want : cam + (want - cam) * 0.14;
    const ox = max < 0 ? Math.round(max / 2) : Math.round(cam);
    A.paintSky(ctx, vw, buf.height, ox, clock);
    ctx.drawImage(bg, -ox, 0);
    A.paintThings(ctx, g, ox, clock);
  }

  const MAP = { ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right", Space: "jump", ArrowUp: "jump", KeyW: "jump" };
  addEventListener("keydown", (e) => {
    if (!playing || e.ctrlKey || e.metaKey) return;
    const onButton = document.activeElement && document.activeElement.tagName === "BUTTON" && !$("overlay").hidden;
    const k = MAP[e.code];
    if (k && !(onButton && e.code === "Space")) { e.preventDefault(); if (k === "jump" && !e.repeat) jumpPressed = true; keys[k] = true; }
    if (e.repeat) return;
    if (e.code === "KeyP") game.pause();
    if (e.code === "KeyE") report();
    if (e.code === "KeyR") restart();
    if (e.code === "Escape") stop();
  });
  addEventListener("keyup", (e) => { const k = MAP[e.code]; if (k) keys[k] = false; });
  addEventListener("blur", () => Object.keys(keys).forEach((k) => (keys[k] = false)));
  $("pad").querySelectorAll("button").forEach((b) => {
    const k = b.dataset.k;
    b.addEventListener("pointerdown", (e) => { e.preventDefault(); if (k === "pause") game.pause(); else if (k === "report") report(); else { keys[k] = true; if (k === "jump") jumpPressed = true; } });
    ["pointerup", "pointercancel", "pointerleave"].forEach((n) => b.addEventListener(n, () => { if (k in keys) keys[k] = false; }));
  });
  $("play").onclick = start; $("quit").onclick = stop;
  $("sound").onclick = (e) => { muted = !muted; e.target.textContent = muted ? "Sound off" : "Sound on"; e.target.setAttribute("aria-pressed", String(!muted)); e.target.blur(); };
  $("hint").onclick = (e) => {
    const left = Object.keys(HINTS).filter((i) => !game.found.has(Number(i)));
    if (left.length) toast("Hint", HINTS[left[Math.floor(Math.random() * left.length)]]);
    e.target.blur();
  };
  const toTop = () => window.scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" });
  $("respawn").onclick = toTop;
  document.querySelectorAll('a[href^="#"]').forEach((a) => a.addEventListener("click", (e) => { // a srcdoc iframe has no URL of its own to put a hash on
    e.preventDefault(); const t = $(a.getAttribute("href").slice(1)); if (t) t.scrollIntoView({ behavior: calm ? "auto" : "smooth" });
  }));

  /* ---------- the bugs ---------- */
  let dexAt = (D.bugs.find((b) => b.id === 5 && b.clip) || D.bugs[0]).id;
  function pips(n, of) { const p = el("span", "pips"); p.setAttribute("aria-label", `found in ${n} of ${of} runs`); for (let i = 0; i < of; i++) p.append(el("i", i < n ? "on" : "")); return p; }
  function renderDex() {
    const ul = $("dex-list"); ul.textContent = "";
    D.bugs.forEach((b) => {
      const li = el("li"), bt = el("button"); bt.setAttribute("aria-pressed", String(b.id === dexAt));
      bt.append(el("span", "n", b.id), el("span", "", b.name), pips(b.hits, D.agentRuns));
      bt.onclick = () => { dexAt = b.id; renderDex(); ul.children[b.id - 1].firstChild.focus({ preventScroll: true }); }; li.append(bt); ul.append(li);
    });
    const b = D.bugs[dexAt - 1], v = $("dex-view"); v.textContent = "";
    const s = el("div", "screen" + (b.clip ? "" : " none"));
    if (b.clip) { const i = el("img"); i.src = b.clip; i.alt = `Clip recorded before the bug: ${b.name}`; i.loading = "lazy"; i.onerror = () => { i.remove(); s.classList.add("none"); }; s.append(i); }
    v.append(s, el("h3", "", b.name), el("p", "", b.what));
    const who = b.hits ? `The agent found it in ${b.hits} of ${D.agentRuns} runs.` : `The agent never found it in ${D.agentRuns} runs.`;
    v.append(el("p", "", b.clip ? `${who} This clip is from the ${b.clipWho}, step ${b.clipStep}.` : who));
    if (mine.has(b.id)) v.append(el("p", "found-tag", "You found this one."));
    else { const p = el("button", "btn gold", "Find it yourself"); p.onclick = () => { start(); toast("Hint", HINTS[b.id]); }; v.append(p); }
  }
  const never = D.bugs.filter((b) => !b.hits).length;
  $("bugs-lead").textContent = `All 12 were planted on purpose in the Unity version, and in the copy above. The squares show how many of ${D.agentRuns} agent runs caught each one. The agent missed ${never} of them every time.`;
  renderDex();

  /* ---------- a run ---------- */
  let run = null, at = 0, timer = null, shownClip = null;
  const mapGame = new Game(level, { human: true });
  function paintMap() {
    const m = $("map"), c = m.getContext("2d"); m.width = level.w * T; m.height = (level.h + 1) * T;
    A.paintSky(c, m.width, m.height, 0, 0); c.drawImage(A.paintLevel(level, 1), 0, 0); A.paintThings(c, mapGame, 0, 0);
  }
  function pickRun(i) {
    pauseRun(); run = D.runs[i]; at = 0; shownClip = null;
    $("run-facts").textContent = `${run.steps} steps, ${run.tiles} tiles covered, ${run.bugs.length} bugs reported`;
    $("scrub").max = Math.max(0, run.log.length - 1);
    $("ticks").textContent = "";
    run.bugs.forEach((b) => { const t = el("i"), k = logAt(b.step); t.style.left = `${(k / Math.max(1, run.log.length - 1)) * 100}%`; $("ticks").append(t); });
    show();
  }
  const logAt = (step) => { const i = run.log.findIndex((d) => d[0] >= step); return i < 0 ? run.log.length - 1 : i; };
  function show() {
    const d = run.log[at], step = d ? d[0] : run.steps;
    $("scrub").value = at;
    $("say-goal").textContent = d ? d[1] || "Exploring" : "No log for this run";
    $("say-why").textContent = d ? d[2] : ""; $("say-did").textContent = d ? d[3] : "";
    const seen = run.bugs.filter((b) => b.step <= step || at === run.log.length - 1);
    $("run-step").textContent = `Step ${step} of ${run.steps}, ${seen.length} ${seen.length === 1 ? "bug" : "bugs"} so far`;
    const pins = $("pins"), cur = seen[seen.length - 1];
    if (pins.dataset.run !== run.id || pins.children.length > seen.length) { pins.textContent = ""; pins.dataset.run = run.id; }
    seen.slice(pins.children.length).forEach((b) => {
      const p = el("button", "pin check"); p.title = b.title; p.setAttribute("aria-label", `${b.title}, step ${b.step}`);
      p.style.left = `${Math.min(98.5, Math.max(1.5, (b.x + PW / 2) / level.w * 100))}%`; p.style.top = `${Math.min(96, Math.max(3, (b.y + PH / 2) / (level.h + 1) * 100))}%`;
      if (!run.onMap) p.hidden = true;
      p.onclick = () => { pauseRun(); at = logAt(b.step); show(); }; pins.append(p);
    });
    [...pins.children].forEach((p, i) => p.classList.toggle("cur", i === seen.length - 1));
    const key = cur ? cur.title + cur.step : "none";
    if (key !== shownClip) {
      shownClip = key; const f = $("run-clip"); f.textContent = "";
      if (cur && cur.clip) { const im = el("img"); im.src = cur.clip; im.alt = "Clip recorded before the bug"; im.onerror = () => im.remove(); f.append(im); }
      f.append(el("figcaption", "", cur ? `Bug at step ${cur.step}: ${cur.title} (${cur.severity}).` : "No bug found yet at this point in the run."));
    }
  }
  function pauseRun() { clearInterval(timer); timer = null; $("run-play").textContent = "Play"; }
  $("run-play").onclick = () => {
    if (timer) return pauseRun();
    if (at >= run.log.length - 1) at = 0;
    $("run-play").textContent = "Pause"; show();
    timer = setInterval(() => { if (at >= run.log.length - 1) return pauseRun(); at++; show(); }, 1500);
  };
  $("run-next").onclick = () => {
    const step = run.log[at] ? run.log[at][0] : 0, b = run.bugs.find((x) => logAt(x.step) > at && x.step > step);
    if (!b) return; at = logAt(b.step); show();
  };
  $("scrub").oninput = (e) => { pauseRun(); at = Number(e.target.value); show(); };
  if (D.runs.length) {
    D.runs.forEach((r, i) => { const o = el("option", "", `${r.who}, ${r.bugs.length} ${r.bugs.length === 1 ? "bug" : "bugs"} (${r.id})`); o.value = i; $("run-select").append(o); });
    $("run-select").onchange = (e) => pickRun(Number(e.target.value));
    paintMap(); pickRun(0); A.sprite($("face").getContext("2d"), "stand", 0, 0, false);
  } else $("run").hidden = true;

  /* ---------- scores ---------- */
  D.stages.forEach((s) => {
    const box = el("article", "stage"); box.append(el("h3", "", s.name), el("p", "", s.note));
    s.rows.forEach((r) => {
      const b = el("div", "bar12" + (r.agent ? " agent" : "")); b.append(el("span", "", r.who), el("span", "", `${mean(r.found)} of 12`));
      const cells = el("div", "cells"); cells.setAttribute("aria-hidden", "true");
      for (let i = 0; i < 12; i++) { const c = el("i"); c.style.setProperty("--p", `${Math.max(0, Math.min(1, r.found - i)) * 100}%`); cells.append(c); }
      b.append(cells); box.append(b);
    });
    $("stages").append(box);
  });
  D.notes.forEach((n) => $("score-note").append(el("p", "", n)));
  D.clips3d.forEach((c) => { const f = el("figure"), i = el("img"); i.src = c.src; i.loading = "lazy"; i.alt = c.text; i.onerror = () => f.remove(); f.append(i, el("figcaption", "", c.text)); $("clips3d").append(f); });

  /* ---------- page layers ---------- */
  const paintLayer = (sel, base, dark, light, above, n) => { const s = document.querySelector(sel); s.style.backgroundImage = A.texture(base, dark, light, 64, n, 4); s.style.setProperty("--edge", A.edge(above, 4)); };
  paintLayer(".soil", "#4d3022", "#432919", "#593a2a", A.C.soil, 34);
  paintLayer(".stone", "#38445a", "#303b4f", "#424f67", "#4d3022", 26);
  paintLayer(".deep", "#1d2036", "#181a2d", "#252944", "#38445a", 20);

  addEventListener("resize", resize);
  window.__playtester = { get game() { return game; }, get look() { return look; }, get light() { return !!view3d && view3d.light; }, autoQuality: true, start, stop, setLook };
  setLook(look); nextDemo(); requestAnimationFrame(frame);
})();
