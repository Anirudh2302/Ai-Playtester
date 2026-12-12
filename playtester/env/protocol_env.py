"""GameEnv over the playtester protocol: drives any game that runs a protocol server (Unity SDK, Unreal, Python)."""
from __future__ import annotations

import socket
import subprocess
import time
from typing import Any

from ..sdk import DEFAULT_PORT, PROTOCOL_VERSION, REQUIRED_STATE
from ..sdk.wire import LineReader, decode_frame, send
from .base import Observation


class ProtocolError(RuntimeError):
    pass


class ProtocolEnv:
    """Connects to host:port, optionally launching the game build first (passing -playtester-port and -bugs)."""

    def __init__(self, build_path: str = "", bug_seed: list[int] | None = None, seed: int = 0, level: int = 1,
                 host: str = "127.0.0.1", port: int = DEFAULT_PORT, frames_per_step: int = 4,
                 connect_timeout: float = 60.0, launch_args: list[str] | None = None):
        self.seed, self.frames_per_step, self.t = seed, frames_per_step, 0
        self.proc = None
        if build_path:
            args = [build_path, "-playtester-port", str(port), "-level", str(level)] + (launch_args or [])
            if bug_seed:
                args += ["-bugs", ",".join(map(str, bug_seed))]
            self.proc = subprocess.Popen(args)
        self.sock = self._connect(host, port, connect_timeout)
        self.reader = LineReader(self.sock)
        self._next_id = 0
        self.info = self.call("hello", client="ai-playtester", protocol=PROTOCOL_VERSION)
        if self.info.get("protocol") != PROTOCOL_VERSION:
            raise ProtocolError(f"game speaks protocol {self.info.get('protocol')}, agent speaks {PROTOCOL_VERSION}")
        self.name = self.info.get("game", "protocol-game")
        self.actions: list[str] = list(self.info.get("actions", []))
        self.teleports: list[str] = list(self.info.get("teleports", []))
        if bug_seed is not None and not build_path:
            self.call("set_bugs", ids=list(bug_seed))
        self.crashed_hard = False

    @staticmethod
    def _connect(host: str, port: int, timeout: float) -> socket.socket:
        deadline = time.time() + timeout
        while True:
            try:
                s = socket.create_connection((host, port), timeout=timeout)
                s.settimeout(timeout)
                return s
            except OSError:
                if time.time() > deadline:
                    raise ProtocolError(f"no playtester server on {host}:{port} after {timeout:.0f}s")
                time.sleep(0.5)

    def call(self, cmd: str, **args: Any) -> dict[str, Any]:
        self._next_id += 1
        send(self.sock, {"id": self._next_id, "cmd": cmd, "args": args})
        reply = self.reader.read()
        if reply is None:
            raise ConnectionError("game closed the connection")
        if not reply.get("ok"):
            raise ProtocolError(reply.get("error", "unknown error"))
        return reply.get("result", {})

    def _observation(self, result: dict[str, Any]) -> Observation:
        state = dict(result.get("state", {}))
        missing = [k for k in REQUIRED_STATE if k not in state]
        if missing:
            state.setdefault("errors", []).append(f"protocol: state is missing {missing}")
        self._last_frame = decode_frame(result["frame"])
        return Observation(frame=self._last_frame, state=state, step=result.get("step", self.t))

    def reset(self, level: int | None = None, checkpoint: str | None = None) -> Observation:
        self.t = 0
        return self._observation(self.call("reset", checkpoint=checkpoint, seed=self.seed))

    def step(self, action: int | str) -> Observation:
        name = self.actions[action] if isinstance(action, int) else action
        self.t += 1
        try:
            return self._observation(self.call("step", action=name, frames=self.frames_per_step))
        except (ConnectionError, OSError, TimeoutError) as err:
            self.crashed_hard = True  # the game stopped answering: that is itself a crash finding
            state = {"crashed": True, "errors": [f"game stopped responding: {err}"], "events": []}
            return Observation(frame=getattr(self, "_last_frame", None), state=state, step=self.t)

    def nav_path(self, to: list[float] | str) -> dict[str, Any]:
        return self.call("nav_path", to=to)

    def close(self) -> None:
        try:
            if not self.crashed_hard:
                self.call("quit")
        except Exception:
            pass
        self.sock.close()
        if self.proc is not None:
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
