from playtester.env import ACTIONS, make_env
from playtester.oracles import OracleSuite

A = ACTIONS.index


def drive(env, oracles, actions):
    found = []
    for a in actions:
        obs = env.step(a)
        found += oracles.check(obs.step, a, obs.state)
    return obs, found


def test_clean_build_has_no_findings_walking_right():
    env, o = make_env(bug_seed=[]), OracleSuite()
    env.reset()
    _, found = drive(env, o, [A("right")] * 120)
    assert not [f for f in found if f.kind != "stuck"]


def test_bug2_fall_goes_out_of_bounds():
    env, o = make_env(bug_seed=[2]), OracleSuite()
    env.reset()
    _, found = drive(env, o, [A("right")] * 200)
    assert any(f.kind == "out_of_bounds" for f in found)


def test_bug4_pause_mid_jump_softlocks():
    env, o = make_env(bug_seed=[4]), OracleSuite()
    env.reset()
    drive(env, o, [A("noop")] * 5 + [A("jump"), A("noop"), A("pause"), A("pause")])
    _, found = drive(env, o, [A("right_jump"), A("right"), A("left")] * 20)
    assert any(f.kind == "softlock" for f in found)


def test_bug8_low_fps_detected():
    env, o = make_env(bug_seed=[8]), OracleSuite()
    env.reset(checkpoint="key")
    env.x = 25.0  # teleport into the particle garden
    _, found = drive(env, o, [A("noop")] * 10)
    assert any(f.kind == "performance" for f in found)


def test_signature_dedupes_same_bug():
    env, o = make_env(bug_seed=[8]), OracleSuite()
    env.reset()
    env.x = 25.0
    _, a = drive(env, o, [A("noop")] * 10)
    assert a[0].signature == "performance:particle_garden"
