"""
PDKS masaüstü paneli.
Pencere normal kullanıcı olarak açılır (ekran görüntüsü alınabilir).
Hizmet ve .env işlemleri gerektiğinde yönetici izni ister.
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from ctypes import wintypes
from tkinter import messagebox

from PIL import Image, ImageDraw, ImageTk

SERVICE_NAME = "PDKSSyncService"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

BG = "#eef2f6"
CARD = "#ffffff"
INK = "#0f172a"
MUTED = "#64748b"
LINE = "#e2e8f0"
ACCENT = "#2563eb"
ACCENT_DK = "#1d4ed8"
DANGER = "#dc2626"
OK = "#059669"
WARN = "#b45309"

ENV_KEYS = [
    "SUPABASE_URL",
    "SUPABASE_SERVICE_KEY",
    "DEVICE_IP",
    "DEVICE_PORT",
    "SYNC_INTERVAL_SECONDS",
    "LOG_RETENTION_DAYS",
    "SYNC_CLEAR_DEVICE_DATA",
    "SYNC_AUTO_CREATE_PERSONEL",
    "SYNC_DAY_START_HOUR",
    "SYNC_MIN_INTERVAL_SECONDS",
]


def install_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def env_file() -> str:
    return os.path.join(install_dir(), ".env")


def log_dir() -> str:
    return os.path.join(install_dir(), "logs")


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.ULONG),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def elevate(args: list[str]) -> bool:
    """UAC penceresi. Hayır denirse False döner ve komut çalışmaz."""
    params = " ".join(f'"{a}"' for a in args)
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = sys.executable
    info.lpParameters = params
    info.lpDirectory = install_dir()
    info.nShow = 1
    api = ctypes.windll.shell32.ShellExecuteExW
    api.argtypes = [ctypes.POINTER(_ShellExecuteInfo)]
    api.restype = wintypes.BOOL
    if not api(ctypes.byref(info)):
        return False
    if info.hProcess:
        ctypes.windll.kernel32.CloseHandle(info.hProcess)
    return True


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    path = env_file()
    if not os.path.isfile(path):
        return values
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            values[key.strip()] = val.strip()
    return values


def write_env(values: dict[str, str]) -> None:
    current = read_env()
    current.update(values)
    lines = ["# PDKS", ""]
    seen = set()
    for key in ENV_KEYS:
        if key in current:
            lines.append(f"{key}={current[key]}")
            seen.add(key)
    for key, val in current.items():
        if key not in seen:
            lines.append(f"{key}={val}")
    with open(env_file(), "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip() + "\n")


def service_state() -> str:
    try:
        r = subprocess.run(
            ["sc", "query", SERVICE_NAME],
            capture_output=True,
            text=True,
            errors="replace",
            creationflags=NO_WINDOW,
        )
    except Exception:
        return "bilinmiyor"
    out = (r.stdout or "") + "\n" + (r.stderr or "")
    if r.returncode != 0 or "1060" in out:
        return "kurulu değil"
    # Durum numarası dil bağımsız: 1 durdu, 2 açılıyor, 3 duruyor, 4 çalışıyor.
    # İlk sayı hizmet tipi (10) olduğu için STATE/DURUM satırına bakılır.
    match = re.search(r"(?:STATE|DURUM)\s*:\s*(\d+)", out, re.IGNORECASE)
    if match:
        return {
            "1": "durdu",
            "2": "başlıyor",
            "3": "duruyor",
            "4": "çalışıyor",
            "5": "başlıyor",
            "6": "duruyor",
            "7": "durdu",
        }.get(match.group(1), "bilinmiyor")
    if "START_PENDING" in out or "CONTINUE_PENDING" in out:
        return "başlıyor"
    if "STOP_PENDING" in out or "PAUSE_PENDING" in out:
        return "duruyor"
    if "RUNNING" in out:
        return "çalışıyor"
    if "STOPPED" in out or "PAUSED" in out:
        return "durdu"
    return "bilinmiyor"


def sc_cmd(*args: str) -> None:
    subprocess.run(["sc", *args], capture_output=True, text=True, creationflags=NO_WINDOW)


def restart_service() -> None:
    sc_cmd("stop", SERVICE_NAME)
    import time

    for _ in range(20):
        if service_state() in ("durdu", "kurulu değil"):
            break
        time.sleep(0.4)
    sc_cmd("start", SERVICE_NAME)


def clear_log_files() -> int:
    folder = log_dir()
    if not os.path.isdir(folder):
        return 0
    removed = 0
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if os.path.isfile(path) and (name.endswith(".log") or ".log." in name):
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    return removed


def parse_log() -> dict:
    path = os.path.join(log_dir(), "sync.log")
    info = {"start": "—", "end": "—", "added": "—", "skipped": "—", "error": "—"}
    if not os.path.isfile(path):
        return info
    try:
        size = os.path.getsize(path)
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            if size > 250_000:
                f.seek(size - 250_000)
            text = f.read()
    except OSError:
        return info

    last_start = last_end = last_error = None
    added = skipped = None
    round_added = round_skipped = None
    for line in text.splitlines():
        ts = line[:23] if len(line) >= 23 else line
        if "Sync başlatılıyor" in line:
            last_start = ts
            round_added = round_skipped = None
        elif "Supabase kayıt özeti:" in line:
            m = re.search(r"eklenen=(\d+),\s*atlanan=(\d+)", line)
            if m:
                round_added, round_skipped = m.group(1), m.group(2)
        elif "Sync tamamlandı" in line:
            last_end = ts
            added, skipped = round_added, round_skipped
            last_error = None
        elif " - ERROR - " in line or "Sync hatası" in line or "Sync döngü hatası" in line:
            last_error = line.split(" - ", 2)[-1] if " - " in line else line

    if last_start:
        info["start"] = last_start
    if last_end:
        info["end"] = last_end
    if added is not None:
        info["added"] = added
        info["skipped"] = skipped or "0"
    if last_error:
        info["error"] = last_error
    return info


def test_device(ip: str, port: int, timeout: float = 3.0) -> tuple[bool, str]:
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True, f"{ip}:{port} açık"
    except Exception as e:
        return False, f"{ip}:{port} ulaşılamadı ({e})"


def run_cli() -> bool:
    if len(sys.argv) < 2 or not sys.argv[1].startswith("--"):
        return False
    cmd = sys.argv[1]
    if not is_admin():
        elevate(sys.argv[1:])
        return True
    if cmd == "--apply" and len(sys.argv) >= 3:
        try:
            with open(sys.argv[2], "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return True
        write_env(data)
        restart_service()
        try:
            os.remove(sys.argv[2])
        except OSError:
            pass
        return True
    if cmd == "--service" and len(sys.argv) >= 3:
        action = sys.argv[2]
        if action == "start":
            sc_cmd("start", SERVICE_NAME)
        elif action == "stop":
            sc_cmd("stop", SERVICE_NAME)
        elif action == "restart":
            restart_service()
        return True
    if cmd == "--clear-logs":
        clear_log_files()
        return True
    return False


URL_HINT = "https://ornek-proje.supabase.co"
PH = "#94a3b8"
SHELL = "#e6e8ee"
FIELD = "#f3f5f8"
PAGE = "#f5f6f8"


def asset_path(name: str) -> str:
    if getattr(sys, "frozen", False):
        root = getattr(sys, "_MEIPASS", install_dir())
    else:
        root = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(root, "assets", name)


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _bands(stops: list[str], count: int) -> list[tuple[int, int, int]]:
    cols = [_rgb(c) for c in stops]
    if len(cols) == 1:
        return cols * count
    out = []
    span = len(cols) - 1
    for i in range(count):
        x = (i / (count - 1)) * span
        j = min(int(x), span - 1)
        out.append(_lerp(cols[j], cols[j + 1], x - j))
    return out


def _rounded(w: int, h: int, radius: int, fill: str, outline: str | None = None, stroke: int = 1) -> Image.Image:
    scale = 3
    img = Image.new("RGBA", (max(w, 1) * scale, max(h, 1) * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    box = (scale, scale, w * scale - scale, h * scale - scale)
    kw = {"fill": _rgb(fill) + (255,)}
    if outline:
        kw["outline"] = _rgb(outline) + (255,)
        kw["width"] = stroke * scale
    draw.rounded_rectangle(box, radius=radius * scale, **kw)
    return img.resize((max(w, 1), max(h, 1)), Image.Resampling.LANCZOS)


class PillButton(tk.Canvas):
    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command,
        *,
        width: int,
        height: int = 44,
        radius: int = 12,
        fill: str = "#ffffff",
        fg: str = INK,
        hover: str = "#eef2ff",
        canvas_bg: str = "#ffffff",
        font: tuple = ("Segoe UI", 11),
    ) -> None:
        super().__init__(
            parent, width=width, height=height, highlightthickness=0, bd=0, bg=canvas_bg, cursor="hand2"
        )
        self._text = text
        self._command = command
        self._fill = fill
        self._fg = fg
        self._hover = hover
        self._radius = radius
        self._h = height
        self._bw = width
        self._font = font
        self._hot = False
        self._armed = False
        self._paint(fill)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)

    def set_canvas_bg(self, color: str) -> None:
        if self.cget("bg") != color:
            self.configure(bg=color)

    def _paint(self, fill: str) -> None:
        self.delete("all")
        img = _rounded(self._bw, self._h, self._radius, fill)
        self._img = ImageTk.PhotoImage(img)
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(self._bw / 2, self._h / 2, text=self._text, fill=self._fg, font=self._font)

    def _enter(self, _event) -> None:
        self._hot = True
        self._paint(self._hover)

    def _leave(self, _event) -> None:
        self._hot = False
        self._armed = False
        self._paint(self._fill)

    def _press(self, _event) -> None:
        self._armed = True

    def _release(self, event) -> None:
        inside = 0 <= event.x <= self._bw and 0 <= event.y <= self._h
        self._paint(self._hover if inside else self._fill)
        if self._armed and inside:
            self._command()
        self._armed = False


class ToggleSwitch(tk.Canvas):
    def __init__(self, parent: tk.Widget, variable: tk.BooleanVar, command, bg: str) -> None:
        super().__init__(parent, width=52, height=32, highlightthickness=0, bd=0, bg=bg, cursor="hand2")
        self._var = variable
        self._command = command
        self._pos = 1.0 if variable.get() else 0.0
        self._paint()
        self.bind("<Button-1>", self._click)

    def _click(self, _event) -> None:
        self._var.set(not self._var.get())
        if self._command:
            self._command()
        self._step()

    def _step(self) -> None:
        target = 1.0 if self._var.get() else 0.0
        self._pos += (target - self._pos) * 0.45
        self._paint()
        if abs(target - self._pos) > 0.03:
            self.after(16, self._step)
        else:
            self._pos = target
            self._paint()

    def _paint(self) -> None:
        track = _lerp(_rgb("#d7dde8"), _rgb(ACCENT), self._pos)
        img = Image.new("RGBA", (52 * 3, 32 * 3), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((3, 3, 52 * 3 - 3, 32 * 3 - 3), radius=42, fill=track + (255,))
        knob_x = 5 * 3 + self._pos * (22 * 3)
        draw.ellipse((knob_x, 5 * 3, knob_x + 22 * 3, 27 * 3), fill=(255, 255, 255, 255))
        self._img = ImageTk.PhotoImage(img.resize((52, 32), Image.Resampling.LANCZOS))
        self.delete("all")
        self.create_image(0, 0, image=self._img, anchor="nw")


class RoundField(tk.Frame):
    def __init__(self, parent: tk.Widget, secret: bool = False) -> None:
        chrome = parent.cget("bg")
        super().__init__(parent, bg=chrome, height=48, cursor="xterm")
        self._chrome = chrome
        self.pack_propagate(False)
        self._secret = secret
        self._focused = False
        self.entry = tk.Entry(
            self,
            relief="flat",
            bd=0,
            highlightthickness=0,
            bg=FIELD,
            fg=INK,
            insertbackground=INK,
            font=("Segoe UI", 12),
            show="*" if secret else "",
        )
        self.entry._secret = "*" if secret else ""
        self.entry.place(x=14, y=12, relwidth=1, width=-28, height=24)
        self.entry.bind("<FocusIn>", self._focus_in, add="+")
        self.entry.bind("<FocusOut>", self._focus_out, add="+")
        self.bind("<Configure>", self._paint)
        self.bind("<Button-1>", lambda _e: self.entry.focus_set())
        self._keeps_entry = True

    def _paint(self, _event=None) -> None:
        w = max(self.winfo_width(), 20)
        h = 48
        outline = ACCENT if self._focused else SHELL
        stroke = 2 if self._focused else 1
        img = _rounded(w, h, 12, FIELD, outline, stroke)
        self._bg = ImageTk.PhotoImage(img)
        if not hasattr(self, "_plate"):
            self._plate = tk.Label(self, image=self._bg, bd=0, bg=self._chrome, cursor="xterm")
            self._plate.place(x=0, y=0, relwidth=1, relheight=1)
            self._plate.bind("<Button-1>", lambda _e: self.entry.focus_set())
            self._plate._keeps_entry = True
        else:
            self._plate.configure(image=self._bg)
        self.entry.lift()

    def _focus_in(self, _event=None) -> None:
        self._focused = True
        self._paint()

    def _focus_out(self, _event=None) -> None:
        self._focused = False
        self._paint()


def _humanize(text: str) -> str:
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), text)


def config_problems(env: dict[str, str]) -> list[str]:
    if not os.path.isfile(env_file()):
        return ["Ayar dosyası (.env) bulunamadı."]
    problems: list[str] = []
    url = env.get("SUPABASE_URL", "").strip()
    if not url:
        problems.append("Supabase URL boş.")
    elif not url.startswith("https://") or len(url) < 12:
        problems.append("Supabase URL geçersiz. https:// ile başlayan tam adresi girin.")
    key = env.get("SUPABASE_SERVICE_KEY", "").strip()
    if not key:
        problems.append("Service Role key boş.")
    elif len(key) < 20:
        problems.append("Service Role key eksik veya çok kısa.")
    ip = env.get("DEVICE_IP", "").strip()
    parts = ip.split(".")
    if not ip:
        problems.append("Cihaz IP boş.")
    elif len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        problems.append("Cihaz IP geçersiz.")
    port = env.get("DEVICE_PORT", "").strip()
    if not port:
        problems.append("Port boş.")
    elif not port.isdigit() or not (1 <= int(port) <= 65535):
        problems.append("Port geçersiz.")
    return problems


def latest_error() -> str:
    info = parse_log()
    if info["error"] != "—":
        return _humanize(info["error"])[:360]
    path = os.path.join(log_dir(), "nssm-stderr.log")
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 12000))
            lines = f.read().splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        if any(token in line for token in ("ERROR", "Error", "Exception", "Sync başlatılmadı")):
            return _humanize(line.split(" - ", 2)[-1].strip())[:360]
    return ""


def _real(entry: tk.Entry) -> str:
    if getattr(entry, "_showing_ph", False):
        return ""
    return entry.get().strip()


def _bind_placeholder(entry: tk.Entry, hint: str) -> None:
    def show() -> None:
        if entry.get().strip():
            return
        entry.delete(0, "end")
        entry.insert(0, hint)
        entry.configure(fg=PH, show="")
        entry._showing_ph = True

    def hide(_event=None) -> None:
        if getattr(entry, "_showing_ph", False):
            entry.delete(0, "end")
            entry.configure(fg=INK, show=getattr(entry, "_secret", ""))
            entry._showing_ph = False

    def focus_out(_event=None) -> None:
        if not entry.get().strip():
            show()

    entry._showing_ph = False
    entry.bind("<FocusIn>", hide, add="+")
    entry.bind("<FocusOut>", focus_out, add="+")
    if not entry.get().strip():
        show()


def _drop_focus_on_blank(root: tk.Misc) -> None:
    """Boş alana tıklanınca metin kutusundan odağı kaldır."""
    keep = (tk.Entry, tk.Text, tk.Spinbox)

    def on_click(event) -> None:
        widget = event.widget
        if isinstance(widget, keep) or getattr(widget, "_keeps_entry", False):
            return
        root.focus_set()

    def walk(widget: tk.Misc) -> None:
        if not isinstance(widget, keep) and not getattr(widget, "_keeps_entry", False):
            widget.bind("<Button-1>", on_click, add="+")
        for child in widget.winfo_children():
            walk(child)

    walk(root)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("PDKS")
        self.geometry("440x740")
        self.minsize(400, 680)
        self.configure(bg="#c8f25a")
        self.env = read_env()
        self.pending: str | None = None
        self._polls = 0
        self._power = (0.0, 0.0, 1.0)
        self._phase = 0.0
        self._hover = 0.0
        self._hover_power = False
        self._state = "bilinmiyor"
        self._problems: list[str] = []
        self._status_base = "…"
        self._status_fg = INK
        self._force_detail = ""
        self._hold_fail = False

        self._photo = None
        self._orb_id = None
        self._halo_id = None
        self._halo_img = None
        self._frames: list = []
        self._frame_key = None
        self._fi = 0
        self._chrome_base = ""
        self._spin_id = None
        self._spin_deg = 0.0
        self._dots = 1
        self._dot_ms = 0
        self._ping_busy = False
        self._ping_seq = 0
        self._warn_if_down = False
        self._await_ip = ""
        self._ip_recheck = False
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, cursor="")
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        self.logo_lbl = tk.Label(self, bd=0, bg="#c8f25a")
        self._load_logo()
        self.logo_lbl.place(x=18, y=16)

        self.gear = tk.Label(self, bd=0, bg="#c8f25a", cursor="hand2")
        self.gear.place(relx=1, x=-16, y=14, anchor="ne")
        self.gear.bind("<Enter>", lambda _e: self._paint_gear(True))
        self.gear.bind("<Leave>", lambda _e: self._paint_gear(False))
        self.gear.bind("<Button-1>", lambda _e: self.open_settings())
        self._gear_hot = False

        self.status_lbl = tk.Label(self, text="…", font=("Segoe UI", 22, "bold"), bd=0, fg=INK)
        self.status_lbl.place(relx=0.5, rely=0.655, anchor="center")
        self.detail_lbl = tk.Label(
            self, text="", font=("Segoe UI", 10), bd=0, wraplength=340, justify="center", fg=MUTED
        )
        self.detail_lbl.place(relx=0.5, rely=0.72, anchor="n")

        self.bottom = tk.Frame(self, bd=0, bg="#c8f25a")
        self.bottom.place(relx=0.5, rely=0.93, anchor="center")
        restart = PillButton(
            self.bottom, "Yeniden başlat", self.restart_clicked, width=148, height=40, radius=20, canvas_bg="#c8f25a"
        )
        refresh = PillButton(
            self.bottom, "Yenile", self.refresh_now, width=96, height=40, radius=20, canvas_bg="#c8f25a"
        )
        restart.pack(side="left", padx=6)
        refresh.pack(side="left", padx=6)

        self.device_row = tk.Frame(self, bd=0, bg="#c8f25a")
        self.device_row.place(relx=0.5, rely=0.82, anchor="center")
        self.device_lbl = tk.Label(
            self.device_row,
            text="Cihaz kontrol ediliyor",
            font=("Segoe UI", 10),
            bd=0,
            fg=MUTED,
            bg="#c8f25a",
        )
        self.device_lbl.pack(side="left", padx=(0, 8))
        self.device_btn = PillButton(
            self.device_row,
            "Yenile",
            self.ping_now,
            width=84,
            height=32,
            radius=16,
            canvas_bg="#c8f25a",
            font=("Segoe UI", 10),
        )
        self.device_btn.pack(side="left")
        self._home_pills = (restart, refresh, self.device_btn)

        self._apply_window_icon()
        self.after(16, self._anim)
        self.after(80, self._tick)
        self.after(600, self._ping_loop)

    def _chip(self, parent: tk.Widget, text: str, command, primary: bool = False) -> tk.Label:
        bg = ACCENT if primary else "#ffffff"
        fg = "#ffffff" if primary else INK
        hover_bg = "#1e40af" if primary else INK
        hover_fg = "#ffffff"
        lbl = tk.Label(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=("Segoe UI", 10),
            padx=16,
            pady=8,
            cursor="hand2",
            bd=0,
        )
        armed = {"on": False}

        def enter(_event) -> None:
            lbl.configure(bg=hover_bg, fg=hover_fg)

        def leave(_event) -> None:
            armed["on"] = False
            lbl.configure(bg=bg, fg=fg)

        def press(_event) -> None:
            armed["on"] = True
            lbl.configure(bg=hover_bg, fg=hover_fg)

        def release(event) -> None:
            inside = 0 <= event.x <= lbl.winfo_width() and 0 <= event.y <= lbl.winfo_height()
            lbl.configure(bg=hover_bg if inside else bg, fg=hover_fg if inside else fg)
            if armed["on"] and inside:
                command()
            armed["on"] = False

        lbl.bind("<Enter>", enter)
        lbl.bind("<Leave>", leave)
        lbl.bind("<ButtonPress-1>", press)
        lbl.bind("<ButtonRelease-1>", release)
        return lbl

    def _palette(self) -> tuple[str, list[str], str]:
        if self.pending == "start":
            return "#fff8e8", ["#ffe7a8", "#ffd36a", "#f5b942"], "#b45309"
        if self.pending == "stop":
            return "#fff5f5", ["#ffd5d5", "#ffb4b4", "#f08a8a"], "#dc2626"
        if self._state == "çalışıyor":
            return "#f4fce4", ["#d9f56e", "#b4e63c", "#86cc16"], "#1c7a10"
        return "#f6f7fa", ["#e3e8f0", "#c9d2de", "#aeb9c8"], "#3d4a5c"

    def _load_logo(self) -> None:
        path = asset_path("logo.png")
        if not os.path.isfile(path):
            self.logo_lbl.configure(text="L", fg=INK, font=("Segoe UI", 18, "bold"))
            return
        img = Image.open(path).convert("RGBA")
        img.thumbnail((44, 48), Image.Resampling.LANCZOS)
        self._logo_img = ImageTk.PhotoImage(img)
        self.logo_lbl.configure(image=self._logo_img)

    def _apply_window_icon(self) -> None:
        path = asset_path("logo.png")
        if not os.path.isfile(path):
            return
        img = Image.open(path).convert("RGBA")
        img.thumbnail((64, 64), Image.Resampling.LANCZOS)
        self._window_icon = ImageTk.PhotoImage(img)
        self.iconphoto(True, self._window_icon)

    def _paint_gear(self, hot: bool) -> None:
        self._gear_hot = hot
        base, _rings, accent = self._palette()
        size = 42
        scale = 4
        s = size * scale
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        fill = _rgb(INK if hot else "#ffffff")
        fg = (255, 255, 255) if hot else _rgb(accent)
        draw.ellipse((2, 2, s - 3, s - 3), fill=fill + (255,))
        cx = cy = s / 2
        teeth = 8
        outer, inner = s * 0.30, s * 0.22
        pts = []
        steps = teeth * 4
        for i in range(steps):
            ang = -math.pi / 2 + i * (2 * math.pi / steps)
            radius = outer if i % 4 in (0, 1) else inner
            pts.append((cx + math.cos(ang) * radius, cy + math.sin(ang) * radius))
        draw.polygon(pts, fill=fg + (255,))
        hole = s * 0.09
        draw.ellipse((cx - hole, cy - hole, cx + hole, cy + hole), fill=fill + (255,))
        self._gear_img = ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))
        self.gear.configure(image=self._gear_img, bg=base)

    def _render_orb(self, side: int, phase: float, base: str, rings: list[str], accent: str) -> Image.Image:
        scale = 2
        s = side * scale
        img = Image.new("RGB", (s, s), _rgb(base))
        draw = ImageDraw.Draw(img)
        cx = cy = s / 2
        breathe = 1 + math.sin(phase) * 0.018
        for frac, color in zip((0.46, 0.335, 0.22), rings):
            radius = frac * side * breathe * scale
            draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=_rgb(color))
        br = 0.145 * side * scale
        draw.ellipse((cx - br, cy - br + 2 * scale, cx + br, cy + br + 3 * scale), fill=_rgb(rings[-1]))
        draw.ellipse((cx - br, cy - br, cx + br, cy + br), fill=(255, 255, 255))
        ink = _rgb(accent)
        icon = 0.052 * side * scale
        width = max(4, int(2.3 * scale))
        draw.arc((cx - icon, cy - icon, cx + icon, cy + icon), start=128, end=412, fill=ink, width=width)
        draw.line((cx, cy - icon - icon * 0.55, cx, cy - icon * 0.05), fill=ink, width=width)
        return img.resize((side, side), Image.Resampling.LANCZOS)

    def _sync_theme(self, base: str) -> None:
        self.configure(bg=base)
        self.canvas.configure(bg=base)
        self.status_lbl.configure(bg=base)
        self.detail_lbl.configure(bg=base)
        self.bottom.configure(bg=base)
        self.logo_lbl.configure(bg=base)
        self.device_row.configure(bg=base)
        self.device_lbl.configure(bg=base)
        for btn in getattr(self, "_home_pills", ()):
            btn.set_canvas_bg(base)
        if base != self._chrome_base:
            self._chrome_base = base
            self._paint_gear(self._gear_hot)

    def _scene_key(self) -> tuple:
        base, rings, accent = self._palette()
        w = max(self.winfo_width(), 2)
        h = max(self.winfo_height(), 2)
        side = int(min(w * 0.78, h * 0.52, 420))
        side = max(300, (side // 8) * 8)
        return side, base, tuple(rings), accent, w, h

    def _ensure_frames(self) -> None:
        side, base, rings, accent, w, h = self._scene_key()
        key = (side, base, rings, accent)
        cx, cy = w / 2, h * 0.40
        self._power = (cx, cy, side * 0.145)
        if key == self._frame_key and self._frames:
            if self._orb_id is not None:
                self.canvas.coords(self._orb_id, cx, cy)
                if self._halo_id is not None:
                    self.canvas.coords(self._halo_id, cx, cy)
            return
        self._frame_key = key
        self._sync_theme(base)
        frames = []
        count = 30
        for i in range(count):
            phase = i / count * math.tau
            frames.append(ImageTk.PhotoImage(self._render_orb(side, phase, base, list(rings), accent)))
        self._frames = frames
        self._fi = 0
        self._photo = frames[0]
        if self._orb_id is None:
            self._orb_id = self.canvas.create_image(cx, cy, image=self._photo)
        else:
            self.canvas.coords(self._orb_id, cx, cy)
            self.canvas.itemconfig(self._orb_id, image=self._photo)
        halo = Image.new("RGBA", (side * 2, side * 2), (0, 0, 0, 0))
        draw = ImageDraw.Draw(halo)
        r = 0.145 * side * 2 + 10
        c = side
        draw.ellipse((c - r, c - r, c + r, c + r), outline=_rgb(accent) + (255,), width=4)
        self._halo_img = ImageTk.PhotoImage(halo.resize((side, side), Image.Resampling.LANCZOS))
        if self._halo_id is None:
            self._halo_id = self.canvas.create_image(cx, cy, image=self._halo_img, state="hidden")
        else:
            self.canvas.coords(self._halo_id, cx, cy)
            self.canvas.itemconfig(self._halo_id, image=self._halo_img)

    def _sync_spinner(self) -> None:
        if not self.pending:
            if self._spin_id is not None:
                self.canvas.itemconfig(self._spin_id, state="hidden")
            return
        cx, cy, radius = self._power
        pad = radius + 8
        # ~4 saniyede bir tur. Kare hızı aynı kalır, yay yavaş döner.
        self._spin_deg = (self._spin_deg + 2.4) % 360
        box = (cx - pad, cy - pad, cx + pad, cy + pad)
        accent = self._palette()[2]
        if self._spin_id is None:
            self._spin_id = self.canvas.create_arc(
                *box,
                start=self._spin_deg,
                extent=70,
                style="arc",
                outline=accent,
                width=3,
            )
        else:
            self.canvas.coords(self._spin_id, *box)
            self.canvas.itemconfig(self._spin_id, start=self._spin_deg, outline=accent, state="normal")
        self.canvas.tag_raise(self._spin_id)
        if self._halo_id is not None:
            self.canvas.tag_raise(self._halo_id)

    def _tick_dots(self) -> None:
        if not (self.pending and self._status_base in ("Açılıyor", "Durduruluyor")):
            return
        self._dot_ms += 33
        if self._dot_ms < 500:
            return
        self._dot_ms = 0
        self._dots = self._dots % 3 + 1
        text = self._status_base + "." * self._dots
        if self.status_lbl.cget("text") != text:
            self.status_lbl.configure(text=text)

    def _commit_status(self) -> None:
        animated = self.pending and self._status_base in ("Açılıyor", "Durduruluyor")
        if animated:
            self.status_lbl.configure(fg=self._status_fg)
            return
        self.status_lbl.configure(text=self._status_base, fg=self._status_fg)

    def _anim(self) -> None:
        if self.state() != "iconic":
            self._ensure_frames()
            if self._frames and self._orb_id is not None:
                self._fi = (self._fi + 1) % len(self._frames)
                frame = self._frames[self._fi]
                self._photo = frame
                self.canvas.itemconfig(self._orb_id, image=frame)
            self._sync_spinner()
            self._tick_dots()
        self.after(33, self._anim)

    def _on_motion(self, event) -> None:
        cx, cy, r = self._power
        inside = (event.x - cx) ** 2 + (event.y - cy) ** 2 <= (r + 10) ** 2
        if inside != self._hover_power:
            self._hover_power = inside
            self.canvas.configure(cursor="hand2" if inside else "")
            if self._halo_id is not None:
                self.canvas.itemconfig(self._halo_id, state="normal" if inside else "hidden")

    def _on_leave(self, _event) -> None:
        self._hover_power = False
        self.canvas.configure(cursor="")
        if self._halo_id is not None:
            self.canvas.itemconfig(self._halo_id, state="hidden")

    def _on_canvas_click(self, event) -> None:
        cx, cy, r = self._power
        if (event.x - cx) ** 2 + (event.y - cy) ** 2 <= (r + 8) ** 2:
            self.toggle_power()

    def _paint_detail(self) -> None:
        if self._status_base in ("Başlatılamadı", "Durdurulamadı") and self._force_detail:
            text, fg = self._force_detail, DANGER
        elif self._problems and not self.pending:
            text, fg = "\n".join(self._problems), DANGER
        else:
            info = parse_log()
            if info["error"] != "—":
                text, fg = _humanize(info["error"]), DANGER
            elif info["added"] == "—":
                text, fg = "Henüz tur yok", MUTED
            else:
                text = f"Son tur: eklenen {info['added']}, atlanan {info['skipped']}\n{info['end']}"
                fg = MUTED
        self.detail_lbl.configure(text=text, fg=fg)

    def _fail(self, title: str, message: str) -> None:
        self.pending = None
        self._polls = 0
        self._hold_fail = True
        self._status_base = title
        self._status_fg = DANGER
        self._force_detail = message
        self.status_lbl.configure(fg=DANGER, text=title)
        self._paint_detail()
        messagebox.showerror("PDKS", f"{title}\n\n{message}")

    def _begin(self, kind: str) -> None:
        self._force_detail = ""
        self._hold_fail = False
        self.pending = kind
        self._polls = 0
        self._dots = 1
        self._dot_ms = 0
        if kind == "start":
            self._status_base = "Açılıyor"
            self._status_fg = WARN
        else:
            self._status_base = "Durduruluyor"
            self._status_fg = DANGER
        self.status_lbl.configure(text=self._status_base + ".", fg=self._status_fg)

    def _poll_state(self) -> None:
        state = service_state()
        self._state = state
        self._problems = config_problems(read_env())
        if self._hold_fail and not self.pending:
            if state == "çalışıyor" and self._status_base == "Başlatılamadı":
                self._hold_fail = False
            elif state in ("durdu", "kurulu değil") and self._status_base == "Durdurulamadı":
                self._hold_fail = False
            else:
                self._paint_detail()
                return
        if self.pending == "start":
            self._polls += 1
            if state == "çalışıyor":
                self.pending = None
                self._status_base = "Çalışıyor"
                self._status_fg = OK
                self._force_detail = ""
            elif state == "kurulu değil":
                self._fail("Başlatılamadı", "PDKS hizmeti kurulu değil. Kurulumu yeniden çalıştırın.")
            elif self._polls >= 70:
                self._fail(
                    "Başlatılamadı",
                    latest_error() or "Hizmet açılmadı. Yönetici izni verilmemiş olabilir.",
                )
            else:
                self._status_base = "Açılıyor"
                self._status_fg = WARN
        elif self.pending == "stop":
            self._polls += 1
            if state in ("durdu", "kurulu değil"):
                self.pending = None
                self._status_base = "Durduruldu" if state == "durdu" else "Hizmet yok"
                self._status_fg = MUTED
                self._force_detail = ""
            elif self._polls >= 70:
                self._fail("Durdurulamadı", "Hizmet durdurulamadı. Yönetici izni verilmemiş olabilir.")
            else:
                self._status_base = "Durduruluyor"
                self._status_fg = DANGER
        elif self._problems:
            self._status_base = "Ayar eksik"
            self._status_fg = DANGER
        else:
            labels = {
                "çalışıyor": ("Çalışıyor", OK),
                "durdu": ("Durdu", MUTED),
                "başlıyor": ("Açılıyor", WARN),
                "duruyor": ("Durduruluyor", DANGER),
                "kurulu değil": ("Hizmet yok", DANGER),
            }
            self._status_base, self._status_fg = labels.get(state, (state, MUTED))
        self._commit_status()
        self._paint_detail()

    def _tick(self) -> None:
        self._poll_state()
        self.after(400 if self.pending else 1500, self._tick)

    def refresh_now(self) -> None:
        self._force_detail = ""
        self._hold_fail = False
        self._poll_state()
        self.ping_now()

    def _ping_loop(self) -> None:
        self._start_ping(False)
        self.after(1000 if self._await_ip else 5000, self._ping_loop)

    def ping_now(self) -> None:
        self._ping_busy = False
        self._start_ping(True)

    def _mark_ip_recheck(self, ip: str) -> None:
        self._await_ip = ip.strip()
        self._ip_recheck = True
        self._ping_seq += 1
        self._ping_busy = False
        self.device_lbl.configure(text="Cihaz IP'si kontrol ediliyor", fg=MUTED)
        self.update_idletasks()

    def _cancel_ip_recheck(self) -> None:
        self._await_ip = ""
        self._ip_recheck = False
        self.ping_now()

    def _start_ping(self, show_wait: bool) -> None:
        if self._ping_busy:
            return
        if self._await_ip and read_env().get("DEVICE_IP", "").strip() != self._await_ip:
            return
        self._await_ip = ""
        env = read_env()
        ip = env.get("DEVICE_IP", "").strip()
        port_s = env.get("DEVICE_PORT", "").strip()
        if not port_s.isdigit() or not (1 <= int(port_s) <= 65535) or not ip:
            self.device_lbl.configure(text="Cihaz ayarı eksik", fg=DANGER)
            return
        port = int(port_s)
        if show_wait and not self._ip_recheck:
            self.device_lbl.configure(text="Cihaz kontrol ediliyor", fg=MUTED)
        self._ping_busy = True
        self._ping_seq += 1
        seq = self._ping_seq

        def work() -> None:
            ok, _detail = test_device(ip, port, timeout=2.5)
            self.after(0, lambda: self._ping_done(seq, ok, ip, port))

        threading.Thread(target=work, daemon=True).start()

    def _ping_done(self, seq: int, ok: bool, ip: str, port: int) -> None:
        if not self.winfo_exists() or seq != self._ping_seq:
            return
        self._ping_busy = False
        self._ip_recheck = False
        if ok:
            self.device_lbl.configure(text=f"Cihaz bağlı · {ip}:{port}", fg=OK)
            self._warn_if_down = False
            return
        self.device_lbl.configure(text=f"Cihaz bağlı değil · {ip}:{port}", fg=DANGER)
        if not self._warn_if_down:
            return
        self._warn_if_down = False
        messagebox.showerror(
            "PDKS",
            f"Cihaza ulaşılamadı: {ip}:{port}\n\nHizmet çalışmaya devam eder. Bağlantı gelince kayıt alınır.",
        )

    def _block_for_config(self) -> bool:
        problems = config_problems(read_env())
        self._problems = problems
        if not problems:
            return False
        self._status_base = "Ayar eksik"
        self._status_fg = DANGER
        self.status_lbl.configure(fg=DANGER, text="Ayar eksik")
        self._paint_detail()
        messagebox.showerror("PDKS", "Hizmet başlatılamadı.\n\n" + "\n".join(f"• {p}" for p in problems))
        self.open_settings()
        return True

    def toggle_power(self) -> None:
        if self.pending:
            return
        if service_state() == "çalışıyor":
            if not self._need_admin(["--service", "stop"]):
                messagebox.showerror("PDKS", "Yönetici izni verilmedi. Hizmet durdurulmadı.")
                return
            self._begin("stop")
            if is_admin():
                sc_cmd("stop", SERVICE_NAME)
            return
        if self._block_for_config():
            return
        if service_state() == "kurulu değil":
            messagebox.showerror("PDKS", "PDKS hizmeti kurulu değil. pdks_setup ile kurulumu tamamlayın.")
            self._status_base = "Hizmet yok"
            self._status_fg = DANGER
            self.status_lbl.configure(fg=DANGER, text="Hizmet yok")
            return
        if not self._need_admin(["--service", "start"]):
            messagebox.showerror("PDKS", "Yönetici izni verilmedi. Hizmet başlatılmadı.")
            return
        self._begin("start")
        self._warn_if_down = True
        if is_admin():
            sc_cmd("start", SERVICE_NAME)
        self.ping_now()

    def _need_admin(self, args: list[str]) -> bool:
        if is_admin():
            return True
        return elevate(args)

    def restart_clicked(self) -> None:
        if self.pending:
            return
        if self._block_for_config():
            return
        if service_state() == "kurulu değil":
            messagebox.showerror("PDKS", "PDKS hizmeti kurulu değil. pdks_setup ile kurulumu tamamlayın.")
            return
        if not self._need_admin(["--service", "restart"]):
            messagebox.showerror("PDKS", "Yönetici izni verilmedi. Hizmet yeniden başlatılmadı.")
            return
        self._begin("start")
        self._warn_if_down = True
        if is_admin():
            threading.Thread(target=restart_service, daemon=True).start()
        self.ping_now()

    def open_settings(self) -> None:
        if getattr(self, "_settings", None) and self._settings.winfo_exists():
            self._settings.lift()
            return
        self.env = read_env()
        win = tk.Toplevel(self)
        self._settings = win
        win.title("Ayarlar")
        win.configure(bg=PAGE)
        win.transient(self)
        win.resizable(False, False)
        x = self.winfo_rootx() + max(0, (self.winfo_width() - 480) // 2)
        y = self.winfo_rooty() + 28
        win.geometry(f"480x784+{x}+{y}")
        win.bind("<Escape>", lambda _e: win.destroy())

        body = tk.Frame(win, bg=PAGE)
        body.pack(fill="both", expand=True, padx=22, pady=(12, 10))

        def heading(text: str) -> None:
            tk.Label(body, text=text, bg=PAGE, fg=INK, font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(8, 2))

        labels: dict[str, tk.Label] = {}
        fields: dict[str, RoundField] = {}
        hints: dict[str, tk.Label] = {}
        original: dict[str, str] = {}
        hint_text = {
            "SUPABASE_URL": "Örnek: https://ornek-proje.supabase.co",
            "SUPABASE_SERVICE_KEY": "Yapıştırınca gizlenir.",
            "DEVICE_IP": "Örnek: 192.168.1.50",
            "DEVICE_PORT": "Örnek: 4370",
            "SYNC_INTERVAL_SECONDS": "Örnek: 300",
            "LOG_RETENTION_DAYS": "Örnek: 14",
        }

        def mark() -> None:
            for key, title in (
                ("SUPABASE_URL", "Supabase URL"),
                ("SUPABASE_SERVICE_KEY", "Service Role key"),
                ("DEVICE_IP", "Cihaz IP"),
                ("DEVICE_PORT", "Port"),
                ("SYNC_INTERVAL_SECONDS", "Sync aralığı (sn)"),
                ("LOG_RETENTION_DAYS", "Log saklama (gün)"),
            ):
                current = fields[key].entry.get().strip()
                changed = current != original[key]
                labels[key].configure(
                    text=f"{title}  ·  değişti" if changed else title,
                    fg=DANGER if changed else MUTED,
                )
                if key == "SUPABASE_SERVICE_KEY" and not current and self.env.get(key):
                    hints[key].configure(text="Kayıtlı anahtar duruyor. Yapıştırınca gizlenir.")
                else:
                    hints[key].configure(text="" if current else hint_text[key])
            changed_clear = clear_var.get() != original_clear
            clear_label.configure(
                text="Sync sonrası cihaz kayıtlarını sil  ·  değişti" if changed_clear else "Sync sonrası cihaz kayıtlarını sil",
                fg=DANGER if changed_clear else INK,
            )

        def add_field(parent: tk.Widget, key: str, title: str, secret: bool = False) -> None:
            label = tk.Label(parent, text=title, bg=PAGE, fg=MUTED, font=("Segoe UI", 10), anchor="w")
            label.pack(fill="x", pady=(6, 2))
            labels[key] = label
            field = RoundField(parent, secret=secret)
            field.pack(fill="x")
            fields[key] = field
            value = "" if secret else self.env.get(key, "")
            original[key] = "" if secret else value
            if value:
                field.entry.insert(0, value)
            hint = tk.Label(
                parent,
                text="" if value else hint_text[key],
                bg=PAGE,
                fg=PH,
                font=("Segoe UI", 9),
                anchor="w",
                height=1,
            )
            hint.pack(fill="x", pady=(2, 0))
            hints[key] = hint
            field.entry.bind("<KeyRelease>", lambda _e: mark())

        heading("Bağlantı")
        add_field(body, "SUPABASE_URL", "Supabase URL")
        saved_key = bool(self.env.get("SUPABASE_SERVICE_KEY"))
        add_field(body, "SUPABASE_SERVICE_KEY", "Service Role key", secret=True)
        if saved_key:
            hints["SUPABASE_SERVICE_KEY"].configure(text="Kayıtlı anahtar duruyor. Yapıştırınca gizlenir.")

        heading("Cihaz")
        row = tk.Frame(body, bg=PAGE)
        row.pack(fill="x")
        left = tk.Frame(row, bg=PAGE)
        right = tk.Frame(row, bg=PAGE)
        left.pack(side="left", fill="x", expand=True, padx=(0, 8))
        right.pack(side="left", fill="x", expand=True)
        add_field(left, "DEVICE_IP", "Cihaz IP")
        add_field(right, "DEVICE_PORT", "Port")

        heading("Zamanlama")
        row2 = tk.Frame(body, bg=PAGE)
        row2.pack(fill="x")
        c1 = tk.Frame(row2, bg=PAGE)
        c2 = tk.Frame(row2, bg=PAGE)
        c1.pack(side="left", fill="x", expand=True, padx=(0, 8))
        c2.pack(side="left", fill="x", expand=True)
        add_field(c1, "SYNC_INTERVAL_SECONDS", "Sync aralığı (sn)")
        add_field(c2, "LOG_RETENTION_DAYS", "Log saklama (gün)")

        clear_var = tk.BooleanVar(value=self.env.get("SYNC_CLEAR_DEVICE_DATA", "true").lower() == "true")
        original_clear = clear_var.get()
        clear_row = tk.Frame(body, bg="#eef1f6", height=52, cursor="hand2")
        clear_row.pack(fill="x", pady=(12, 2))
        clear_row.pack_propagate(False)
        clear_label = tk.Label(
            clear_row,
            text="Sync sonrası cihaz kayıtlarını sil",
            bg="#eef1f6",
            fg=INK,
            font=("Segoe UI", 10),
            cursor="hand2",
        )
        clear_label.pack(side="left", padx=14)
        toggle = ToggleSwitch(clear_row, clear_var, mark, "#eef1f6")
        toggle.pack(side="right", padx=12)

        def flip(_event=None) -> None:
            clear_var.set(not clear_var.get())
            mark()
            toggle._step()

        clear_label.bind("<Button-1>", flip)

        def values() -> dict[str, str] | None:
            data = {key: field.entry.get().strip() for key, field in fields.items()}
            if not data["SUPABASE_URL"].startswith("https://"):
                messagebox.showerror(
                    "PDKS",
                    "Supabase URL boş veya geçersiz. https:// ile başlayan tam adresi girin.",
                    parent=win,
                )
                return None
            typed = data["SUPABASE_SERVICE_KEY"]
            if typed:
                if len(typed) < 20:
                    messagebox.showerror("PDKS", "Service Role key eksik veya çok kısa.", parent=win)
                    return None
            else:
                existing = self.env.get("SUPABASE_SERVICE_KEY", "")
                if len(existing) < 20:
                    messagebox.showerror("PDKS", "Service Role key boş. Anahtarı yapıştırın.", parent=win)
                    return None
                data["SUPABASE_SERVICE_KEY"] = existing
            parts = data["DEVICE_IP"].split(".")
            if not data["DEVICE_IP"]:
                messagebox.showerror("PDKS", "Cihaz IP boş.", parent=win)
                return None
            if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                messagebox.showerror("PDKS", "Cihaz IP geçersiz.", parent=win)
                return None
            if not data["DEVICE_PORT"].isdigit() or not (1 <= int(data["DEVICE_PORT"]) <= 65535):
                messagebox.showerror("PDKS", "Port boş veya geçersiz.", parent=win)
                return None
            if not data["SYNC_INTERVAL_SECONDS"].isdigit() or int(data["SYNC_INTERVAL_SECONDS"]) < 30:
                messagebox.showerror("PDKS", "Sync aralığı en az 30 saniye olmalı.", parent=win)
                return None
            if not data["LOG_RETENTION_DAYS"].isdigit() or int(data["LOG_RETENTION_DAYS"]) < 1:
                messagebox.showerror("PDKS", "Log saklama süresi en az 1 gün olmalı.", parent=win)
                return None
            data["SYNC_CLEAR_DEVICE_DATA"] = "true" if clear_var.get() else "false"
            return data

        def save() -> None:
            data = values()
            if not data:
                return
            ip_changed = data["DEVICE_IP"].strip() != original.get("DEVICE_IP", "").strip()
            if ip_changed:
                self._mark_ip_recheck(data["DEVICE_IP"])
            if is_admin():
                try:
                    write_env(data)
                except OSError as e:
                    if ip_changed:
                        self._cancel_ip_recheck()
                    messagebox.showerror("PDKS", f"Ayar dosyası yazılamadı: {e}", parent=win)
                    return
                self.env = read_env()
                self._problems = config_problems(self.env)
                self._begin("start")
                if ip_changed:
                    self._warn_if_down = True
                    self.ping_now()
                threading.Thread(target=restart_service, daemon=True).start()
                messagebox.showinfo("PDKS", "Ayarlar kaydedildi. Hizmet yeniden başlatıldı.", parent=win)
                win.destroy()
                return
            path = os.path.join(tempfile.gettempdir(), "pdks-pending.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            if not self._need_admin(["--apply", path]):
                if ip_changed:
                    self._cancel_ip_recheck()
                messagebox.showerror("PDKS", "Yönetici izni verilmedi. Ayarlar kaydedilmedi.", parent=win)
                return
            self._begin("start")
            if ip_changed:
                self._warn_if_down = True
            win.destroy()

        def wipe() -> None:
            if not messagebox.askyesno("PDKS", "Log dosyaları silinsin mi?", parent=win):
                return
            if is_admin():
                n = clear_log_files()
                self.refresh_now()
                messagebox.showinfo("PDKS", f"{n} log dosyası silindi.", parent=win)
            elif not self._need_admin(["--clear-logs"]):
                messagebox.showerror("PDKS", "Yönetici izni verilmedi. Loglar silinmedi.", parent=win)

        def open_folder(_event=None) -> None:
            os.startfile(install_dir())

        PillButton(
            body,
            "Kaydet ve yeniden başlat",
            save,
            width=436,
            height=46,
            radius=14,
            fill=ACCENT,
            fg="#ffffff",
            hover="#1d4ed8",
            canvas_bg=PAGE,
            font=("Segoe UI", 11, "bold"),
        ).pack(pady=(12, 8))
        PillButton(
            body,
            "Logları sil",
            wipe,
            width=436,
            height=42,
            radius=12,
            canvas_bg=PAGE,
            hover="#fee2e2",
            fg=DANGER,
        ).pack()

        link = tk.Label(
            body,
            text="Kurulum klasörünü aç",
            bg=PAGE,
            fg=ACCENT,
            cursor="hand2",
            font=("Segoe UI", 10, "underline"),
        )
        link.pack(anchor="w", pady=(10, 0))
        link.bind("<Enter>", lambda _e: link.configure(fg="#1d4ed8"))
        link.bind("<Leave>", lambda _e: link.configure(fg=ACCENT))
        link.bind("<Button-1>", open_folder)
        path_lbl = tk.Label(body, text=install_dir(), bg=PAGE, fg=MUTED, font=("Segoe UI", 9), cursor="hand2")
        path_lbl.pack(anchor="w", pady=(2, 0))
        path_lbl.bind("<Button-1>", open_folder)
        path_lbl.bind("<Enter>", lambda _e: path_lbl.configure(fg=ACCENT))
        path_lbl.bind("<Leave>", lambda _e: path_lbl.configure(fg=MUTED))

        _drop_focus_on_blank(win)
        win.grab_set()


def main() -> None:
    if run_cli():
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Lulus.PDKS")
    except Exception:
        pass
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
