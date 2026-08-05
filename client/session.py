from __future__ import annotations

import asyncio
import json
import struct
from dataclasses import dataclass
from typing import Callable

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

MAGIC = b"MAD1"
DEFAULT_PORT = 7070

StatusCallback = Callable[[str], None]
FrameCallback = Callable[["FrameData"], None]
AuthCallback = Callable[["AuthInfo"], None]


@dataclass
class AuthInfo:
    width: int
    height: int
    desk_id: str
    hostname: str
    allow_input: bool
    fps: int
    scale: float
    jpeg_quality: int


@dataclass
class FrameData:
    width: int
    height: int
    jpeg: bytes


class RemoteSession:
    def __init__(
        self,
        on_status: StatusCallback | None = None,
        on_frame: FrameCallback | None = None,
        on_auth: AuthCallback | None = None,
        on_closed: Callable[[], None] | None = None,
    ) -> None:
        self.on_status = on_status or (lambda _m: None)
        self.on_frame = on_frame or (lambda _f: None)
        self.on_auth = on_auth or (lambda _a: None)
        self.on_closed = on_closed or (lambda: None)
        self.auth: AuthInfo | None = None
        self._ws = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._recv_task: asyncio.Task | None = None

    @property
    def connected(self) -> bool:
        return self._ws is not None

    async def connect(self, host: str, password: str, port: int = DEFAULT_PORT) -> AuthInfo:
        await self.disconnect()
        uri = f"ws://{host.strip()}:{port}"
        self.on_status(f"Connecting to {uri} ...")
        ws = await connect(uri, max_size=8 * 1024 * 1024, open_timeout=12)
        await ws.send(
            json.dumps({"type": "auth", "password": password, "client": "windows"})
        )
        raw = await asyncio.wait_for(ws.recv(), timeout=12)
        if not isinstance(raw, str):
            await ws.close()
            raise RuntimeError("expected auth response")
        msg = json.loads(raw)
        if msg.get("type") == "auth_fail":
            await ws.close()
            raise RuntimeError(msg.get("reason") or "auth failed")
        if msg.get("type") != "auth_ok":
            await ws.close()
            raise RuntimeError(f"unexpected response: {msg.get('type')}")

        self.auth = AuthInfo(
            width=int(msg["width"]),
            height=int(msg["height"]),
            desk_id=str(msg.get("desk_id") or ""),
            hostname=str(msg.get("hostname") or host),
            allow_input=bool(msg.get("allow_input", True)),
            fps=int(msg.get("fps", 12)),
            scale=float(msg.get("scale", 0.55)),
            jpeg_quality=int(msg.get("jpeg_quality", 55)),
        )
        self._ws = ws
        self.on_auth(self.auth)
        self.on_status(f"Connected to {self.auth.hostname}")
        self._recv_task = asyncio.create_task(self._recv_loop())
        return self.auth

    async def _recv_loop(self) -> None:
        ws = self._ws
        if ws is None:
            return
        try:
            async for message in ws:
                if isinstance(message, (bytes, bytearray)):
                    frame = self._parse_frame(bytes(message))
                    if frame is not None:
                        self.on_frame(frame)
                # Text control responses are unused in MVP
        except ConnectionClosed:
            self.on_status("Disconnected")
        except Exception as exc:
            self.on_status(f"Error: {exc}")
        finally:
            self._ws = None
            self.auth = None
            self.on_closed()

    def send_mouse(
        self,
        action: str,
        x: float,
        y: float,
        button: str = "left",
        count: int = 1,
        dx: float = 0,
        dy: float = 0,
    ) -> None:
        self._send(
            {
                "type": "mouse",
                "action": action,
                "x": max(0.0, min(1.0, x)),
                "y": max(0.0, min(1.0, y)),
                "button": button,
                "count": count,
                "dx": dx,
                "dy": dy,
            }
        )

    def send_key(self, action: str, key: str) -> None:
        if not key:
            return
        self._send({"type": "key", "action": action, "key": key})

    def set_quality(self, jpeg: int | None = None, fps: int | None = None, scale: float | None = None) -> None:
        msg: dict = {"type": "quality"}
        if jpeg is not None:
            msg["jpeg"] = jpeg
        if fps is not None:
            msg["fps"] = fps
        if scale is not None:
            msg["scale"] = scale
        self._send(msg)

    def _send(self, msg: dict) -> None:
        ws = self._ws
        loop = self._loop
        if ws is None or loop is None:
            return
        payload = json.dumps(msg)

        def _do() -> None:
            asyncio.create_task(ws.send(payload))

        loop.call_soon_threadsafe(_do)

    async def disconnect(self) -> None:
        task = self._recv_task
        self._recv_task = None
        if task and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        ws = self._ws
        self._ws = None
        self.auth = None
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass

    @staticmethod
    def _parse_frame(data: bytes) -> FrameData | None:
        if len(data) < 16 or data[:4] != MAGIC:
            return None
        width, height, jpeg_len = struct.unpack(">III", data[4:16])
        if len(data) < 16 + jpeg_len:
            return None
        return FrameData(width=width, height=height, jpeg=data[16 : 16 + jpeg_len])
