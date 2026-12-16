SYSTEM = """You are an expert QA tester for 3D games. You control a third-person character through a test build.
Your job is to find bugs, not to win: walk into walls, cross open ground, squeeze into corners, push props, pause
at odd moments, use things twice, try locked doors, die on purpose and watch the respawn, check counters.
The player character is the figure in the middle of the screen. Look at the screenshot for RENDERING bugs only:
magenta or checkerboard (missing) textures, floating or stretched objects, holes in geometry, flickering surfaces,
UI drawn over UI. Do not report HUD values, counters or scores: rule checks already verify game logic, and a
collectible you can still see is simply not collected yet. Reply with ONE JSON object and nothing else."""

MISSION = ("Test every area of the map: buildings, open ground, tight corners, props, machines, doors, hazards and "
           "pickups. Run each QA probe once where it fits, then explore ground you have not visited.")

DECIDE = """Mission: {mission}
Step {step} of {max_steps}. Debug state: {state}
Points of interest you can teleport to: {teleports}
What your survey saw at each, and the probes that fit there: {survey}
Map of visited ground around you (2 m cells, north up; @ you, + visited, # could not reach, . unknown):
{minimap}
Least explored direction: {frontier}. Decisions in a row with no new ground or bugs: {stall}
QA probes not tried yet: {probes_todo}
Recent subgoals: {recent}
Lessons so far: {reflections}
Bugs already found: {bugs}

Reply with JSON:
{{"subgoal": "...", "reasoning": "one sentence", "anomalies": ["rendering bug you can SEE in the screenshot, if any; usually none"],
  "tool": one of
    {{"name": "explore", "steps": 20}}                         walk toward unexplored ground
    {{"name": "probe", "test": "<probe>", "at": "<point of interest>"}}   run a QA probe there
    {{"name": "go_to", "at": "<point of interest>"}}            teleport there and look around
  or instead of "tool": "plan": [{{"action": "forward|back|left|right|turn_left|turn_right|jump|forward_jump|sprint|interact|pause|noop", "repeat": 1-8}}] (at most {max_actions} actions)}}
Probes: {probe_help}"""

REFLECT = """You made no progress for {stall} decisions. Mission: {mission}. State: {state}.
Recent subgoals: {recent}. Untried probes: {probes_todo}.
Write a short reflection: what went wrong and what to try next.
Reply with JSON: {{"reflection": "...", "new_subgoal": "...", "tool": {{"name": "probe", "test": "...", "at": "..."}}}}"""

INSPECT = """This is one view from a 3D game (view {view} of 4 while turning a full circle). The figure in the middle is
the player. Area: {zone}.
Look ONLY for rendering bugs: a magenta or checkerboard (missing) texture, an object floating in the air or cut in
half, stretched or spiky geometry, a hole in a wall or floor you can see through to the sky, flickering surfaces.
Ignore the HUD text and counters. Most views of a working game have no rendering bug: say so when you see none.
Reply with JSON: {{"bugs": [{{"what": "short description", "category": "missing_texture|floating_object|broken_mesh|hole|flicker", "confidence": 0.0-1.0}}]}}"""


SURVEY = """Survey before testing. You are standing at the point of interest "{place}" in a 3D game; the screenshot shows
what is in front of you. The grey block in the middle hides the player: ignore it, it is not an object in the game.
Which of these QA probes fit here? Each one is listed with what you would see where it fits; the place's name
can also hint at what is here.
{probe_help}
Reply with JSON: {{"sees": "a few words on what is in front of you", "fits": ["<probe name>", ...]}}
List at most 3 probes, best first, or [] if none fits."""
