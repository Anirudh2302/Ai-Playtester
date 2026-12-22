"""Record a playtest for the demo video: full-resolution game frames plus a timeline of what the agent thought.

    python scripts/record_demo.py --game unity3d/Builds/Windows/GlitchCity.exe --level 3 --out demo/recording

Writes, under --out:
  llm/frames/000000.jpg ...   every frame the agent's steps rendered (the game's -playtester-record flag)
  llm/timeline.jsonl          one line per game call, model answer and new finding, in order, with the frame index
  llm/run/                    the run's normal outputs (bugs.json, report.md, decisions, survey, clips)
  random/...                  the same for a short random-input run, for contrast
and zips it all into <out>.zip. Needs a build with the SDK's recorder (any build from 2026-12-17 on).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playtester.agent.memory import BugMemory  # noqa: E402
from playtester.agent3d import graph as graph3d  # noqa: E402
from playtester.config import RunConfig  # noqa: E402
from playtester.env.protocol_env import ProtocolEnv  # noqa: E402
from playtester.eval.ground_truth3d import seeded_3d  # noqa: E402

LOG: list[dict] = []
LAST = {"rec_frame": -1}
T0 = time.time()


def log(**kw) -> None:
    LOG.append({"t": round(time.time() - T0, 2), "rec_frame": LAST["rec_frame"], **kw})


class TimelineEnv:
    """The protocol env, logging every reset and step with the recorded frame it ended on."""

    def __init__(self, env):
        self._env = env

    def __getattr__(self, name):
        return getattr(self._env, name)

    def _seen(self, obs, **kw):
        s = obs.state
        LAST["rec_frame"] = s.get("rec_frame", LAST["rec_frame"])
        log(**kw, zone=s.get("zone"), x=s.get("x"), z=s.get("z"), coins=s.get("coins"), fps=s.get("fps"),
            deaths=s.get("deaths"))
        return obs

    def reset(self, *a, **kw):
        return self._seen(self._env.reset(*a, **kw), call="reset", checkpoint=kw.get("checkpoint"))

    def step(self, action, *a, **kw):
        return self._seen(self._env.step(action, *a, **kw), call="step", action=action)


class TimelineLLM:
    """The model client, logging what each call was for and what the model answered."""

    def __init__(self, llm):
        self._llm, self._last = llm, ""

    def __getattr__(self, name):
        return getattr(self._llm, name)

    def json_chat(self, system, user, images=None):
        t = time.time()
        out = self._llm.json_chat(system, user, images)
        kind = ("survey" if user.startswith("Survey") else "inspect" if user.startswith("This is one view")
                else "reflect" if user.startswith("The last ") else "decide")
        masked = kind == "inspect" and user == self._last      # the same question again: the player is painted out
        self._last = user
        if kind == "decide" and isinstance(out, dict):     # turn the menu number into words for the video
            picked = next((ln for ln in user.splitlines() if ln.startswith(f"{out.get('choice')}. ")), "")
            out = {**out, "picked": picked.partition(". ")[2].partition(":")[0]}
        extra = {"place": user.split('"')[1]} if kind == "survey" else {}
        log(call="llm", kind=kind, masked=masked, seconds=round(time.time() - t, 2), answer=out, **extra)
        return out


def patch_findings() -> None:
    add = BugMemory.add

    def logged_add(self, finding, replay):
        new = add(self, finding, replay)
        if new:
            log(call="finding", kind=finding.kind, title=finding.title, zone=finding.zone, source=finding.source)
        return new
    BugMemory.add = logged_add

    verify = graph3d.Runtime3D.verify

    def logged_verify(self, bug, cfg):
        if not any(e.get("call") == "verify_start" for e in LOG):
            log(call="verify_start")
        ok = verify(self, bug, cfg)
        log(call="verified", title=bug.get("title"), ok=ok)
        return ok
    graph3d.Runtime3D.verify = logged_verify


def record(name: str, a, use_llm: bool, steps: int, out: Path) -> None:
    LOG.clear()
    LAST["rec_frame"] = -1
    frames = (out / name / "frames").resolve()
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    seeded = list(seeded_3d(a.level))
    cfg = RunConfig(bug_seed=seeded, max_steps=steps, level=a.level, seed=0, use_llm=use_llm,
                    policy="explorer" if use_llm else "random", out_dir=str(out / name / "runs"))
    llm = None
    if use_llm:
        from playtester.llm import make_client
        llm = TimelineLLM(make_client(cfg.llm_provider, cfg.llm_model, cfg.llm_api_key))
    env = TimelineEnv(ProtocolEnv(build_path=a.game, bug_seed=seeded, port=a.port, level=a.level,
                                  launch_args=["-playtester-record", str(frames)]))
    log(call="start", setup=name, level=a.level, steps=steps)
    summary = graph3d.run_playtest3d(cfg, env, llm=llm)
    log(call="end", bugs=summary.get("bugs_found"), confirmed=summary.get("bugs_confirmed"))
    cut = next((e["rec_frame"] for e in LOG if e.get("call") == "verify_start"), None)
    if cut is not None:   # the replay check re-plays every finding: not needed in the video, and it doubles the size
        for f in frames.glob("*.jpg"):
            if int(f.stem) > cut:
                f.unlink()
    (out / name / "timeline.jsonl").write_text("\n".join(json.dumps(e) for e in LOG) + "\n")
    run_dir = Path(summary["dir"])
    shutil.copytree(run_dir, out / name / "run", dirs_exist_ok=True)
    print(f"{name}: {len(list(frames.glob('*.jpg')))} frames, {len(LOG)} timeline lines, run {run_dir}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--game", required=True)
    p.add_argument("--port", type=int, default=7777)
    p.add_argument("--level", type=int, default=3)
    p.add_argument("--steps", type=int, default=600)
    p.add_argument("--random-steps", type=int, default=200)
    p.add_argument("--out", default="demo/recording")
    a = p.parse_args()
    out = Path(a.out)
    patch_findings()
    record("llm", a, True, a.steps, out)
    if a.random_steps:
        record("random", a, False, a.random_steps, out)
    archive = shutil.make_archive(str(out), "zip", root_dir=out)
    print("Wrote", archive)


if __name__ == "__main__":
    main()
