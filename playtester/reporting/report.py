"""Turn a finished run into verified bug reports, clips and metrics on disk."""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..oracles.rules import OracleSuite

SEVERITY = {"crash": "critical", "softlock": "high", "out_of_bounds": "high", "physics": "high", "clipping": "medium", "collision": "medium",
            "stuck": "medium", "logic": "medium", "performance": "low", "visual": "low"}


MAX_REPLAY = 1500  # longer input histories are not worth replaying at report time


def verify_repro(bug: dict[str, Any], cfg, env=None) -> bool:
    """Replay the recorded inputs from the same start; the bug is confirmed if the same oracle fires.

    On the mock a fresh game is built. On a Unity build the run's own game process is reused: it is
    reset to the bug's start point (spawn or debug checkpoint) and fed the same actions, so the
    finding has to come back from the game itself, not from the agent's memory. Findings made only
    by the vision model (no rule oracle) are left unverified.
    """
    actions = bug["replay"]["actions"]
    if bug["source"] != "rule" or not actions or len(actions) > MAX_REPLAY:
        return False
    own_env = False
    if cfg.unity_build_path:
        if env is None or getattr(env, "crashed_hard", False):
            return False  # the game process is gone (a hard crash): nothing to replay on
    else:
        from ..env.mock_game import MockPlatformer

        env, own_env = MockPlatformer(cfg.bug_seed, seed=cfg.seed, render=False,
                                      level=getattr(cfg, "level", 1)), True
    oracles = OracleSuite()
    try:
        env.reset(checkpoint=bug["replay"]["checkpoint"])
        for a in actions:
            obs = env.step(a)
            if any(f.kind == bug["kind"] for f in oracles.check(obs.step, a, obs.state)):
                return True
    except Exception:
        return False
    finally:
        if own_env:
            env.close()
    return False


def save_clip(frames, path: Path) -> str | None:
    if not frames:
        return None
    frames = frames[-30:]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=90, loop=0, optimize=False)
    return path.name


def write_run(rt, final: dict[str, Any]) -> dict[str, Any]:
    cfg = rt.cfg
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + __import__("uuid").uuid4().hex[:4]
    out = Path(cfg.out_dir) / run_id
    (out / "clips").mkdir(parents=True, exist_ok=True)

    bugs = []
    for sig, b in rt.bugs.bugs.items():
        b = dict(b)
        b["severity"] = SEVERITY.get(b["kind"], "low")
        if b["kind"] == "crash" and b["evidence"].get("game_stopped") is False:
            b["severity"] = "high"      # an error in the log while the game kept running
        if b["evidence"].get("only_jumping_helps"):
            b["severity"] = "low"
        b["reproduced"] = rt.verify(b, cfg) if hasattr(rt, "verify") else verify_repro(b, cfg, rt.env)
        b["seconds_to_find"] = round(rt.bug_times.get(sig, 0.0), 2)
        # error messages can hold characters Windows does not allow in file names, and can be long
        safe = f"{len(bugs) + 1:02d}_" + re.sub(r"[^A-Za-z0-9_-]+", "_", sig.replace(" ", ""))[:70]
        b["clip"] = save_clip(rt.clips.get(sig, []), out / "clips" / f"{safe}.gif")
        b["replay_length"] = len(b["replay"]["actions"])
        bugs.append(b)
    bugs.sort(key=lambda b: b["step"])

    usage = asdict(rt.llm.usage) if rt.llm is not None and hasattr(rt.llm, "usage") else {}
    metrics = {
        "run_id": run_id, "game": rt.env.name, "level": getattr(cfg, "level", 1), "bug_seed": cfg.bug_seed,
        "llm": f"{cfg.llm_provider}/{cfg.llm_model}" if cfg.use_llm else f"none ({cfg.policy} policy)",
        "steps": final.get("step", 0), "decisions": final.get("decisions", 0),
        "coverage_tiles": rt.coverage.size, "levels_completed": rt.levels_completed,
        "bugs_found": len(bugs), "bugs_confirmed": sum(b["reproduced"] for b in bugs),
        "bugs_by_kind": {k: sum(b["kind"] == k for b in bugs) for k in SEVERITY if any(b["kind"] == k for b in bugs)},
        "chosen_by_model": sum(e.get("chosen_by") == "model" for e in final.get("log", [])),
        "dismissed": getattr(rt, "dismissed", []),
        "wall_seconds": round(time.time() - rt.t0, 1), "llm_usage": usage,
        "reflections": final.get("reflections", []),
    }
    (out / "bugs.json").write_text(json.dumps(bugs, indent=2))
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (out / "decisions.jsonl").write_text("\n".join(json.dumps(e) for e in final.get("log", [])))
    (out / "report.md").write_text(render_markdown(metrics, bugs))
    metrics["dir"] = str(out)
    return metrics


def render_markdown(m: dict[str, Any], bugs: list[dict[str, Any]]) -> str:
    lines = [f"# Playtest run {m['run_id']}", "",
             f"- Game: {m['game']} (bug seed {m['bug_seed'] or 'clean'})",
             f"- Model: {m['llm']}",
             f"- Steps: {m['steps']}, decisions: {m['decisions']}, tiles covered: {m['coverage_tiles']}",
             f"- Bugs found: {m['bugs_found']} ({m['bugs_confirmed']} reproduced by replay)", ""]
    for i, b in enumerate(bugs, 1):
        lines += [f"## {i}. [{b['severity']}] {b['title']}", "",
                  f"- Type: {b['kind']} (detected by {b['source']})",
                  f"- Found at step {b['step']}, position {b['position']}, area `{b['zone']}`",
                  f"- Reproduced by input replay: {'yes' if b['reproduced'] else 'not verified'}",
                  f"- Repro: reset{' to checkpoint ' + b['replay']['checkpoint'] if b['replay']['checkpoint'] else ''},"
                  f" then replay {b['replay_length']} recorded inputs",
                  f"- Clip: `clips/{b['clip']}`" if b["clip"] else "- Clip: none", ""]
    return "\n".join(lines)
