"""The protocol round trip, the 3D mock town's seeded bugs, and the 3D oracles that catch them."""
import pytest

from playtester.env.mock3d import MockTown3D
from playtester.env.protocol_env import ProtocolEnv, ProtocolError
from playtester.eval.bug_scripts3d import SCRIPTS, play_script
from playtester.eval.ground_truth3d import SEEDED_3D
from playtester.oracles.rules3d import OracleSuite3D
from playtester.sdk.server import ProtocolServer


def connect(bugs):
    server = ProtocolServer(MockTown3D()).serve_in_background()
    return ProtocolEnv(bug_seed=bugs, port=server.port, connect_timeout=5)


run = play_script


def matches(found, bug_id):
    return any(SEEDED_3D[bug_id][1](b) for b in found)


def test_handshake_and_frames():
    env = connect([])
    assert env.info["protocol"] == 1 and "forward" in env.actions and "market" in env.teleports
    obs = env.reset()
    assert obs.frame.size == (480, 270) and obs.state["zone"] == "plaza"
    with pytest.raises(ProtocolError):
        env.call("teleport_everywhere")     # unknown command: an error reply, not a dropped connection
    assert env.step("forward").state["z"] > obs.state["z"]
    env.close()


@pytest.mark.parametrize("bug_id", sorted(SCRIPTS))
def test_seeded_bug_is_caught_only_when_on(bug_id):
    checkpoint, script = SCRIPTS[bug_id]
    env = connect([bug_id])
    _, found = run(env, script, checkpoint)
    env.close()
    assert matches(found, bug_id), found
    clean = connect([])
    _, found_clean = run(clean, script, checkpoint)
    clean.close()
    assert found_clean == [], found_clean   # clean build: no findings at all


@pytest.mark.parametrize("level,landmark", [(2, "pier"), (3, "boardwalk"), (4, "sheep_pen"), (5, "sheep_pen"),
                                            (6, "runway"), (7, "runway")])
@pytest.mark.parametrize("bug_id", sorted(SCRIPTS))
def test_held_out_map_bug_is_caught_only_when_on(bug_id, level, landmark):
    """Maps 2 (harbour), 3 (campus), 4/5 (farm) and 6/7 (airfield): same bug types, scored with their own zone names."""
    from playtester.eval.bug_scripts3d import scripts_for
    from playtester.eval.ground_truth3d import seeded_3d

    checkpoint, script = scripts_for(level)[bug_id]
    seeded = seeded_3d(level)
    for bugs, want in (([bug_id], True), ([], False)):
        server = ProtocolServer(MockTown3D(level=level)).serve_in_background()
        env = ProtocolEnv(bug_seed=bugs, port=server.port, connect_timeout=5)
        assert env.info and landmark in env.teleports and "market" not in env.teleports
        _, found = run(env, script, checkpoint)
        env.close()
        assert (any(seeded[bug_id][1](b) for b in found) if want else found == []), found


def test_map_5_is_map_4_with_other_start_points():
    import json

    from playtester.env.mock3d import layout_path

    farm, near = (json.loads(layout_path(n).read_text()) for n in (4, 5))
    assert [t["name"] for t in farm["teleports"]] == [t["name"] for t in near["teleports"]]
    assert [t["yaw"] for t in farm["teleports"]] == [t["yaw"] for t in near["teleports"]]
    moved = {"_doc", "name", "teleports"}
    assert {k: v for k, v in farm.items() if k not in moved} == {k: v for k, v in near.items() if k not in moved}


def test_map_7_is_map_6_with_more_start_points():
    import json

    from playtester.env.mock3d import layout_path

    few, many = (json.loads(layout_path(n).read_text()) for n in (6, 7))
    assert len(few["teleports"]) == 15 and len({t["name"] for t in many["teleports"]}) == 30
    assert many["teleports"][:15] == few["teleports"]
    added = {"_doc", "name", "teleports"}
    assert {k: v for k, v in few.items() if k not in added} == {k: v for k, v in many.items() if k not in added}


def test_falling_fast_is_not_a_physics_launch():
    from playtester.oracles.rules3d import OracleSuite3D

    state = {"x": 0, "y": 5, "z": 0, "grounded": False, "fps": 60}
    assert not OracleSuite3D().check(1, "forward", {**state, "vel": [0, -50, 3]})
    assert [f.kind for f in OracleSuite3D().check(1, "forward", {**state, "vel": [0, 40, 3]})] == ["physics"]


def test_the_same_exception_in_two_places_is_two_bugs():
    from playtester.oracles.rules3d import OracleSuite3D

    null = "NullReferenceException: Object reference not set to an instance of an object"
    state = {"x": 0, "y": 0, "z": 0, "fps": 60, "errors": [
        f"{null} (at GameStateSO.AddAlertEnemy (UnityEngine.Transform enemy))",
        f"{null} (at GameStateSO.RemoveAlertEnemy (UnityEngine.Transform enemy))",
        f"{null} (at GameStateSO.AddAlertEnemy (UnityEngine.Transform enemy))"]}
    found = OracleSuite3D().check(1, "noop", state)
    assert len({f.signature for f in found}) == len(found) == 2
    assert "GameStateSO.AddAlertEnemy" in found[0].title
