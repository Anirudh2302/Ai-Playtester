"""Drives the Unity build through the ML-Agents Python API.

Requires `pip install -e .[unity]` (mlagents-envs, Python 3.10). The Unity side is
Assets/Playtester/Scripts/Agent: the agent sends a camera frame, a vector observation and
a JSON debug state each step, and accepts commands over the side channel.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

import numpy as np
from PIL import Image

from .base import Observation

CHANNEL_ID = uuid.UUID("a1d6c1f0-6c43-4e0a-9d6b-6a1b7d2f9e11")  # must match PlaytesterSideChannel.cs


def _make_channel():
    from mlagents_envs.side_channel.side_channel import IncomingMessage, OutgoingMessage, SideChannel

    class PlaytesterChannel(SideChannel):
        def __init__(self) -> None:
            super().__init__(CHANNEL_ID)
            self.latest: dict[str, Any] = {}
            self.events: list[dict[str, Any]] = []

        def on_message_received(self, msg: IncomingMessage) -> None:
            state = json.loads(msg.read_string())
            self.events.extend(state.get("events", []))
            self.latest = state

        def send(self, command: str, arg: str = "") -> None:
            out = OutgoingMessage()
            out.write_string(f"{command}|{arg}")
            self.queue_message_to_send(out)

    return PlaytesterChannel()


class UnityGameEnv:
    name = "unity-glitch-garden"

    def __init__(self, build_path: str, bug_seed: list[int], seed: int = 0, time_scale: float = 1.0,
                 worker_id: int = 0, graphics: bool = True, level: int = 1):
        from mlagents_envs.environment import UnityEnvironment
        from mlagents_envs.side_channel.engine_configuration_channel import EngineConfigurationChannel

        self.level = level
        if level != 1:
            self.name = f"unity-glitch-garden-level{level}"
        self.channel = _make_channel()
        engine = EngineConfigurationChannel()
        self.env = UnityEnvironment(
            file_name=build_path, seed=seed, worker_id=worker_id, no_graphics=not graphics,
            side_channels=[self.channel, engine],
            additional_args=(["-bugs", ",".join(map(str, bug_seed))] if bug_seed else []) + ["-level", str(level)],
        )
        engine.set_configuration_parameters(width=1320, height=440, time_scale=time_scale, target_frame_rate=60)
        self.env.reset()
        self.behavior = list(self.env.behavior_specs)[0]
        self.channel.send("set_bugs", ",".join(map(str, bug_seed)))
        self.channel.send("control", "1")
        self.t = 0
        self.last_frame = Image.new("RGB", (528, 176))
        self.crashed_hard = False

    def _observe(self) -> Observation:
        steps, _ = self.env.get_steps(self.behavior)
        vector = None
        if len(steps) > 0:
            for o in steps.obs:
                if o.ndim == 4:  # camera sensor: (agents, C, H, W) in ML-Agents 4 / mlagents-envs 1.x
                    img = o[0]
                    if img.shape[0] in (1, 3) and img.shape[-1] not in (1, 3):
                        img = np.transpose(img, (1, 2, 0))  # channel-first -> H, W, C
                    if img.shape[-1] == 1:
                        img = np.repeat(img, 3, axis=-1)
                    self.last_frame = Image.fromarray((img * 255).clip(0, 255).astype(np.uint8))
                elif o.ndim == 2:
                    vector = o[0].tolist()
        state = dict(self.channel.latest)
        state["events"] = self.channel.events
        self.channel.events = []
        if vector is not None:
            state["vector"] = vector
        if self.crashed_hard:
            state.update(crashed=True, errors=state.get("errors", []) + ["Unity process stopped responding"])
        return Observation(frame=self.last_frame, state=state, step=self.t)

    def reset(self, level: int = 1, checkpoint: str | None = None) -> Observation:
        self.channel.send("reset", checkpoint or "")
        return self.step(0)

    def step(self, action: int) -> Observation:
        from mlagents_envs.base_env import ActionTuple
        from mlagents_envs.exception import UnityCommunicatorStoppedException, UnityTimeOutException

        if not self.crashed_hard:
            try:
                steps, _ = self.env.get_steps(self.behavior)
                if len(steps) > 0:
                    self.env.set_actions(self.behavior, ActionTuple(discrete=np.array([[action]], dtype=np.int32)))
                self.env.step()
            except (UnityCommunicatorStoppedException, UnityTimeOutException):
                self.crashed_hard = True  # the game process itself died
        self.t += 1
        return self._observe()

    def close(self) -> None:
        try:
            self.env.close()
        except Exception:
            pass
