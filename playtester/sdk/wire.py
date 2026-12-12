"""Newline-delimited JSON framing shared by the client and the reference server."""
from __future__ import annotations

import base64
import io
import json
import socket
from typing import Any

from PIL import Image


def send(sock: socket.socket, msg: dict[str, Any]) -> None:
    sock.sendall((json.dumps(msg, separators=(",", ":")) + "\n").encode())


class LineReader:
    def __init__(self, sock: socket.socket):
        self.sock, self.buf = sock, b""

    def read(self) -> dict[str, Any] | None:
        while b"\n" not in self.buf:
            chunk = self.sock.recv(1 << 20)
            if not chunk:
                return None
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return json.loads(line)


def encode_frame(img: Image.Image, quality: int = 80) -> str:
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=quality)
    return base64.b64encode(out.getvalue()).decode()


def decode_frame(data: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
