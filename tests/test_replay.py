"""Replay verification: a finding counts as reproduced only if the game shows it again."""
from types import SimpleNamespace

from playtester.env.base import Observation
from playtester.reporting.report import verify_repro


class ScriptedEnv:
    """Stands in for the Unity game: goes out of bounds after `fail_at` right moves (or never)."""

    def __init__(self, fail_at=None):
        self.fail_at, self.rights, self.t, self.resets = fail_at, 0, 0, []
        self.crashed_hard = False

    def reset(self, level=1, checkpoint=None):
        self.resets.append(checkpoint)
        self.rights, self.t = 0, 0
        return self._obs()

    def step(self, action):
        self.t += 1
        self.rights += action == 2
        return self._obs()

    def _obs(self):
        y = -5.0 if self.fail_at is not None and self.rights >= self.fail_at else 3.0
        state = {"x": float(self.rights), "y": y, "zone": "main", "errors": [], "bounds": {"xmin": 0, "xmax": 44, "ymin": 0, "ymax": 14}}
        return Observation(frame=None, state=state, step=self.t)


def bug(kind="out_of_bounds", source="rule", actions=(2, 2, 2, 2), checkpoint="key"):
    return {"kind": kind, "source": source, "replay": {"checkpoint": checkpoint, "actions": list(actions)}}


CFG = SimpleNamespace(unity_build_path="Builds/Windows/GlitchGarden.exe", bug_seed=[2], seed=0)


def test_unity_replay_confirms_when_game_repeats_the_bug():
    env = ScriptedEnv(fail_at=3)
    assert verify_repro(bug(), CFG, env) is True
    assert env.resets == ["key"]  # replays from the bug's own start point


def test_unity_replay_rejects_when_game_does_not_repeat_it():
    assert verify_repro(bug(), CFG, ScriptedEnv(fail_at=None)) is False


def test_unverifiable_findings_stay_unconfirmed():
    env = ScriptedEnv(fail_at=1)
    assert verify_repro(bug(source="vision"), CFG, env) is False  # vision-only finding
    env.crashed_hard = True
    assert verify_repro(bug(), CFG, env) is False  # game process is gone


def test_held_out_level_has_the_same_qa_hooks():
    from playtester.env.levels import load_level

    l1, l2 = load_level(1), load_level(2)
    assert len(l2.rows) == len(l1.rows) and len(l2.rows[0]) == len(l1.rows[0])  # same obs size
    assert set(l2.zones) == set(l1.zones) and set(l2.teleports) == set(l1.teleports)
    assert l2.rows != l1.rows
    for name, (c, r) in l2.teleports.items():  # every teleport lands in open space
        assert l2.rows[r][c] in ".CXKNR", (name, l2.rows[r][c])
    for ch in "@WCXKDEFMNR":  # every object type is placed
        assert any(ch in row for row in l2.rows), ch
