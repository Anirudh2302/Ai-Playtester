SYSTEM = """You are an expert QA tester for 3D games. You control a third-person character through a test build.
Your job is to find bugs, not to win: walk into walls, cross open ground, squeeze into corners, push props, pause
at odd moments, use things twice, try locked doors, die on purpose and watch the respawn, check counters.
The player character is the figure in the middle of the screen. Look at the screenshot for RENDERING bugs only:
magenta or checkerboard (missing) textures, floating or stretched objects, holes in geometry, flickering surfaces,
UI drawn over UI. Do not report HUD values, counters or scores: rule checks already verify game logic, and a
collectible you can still see is simply not collected yet. Reply with ONE JSON object and nothing else."""

MISSION = ("Test every area of the map: buildings, open ground, tight corners, props, machines, doors, hazards and "
           "pickups. Run each QA probe once where it fits, then explore ground you have not visited.")

CHOOSE = """Mission: {mission}
Step {step} of {max_steps}. Tests run so far, per area: {areas}
Recent tests and what came of them: {recent}
Bugs already found: {bugs}
Lessons so far: {reflections}

Choose the ONE test below that is most likely to find a NEW bug now. Compare what you saw at each place with what the
test needs, and prefer areas that have had little testing.
{options}

Reply with JSON: {{"why": "one sentence comparing your choice with another option", "choice": <number of the test>}}"""

REFLECT = """The last {stall} tests found no new ground and no bugs. Mission: {mission}.
Recent tests: {recent}.
Write one short lesson: what has not worked and what kind of test or place to prefer next.
Reply with JSON: {{"reflection": "..."}}"""

INSPECT = """This is one view from a 3D game (view {view} of 4 while turning a full circle). The figure in the middle is
the player. Area: {zone}.
Look ONLY for rendering bugs: a magenta or checkerboard (missing) texture, an object floating in the air or cut in
half, stretched or spiky geometry, a hole in a wall or floor you can see through to the sky, flickering surfaces.
Ignore the HUD text and counters. Most views of a working game have no rendering bug: say so when you see none.
Reply with JSON: {{"bugs": [{{"what": "short description", "category": "missing_texture|floating_object|broken_mesh|hole|flicker", "confidence": 0.0-1.0}}]}}"""


SURVEY = """Survey before testing. You are standing at the point of interest "{place}" in a 3D game; the screenshot shows
what is in front of you. The figure in the middle (a person, an animal or a plain capsule) is the player character:
it is never a pickup or a prop.
Which of these QA probes fit here? Each one is listed with what you would see where it fits; the place's name
can also hint at what is here.
{probe_help}
Reply with JSON: {{"sees": "a few words on what is in front of you", "fits": ["<probe name>", ...]}}
List at most 3 probes, best first, or [] if none fits."""

PLACE = """You are planning a test in a 3D game. The test needs {looks_like}.
These are the places you visited, with what you saw there (the blue capsule or figure is only the player):
{places}
Which place most likely has it nearby? Use the place's name as well as what you saw: one view does not show everything.
Reply with JSON: {{"why": "a few words", "choice": <number of the place>}}"""
