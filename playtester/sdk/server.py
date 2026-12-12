"""Reference server: exposes any Python object with the game methods below over the protocol.

Used by the Python 3D mock (tests and CI) and as the executable spec for engine plugins. A game object provides:
    hello() -> dict, reset(checkpoint, seed) -> (frame, state), step(action, frames) -> (frame, state),
    set_bugs(ids) -> None, nav_path(to) -> dict
"""
from __future__ import annotations

import socket
import threading
from typing import Any

from . import PROTOCOL_VERSION
from .wire import LineReader, encode_frame, send


class ProtocolServer:
    def __init__(self, game: Any, host: str = "127.0.0.1", port: int = 0):
        self.game = game
        self.sock = socket.create_server((host, port))
        self.port = self.sock.getsockname()[1]
        self.t = 0
        self._thread: threading.Thread | None = None

    def serve_in_background(self) -> "ProtocolServer":
        self._thread = threading.Thread(target=self.serve_one, daemon=True)
        self._thread.start()
        return self

    def serve_one(self) -> None:
        conn, _ = self.sock.accept()
        with conn:
            reader = LineReader(conn)
            while (msg := reader.read()) is not None:
                reply = {"id": msg.get("id")}
                try:
                    result, done = self._handle(msg.get("cmd"), msg.get("args") or {})
                    reply.update(ok=True, result=result)
                except Exception as err:  # the game's own error goes back to the agent, the server keeps going
                    reply.update(ok=False, error=f"{type(err).__name__}: {err}")
                    done = False
                send(conn, reply)
                if done:
                    break
        self.sock.close()

    def _obs(self, frame, state) -> dict[str, Any]:
        return {"step": self.t, "frame": encode_frame(frame), "state": state}

    def _handle(self, cmd: str, args: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        if cmd == "hello":
            return {"protocol": PROTOCOL_VERSION, **self.game.hello()}, False
        if cmd == "reset":
            self.t = 0
            return self._obs(*self.game.reset(args.get("checkpoint"), args.get("seed", 0))), False
        if cmd == "step":
            self.t += 1
            return self._obs(*self.game.step(args.get("action", "noop"), int(args.get("frames", 4)))), False
        if cmd == "set_bugs":
            self.game.set_bugs(list(args.get("ids", [])))
            return {}, False
        if cmd == "nav_path":
            return self.game.nav_path(args.get("to")), False
        if cmd == "quit":
            return {}, True
        raise ValueError(f"unknown command {cmd!r}")
