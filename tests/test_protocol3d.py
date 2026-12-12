"""The protocol round trip, the 3D mock town's seeded bugs, and the 3D oracles that catch them."""
import pytest

from playtester.env.mock3d import MockTown3D
from playtester.env.protocol_env import ProtocolEnv, ProtocolError
from playtester.eval.ground_truth3d import SEEDED_3D
from playtester.oracles.rules3d import OracleSuite3D
from playtester.sdk.server import ProtocolServer


def connect(bugs):
    server = ProtocolServer(MockTown3D()).serve_in_background()
    return ProtocolEnv(bug_seed=bugs, port=server.port, connect_timeout=5)


def run(env, script, checkpoint=None):
    """Play a list of actions; return every finding as a bug dict (like reports store them)."""
    oracles, found = OracleSuite3D(), []
    obs = env.reset(checkpoint=checkpoint)
    for a in script:
        obs = env.step(a)
        for f in oracles.check(obs.step, a, obs.state):
            found.append({"kind": f.kind, "title": f.title, "zone": f.zone, "evidence": f.evidence})
    return obs, found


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


SCRIPTS = {
    1: ("alley", ["forward"] * 40),
    2: ("park", ["forward"] * 30 + ["turn_left", "forward", "forward", "turn_right", "turn_right", "forward", "forward"] + ["forward"] * 6),
    3: ("market", ["forward"] * 12),
    4: ("corner", ["forward"] * 8 + ["back"] * 4 + ["left"] * 4 + ["right"] * 4),
    5: ("crate", ["forward"] * 3),
    6: (None, ["sprint", "pause", "pause"] + ["forward", "back", "left", "right"] * 3),
    7: ("vending", ["interact", "interact"]),
    8: ("market", ["noop"] * 4),
    10: ("garage", ["forward"] * 11 + ["interact"]),
    11: ("canal", ["forward"] * 6 + ["noop"] * 40),
    12: ("coin", ["forward"] * 10),
}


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
