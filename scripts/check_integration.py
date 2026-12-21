"""Check a third-party game's playtester adapter before spending a model on it.

Visits every start point and checks that the player arrives there, can move, can turn by about 45 degrees and can
pause and unpause. Saves one picture per start point, to be looked at by a person.

    python scripts/check_integration.py --game path/to/Game.exe --out results/check_chop
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from playtester.env.protocol_env import ProtocolEnv


def turn_error(before: float, after: float, wanted: float) -> float:
    return abs((after - before - wanted + 540) % 360 - 180)


def check_place(env: ProtocolEnv, place: str | None, out: Path) -> dict:
    s0 = env.reset(checkpoint=place)
    s0.frame.save(out / f"{(place or 'spawn').replace(' ', '_')}.jpg")
    a = s0.state
    yaw = env.step("turn_right").state["yaw"]
    best = 0.0
    for heading in range(4):        # a start point may face a wall: try four directions
        start = env.step("noop").state
        for _ in range(6):
            s = env.step("forward").state
        best = max(best, math.dist((start["x"], start["z"]), (s["x"], s["z"])))
        if best > 1.0:
            break
        for _ in range(2):
            env.step("turn_right")
    return {"place": place or "spawn", "zone": a["zone"], "mode": a.get("mode"), "grounded": a["grounded"],
            "inside_geometry": a.get("inside_geometry"), "turn_error": round(turn_error(a["yaw"], yaw, 45), 1),
            "moved_m": round(best, 2), "fps": a["fps"], "errors": a["errors"][:3]}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--game", required=True, help="path to a build, or 'connect' for a game that is already running")
    p.add_argument("--out", default="results/check_integration")
    p.add_argument("--port", type=int, default=7777)
    p.add_argument("--only", default="", help="only start points containing this text")
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    env = ProtocolEnv(build_path="" if a.game == "connect" else a.game, port=a.port, connect_timeout=90)
    rows, failed = [], []
    try:
        print(env.info["game"], env.info["engine"], len(env.teleports), "start points")
        for place in [None] + [t for t in env.teleports if a.only in t]:
            try:
                r = check_place(env, place, out)
            except Exception as err:
                r = {"place": place or "spawn", "failed": f"{type(err).__name__}: {err}"}
            r["ok"] = ("failed" not in r and r["grounded"] and not r["inside_geometry"] and r["moved_m"] > 1.0
                       and r["turn_error"] < 15)
            rows.append(r)
            print("ok  " if r["ok"] else "FAIL", json.dumps(r), flush=True)
        env.reset()
        paused = env.step("pause").state["paused"]
        resumed = not env.step("pause").state["paused"]
        rows.append({"place": "pause and unpause", "ok": bool(paused and resumed)})
        print("ok  " if paused and resumed else "FAIL", "pause and unpause", paused, resumed)
    finally:
        env.close()
        (out / "check.json").write_text(json.dumps(rows, indent=1))
    failed = [r["place"] for r in rows if not r["ok"]]
    print(f"{len(rows) - len(failed)}/{len(rows)} checks passed", failed or "")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
