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
