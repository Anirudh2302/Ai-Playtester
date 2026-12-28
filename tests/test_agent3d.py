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
        self.real, self.second_look = real, False

    def json_chat(self, system, user, images=None):
        if user.startswith("This is one view"):
            masked, self.second_look = self.second_look, not self.second_look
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


def test_survey_places_probes_on_a_map_whose_names_it_has_never_seen(tmp_path):
    from playtester.eval.ground_truth3d import seeded_3d

    seeded = seeded_3d(2)
    cfg = RunConfig(bug_seed=list(seeded), max_steps=450, use_llm=True, out_dir=str(tmp_path), level=2)
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=SurveyLLM())
    bugs = json.loads(Path(summary["dir"], "bugs.json").read_text())
    found = {i for i in seeded if any(seeded[i][1](b) for b in bugs)}
    assert {5, 7, 10, 12} <= found, found            # bugs that need a test at the right place
    log = [json.loads(line) for line in Path(summary["dir"], "decisions.jsonl").read_text().splitlines()]
    ran = {e["probe"] for e in log if e.get("probe")}
    assert {f"{tests[0]}@{place}" for place, tests in SurveyLLM.FITS.items()} <= ran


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
            if user.startswith("You are planning") and "corner" in user.split("These are")[0]:
                lines = [ln for ln in user.splitlines() if "stairwell" in ln]
                return {"choice": int(lines[0].split(".")[0])}
            return super().json_chat(system, user, images)

    cfg = RunConfig(bug_seed=[4], max_steps=450, use_llm=True, out_dir=str(tmp_path), level=3)
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg), llm=Guesser())
    log = [json.loads(line) for line in Path(summary["dir"], "decisions.jsonl").read_text().splitlines()]
    assert any(e.get("probe") == "squeeze_corners@stairwell" for e in log)


def test_painting_out_the_player_leaves_no_block_and_keeps_the_scene():
    from PIL import Image, ImageDraw

    from playtester.agent3d.graph import mask_player, shows_error_colour

    frame = Image.new("RGB", (640, 360), (90, 140, 200))
    ImageDraw.Draw(frame).rectangle([290, 150, 350, 330], fill=(0, 90, 255))        # the player
    painted = mask_player(frame)
    assert painted.getpixel((320, 240)) == (90, 140, 200)                          # filled from the scene beside it
    assert not shows_error_colour(frame)
    ImageDraw.Draw(frame).rectangle([300, 200, 330, 230], fill=(255, 0, 255))
    assert not shows_error_colour(frame)                                            # on the player: not evidence
    ImageDraw.Draw(frame).rectangle([500, 100, 530, 120], fill=(230, 40, 210))
    assert shows_error_colour(frame) and mask_player(frame).getpixel((510, 110)) == (230, 40, 210)


@pytest.mark.parametrize("magenta", [True, False])
def test_a_missing_texture_needs_a_second_look_or_the_engines_error_colour(magenta):
    """On map 3 the model saw the broken sign in every run, then described the grey block of the recheck instead."""
    from types import SimpleNamespace

    from PIL import Image, ImageDraw

    from playtester.agent3d.graph import Runtime3D, inspect_view

    answers = [{"bugs": [{"what": "pink and black checkered sign", "category": "missing_texture", "confidence": 0.96}]},
               {"bugs": [{"what": "Missing texture area in center", "category": "missing_texture", "confidence": 0.9}]}]
    env = HeldEnv(0)
    rt = Runtime3D(cfg=RunConfig(), env=env, llm=SimpleNamespace(json_chat=lambda *a: answers.pop(0)))
    rt.reset()
    rt.obs.frame = Image.new("RGB", (640, 360), (90, 140, 200))
    if magenta:
        ImageDraw.Draw(rt.obs.frame).rectangle([500, 100, 530, 120], fill=(230, 40, 210))
    inspect_view(rt, 1)
    assert bool(rt.bugs.bugs) is magenta
    assert bool(rt.clips) is magenta


def test_a_trap_that_only_jumping_leaves_is_reported_as_that():
    from playtester.agent3d.graph import Runtime3D

    class Pocket(HeldEnv):
        actions = HeldEnv.actions + ["forward_jump"]

        def step(self, action):
            self.t += 1
            self.x += 1.0 if action == "forward_jump" else 0.0
            return self.obs()

    rt = Runtime3D(cfg=RunConfig(), env=Pocket(0))
    rt.reset()
    for a in ["forward", "left", "right", "back"] * 3:
        rt.step_and_handle(a)
    assert [b["title"] for b in rt.bugs.bugs.values()] == ["Player is trapped: only jumping gets out"]


def run_one_test(monkeypatch, env, probe, place, level=1):
    """Let the agent run a single test at a place, and return its log entry and the bugs it found."""
    from playtester.agent3d import graph
    from playtester.agent3d.planner import Option

    monkeypatch.setattr(graph, "build_menu", lambda *a, **k: [Option("probe", probe, place)])
    rt = graph.Runtime3D(cfg=RunConfig(max_steps=1000, level=level), env=env, llm=ProbeLLM())
    rt.reset()
    for state in graph.build_graph(rt).stream({"step": 0, "goals": [], "reflections": [], "log": []},
                                              {"recursion_limit": 20}, stream_mode="values"):
        if state.get("log"):
            return state["log"][0], list(rt.bugs.bugs.values())


TESTS_FOR = {1: "sweep_open_ground", 2: "sweep_open_ground", 3: "walk_into_walls", 4: "squeeze_corners", 5: "push_props",
             7: "double_interact", 10: "door_without_key", 11: "die_and_respawn", 12: "collect_and_check"}


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_every_test_reaches_its_bug_from_the_right_start_point(monkeypatch, level):
    """On the farm (map 4) four of these nine walked a fixed distance and stopped short, up to v8.4."""
    from playtester.eval.bug_scripts3d import scripts_for
    from playtester.eval.ground_truth3d import seeded_3d

    missed = []
    for bug, probe in TESTS_FOR.items():
        cfg = RunConfig(bug_seed=[bug], level=level)
        _, bugs = run_one_test(monkeypatch, open_game3d("mock", 0, cfg), probe, scripts_for(level)[bug][0], level)
        if not any(seeded_3d(level)[bug][1](b) for b in bugs):
            missed.append((bug, probe))
    assert missed == []


class Corridor(HeldEnv):
    """Walk forward along x; `end` metres ahead is a wall, or water if `water`."""

    actions = HeldEnv.actions + ["noop", "forward_jump", "interact"]

    def __init__(self, end, water=False):
        super().__init__(hold=0)
        self.end, self.water = end, water

    def step(self, action):
        self.t += 1
        self.x = min(self.end, self.x + 0.5 * (action in ("forward", "forward_jump")) - 0.5 * (action == "back"))
        return self.obs()

    def obs(self):
        obs = super().obs()
        obs.state["dead"] = self.water and self.x >= self.end
        return obs


@pytest.mark.parametrize("end", [2.0, 9.0, 17.0])
def test_a_walk_goes_on_until_the_player_is_blocked(monkeypatch, end):
    entry, _ = run_one_test(monkeypatch, Corridor(end), "squeeze_corners", "gap")
    steps = entry["step"] - 1 - 12                       # without the reset and the corner manoeuvre
    assert steps == end / 0.5 + 2 + 3                      # two blocked steps, then use it twice and step back


def test_waiting_for_a_respawn_needs_a_death_first(monkeypatch):
    drowned, _ = run_one_test(monkeypatch, Corridor(6.0, water=True), "die_and_respawn", "lake")
    dry, _ = run_one_test(monkeypatch, Corridor(6.0), "die_and_respawn", "lake")
    assert drowned["step"] == 1 + 12 + 30 and dry["step"] == 1 + 14 + 3


def test_guesses_skip_places_where_a_walk_met_nothing():
    import random

    from playtester.agent3d.planner import Option, build_menu

    places = ["one", "two", "three"]
    done = [Option("probe", p, None) for p in PROBES3D]
    offered = lambda empty: {o.at for o in build_menu(places, {}, {}, done, 1000, random.Random(0), False, empty=empty)}
    assert offered(set()) == set(places)
    assert offered({"two"}) == {"one", "three"}


@pytest.mark.parametrize("bug,place,probe", [(7, "fuel_pump", "walk_into_walls"), (10, "tractor_shed", "push_props"),
                                             (4, "woodshed", "walk_into_walls")])
def test_any_walk_checks_what_stopped_it(monkeypatch, bug, place, probe):
    """The machine, the door and the corner trap are also found by a test that was meant for something else."""
    from playtester.eval.ground_truth3d import seeded_3d

    found = {}
    for bugs in ([bug], []):
        env = open_game3d("mock", 0, RunConfig(bug_seed=bugs, level=4))
        _, reports = run_one_test(monkeypatch, env, probe, place, level=4)
        found[bool(bugs)] = [seeded_3d(4)[bug][1](b) for b in reports]
    assert any(found[True]) and found[False] == []


def test_a_place_the_survey_saw_comes_before_the_models_later_guess():
    from playtester.agent3d.probes import spots_for

    places = ["farm_sign", "fuel_pump", "stable"]
    survey = {"fuel_pump": ["double_interact"]}
    assert spots_for("double_interact", places, survey, {"double_interact": "farm_sign"}) == ["fuel_pump", "farm_sign"]
    assert spots_for("double_interact", places, {}, {"double_interact": "farm_sign"}) == ["farm_sign"]


def test_a_run_visits_new_places_before_going_back_to_one():
    import random

    from playtester.agent3d.planner import build_menu

    places = [f"place {i}" for i in range(12)]
    survey = {p: ["sweep_open_ground", "push_props"] for p in places[:2]}      # a survey that names only two places
    done, rng = [], random.Random(0)
    while len({o.at for o in done if o.at}) < len(places):
        done.append(rng.choice(build_menu(places, survey, {}, done, 1000, rng, explore_ok=False)))
    visits = [o.at for o in done if o.at]
    assert len(visits) == len(set(visits))


@pytest.mark.parametrize("seeded", [True, False])
def test_the_tests_can_run_without_any_model(tmp_path, seeded):
    from playtester.eval.ground_truth3d import seeded_3d

    bugs = list(seeded_3d(2)) if seeded else []
    cfg = RunConfig(bug_seed=bugs, max_steps=600, use_llm=False, policy="tests", out_dir=str(tmp_path), level=2)
    summary = run_playtest3d(cfg, open_game3d("mock", 0, cfg))
    reports = json.loads(Path(summary["dir"], "bugs.json").read_text())
    found = {i for i in bugs if any(seeded_3d(2)[i][1](b) for b in reports)}
    assert (len(found) >= 8) if seeded else reports == []
    assert summary["llm_usage"] == {} and not summary["chosen_by_model"]
