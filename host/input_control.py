from __future__ import annotations

import ctypes

from pynput.keyboard import Controller as KeyboardController
from pynput.keyboard import Key
from pynput.mouse import Button
from pynput.mouse import Controller as MouseController

user32 = ctypes.windll.user32


class InputController:
    def __init__(self) -> None:
        self._mouse = MouseController()
        self._keyboard = KeyboardController()

    def screen_size(self) -> tuple[int, int]:
        return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))

    def move_norm(self, x: float, y: float) -> None:
        w, h = self.screen_size()
        self._mouse.position = (int(x * (w - 1)), int(y * (h - 1)))

    def click(self, x: float, y: float, button: str = "left", count: int = 1) -> None:
        self.move_norm(x, y)
        btn = self._button(button)
        self._mouse.click(btn, count)

    def button(self, action: str, button: str = "left") -> None:
        btn = self._button(button)
        if action == "down":
            self._mouse.press(btn)
        elif action == "up":
            self._mouse.release(btn)

    def scroll(self, dx: float = 0, dy: float = 0) -> None:
        # pynput scroll units; clamp for touchpad-like gestures
        self._mouse.scroll(int(dx), int(dy))

    def key(self, action: str, key: str) -> None:
        k = self._parse_key(key)
        if action == "down":
            self._keyboard.press(k)
        elif action == "up":
            self._keyboard.release(k)
        elif action == "tap":
            self._keyboard.press(k)
            self._keyboard.release(k)

    @staticmethod
    def _button(name: str) -> Button:
        name = (name or "left").lower()
        if name == "right":
            return Button.right
        if name == "middle":
            return Button.middle
        return Button.left

    @staticmethod
    def _parse_key(key: str):
        special = {
            "enter": Key.enter,
            "return": Key.enter,
            "backspace": Key.backspace,
            "tab": Key.tab,
            "escape": Key.esc,
            "esc": Key.esc,
            "space": Key.space,
            "shift": Key.shift,
            "ctrl": Key.ctrl,
            "alt": Key.alt,
            "cmd": Key.cmd,
            "win": Key.cmd,
            "up": Key.up,
            "down": Key.down,
            "left": Key.left,
            "right": Key.right,
            "delete": Key.delete,
            "home": Key.home,
            "end": Key.end,
            "pageup": Key.page_up,
            "pagedown": Key.page_down,
            "f1": Key.f1,
            "f2": Key.f2,
            "f3": Key.f3,
            "f4": Key.f4,
            "f5": Key.f5,
            "f6": Key.f6,
            "f7": Key.f7,
            "f8": Key.f8,
            "f9": Key.f9,
            "f10": Key.f10,
            "f11": Key.f11,
            "f12": Key.f12,
        }
        low = key.lower()
        if low in special:
            return special[low]
        if len(key) == 1:
            return key
        return key
