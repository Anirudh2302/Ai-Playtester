"""Check a 3D game against the playtester protocol and the seeded-bug scripts (conformance + parity).

    python scripts/check_game3d.py --game mock
    python scripts/check_game3d.py --game unity3d/Builds/Windows/GlitchCity.exe
    python scripts/check_game3d.py --game mock --level 2   # map 2, the held-out harbour district
    python scripts/check_game3d.py --game connect            # a game already running (e.g. Unity Play mode)

Checks: the handshake and required state keys, frames decode, an unknown command is an error reply (not a dropped
connection), lockstep determinism (the same actions from the same reset end in the same place), and for every seeded
bug script: caught with the bug on, no findings with it off. Saves a frame per check to --out for a visual look.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playtester.cli import open_game3d  # noqa: E402
from playtester.config import RunConfig  # noqa: E402
from playtester.env.protocol_env import ProtocolError  # noqa: E402
from playtester.eval.bug_scripts3d import play_script, scripts_for, teleport_for  # noqa: E402
from playtester.eval.ground_truth3d import seeded_3d  # noqa: E402
from playtester.sdk import REQUIRED_STATE  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="mock")
    ap.add_argument("--port", type=int, default=7777)
    ap.add_argument("--out", default="results/check3d")
    ap.add_argument("--bugs", default="", help="only these bug scripts, e.g. 1,5")
    ap.add_argument("--level", type=int, default=1, help="map: 1 = town centre, 2 = harbour district (held out)")
    a = ap.parse_args()
    SCRIPTS, SEEDED_3D, spot = scripts_for(a.level), seeded_3d(a.level), lambda n: teleport_for(n, a.level)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    env = open_game3d(a.game, a.port, RunConfig(bug_seed=[], level=a.level))
    results: list[dict] = []

    def record(name: str, ok: bool, detail: str = "") -> None:
        results.append({"check": name, "ok": ok, "detail": detail})
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")

    def save(name: str, obs) -> None:
        if obs.frame is not None:
            obs.frame.save(out / f"{name}.png")

    info = env.info
    record("hello", info.get("protocol") == 1 and bool(env.actions) and bool(env.teleports),
           f"game={info.get('game')} engine={info.get('engine')} actions={len(env.actions)} teleports={len(env.teleports)}")
    env.call("set_bugs", ids=[])
    t0 = time.time()
    obs = env.reset()
    missing = [k for k in REQUIRED_STATE if k not in obs.state]
    record("reset state keys", not missing, f"missing={missing}" if missing else f"zone={obs.state.get('zone')}")
    record("frame decodes", obs.frame is not None, f"size={getattr(obs.frame, 'size', None)}")
    save("spawn", obs)
    try:
        env.call("teleport_everywhere")
        record("unknown command is an error", False, "the game accepted it")
    except ProtocolError:
        record("unknown command is an error", True)
    p0 = (obs.state["x"], obs.state["z"])
    for _ in range(5):
        obs = env.step("forward")
    moved = math.dist(p0, (obs.state["x"], obs.state["z"]))   # any spawn heading: map 3 spawns facing east
    record("forward moves the player", moved > 0.5, f"moved {moved:.2f} m")
    save("after_forward", obs)
    steps_per_s = 6 / max(1e-6, time.time() - t0)
    record("speed", True, f"{steps_per_s:.1f} steps/s")

    for tp in env.teleports:
        obs = env.reset(checkpoint=tp)
        save(f"tp_{tp}", obs)
    record("teleports", True, f"{len(env.teleports)} frames saved")

    try:
        path = env.nav_path(spot("market"))
        record("nav_path", bool(path.get("points")), f"reachable={path.get('reachable')} points={len(path.get('points', []))}")
    except ProtocolError as err:
        record("nav_path", False, str(err))

    script = ["forward"] * 6 + ["turn_right"] + ["forward"] * 6 + ["jump"] + ["noop"] * 4
    ends = []
    for _ in range(2):
        last, _ = play_script(env, script, spot("plaza"))
        ends.append((last.state["x"], last.state["y"], last.state["z"]))
    drift = math.dist(*ends)
    record("lockstep determinism", drift < 0.05, f"end positions differ by {drift:.3f} m")

    wanted = {int(b) for b in a.bugs.split(",") if b} or set(SCRIPTS)
    for bug_id in sorted(wanted & set(SCRIPTS)):
        checkpoint, actions = SCRIPTS[bug_id]
        env.call("set_bugs", ids=[bug_id])
        last, found = play_script(env, actions, checkpoint)
        save(f"bug{bug_id}_on", last)
        hit = any(SEEDED_3D[bug_id][1](b) for b in found)
        record(f"bug {bug_id} caught when on", hit, json.dumps([f"{b['kind']}:{b['title'][:50]}@{b['zone']}" for b in found])[:300])
        env.call("set_bugs", ids=[])
        last, clean = play_script(env, actions, checkpoint)
        record(f"bug {bug_id} script clean when off", not clean, json.dumps([f"{b['kind']}:{b['title'][:50]}" for b in clean])[:300])

    env.call("set_bugs", ids=[9])
    save("bug9_on_billboard", env.reset(checkpoint=spot("billboard")))
    env.call("set_bugs", ids=[])
    save("bug9_off_billboard", env.reset(checkpoint=spot("billboard")))

    env.close()
    (out / "report.json").write_text(json.dumps(results, indent=1))
    failed = [r for r in results if not r["ok"]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed; frames and report.json in {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
