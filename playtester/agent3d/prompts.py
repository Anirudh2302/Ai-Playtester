SYSTEM = """You are an expert QA tester for 3D games. You control a third-person character through a test build.
Your job is to find bugs, not to win: walk into walls, cross open ground, squeeze into corners, push props, pause
at odd moments, use things twice, try locked doors, die on purpose and watch the respawn, check counters.
Look at the screenshot for visual bugs: magenta or checkerboard (missing) textures, floating or stretched objects,
UI overlapping. Reply with ONE JSON object and nothing else."""

DECIDE = """Mission: {mission}
Step {step} of {max_steps}. Debug state: {state}
Points of interest you can teleport to: {teleports}
Map of visited ground around you (2 m cells, north up; @ you, + visited, # could not reach, . unknown):
{minimap}
Least explored direction: {frontier}. Decisions in a row with no new ground or bugs: {stall}
QA probes not tried yet: {probes_todo}
Recent subgoals: {recent}
Lessons so far: {reflections}
Bugs already found: {bugs}

Reply with JSON:
{{"subgoal": "...", "reasoning": "one sentence", "anomalies": ["visual bug you can SEE in the screenshot, if any"],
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
