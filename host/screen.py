from __future__ import annotations

import io
from dataclasses import dataclass

import mss
from PIL import Image


@dataclass
class FramePacket:
    width: int
    height: int
    jpeg: bytes


class ScreenCapturer:
    def __init__(self, monitor_index: int = 1) -> None:
        self._monitor_index = monitor_index
        self._sct = mss.mss()

    def close(self) -> None:
        self._sct.close()

    @property
    def native_size(self) -> tuple[int, int]:
        mon = self._sct.monitors[self._monitor_index]
        return int(mon["width"]), int(mon["height"])

    def capture(self, scale: float = 0.55, jpeg_quality: int = 55) -> FramePacket:
        mon = self._sct.monitors[self._monitor_index]
        raw = self._sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

        native_w, native_h = img.size
        out_w = max(160, int(native_w * scale))
        out_h = max(90, int(native_h * scale))
        if (out_w, out_h) != img.size:
            img = img.resize((out_w, out_h), Image.Resampling.BILINEAR)

        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
        return FramePacket(width=native_w, height=native_h, jpeg=buf.getvalue())
