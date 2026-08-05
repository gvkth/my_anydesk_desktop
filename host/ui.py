from __future__ import annotations

import asyncio
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from client.ui import ConnectPanel
from host.config import HostConfig
from host.identity import generate_password
from host.server import HostServer, local_ips


class HostPanel(ttk.Frame):
    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master)
        self.config_data = HostConfig.load_or_create()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._server: HostServer | None = None
        self._running = False
        self._build()

    def _build(self) -> None:
        wrap = tk.Frame(self, bg="#111827")
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="This PC (Host)",
            font=("Segoe UI Semibold", 18),
            fg="#F9FAFB",
            bg="#111827",
        ).pack(pady=(20, 4))
        tk.Label(
            wrap,
            text="Cho phép điện thoại hoặc PC Windows khác điều khiển máy này",
            font=("Segoe UI", 10),
            fg="#9CA3AF",
            bg="#111827",
        ).pack()

        card = tk.Frame(wrap, bg="#1F2937", bd=0, highlightthickness=0)
        card.pack(fill="x", padx=24, pady=14)

        self._add_row(card, "Desk ID", self.config_data.desk_id, mono=True)
        self.password_var = tk.StringVar(value=self.config_data.password)
        self._add_editable_row(card, "Password", self.password_var)

        ips = "\n".join(local_ips()) or "127.0.0.1"
        self._add_row(card, "LAN IP", ips)
        self._add_row(card, "Port", str(self.config_data.port))

        tk.Label(
            wrap,
            text="Client nhập IP + password (cùng Wi‑Fi).\nDesk ID dùng cho bản relay sau này.",
            font=("Segoe UI", 9),
            fg="#9CA3AF",
            bg="#111827",
            justify="left",
        ).pack(anchor="w", padx=28, pady=(2, 8))

        btns = tk.Frame(wrap, bg="#111827")
        btns.pack(fill="x", padx=24, pady=8)

        self.start_btn = tk.Button(
            btns,
            text="Start Host",
            command=self._toggle,
            bg="#2563EB",
            fg="white",
            activebackground="#1D4ED8",
            activeforeground="white",
            relief="flat",
            font=("Segoe UI Semibold", 11),
            padx=14,
            pady=8,
        )
        self.start_btn.pack(side="left")

        tk.Button(
            btns,
            text="New password",
            command=self._regen_password,
            bg="#374151",
            fg="white",
            activebackground="#4B5563",
            activeforeground="white",
            relief="flat",
            font=("Segoe UI", 10),
            padx=12,
            pady=8,
        ).pack(side="left", padx=8)

        self.status_var = tk.StringVar(value="Stopped")
        self.client_var = tk.StringVar(value="No clients")

        tk.Label(
            wrap,
            textvariable=self.status_var,
            font=("Segoe UI", 10),
            fg="#34D399",
            bg="#111827",
            anchor="w",
        ).pack(fill="x", padx=28, pady=(12, 2))

        tk.Label(
            wrap,
            textvariable=self.client_var,
            font=("Segoe UI", 10),
            fg="#93C5FD",
            bg="#111827",
            anchor="w",
        ).pack(fill="x", padx=28, pady=(0, 16))

    def _add_row(self, parent: tk.Frame, label: str, value: str, mono: bool = False) -> None:
        row = tk.Frame(parent, bg="#1F2937")
        row.pack(fill="x", padx=14, pady=8)
        tk.Label(row, text=label, fg="#9CA3AF", bg="#1F2937", font=("Segoe UI", 9)).pack(anchor="w")
        font = ("Consolas", 16, "bold") if mono else ("Segoe UI Semibold", 13)
        tk.Label(row, text=value, fg="#F9FAFB", bg="#1F2937", font=font, justify="left").pack(anchor="w")

    def _add_editable_row(self, parent: tk.Frame, label: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg="#1F2937")
        row.pack(fill="x", padx=14, pady=8)
        tk.Label(row, text=label, fg="#9CA3AF", bg="#1F2937", font=("Segoe UI", 9)).pack(anchor="w")
        entry = tk.Entry(
            row,
            textvariable=var,
            font=("Consolas", 14, "bold"),
            bg="#111827",
            fg="#F9FAFB",
            insertbackground="#F9FAFB",
            relief="flat",
        )
        entry.pack(fill="x", pady=(4, 0), ipady=6)

    def _regen_password(self) -> None:
        if self._running:
            messagebox.showinfo("MyAnydesk", "Stop host before changing password.")
            return
        self.password_var.set(generate_password())
        self._persist_config()

    def _persist_config(self) -> None:
        self.config_data.password = self.password_var.get().strip()
        self.config_data.save()

    def _toggle(self) -> None:
        if self._running:
            self._stop_server()
        else:
            self._start_server()

    def _start_server(self) -> None:
        self._persist_config()
        self._running = True
        self.start_btn.configure(text="Stop Host", bg="#DC2626", activebackground="#B91C1C")
        self.status_var.set("Starting...")

        def runner() -> None:
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._server = HostServer(
                self.config_data,
                on_status=lambda m: self.after(0, lambda: self.status_var.set(m)),
                on_client=lambda m: self.after(0, lambda: self.client_var.set(m)),
            )
            try:
                self._loop.run_until_complete(self._server.start())
            finally:
                self._loop.close()
                self.after(0, self._mark_stopped)

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()

    def _stop_server(self) -> None:
        if self._server and self._loop:
            self._loop.call_soon_threadsafe(self._server.request_stop)

    def _mark_stopped(self) -> None:
        self._running = False
        self.start_btn.configure(text="Start Host", bg="#2563EB", activebackground="#1D4ED8")
        self.status_var.set("Stopped")
        self.client_var.set("No clients")

    def shutdown(self) -> None:
        if self._running:
            self._stop_server()


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MyAnydesk")
        self.geometry("480x580")
        self.minsize(440, 520)
        self.configure(bg="#111827")

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TNotebook", background="#111827", borderwidth=0)
        style.configure("TNotebook.Tab", padding=[14, 8], font=("Segoe UI", 10))
        style.map("TNotebook.Tab", background=[("selected", "#1F2937")])

        tk.Label(
            self,
            text="MyAnydesk",
            font=("Segoe UI Semibold", 22),
            fg="#F9FAFB",
            bg="#111827",
        ).pack(pady=(14, 2))

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=(4, 10))

        self.host_panel = HostPanel(nb)
        self.connect_panel = ConnectPanel(nb)
        nb.add(self.host_panel, text="  Host  ")
        nb.add(self.connect_panel, text="  Connect  ")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self) -> None:
        self.host_panel.shutdown()
        self.connect_panel.shutdown()
        self.after(200, self.destroy)


def run_ui() -> None:
    app = App()
    app.mainloop()
