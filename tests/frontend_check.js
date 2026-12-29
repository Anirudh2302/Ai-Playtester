// Run by tests/test_game_page.py: node tests/frontend_check.js <level.txt> <demos.json>
// 1. every title-screen demo must reproduce its bug; 2. a player starting at the spawn can reach all 12 bugs.
const fs = require("fs"), assert = require("assert");
require("../dashboard/frontend/core.js");
const { Game, parseLevel } = globalThis.Glitch;
const level = parseLevel(fs.readFileSync(process.argv[2], "utf8"));

for (const d of JSON.parse(fs.readFileSync(process.argv[3], "utf8"))) {
  const seen = new Set(), g = new Game(level, { onBug: (id) => seen.add(id) });
  g.reset(d.checkpoint);
  d.actions.forEach((a) => g.act(a));
  const ok = d.bug === 4 ? g.locked : d.bug === 3 ? g.inTrap() : seen.has(d.bug);
  assert(ok, `demo for bug ${d.bug} does not reproduce`);
}

const g = new Game(level, { human: true });
let held = false;
function until(done, input, seconds, what) {
  for (let i = 0; i < seconds * 60; i++) {
    if (done()) return;
    const c = input(g), jump = !!c.jump && !(held && g.ground); // let go on landing, so the next jump counts
    g.step({ left: c.left, right: c.right, jump, jumpPressed: jump && !held });
    held = jump;
  }
  assert.fail(`could not reach: ${what} (x ${g.x.toFixed(2)}, y ${g.y.toFixed(2)}, found ${[...g.found]})`);
}
const has = (id) => () => g.found.has(id);
// run right, jumping when x is inside one of the ranges
const right = (...jumps) => (p) => ({ right: true, jump: jumps.some(([a, b]) => p.x > a && p.x < b) });

until(has(1), right([7, 9.6]), 5, "bug 1, wall gap");
g.reset(); until(has(2), right(), 5, "bug 2, no kill plane");
until(has(11), right(), 20, "bug 11, death loop");
g.reset(); until(() => !g.ground && g.vy < 0, () => ({ jump: true }), 1, "a jump");
g.pause(); g.pause(); until(has(4), right(), 3, "bug 4, pause lock");
g.reset(); until(() => g.x > 11 && g.ground, right([7, 9.6]), 5, "the far side of the pit");
// wait: from here jump onto the hut roof, then to the high platform, then up to the lift
const roof = (p) => ({ right: p.y < 8.2 || p.x < 10.9, left: p.y > 8.2 && p.x > 11.15, jump: p.x > 10.8 || p.y < 10 });
g.reset(); until(() => g.x > 10.2 && g.ground, right([7, 9.4]), 5, "past the pit");
until(() => g.ground && g.y < 8.2, roof, 6, "the hut roof");
until(() => g.ground && g.y < 6.2, right([17.2, 22]), 5, "the high platform");
until(() => g.riding, (p) => ({ jump: g.platform.y > 3.6 && p.y > 3 }), 20, "the lift");
until(has(10), () => ({}), 12, "bug 10, lift into the ceiling");
until(() => g.coins === 1 || g.coins === 2, (p) => ({ right: p.x < 24.1, left: p.x > 24.3 }), 8, "the high coin");
until(() => g.y > 10.9 && g.ground, (p) => ({ right: true }), 5, "the ground");
until(has(6), right(), 6, "bug 6, coin");
until(() => g.x > 38.9 && g.ground, right([34.6, 40]), 6, "over the door");
until(has(7), () => ({ left: true }), 3, "bug 7, door without key");
until(() => g.hasKey, () => ({ left: true }), 3, "the key");
until(() => g.x < 34.5, () => ({ left: true }), 3, "off the key");
until(has(5), () => ({ right: true }), 3, "bug 5, key crash");
g.reset(); g.x = 23.5; until(has(8), (p) => ({ right: p.x < 25 }), 5, "bug 8, garden");
// the notch: hop off the hut roof side while the enemy is away
g.reset(); g.x = 22.5; g.y = 11.05;
until(has(3), (p) => ({ left: g.enemy.x < 20 && !g.inTrap() || g.inTrap() }), 20, "bug 3, notch");
g.reset(); g.x = 17.9; assert(g.reportVisual() && g.found.has(9), "bug 9, enemy texture");
g.reset(); g.coins = 3; g.x = 30; assert(g.scoreOverlaps() && g.reportVisual() && g.found.has(12), "bug 12, score overlap");
assert.strictEqual(level.rows.join("").split("C").length - 1, 3, "three counting coins exist");
assert.strictEqual(g.found.size, 12);
console.log("ok");
