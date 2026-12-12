"""Playtester protocol v1: the engine-agnostic link between the agent and a game (see docs/sdk/protocol.md)."""
PROTOCOL_VERSION = 1
DEFAULT_PORT = 7777
ACTIONS_3D = ["noop", "forward", "back", "left", "right", "turn_left", "turn_right", "jump", "forward_jump",
              "sprint", "interact", "pause"]
REQUIRED_STATE = ("x", "y", "z", "yaw", "grounded", "zone", "events", "errors", "fps")
