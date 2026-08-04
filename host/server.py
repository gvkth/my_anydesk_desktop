from __future__ import annotations

import asyncio
import json
import logging
import socket
import struct
import time
from typing import Callable

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from host.config import HostConfig
from host.input_control import InputController
from host.screen import ScreenCapturer

log = logging.getLogger("myanydesk.server")

MAGIC = b"MAD1"
StatusCallback = Callable[[str], None]


def local_ips() -> list[str]:
    ips: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
    except OSError:
        pass

    # Fallback: UDP trick to discover primary outbound interface
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip not in ips:
            ips.insert(0, ip)
    except OSError:
        pass

    return ips or ["127.0.0.1"]


class HostServer:
    def __init__(
        self,
        config: HostConfig,
        on_status: StatusCallback | None = None,
        on_client: StatusCallback | None = None,
    ) -> None:
        self.config = config
        self.on_status = on_status or (lambda _m: None)
        self.on_client = on_client or (lambda _m: None)
        self._capturer = ScreenCapturer()
        self._input = InputController()
        self._clients: set[ServerConnection] = set()
        self._stop = asyncio.Event()
        self._server = None

    async def start(self) -> None:
        self._stop.clear()
        self._server = await serve(
            self._handler,
            "0.0.0.0",
            self.config.port,
            max_size=8 * 1024 * 1024,
            ping_interval=20,
            ping_timeout=20,
        )
        self.on_status(f"Listening on port {self.config.port}")
        stream_task = asyncio.create_task(self._stream_loop())
        await self._stop.wait()
        stream_task.cancel()
        self._server.close()
        await self._server.wait_closed()
        self._capturer.close()
        self.on_status("Server stopped")

    def request_stop(self) -> None:
        self._stop.set()

    async def _handler(self, ws: ServerConnection) -> None:
        peer = getattr(ws, "remote_address", ("?", 0))
        authenticated = False
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=20)
            if not isinstance(raw, str):
                await ws.close(4000, "expected auth json")
                return
            msg = json.loads(raw)
            if msg.get("type") != "auth" or msg.get("password") != self.config.password:
                await ws.send(json.dumps({"type": "auth_fail", "reason": "invalid password"}))
                await ws.close(4001, "auth failed")
                return

            width, height = self._capturer.native_size
            await ws.send(
                json.dumps(
                    {
                        "type": "auth_ok",
                        "width": width,
                        "height": height,
                        "desk_id": self.config.desk_id,
                        "hostname": socket.gethostname(),
                        "fps": self.config.fps,
                        "scale": self.config.scale,
                        "jpeg_quality": self.config.jpeg_quality,
                        "allow_input": self.config.allow_input,
                    }
                )
            )
            authenticated = True
            self._clients.add(ws)
            self.on_client(f"Connected: {peer[0]}")

            async for message in ws:
                if isinstance(message, str):
                    await self._handle_control(json.loads(message))
        except (asyncio.TimeoutError, json.JSONDecodeError, ConnectionClosed) as exc:
            log.info("client ended: %s", exc)
        finally:
            self._clients.discard(ws)
            if authenticated:
                self.on_client(f"Disconnected: {peer[0]}")

    async def _handle_control(self, msg: dict) -> None:
        mtype = msg.get("type")
        if mtype == "quality":
            if "jpeg" in msg:
                self.config.jpeg_quality = int(msg["jpeg"])
            if "fps" in msg:
                self.config.fps = max(1, min(30, int(msg["fps"])))
            if "scale" in msg:
                self.config.scale = max(0.2, min(1.0, float(msg["scale"])))
            self.config.save()
            return

        if not self.config.allow_input:
            return

        if mtype == "mouse":
            action = msg.get("action")
            x = float(msg.get("x", 0))
            y = float(msg.get("y", 0))
            button = msg.get("button", "left")
            if action == "move":
                self._input.move_norm(x, y)
            elif action == "down":
                self._input.move_norm(x, y)
                self._input.button("down", button)
            elif action == "up":
                self._input.move_norm(x, y)
                self._input.button("up", button)
            elif action == "click":
                self._input.click(x, y, button, int(msg.get("count", 1)))
            elif action == "scroll":
                self._input.scroll(float(msg.get("dx", 0)), float(msg.get("dy", 0)))
        elif mtype == "key":
            self._input.key(msg.get("action", "tap"), str(msg.get("key", "")))

    async def _stream_loop(self) -> None:
        while not self._stop.is_set():
            started = time.perf_counter()
            if self._clients:
                try:
                    frame = await asyncio.to_thread(
                        self._capturer.capture,
                        self.config.scale,
                        self.config.jpeg_quality,
                    )
                    packet = (
                        MAGIC
                        + struct.pack(">II", frame.width, frame.height)
                        + struct.pack(">I", len(frame.jpeg))
                        + frame.jpeg
                    )
                    dead: list[ServerConnection] = []
                    for ws in list(self._clients):
                        try:
                            await ws.send(packet)
                        except ConnectionClosed:
                            dead.append(ws)
                    for ws in dead:
                        self._clients.discard(ws)
                except Exception:
                    log.exception("capture/stream failed")

            elapsed = time.perf_counter() - started
            delay = max(0.0, (1.0 / max(1, self.config.fps)) - elapsed)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass
