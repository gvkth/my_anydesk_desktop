from __future__ import annotations

import asyncio
import io
import json
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from client.session import DEFAULT_PORT, AuthInfo, FrameData, RemoteSession

CLIENT_CFG = Path.home() / ".myanydesk" / "client.json"

# Map Tk keysym → protocol key names understood by host InputController
_SPECIAL = {
    "Return": "enter",
    "BackSpace": "backspace",
    "Tab": "tab",
    "Escape": "esc",
    "space": "space",
    "Shift_L": "shift",
    "Shift_R": "shift",
    "Control_L": "ctrl",
    "Control_R": "ctrl",
    "Alt_L": "alt",
    "Alt_R": "alt",
    "Win_L": "win",
    "Win_R": "win",
    "Up": "up",
    "Down": "down",
    "Left": "left",
    "Right": "right",
    "Delete": "delete",
    "Home": "home",
    "End": "end",
    "Prior": "pageup",
    "Next": "pagedown",
}


def _load_client_cfg() -> dict:
    if CLIENT_CFG.exists():
        try:
            return json.loads(CLIENT_CFG.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {"host": "", "password": "", "port": DEFAULT_PORT}


def _save_client_cfg(host: str, password: str, port: int) -> None:
    CLIENT_CFG.parent.mkdir(parents=True, exist_ok=True)
    CLIENT_CFG.write_text(
        json.dumps({"host": host, "password": password, "port": port}, indent=2),
        encoding="utf-8",
    )


def _key_name(event: tk.Event) -> str | None:
    sym = event.keysym
    if sym in _SPECIAL:
        return _SPECIAL[sym]
    if sym.startswith("F") and sym[1:].isdigit():
        return sym.lower()
    ch = event.char
    if ch and ch.isprintable() and len(ch) == 1:
        return ch
    if len(sym) == 1:
        return sym.lower()
    return None


class RemoteView(tk.Toplevel):
    def __init__(self, master: tk.Misc, session: RemoteSession, auth: AuthInfo) -> None:
        super().__init__(master)
        self.session = session
        self.auth = auth
        self.title(f"MyAnydesk — {auth.hostname}")
        self.configure(bg="#0B1220")
        self.geometry("960x600")
        self.minsize(640, 400)

        self._photo: ImageTk.PhotoImage | None = None
        self._remote_w = max(1, auth.width)
        self._remote_h = max(1, auth.height)
        self._pressed = False
        self._last_xy = (0.5, 0.5)

        bar = tk.Frame(self, bg="#111827")
        bar.pack(fill="x")
        tk.Button(
            bar,
            text="Disconnect",
            command=self._disconnect,
            bg="#DC2626",
            fg="white",
            relief="flat",
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
        ).pack(side="left", padx=8, pady=6)
        self.status = tk.StringVar(value=f"{auth.hostname} · {auth.desk_id}")
        tk.Label(bar, textvariable=self.status, fg="#9CA3AF", bg="#111827", font=("Segoe UI", 9)).pack(
            side="left", padx=8
        )
        tk.Button(
            bar, text="Low", command=lambda: session.set_quality(40, 8, 0.4),
            bg="#374151", fg="white", relief="flat", font=("Segoe UI", 8), padx=8, pady=3,
        ).pack(side="right", padx=4, pady=6)
        tk.Button(
            bar, text="Balanced", command=lambda: session.set_quality(55, 12, 0.55),
            bg="#374151", fg="white", relief="flat", font=("Segoe UI", 8), padx=8, pady=3,
        ).pack(side="right", padx=4, pady=6)
        tk.Button(
            bar, text="High", command=lambda: session.set_quality(75, 18, 0.75),
            bg="#374151", fg="white", relief="flat", font=("Segoe UI", 8), padx=8, pady=3,
        ).pack(side="right", padx=4, pady=6)

        self.canvas = tk.Canvas(self, bg="black", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self._img_id = self.canvas.create_image(0, 0, anchor="nw")

        self.canvas.bind("<Configure>", lambda _e: self._redraw())
        self.canvas.bind("<Motion>", self._on_move)
        self.canvas.bind("<ButtonPress-1>", lambda e: self._on_button(e, "left", "down"))
        self.canvas.bind("<ButtonRelease-1>", lambda e: self._on_button(e, "left", "up"))
        self.canvas.bind("<ButtonPress-3>", lambda e: self._on_button(e, "right", "down"))
        self.canvas.bind("<ButtonRelease-3>", lambda e: self._on_button(e, "right", "up"))
        self.canvas.bind("<Double-Button-1>", lambda e: self._on_click(e, "left", 2))
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.bind("<KeyPress>", self._on_key_down)
        self.bind("<KeyRelease>", self._on_key_up)
        self.protocol("WM_DELETE_WINDOW", self._disconnect)
        self.focus_set()

    def show_frame(self, frame: FrameData) -> None:
        self._remote_w = max(1, frame.width)
        self._remote_h = max(1, frame.height)
        try:
            img = Image.open(io.BytesIO(frame.jpeg))
        except OSError:
            return
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        scale = min(cw / self._remote_w, ch / self._remote_h)
        tw = max(1, int(self._remote_w * scale))
        th = max(1, int(self._remote_h * scale))
        if (tw, th) != img.size:
            img = img.resize((tw, th), Image.Resampling.BILINEAR)
        self._photo = ImageTk.PhotoImage(img)
        ox = (cw - tw) // 2
        oy = (ch - th) // 2
        self.canvas.coords(self._img_id, ox, oy)
        self.canvas.itemconfigure(self._img_id, image=self._photo)

    def set_status(self, text: str) -> None:
        self.status.set(text)

    def _fitted(self) -> tuple[int, int, int, int]:
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        scale = min(cw / self._remote_w, ch / self._remote_h)
        tw = int(self._remote_w * scale)
        th = int(self._remote_h * scale)
        return (cw - tw) // 2, (ch - th) // 2, tw, th

    def _norm(self, event: tk.Event) -> tuple[float, float] | None:
        ox, oy, tw, th = self._fitted()
        if tw <= 0 or th <= 0:
            return None
        x = (event.x - ox) / tw
        y = (event.y - oy) / th
        if x < 0 or y < 0 or x > 1 or y > 1:
            return None
        self._last_xy = (x, y)
        return x, y

    def _on_move(self, event: tk.Event) -> None:
        n = self._norm(event)
        if n is None or not self.auth.allow_input:
            return
        self.session.send_mouse("move", n[0], n[1])

    def _on_button(self, event: tk.Event, button: str, action: str) -> None:
        n = self._norm(event)
        if n is None or not self.auth.allow_input:
            return
        if action == "down":
            self._pressed = True
        elif action == "up":
            self._pressed = False
        self.session.send_mouse(action, n[0], n[1], button=button)

    def _on_click(self, event: tk.Event, button: str, count: int) -> None:
        n = self._norm(event)
        if n is None or not self.auth.allow_input:
            return
        self.session.send_mouse("click", n[0], n[1], button=button, count=count)

    def _on_wheel(self, event: tk.Event) -> None:
        if not self.auth.allow_input:
            return
        dy = 1 if event.delta > 0 else -1
        x, y = self._last_xy
        self.session.send_mouse("scroll", x, y, dy=float(dy * 3))

    def _on_key_down(self, event: tk.Event) -> None:
        if not self.auth.allow_input:
            return
        key = _key_name(event)
        if key:
            self.session.send_key("down", key)

    def _on_key_up(self, event: tk.Event) -> None:
        if not self.auth.allow_input:
            return
        key = _key_name(event)
        if key:
            self.session.send_key("up", key)

    def _redraw(self) -> None:
        # Frame callback will resize next image; nothing forced here.
        pass

    def _disconnect(self) -> None:
        # Parent ConnectPanel owns the async disconnect.
        self.event_generate("<<RemoteDisconnect>>")


class ConnectPanel(ttk.Frame):
    """Embeddable Connect tab: form + opens RemoteView on success."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._session: RemoteSession | None = None
        self._view: RemoteView | None = None
        self._busy = False

        cfg = _load_client_cfg()
        self.host_var = tk.StringVar(value=cfg.get("host", ""))
        self.pass_var = tk.StringVar(value=cfg.get("password", ""))
        self.port_var = tk.StringVar(value=str(cfg.get("port", DEFAULT_PORT)))
        self.status_var = tk.StringVar(value="Nhập IP máy Host cùng LAN rồi Connect.")

        wrap = tk.Frame(self, bg="#111827")
        wrap.pack(fill="both", expand=True)

        title = tk.Label(
            wrap, text="Connect to PC", font=("Segoe UI Semibold", 18),
            fg="#F9FAFB", bg="#111827",
        )
        title.pack(pady=(20, 4))
        tk.Label(
            wrap,
            text="Điều khiển máy Windows khác (Host đang Start)",
            font=("Segoe UI", 10),
            fg="#9CA3AF",
            bg="#111827",
        ).pack()

        card = tk.Frame(wrap, bg="#1F2937")
        card.pack(fill="x", padx=24, pady=16)
        self._field(card, "Host IP", self.host_var)
        self._field(card, "Password", self.pass_var, show="*")
        self._field(card, "Port", self.port_var)

        self.connect_btn = tk.Button(
            wrap,
            text="Connect",
            command=self._connect,
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            activeforeground="white",
            relief="flat",
            font=("Segoe UI Semibold", 11),
            padx=16,
            pady=10,
        )
        self.connect_btn.pack(pady=8)

        tk.Label(
            wrap,
            textvariable=self.status_var,
            font=("Segoe UI", 9),
            fg="#93C5FD",
            bg="#111827",
            wraplength=400,
            justify="left",
        ).pack(fill="x", padx=24, pady=8)

        tk.Label(
            wrap,
            text="Hai máy Windows cùng Wi‑Fi.\nMáy đích chạy tab Host → Start Host.",
            font=("Segoe UI", 9),
            fg="#6B7280",
            bg="#111827",
            justify="center",
        ).pack(pady=(4, 16))

    def _field(self, parent: tk.Frame, label: str, var: tk.StringVar, show: str | None = None) -> None:
        row = tk.Frame(parent, bg="#1F2937")
        row.pack(fill="x", padx=14, pady=8)
        tk.Label(row, text=label, fg="#9CA3AF", bg="#1F2937", font=("Segoe UI", 9)).pack(anchor="w")
        entry = tk.Entry(
            row,
            textvariable=var,
            font=("Consolas", 13),
            bg="#111827",
            fg="#F9FAFB",
            insertbackground="#F9FAFB",
            relief="flat",
            show=show or "",
        )
        entry.pack(fill="x", pady=(4, 0), ipady=6)

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        if self._loop and self._thread and self._thread.is_alive():
            return self._loop

        ready = threading.Event()
        holder: dict[str, asyncio.AbstractEventLoop] = {}

        def runner() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            holder["loop"] = loop
            ready.set()
            loop.run_forever()
            pending = asyncio.all_tasks(loop)
            for t in pending:
                t.cancel()
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.close()

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()
        ready.wait(timeout=5)
        self._loop = holder["loop"]
        return self._loop

    def _connect(self) -> None:
        if self._busy:
            return
        host = self.host_var.get().strip()
        password = self.pass_var.get()
        try:
            port = int(self.port_var.get().strip() or DEFAULT_PORT)
        except ValueError:
            messagebox.showerror("MyAnydesk", "Port không hợp lệ")
            return
        if not host or not password:
            messagebox.showerror("MyAnydesk", "Nhập Host IP và Password")
            return

        _save_client_cfg(host, password, port)
        self._busy = True
        self.connect_btn.configure(state="disabled")
        self.status_var.set("Connecting...")

        loop = self._ensure_loop()

        def on_frame(frame: FrameData) -> None:
            self.after(0, lambda: self._view.show_frame(frame) if self._view else None)

        def on_status(msg: str) -> None:
            self.after(0, lambda: self._on_status(msg))

        def on_closed() -> None:
            self.after(0, self._on_session_closed)

        session = RemoteSession(on_status=on_status, on_frame=on_frame, on_closed=on_closed)
        session._loop = loop
        self._session = session

        async def run() -> None:
            try:
                auth = await session.connect(host, password, port)
                self.after(0, lambda: self._open_view(auth))
            except Exception as exc:
                await session.disconnect()
                self.after(0, lambda: self._connect_failed(str(exc)))

        asyncio.run_coroutine_threadsafe(run(), loop)

    def _open_view(self, auth: AuthInfo) -> None:
        self._busy = False
        self.connect_btn.configure(state="normal")
        self.status_var.set(f"Connected · {auth.hostname}")
        if self._view is not None:
            try:
                self._view.destroy()
            except tk.TclError:
                pass
        assert self._session is not None
        view = RemoteView(self.winfo_toplevel(), self._session, auth)
        view.bind("<<RemoteDisconnect>>", lambda _e: self._request_disconnect())
        self._view = view

    def _connect_failed(self, err: str) -> None:
        self._busy = False
        self.connect_btn.configure(state="normal")
        self.status_var.set(f"Failed: {err}")
        messagebox.showerror("MyAnydesk", err)

    def _on_status(self, msg: str) -> None:
        self.status_var.set(msg)
        if self._view is not None:
            try:
                self._view.set_status(msg)
            except tk.TclError:
                pass

    def _request_disconnect(self) -> None:
        session = self._session
        loop = self._loop
        if session and loop:
            asyncio.run_coroutine_threadsafe(session.disconnect(), loop)
        self._on_session_closed()

    def _on_session_closed(self) -> None:
        self._busy = False
        self.connect_btn.configure(state="normal")
        if self._view is not None:
            try:
                self._view.destroy()
            except tk.TclError:
                pass
            self._view = None
        self.status_var.set("Disconnected")

    def shutdown(self) -> None:
        self._request_disconnect()
        loop = self._loop
        if loop and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)
