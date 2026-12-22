"""The 3D agent end to end on the mock town: probes find the seeded bugs, a clean build gives no rule findings."""
import json
from pathlib import Path

import pytest

from playtester.agent3d.graph import run_playtest3d
from playtester.agent3d.probes import PROBES3D
from playtester.cli import open_game3d
from playtester.config import RunConfig
from playtester.eval.ground_truth3d import SEEDED_3D


class ProbeLLM:
    """Stands in for the vision model: runs each QA probe once, then explores."""

    def __init__(self):
        self.i = 0

    def json_chat(self, system, user, images=None):
        if user.startswith("This is one view"):      # the look_around inspection: this stand-in sees nothing
            return {"bugs": []}
        if user.startswith("Survey"):                # the survey: this stand-in recognises nothing
            return {"fits": []}
        names = list(PROBES3D)
        self.i += 1
        if self.i <= len(names):
            return {"subgoal": names[self.i - 1], "tool": {"name": "probe", "test": names[self.i - 1]}}
        return {"tool": {"name": "explore", "steps": 20}}


def play(bugs, tmp_path, llm=True):
    cfg = RunConfig(bug_seed=bugs, max_steps=450, use_llm=llm, out_dir=str(tmp_path))
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=ProbeLLM() if llm else None)
    return summary, json.loads(Path(summary["dir"], "bugs.json").read_text())


def test_probes_find_most_seeded_bugs_and_replay_confirms_them(tmp_path):
    seeded = list(SEEDED_3D)
    summary, bugs = play(seeded, tmp_path)
    found = {i for i in seeded if any(SEEDED_3D[i][1](b) for b in bugs)}
    assert len(found) >= 9, found
    assert all(any(SEEDED_3D[i][1](b) for i in seeded) for b in bugs)  # no false positives
    assert summary["bugs_confirmed"] >= len(bugs) - 1                    # nearly every finding replays


def test_clean_town_gives_no_findings(tmp_path):
    _, bugs = play([], tmp_path)
    assert bugs == []


class LoopingLLM:
    """What qwen3-vl:4b did on the first Unity benchmark: the same probe every time, plus HUD-reading 'bugs'."""

    def json_chat(self, system, user, images=None):
        return {"subgoal": "check coins", "tool": {"name": "probe", "test": "collect_and_check", "at": "plaza"},
                "anomalies": ["UI shows 'Coins 0' but a coin is visually present", "The coin counter does not update"]}


def test_a_looping_model_is_redirected_and_hud_reports_are_dropped(tmp_path):
    cfg = RunConfig(bug_seed=list(SEEDED_3D), max_steps=450, use_llm=True, out_dir=str(tmp_path))
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=LoopingLLM())
    bugs = json.loads(Path(summary["dir"], "bugs.json").read_text())
    assert not [b for b in bugs if b["kind"] == "visual"]          # HUD readings never become bug reports
    found = {i for i in SEEDED_3D if any(SEEDED_3D[i][1](b) for b in bugs)}
    assert len(found) >= 6, found                                     # the loop is broken: other probes ran


class SeesThingsLLM(LoopingLLM):
    """Claims a floating object in every look_around view. With `real` False the claim is about the player, so it
    disappears once the player's screen area is masked (the masked frame has a grey block in the centre)."""

    def __init__(self, real):
        self.real = real

    def json_chat(self, system, user, images=None):
        if user.startswith("This is one view"):
            masked = images and images[0].getpixel((images[0].width // 2, int(images[0].height * 0.6))) == (128, 128, 128)
            if masked and not self.real:
                return {"bugs": []}
            return {"bugs": [{"what": "blue object floating in air", "category": "floating_object", "confidence": 0.98}],
                    "anomalies": ["blue object floating in air"]}
        return {"tool": {"name": "probe", "test": "look_around"}, "anomalies": ["blue object floating in air"]}


@pytest.mark.parametrize("real", [False, True])
def test_visual_claims_must_survive_masking_the_player_and_are_filed_once(tmp_path, real):
    cfg = RunConfig(bug_seed=[], max_steps=200, use_llm=True, out_dir=str(tmp_path))
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=SeesThingsLLM(real))
    visual = [b for b in json.loads(Path(summary["dir"], "bugs.json").read_text()) if b["kind"] == "visual"]
    assert len(visual) == (1 if real else 0)   # the player was the 'bug', or one report with later sightings attached


class SurveyLLM(ProbeLLM):
    """ProbeLLM that, in the survey, names the probes that fit each map-2 place (as a seeing model would)."""

    FITS = {"depot": ["door_without_key"], "kiosk": ["double_interact"], "pallets": ["push_props"],
            "loading_bay": ["squeeze_corners"], "fountain": ["collect_and_check"], "harbor": ["die_and_respawn"]}

    def json_chat(self, system, user, images=None):
        if user.startswith("Survey"):
            place = user.split('"')[1]
            return {"sees": place, "fits": self.FITS.get(place, [])}
        return super().json_chat(system, user, images)


@pytest.mark.parametrize("surveyed", [False, True])
def test_survey_places_probes_on_a_map_whose_names_it_has_never_seen(tmp_path, surveyed):
    from playtester.eval.ground_truth3d import seeded_3d

    seeded = seeded_3d(2)
    cfg = RunConfig(bug_seed=list(seeded), max_steps=450, use_llm=True, out_dir=str(tmp_path), level=2)
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=SurveyLLM() if surveyed else ProbeLLM())
    bugs = json.loads(Path(summary["dir"], "bugs.json").read_text())
    found = {i for i in seeded if any(seeded[i][1](b) for b in bugs)}
    placed = {5, 7, 10, 12}            # bugs only a probe run at the right place can find
    assert (placed <= found) if surveyed else not (placed & found), found


class ExploringLLM:
    """What qwen3-vl:4b did in the v7.1 round: "explore" at nearly every decision."""

    def json_chat(self, system, user, images=None):
        if user.startswith("This is one view"):
            return {"bugs": []}
        if user.startswith("Survey"):
            return {"fits": []}
        return {"tool": {"name": "explore", "steps": 20}}


def test_a_model_that_only_explores_still_runs_every_probe(tmp_path):
    cfg = RunConfig(bug_seed=list(SEEDED_3D), max_steps=450, use_llm=True, out_dir=str(tmp_path))
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=ExploringLLM())
    bugs = json.loads(Path(summary["dir"], "bugs.json").read_text())
    found = {i for i in SEEDED_3D if any(SEEDED_3D[i][1](b) for b in bugs)}
    assert len(found) >= 8, found


class PickingLLM(ExploringLLM):
    """Always takes the last line of the menu it is offered."""

    def json_chat(self, system, user, images=None):
        if user.startswith("Mission:"):
            return {"why": "last one", "choice": sum(line[:1].isdigit() for line in user.splitlines())}
        return super().json_chat(system, user, images)


def test_the_models_pick_is_the_test_that_runs(tmp_path):
    cfg = RunConfig(bug_seed=[], max_steps=450, use_llm=True, out_dir=str(tmp_path))
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=PickingLLM())
    log = [json.loads(line) for line in Path(summary["dir"], "decisions.jsonl").read_text().splitlines()]
    chosen = [e for e in log if e["chosen_by"] == "model"]
    assert chosen and len(chosen) == summary["chosen_by_model"]
    for e in chosen:
        assert e["picked"] == len(e["menu"])
        assert e["result"].startswith(e["menu"][-1].replace("@None", "@normal start"))


def test_no_probe_takes_over_a_run_and_tests_spread_over_areas():
    import random
    from collections import Counter

    from playtester.agent3d.planner import PROBE_SHARE, build_menu, cost

    places = [f"{a} {i}" for a in ("cave", "forest", "town") for i in range(12)]
    survey = {p: ["walk_into_walls"] for p in places}          # what one third-party game's survey was mostly like
    areas = {p: p.split()[0] for p in places}
    done, rng = [], random.Random(0)
    for _ in range(25):
        done.append(build_menu(places, survey, areas, done, 1000, rng, not done or done[-1].kind != "explore")[0])
    probes = Counter(o.test for o in done if o.kind == "probe")
    assert probes["walk_into_walls"] * cost("walk_into_walls") <= PROBE_SHARE * 1000
    assert set(probes) == set(PROBES3D)                         # every probe ran, also those the survey never placed
    walls = Counter(areas[o.at] for o in done if o.test == "walk_into_walls")
    assert set(walls) == {"cave", "forest", "town"} and max(walls.values()) - min(walls.values()) <= 1


class HeldEnv:
    """The player is held still for `hold` steps, then (if ever) can walk again."""

    actions = ["forward", "back", "left", "right", "turn_right"]

    def __init__(self, hold, dies=False):
        self.hold, self.dies = hold, dies

    def reset(self, checkpoint=None):
        self.t, self.x = 0, 0.0
        return self.obs()

    def step(self, action):
        self.t += 1
        self.x += self.t > self.hold
        return self.obs()

    def obs(self):
        from playtester.env.base import Observation

        return Observation(None, {"x": self.x, "y": 0, "z": 0, "yaw": 0, "grounded": True, "zone": "a", "fps": 60,
                                  "dead": self.dies and 0 < self.t <= self.hold}, self.t)


@pytest.mark.parametrize("hold,dies,stuck", [(10**6, False, True), (14, False, False), (30, True, False)])
def test_stuck_is_reported_only_if_the_player_cannot_walk_away(hold, dies, stuck):
    from playtester.agent3d.graph import Runtime3D

    rt = Runtime3D(cfg=RunConfig(), env=HeldEnv(hold, dies))
    rt.reset()
    for a in ["forward", "left", "right", "back"] * 3:
        rt.step_and_handle(a)
    assert bool(rt.bugs.bugs) is stuck
    assert bool(rt.dismissed) is (not stuck and not dies)
    assert all(rt.verify(b, rt.cfg) for b in rt.bugs.bugs.values())


def test_a_fall_that_replays_a_little_later_is_still_confirmed():
    from playtester.agent3d.graph import Runtime3D
    from playtester.env.base import Observation

    class Ledge(HeldEnv):
        def obs(self):
            return Observation(None, {"x": 0, "y": -float(self.t), "z": 0, "grounded": False, "zone": "a", "fps": 60,
                                      "bounds": {"min": [-9, -30, -9], "max": [9, 9, 9]}}, self.t)

    rt = Runtime3D(cfg=RunConfig(), env=Ledge(0))
    bug = {"source": "rule", "kind": "out_of_bounds", "signature": "", "replay": {"checkpoint": None}}
    assert rt.verify({**bug, "replay": {"checkpoint": None, "actions": ["forward"] * 25}}, rt.cfg)
    assert not rt.verify({**bug, "kind": "physics", "replay": {"checkpoint": None, "actions": ["forward"] * 25}}, rt.cfg)


def test_a_probe_the_survey_never_placed_goes_where_the_model_guesses(tmp_path):
    class Guesser(ExploringLLM):
        def json_chat(self, system, user, images=None):
            if user.startswith("You are planning") and "corner" in user.split("Your survey")[0]:
                lines = [ln for ln in user.splitlines() if "stairwell" in ln]
                return {"choice": int(lines[0].split(".")[0])}
            return super().json_chat(system, user, images)

    cfg = RunConfig(bug_seed=[4], max_steps=450, use_llm=True, out_dir=str(tmp_path), level=3)
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=Guesser())
    log = [json.loads(line) for line in Path(summary["dir"], "decisions.jsonl").read_text().splitlines()]
    assert any(e.get("probe") == "squeeze_corners@stairwell" for e in log)
