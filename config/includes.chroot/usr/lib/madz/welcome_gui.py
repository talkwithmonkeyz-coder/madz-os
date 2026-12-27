"""Madz Setup - the macOS-style first-login welcome / setup assistant.

Pages: Hello -> Profile (name + photo) -> Appearance (Light/Dark/Auto + accent)
-> Wallpaper -> Madz AI model -> Privacy -> All set (+ optional feature tour).

Shown once per user on first login (autostart), re-run any time from Start
("Madz Setup") or `madz-welcome --force`.  Appearance, accent and wallpaper
apply live when picked; everything else is applied on the last page.

MADZ_SETUP_DRY=1 never touches the system (used for previews/tests).
"""
from __future__ import annotations

import configparser
import datetime
import glob
import math
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/madz")

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

HOME = Path.home()
USER_CONF = HOME / ".config" / "madz" / "madz.conf"
MARK = HOME / ".local" / "share" / "madz" / "welcome-shown"
LOGO = "/usr/share/madz/madz-logo.svg"
ICONS = "/usr/share/madz/icons"
WALL = "/usr/share/wallpapers/MadzOS/contents/images"
DRY = os.environ.get("MADZ_SETUP_DRY") == "1"

HELLOS = ["Hello", "வணக்கம்", "Vanakkam", "Hola", "Bonjour", "Ciao", "Hallo", "Olá", "Namaste"]

ACCENTS = [  # name used by madz-theme, colour
    ("blue", "#3d9bff"), ("cyan", "#22d3ee"), ("purple", "#a06eff"), ("pink", "#ff7ad6"),
    ("red", "#ff4c4c"), ("orange", "#ff963c"), ("yellow", "#ffd246"), ("green", "#2bffa0"),
]

# (ollama tag, title, blurb, min RAM GB, download size)
MODELS = [
    ("qwen3:1.7b", "Qwen3 1.7B", "Light · snappy on any laptop", 4, "1.4 GB"),
    ("llama3.2:3b", "Llama 3.2 3B", "Swift · Meta's compact all-rounder", 6, "2.0 GB"),
    ("qwen3:4b", "Qwen3 4B", "Balanced · great Tamil + English chat", 7, "2.5 GB"),
    ("gemma3:4b", "Gemma 3 4B", "Vision · also understands images", 8, "3.3 GB"),
    ("qwen3:8b", "Qwen3 8B", "Smart · stronger reasoning and code", 14, "5.2 GB"),
    ("deepseek-r1:8b", "DeepSeek-R1 8B", "Thinker · step-by-step reasoning", 14, "5.2 GB"),
    ("qwen3:14b", "Qwen3 14B", "Genius · best local quality", 30, "9.3 GB"),
]

AVATAR_PRESETS = [  # (glyph or "" for initials, gradient top, gradient bottom)
    ("", "#5ac8fa", "#007aff"), ("🦊", "#ffb36b", "#ff6a3d"), ("🐼", "#d9e4f5", "#8fa3bf"),
    ("🚀", "#a78bfa", "#6d28d9"), ("🌙", "#334a7a", "#141c33"), ("⚡", "#ffe259", "#ffa751"),
    ("🎧", "#ff7ad6", "#c2185b"), ("🐯", "#7ee8a1", "#11998e"),
]

TOUR = [
    ("madz-spotlight", "Madz Spotlight", "Meta+Space · launch, calculate or ask AI"),
    ("madz-voice", "Madz Voice", "Meta+Shift+Space · talk in Tamil/Tanglish/English"),
    ("madz-captions", "Madz Captions", "Meta+Alt+C · live subtitles + Tamil/English translate"),
    ("madz-terminal", "Madz AI Terminal", "Meta+Enter · type what you want, it does it"),
    ("madz-ai", "Madz AI", "Meta+J · your assistant for anything"),
    ("madz-hub", "Madz Hub", "Meta+H · weather, vitals and quick launch"),
    ("madz-editor", "Madz Editor", "VS Code with built-in local AI"),
    ("madz-security", "Security Console", "describe a target, it runs the right tools"),
    ("madz-hackpad", "Madz Hackpad", "pick a tool, fill the target, one-click run"),
    ("madz-vpn", "Madz VPN", "WireGuard, OpenVPN and Tor in one click"),
    ("madz-phone", "Madz Phone Link", "notifications, SMS, files and clipboard with your phone"),
    ("madz-timemachine", "Time Machine", "snapshots: undo a bad change"),
    ("madz-theme", "Madz Theme", "change accent colours instantly"),
    ("madz-easy", "Madz Easy", "Meta+F1 · help in plain English/Tamil + bigger text, zoom, screen reader"),
    ("madz-clip", "Madz Clipboard", "Meta+V · clipboard history + AI translate/summarise"),
    ("madz-share", "Madz Share", "send files phone ↔ PC over your network (LocalSend)"),
    ("madz-box", "Madz Box", "run Ubuntu / Arch / Fedora / Kali apps on Madz"),
    ("madz-recon", "Madz Recon", "ProjectDiscovery fast recon in one click"),
    ("madz-caido", "Madz Caido", "modern web security proxy (Burp-style)"),
    ("madz-pentest", "Pentest AI", "Madz AI explains scan results + next steps"),
    ("madz-ctf", "Madz CTF Lab", "one-click vulnerable practice targets (DVWA, Juice Shop)"),
]


# --------------------------------------------------------------------------- system helpers

def log(*a):
    print("[madz-setup]", *a, flush=True)


def run(cmd: list[str], timeout: int = 30) -> int:
    if DRY:
        log("would run:", " ".join(shlex.quote(c) for c in cmd))
        return 0
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=timeout).returncode
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return 127


def spawn(cmd: list[str]) -> None:
    if DRY:
        log("would spawn:", " ".join(shlex.quote(c) for c in cmd))
        return
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except FileNotFoundError:
        pass


def set_conf(section: str, key: str, value: str) -> None:
    if DRY:
        log(f"would set [{section}] {key} = {value}")
        return
    cp = configparser.ConfigParser()
    cp.read(USER_CONF)
    if not cp.has_section(section):
        cp.add_section(section)
    cp.set(section, key, value)
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    with open(USER_CONF, "w") as fh:
        cp.write(fh)


def ram_gb() -> int:
    try:
        for ln in open("/proc/meminfo"):
            if ln.startswith("MemTotal"):
                return round(int(ln.split()[1]) / 1024 / 1024)
    except OSError:
        pass
    return 8


def auto_models(ram: int) -> tuple[str, str, str]:
    """Same tiers as madz-firstboot: (chat, code, fast)."""
    if ram >= 30:
        return "qwen3:14b", "qwen2.5-coder:14b", "qwen2.5:3b"
    if ram >= 14:
        return "qwen3:8b", "qwen2.5-coder:7b", "qwen2.5:3b"
    if ram >= 7:
        return "qwen3:4b", "qwen2.5-coder:3b", "qwen2.5:1.5b"
    return "qwen3:1.7b", "qwen2.5-coder:1.5b", "qwen2.5:0.5b"


def is_live_session() -> bool:
    try:
        return "boot=live" in open("/proc/cmdline").read()
    except OSError:
        return False


def remote_enabled() -> bool:
    return (HOME / ".config/systemd/user/default.target.wants/madz-remote.service").exists()


def _icon(name: str) -> str:
    """Themed Madz icon (Knight plates when the Knight theme is on)."""
    try:
        import madz_style as S
        return S.icon_path(name)
    except Exception:  # noqa: BLE001
        return f"{ICONS}/{name}.svg"


def _scroll(page: QtWidgets.QWidget) -> QtWidgets.QWidget:
    try:
        import madz_style as S
        return S.scrollable(page)
    except Exception:  # noqa: BLE001
        return page


def _hero_theme() -> str:
    """'knight' / 'swing' when that theme is active (Setup then opens on it), else ''."""
    try:
        import madz_style as S
        return "knight" if S.knight() else "swing" if S.swing() else ""
    except Exception:  # noqa: BLE001
        return ""


def resolve_look(mode: str) -> str:
    if mode != "auto":  # light | dark | knight
        return mode
    return "light" if 7 <= datetime.datetime.now().hour < 19 else "dark"


def user_full_name() -> str:
    try:
        import pwd
        gecos = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
        if gecos:
            return gecos
    except Exception:
        pass
    return os.environ.get("USER", "").capitalize()


def initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p]
    if not parts:
        return "M"
    return (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper()


# --------------------------------------------------------------------------- styling

PALETTE = {
    "dark": dict(card="rgba(24,26,33,0.90)", border="rgba(255,255,255,0.12)", text="#f5f7fb",
                 sub="#a3acbd", tile="rgba(255,255,255,0.055)", tileb="rgba(255,255,255,0.09)",
                 field="rgba(255,255,255,0.08)", veil=QtGui.QColor(6, 8, 14, 80)),
    "light": dict(card="rgba(250,250,252,0.92)", border="rgba(0,0,0,0.10)", text="#1d1d1f",
                  sub="#6e6e73", tile="rgba(0,0,0,0.035)", tileb="rgba(0,0,0,0.08)",
                  field="rgba(0,0,0,0.05)", veil=QtGui.QColor(240, 242, 248, 120)),
    # Madz Knight: matte black armour, amber signal
    "knight": dict(card="rgba(12,13,16,0.94)", border="rgba(176,186,201,0.18)", text="#eceDef",
                   sub="#a2a8b2", tile="rgba(176,186,201,0.06)", tileb="rgba(176,186,201,0.14)",
                   field="rgba(0,0,0,0.45)", veil=QtGui.QColor(4, 5, 7, 110)),
}
PALETTE["swing"] = dict(card="rgba(10,16,40,0.94)", border="rgba(140,170,255,0.20)", text="#f2f5ff",
                        sub="#a9b4d6", tile="rgba(140,170,255,0.07)", tileb="rgba(140,170,255,0.16)",
                        field="rgba(3,6,18,0.55)", veil=QtGui.QColor(4, 6, 20, 100))
KNIGHT_WALL = "/usr/share/wallpapers/MadzKnight/contents/images/3840x2160.jpg"
KNIGHT_AMBER = "#FFB81C"
SWING_WALL = "/usr/share/wallpapers/MadzSwing/contents/images/3840x2160.jpg"
SWING_RED = "#E8263A"


def css(look: str, accent: str) -> str:
    p = PALETTE[look]
    if look == "knight":  # sharp armour corners, black text on amber
        accent = KNIGHT_AMBER
        return _css(p, accent).replace("border-radius:28px", "border-radius:6px").replace(
            "border-radius:16px", "border-radius:4px").replace("border-radius:14px", "border-radius:3px").replace(
            "border-radius:12px", "border-radius:3px").replace("color:white; border:none", "color:#0A0B0D; border:none")
    if look == "swing":
        return _css(p, SWING_RED).replace("border-radius:28px", "border-radius:18px")
    return _css(p, accent)


def _css(p: dict, accent: str) -> str:
    return f"""
    * {{ font-family:'Inter','Noto Sans','Lohit Tamil',sans-serif; color:{p['text']}; }}
    #card {{ background:{p['card']}; border:1px solid {p['border']}; border-radius:28px; }}
    #title {{ font-size:30px; font-weight:800; }}
    #sub {{ color:{p['sub']}; font-size:15px; }}
    #small {{ color:{p['sub']}; font-size:12px; }}
    #hello {{ font-size:84px; font-weight:800; }}
    #tile {{ background:{p['tile']}; border:1px solid {p['tileb']}; border-radius:16px; }}
    #tile[sel="true"] {{ border:2px solid {accent}; background:{p['tile']}; }}
    #tileTitle {{ font-size:15px; font-weight:700; }}
    #chip {{ background:{p['tile']}; border:1px solid {p['tileb']}; border-radius:12px; padding:8px 12px; font-size:13px; }}
    QLineEdit {{ background:{p['field']}; border:1px solid {p['tileb']}; border-radius:12px; padding:11px 14px; font-size:16px; }}
    QLineEdit:focus {{ border:2px solid {accent}; }}
    QPushButton {{ background:{p['tile']}; border:1px solid {p['tileb']}; border-radius:14px; padding:10px 22px; font-size:14px; font-weight:600; }}
    QPushButton:hover {{ border:1px solid {accent}; }}
    QPushButton#primary {{ background:{accent}; color:white; border:none; padding:11px 34px; font-size:15px; font-weight:700; }}
    QPushButton#link {{ background:transparent; border:none; color:{p['sub']}; padding:6px; }}
    QPushButton#link:hover {{ color:{accent}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; border:none; }}
    QScrollBar:vertical {{ width:8px; background:transparent; }}
    QScrollBar::handle:vertical {{ background:{p['tileb']}; border-radius:4px; min-height:30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }}
    """


def load_thumb(path: str, w: int, h: int) -> QtGui.QPixmap:
    r = QtGui.QImageReader(path)
    sz = r.size()
    if sz.isValid() and sz.width() > 0:
        scale = max(w / sz.width(), h / sz.height())
        r.setScaledSize(QtCore.QSize(int(sz.width() * scale) + 1, int(sz.height() * scale) + 1))
    img = r.read()
    if img.isNull():
        pm = QtGui.QPixmap(w, h)
        pm.fill(QtGui.QColor("#1b2433"))
        return pm
    x = max(0, (img.width() - w) // 2)
    y = max(0, (img.height() - h) // 2)
    return QtGui.QPixmap.fromImage(img.copy(x, y, w, h))


def rounded(pm: QtGui.QPixmap, radius: float) -> QtGui.QPixmap:
    out = QtGui.QPixmap(pm.size())
    out.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    path = QtGui.QPainterPath()
    path.addRoundedRect(QtCore.QRectF(out.rect()), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, pm)
    p.end()
    return out


def avatar_pixmap(preset: tuple | None, photo: str | None, name: str, size: int) -> QtGui.QPixmap:
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    path = QtGui.QPainterPath()
    path.addEllipse(QtCore.QRectF(0, 0, size, size))
    p.setClipPath(path)
    if photo:
        p.drawPixmap(0, 0, load_thumb(photo, size, size))
    else:
        glyph, c1, c2 = preset or AVATAR_PRESETS[0]
        g = QtGui.QLinearGradient(0, 0, 0, size)
        g.setColorAt(0, QtGui.QColor(c1))
        g.setColorAt(1, QtGui.QColor(c2))
        p.fillRect(pm.rect(), g)
        f = QtGui.QFont("Noto Color Emoji" if glyph else "Inter")
        f.setPixelSize(int(size * (0.5 if glyph else 0.4)))
        f.setWeight(QtGui.QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QtGui.QColor("white"))
        p.drawText(QtCore.QRectF(0, 0, size, size * (1.04 if glyph else 1.0)),
                   QtCore.Qt.AlignmentFlag.AlignCenter, glyph or initials(name))
    p.end()
    return pm


# --------------------------------------------------------------------------- small widgets

class Switch(QtWidgets.QAbstractButton):
    """iOS/macOS-style toggle."""

    def __init__(self, on: bool, accent: str):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.accent = accent
        self.setFixedSize(52, 30)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self._pos = 1.0 if on else 0.0
        self.anim = QtCore.QVariantAnimation(self, duration=160)
        self.anim.valueChanged.connect(self._set_pos)
        self.toggled.connect(lambda c: (self.anim.setStartValue(self._pos),
                                        self.anim.setEndValue(1.0 if c else 0.0), self.anim.start()))

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        off = QtGui.QColor(120, 120, 128, 90)
        on = QtGui.QColor(self.accent)
        c = QtGui.QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
            int(off.alpha() + (255 - off.alpha()) * self._pos))
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QtCore.QRectF(0, 0, 52, 30), 15, 15)
        p.setBrush(QtGui.QColor("white"))
        x = 3 + self._pos * 22
        p.drawEllipse(QtCore.QRectF(x, 3, 24, 24))


class Tile(QtWidgets.QFrame):
    clicked = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("tile")
        self.setProperty("sel", "false")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def set_selected(self, on: bool):
        self.setProperty("sel", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        if self.isEnabled() and e.button() == QtCore.Qt.MouseButton.LeftButton:
            self.clicked.emit()


class MiniDesktop(QtWidgets.QWidget):
    """Painted thumbnail of a Madz desktop in light, dark or auto (split) style."""

    def __init__(self, mode: str, day: QtGui.QPixmap, night: QtGui.QPixmap, knight: QtGui.QPixmap | None = None,
                 swing: QtGui.QPixmap | None = None, scale: float = 1.0):
        super().__init__()
        self.mode, self.day, self.night, self.knight, self.swing = mode, day, night, knight, swing
        self.k = scale          # painted at 200x126, scaled down to fit five looks on small screens
        self.setFixedSize(round(200 * scale), round(126 * scale))

    BASE = QtCore.QRect(0, 0, 200, 126)

    def _paint_half(self, p, look, rect):
        r = QtCore.QRectF(self.BASE)
        p.save()
        p.setClipRect(rect)
        kn, sw = look == "knight", look == "swing"
        bg = self.day if look == "light" else self.night
        if kn and self.knight is not None and not self.knight.isNull():
            bg = self.knight
        if sw and self.swing is not None and not self.swing.isNull():
            bg = self.swing
        p.drawPixmap(r.toRect(), bg)
        light = look == "light"
        if kn or sw:
            self._paint_hero(p, look)
            p.restore()
            return
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(255, 255, 255, 190) if light else QtGui.QColor(20, 22, 28, 170))
        p.drawRect(QtCore.QRectF(0, 0, r.width(), 9))                       # top bar
        win = QtCore.QRectF(30, 22, 120, 70)
        p.setBrush(QtGui.QColor(246, 246, 248) if light else QtGui.QColor(40, 42, 50))
        p.drawRoundedRect(win, 6, 6)
        p.setBrush(QtGui.QColor(225, 225, 230) if light else QtGui.QColor(55, 58, 68))
        p.drawRoundedRect(QtCore.QRectF(30, 22, 120, 13), 6, 6)
        p.drawRect(QtCore.QRectF(30, 29, 120, 6))
        for i, col in enumerate(("#ff5f57", "#febc2e", "#28c840")):           # traffic lights
            p.setBrush(QtGui.QColor(col))
            p.drawEllipse(QtCore.QRectF(36 + i * 8, 26, 5, 5))
        p.setBrush(QtGui.QColor(0, 0, 0, 30) if light else QtGui.QColor(255, 255, 255, 30))
        for i in range(3):
            p.drawRoundedRect(QtCore.QRectF(40, 44 + i * 12, 90 - i * 22, 6), 3, 3)
        p.setBrush(QtGui.QColor(255, 255, 255, 150) if light else QtGui.QColor(30, 32, 40, 170))
        p.drawRoundedRect(QtCore.QRectF(52, 104, 96, 16), 6, 6)                # dock
        for i, col in enumerate(("#368cff", "#28c840", "#ff963c", "#a06eff", "#ff4c4c")):
            p.setBrush(QtGui.QColor(col))
            p.drawRoundedRect(QtCore.QRectF(58 + i * 18, 107, 11, 11), 3, 3)
        p.restore()

    def _paint_hero(self, p, look):
        """Mini Knight (angular gunmetal, amber) or Swing (navy glass, crimson) desktop."""
        r = QtCore.QRectF(self.BASE)
        acc = KNIGHT_AMBER if look == "knight" else SWING_RED
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(8, 9, 11, 200) if look == "knight" else QtGui.QColor(6, 10, 28, 200))
        p.drawRect(QtCore.QRectF(0, 0, r.width(), 9))
        if look == "knight":
            win = QtGui.QPolygonF([QtCore.QPointF(38, 22), QtCore.QPointF(150, 22), QtCore.QPointF(150, 84),
                                   QtCore.QPointF(142, 92), QtCore.QPointF(30, 92), QtCore.QPointF(30, 30)])
            p.setBrush(QtGui.QColor(20, 22, 26, 235))
            p.drawPolygon(win)
        else:
            p.setBrush(QtGui.QColor(12, 19, 48, 235))
            p.drawRoundedRect(QtCore.QRectF(30, 22, 120, 70), 6, 6)
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 40), 0.8))
            for k in range(5):  # web strands from the window corner
                a = math.radians(180 + k * 22.5)
                p.drawLine(QtCore.QPointF(150, 22), QtCore.QPointF(150 + math.cos(a) * 46, 22 - math.sin(a) * 46))
            p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setPen(QtGui.QPen(QtGui.QColor(acc), 1.6))
        p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(30, 30), QtCore.QPointF(38, 22), QtCore.QPointF(80, 22)]))
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(176, 186, 201, 40))
        for i in range(3):
            p.drawRect(QtCore.QRectF(40, 40 + i * 12, 90 - i * 22, 5))
        p.setBrush(QtGui.QColor(acc))
        p.drawRect(QtCore.QRectF(40, 76, 26, 7))
        p.setBrush(QtGui.QColor(12, 13, 16, 220))
        p.drawRect(QtCore.QRectF(52, 104, 96, 16))
        for i in range(5):
            p.setBrush(QtGui.QColor(34, 37, 43))
            p.drawRect(QtCore.QRectF(58 + i * 18, 107, 11, 11))
            p.setBrush(QtGui.QColor(acc if look == "knight" or i % 2 == 0 else "#2F6BFF"))
            p.drawRect(QtCore.QRectF(61 + i * 18, 110, 5, 5))

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        clip = QtGui.QPainterPath()
        clip.addRoundedRect(QtCore.QRectF(self.rect()), 10, 10)
        p.setClipPath(clip)
        p.scale(self.k, self.k)
        r = self.BASE
        if self.mode == "auto":
            self._paint_half(p, "light", QtCore.QRect(0, 0, r.width() // 2, r.height()))
            self._paint_half(p, "dark", QtCore.QRect(r.width() // 2, 0, r.width() - r.width() // 2, r.height()))
        else:
            self._paint_half(p, self.mode, r)


def label(text: str, obj: str = "", wrap: bool = False, align=None) -> QtWidgets.QLabel:
    lb = QtWidgets.QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    if align is not None:
        lb.setAlignment(align)
    return lb


CENTER = QtCore.Qt.AlignmentFlag.AlignCenter


# --------------------------------------------------------------------------- the assistant

class Setup(QtWidgets.QWidget):
    def __init__(self, start_page: int = 0, windowed: QtCore.QSize | None = None):
        super().__init__()
        self.setWindowTitle("Madz Setup")
        self.setWindowIcon(QtGui.QIcon(f"{ICONS}/madz-setup.svg"))
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Window)
        self.windowed = windowed
        self.ram = ram_gb()

        # choices
        self.name = user_full_name()
        self.photo: str | None = None
        self.preset = AVATAR_PRESETS[0]
        self.look = _hero_theme() or "dark"
        self.accent_name, self.accent = ACCENTS[0]   # Madz azure (design system default)
        self.wallpaper = "dynamic"
        self.model = "auto"
        self.nvidia_key = ""
        self.privacy = {"local_ai": True, "weather": True, "remote": remote_enabled(),
                        "updates": True, "telemetry": False}

        day = f"{WALL}/3840x2160-day.jpg"
        night = f"{WALL}/3840x2160-night.jpg"
        self.bg_day = QtGui.QPixmap(day) if os.path.exists(day) else QtGui.QPixmap()
        self.bg_night = QtGui.QPixmap(night) if os.path.exists(night) else QtGui.QPixmap()
        self.thumb_day = load_thumb(day, 200, 126)
        self.thumb_night = load_thumb(night, 200, 126)
        self.bg_knight = QtGui.QPixmap(KNIGHT_WALL) if os.path.exists(KNIGHT_WALL) else QtGui.QPixmap()
        self.thumb_knight = load_thumb(KNIGHT_WALL, 200, 126)
        self.bg_swing = QtGui.QPixmap(SWING_WALL) if os.path.exists(SWING_WALL) else QtGui.QPixmap()
        self.thumb_swing = load_thumb(SWING_WALL, 200, 126)

        self.card = QtWidgets.QFrame(self)
        self.card.setObjectName("card")
        shadow = QtWidgets.QGraphicsDropShadowEffect(self.card, blurRadius=60, offset=QtCore.QPointF(0, 18))
        shadow.setColor(QtGui.QColor(0, 0, 0, 110))
        self.card.setGraphicsEffect(shadow)
        v = QtWidgets.QVBoxLayout(self.card)
        v.setContentsMargins(48, 40, 48, 30)
        v.setSpacing(18)
        self.stack = QtWidgets.QStackedWidget()
        v.addWidget(self.stack, 1)

        bar = QtWidgets.QHBoxLayout()
        self.back = QtWidgets.QPushButton("Back")
        self.later = QtWidgets.QPushButton("Set up later")
        self.later.setObjectName("link")
        self.dots = QtWidgets.QLabel()
        self.dots.setAlignment(CENTER)
        self.next = QtWidgets.QPushButton("Continue")
        self.next.setObjectName("primary")
        for b in (self.back, self.later, self.next):
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        bar.addWidget(self.back)
        bar.addWidget(self.later)
        bar.addStretch(1)
        bar.addWidget(self.dots)
        bar.addStretch(1)
        bar.addWidget(self.next)
        v.addLayout(bar)
        self.back.clicked.connect(self.go_back)
        self.next.clicked.connect(self.go_next)
        self.later.clicked.connect(self.skip)

        self.pages = [self.page_hello(), self.page_profile(), self.page_look(), self.page_wallpaper(),
                      self.page_ai(), self.page_privacy(), self.page_done(), self.page_tour()]
        for pg in self.pages:
            self.stack.addWidget(_scroll(pg))   # short screens (1024x600): pages scroll, never squash
        self.restyle()
        self.show_page(start_page)

        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Q"), self, activated=self.skip)

    # ------------------------------------------------------------------ chrome
    def restyle(self):
        look = resolve_look(self.look)
        self.setStyleSheet(css(look, self.accent))
        for sw in self.findChildren(Switch):
            sw.accent = self.accent
            sw.update()
        self.update()

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        look = resolve_look(self.look)
        bg = self.bg_day if look == "light" else self.bg_night
        if look == "knight" and not self.bg_knight.isNull():
            bg = self.bg_knight
        if look == "swing" and not self.bg_swing.isNull():
            bg = self.bg_swing
        if not bg.isNull():
            s = bg.scaled(self.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          QtCore.Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((self.width() - s.width()) // 2, (self.height() - s.height()) // 2, s)
        else:
            p.fillRect(self.rect(), QtGui.QColor("#0b1020"))
        p.fillRect(self.rect(), PALETTE[look]["veil"])

    def resizeEvent(self, _e):
        w = min(980, self.width() - 60)
        h = min(660, self.height() - 60)
        self.card.setGeometry((self.width() - w) // 2, (self.height() - h) // 2, w, h)

    def keyPressEvent(self, e):
        if e.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self.go_next()
        else:
            super().keyPressEvent(e)

    def show_page(self, i: int):
        i = max(0, min(i, len(self.pages) - 1))
        self.stack.setCurrentIndex(i)
        steps = 7
        cur = min(i, steps - 1)
        accent = self.accent
        dim = "#8a93a5"
        self.dots.setText("  ".join(
            f"<span style='color:{accent if k == cur else dim};font-size:18px'>●</span>" for k in range(steps)))
        self.back.setVisible(0 < i)
        self.later.setVisible(i == 0)
        self.next.setText({0: "Get Started", 6: "Start using Madz OS", 7: "Start using Madz OS"}.get(i, "Continue"))
        if i == 1:
            self.name_edit.setFocus()
        else:
            self.setFocus()

    def go_back(self):
        i = self.stack.currentIndex()
        self.show_page(5 if i == 7 else i - 1)

    def go_next(self):
        i = self.stack.currentIndex()
        if i == 1:
            self.name = self.name_edit.text().strip() or self.name
        if i >= 6:
            self.finish()
            return
        if i == 5:
            self.fill_summary()
        self.show_page(i + 1)

    # ------------------------------------------------------------------ pages
    def _page(self, title: str, sub: str = "") -> tuple[QtWidgets.QWidget, QtWidgets.QVBoxLayout]:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label(title, "title", align=CENTER))
        if sub:
            lay.addWidget(label(sub, "sub", wrap=True, align=CENTER))
        lay.addSpacing(14)
        return w, lay

    def page_hello(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.addStretch(2)
        logo = QtWidgets.QLabel()
        logo.setPixmap(QtGui.QIcon(LOGO).pixmap(92, 92))
        logo.setAlignment(CENTER)
        lay.addWidget(logo)
        lay.addSpacing(6)
        self.hello = label(HELLOS[0], "hello", align=CENTER)
        self.hello_fx = QtWidgets.QGraphicsOpacityEffect(self.hello)
        self.hello.setGraphicsEffect(self.hello_fx)
        lay.addWidget(self.hello)
        lay.addWidget(label("Welcome to Madz OS. Let's make it yours — this takes about a minute.", "sub",
                            align=CENTER))
        lay.addStretch(3)
        lay.addWidget(label("Madz OS 1.0 “Nova”", "small", align=CENTER))
        self.hello_i = 0
        self.fade = QtCore.QPropertyAnimation(self.hello_fx, b"opacity", self, duration=700)
        self.hello_timer = QtCore.QTimer(self, interval=2400, timeout=self._next_hello)
        self.hello_timer.start()
        return w

    def _next_hello(self):
        if self.stack.currentIndex() != 0 or self.fade.state() == QtCore.QAbstractAnimation.State.Running:
            return
        self.fade.setStartValue(1.0)
        self.fade.setEndValue(0.0)
        self.fade.finished.connect(self._swap_hello)
        self.fade.start()

    def _swap_hello(self):
        self.fade.finished.disconnect(self._swap_hello)
        self.hello_i = (self.hello_i + 1) % len(HELLOS)
        self.hello.setText(HELLOS[self.hello_i])
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.start()

    def page_profile(self):
        w, lay = self._page("Create your profile", "Your name and photo appear on the login screen, "
                                                   "the Start menu and in Madz AI's replies.")
        self.avatar = QtWidgets.QLabel()
        self.avatar.setAlignment(CENTER)
        lay.addWidget(self.avatar)
        lay.addSpacing(6)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        self.name_edit = QtWidgets.QLineEdit(self.name)
        self.name_edit.setPlaceholderText("Your name")
        self.name_edit.setFixedWidth(340)
        self.name_edit.setAlignment(CENTER)
        self.name_edit.textChanged.connect(self._refresh_avatar)
        row.addWidget(self.name_edit)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addSpacing(16)
        prow = QtWidgets.QHBoxLayout()
        prow.addStretch(1)
        self.preset_btns = []
        for pre in AVATAR_PRESETS:
            t = Tile()
            t.setFixedSize(62, 62)
            tl = QtWidgets.QVBoxLayout(t)
            tl.setContentsMargins(5, 5, 5, 5)
            lb = QtWidgets.QLabel()
            lb.setAlignment(CENTER)
            tl.addWidget(lb)
            t.clicked.connect(lambda p=pre: self._pick_preset(p))
            self.preset_btns.append((t, lb, pre))
            prow.addWidget(t)
        photo = QtWidgets.QPushButton("Choose photo…")
        photo.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        photo.clicked.connect(self._pick_photo)
        prow.addSpacing(8)
        prow.addWidget(photo)
        prow.addStretch(1)
        lay.addLayout(prow)
        lay.addStretch(1)
        self._refresh_avatar()
        return w

    def _refresh_avatar(self, *_):
        name = self.name_edit.text() if hasattr(self, "name_edit") else self.name
        self.avatar.setPixmap(avatar_pixmap(self.preset, self.photo, name, 136))
        for t, lb, pre in self.preset_btns:
            lb.setPixmap(avatar_pixmap(pre, None, name, 50))
            t.set_selected(self.photo is None and pre == self.preset)

    def _pick_preset(self, pre):
        self.preset, self.photo = pre, None
        self._refresh_avatar()

    def _pick_photo(self):
        start = str(HOME / "Pictures") if (HOME / "Pictures").is_dir() else str(HOME)
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Choose a profile photo", start,
                                                     "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if f:
            self.photo = f
            self._refresh_avatar()

    def page_look(self):
        w, lay = self._page("Choose your look", "Pick an appearance. You can change it any time "
                                                "in Settings or just ask Madz AI.")
        try:   # 5 looks: wraps to two centred rows on small screens instead of clipping
            import madz_style as S
            row = S.flow_layout(18, center=True)
        except Exception:  # noqa: BLE001
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(18)
        self.look_tiles = {}
        scr = QtGui.QGuiApplication.primaryScreen()
        avail = min(1100, scr.availableGeometry().width() if scr else 1100) - 240   # window, card padding, scrollbar
        k = max(0.4, min(1.0, ((avail - 4 * 18) / 5 - 28) / 200))
        for mode, title, sub in (("light", "Light", "Bright and clean"), ("dark", "Dark", "Easy on the eyes"),
                                 ("auto", "Auto", "Light by day, dark at night"),
                                 ("knight", "Knight", "Noir, amber glow"),
                                 ("swing", "Swing", "Crimson, web lines")):
            t = Tile()
            tl = QtWidgets.QVBoxLayout(t)
            tl.setContentsMargins(14, 14, 14, 12)
            tl.addWidget(MiniDesktop(mode, self.thumb_day, self.thumb_night, self.thumb_knight, self.thumb_swing, k),
                         0, CENTER)
            tl.addWidget(label(title, "tileTitle", align=CENTER))
            sl = label(sub, "small", wrap=True, align=CENTER)
            sl.setFixedWidth(round(200 * k))
            tl.addWidget(sl)
            t.clicked.connect(lambda m=mode: self._pick_look(m))
            self.look_tiles[mode] = t
            row.addWidget(t)
        lay.addLayout(row)
        lay.addSpacing(22)
        lay.addWidget(label("Accent colour", "tileTitle", align=CENTER))
        arow = QtWidgets.QHBoxLayout()
        arow.addStretch(1)
        self.accent_btns = []
        for name, col in ACCENTS:
            b = QtWidgets.QPushButton()
            b.setFixedSize(34, 34)
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.setToolTip(name.capitalize())
            b.clicked.connect(lambda _c, n=name, c=col: self._pick_accent(n, c))
            self.accent_btns.append((b, col))
            arow.addWidget(b)
        arow.addStretch(1)
        lay.addLayout(arow)
        # Comfort: the three things people most often need, right here; the rest live in Madz Easy (Meta+F1)
        lay.addSpacing(18)
        lay.addWidget(label("Make it comfortable", "tileTitle", align=CENTER))
        crow = QtWidgets.QHBoxLayout()
        crow.setSpacing(12)
        crow.addStretch(1)
        self.comfort = {}
        for sid, title in (("big_text", "Bigger text"), ("big_cursor", "Bigger pointer"),
                           ("screen_reader", "Read the screen aloud")):
            t = QtWidgets.QFrame()
            t.setObjectName("tile")
            h = QtWidgets.QHBoxLayout(t)
            h.setContentsMargins(14, 8, 10, 8)
            h.addWidget(label(title, "small"))
            sw = Switch(False, self.accent)
            sw.setAccessibleName(title)
            sw.toggled.connect(lambda on, k=sid: self._comfort(k, on))
            self.comfort[sid] = sw
            h.addWidget(sw)
            crow.addWidget(t)
        crow.addStretch(1)
        lay.addLayout(crow)
        lay.addWidget(label("More (zoom, colour filters, sticky keys, Tamil typing…) any time in Madz Easy · Meta+F1",
                            "small", align=CENTER))
        lay.addStretch(1)
        self._mark_look()
        return w

    def _comfort(self, sid: str, on: bool):
        if DRY:
            log("would set", sid, on)
            return
        try:
            import easy
            easy.set_switch(sid, on)
        except Exception as e:  # comfort must never break setup
            log("comfort", sid, e)

    def _mark_look(self):
        for m, t in self.look_tiles.items():
            t.set_selected(m == self.look)
        for b, col in self.accent_btns:
            ring = "3px solid white" if col == self.accent else "2px solid rgba(255,255,255,0.25)"
            b.setStyleSheet(f"QPushButton{{background:{col};border:{ring};border-radius:17px;padding:0}}")

    def _pick_look(self, mode):
        self.look = mode
        self._mark_look()
        self.restyle()
        spawn(["madz-appearance", mode])  # knight | light | dark | auto (leaving Knight returns to Silk)

    def _pick_accent(self, name, col):
        self.accent_name, self.accent = name, col
        self._mark_look()
        self.restyle()
        self.show_page(self.stack.currentIndex())
        spawn(["madz-theme", name])

    def page_wallpaper(self):
        w, lay = self._page("Pick a wallpaper", "Dynamic follows the sun. Live is softly animated.")
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(16)
        opts = [("dynamic", "Dynamic", "Day ↔ Night", None),
                ("live", "Madz Live", "Animated silk", f"{WALL}/3840x2160-night.jpg"),
                ("aurora", "Silk Night", "Madz default", f"{WALL}/3840x2160.jpg"),
                ("day", "Silk Day", "Light & airy", f"{WALL}/3840x2160-day.jpg")]
        # the rest of the Madz Silk collection first, then stock Plasma wallpapers
        walls = sorted(glob.glob("/usr/share/wallpapers/*/contents/images"),
                       key=lambda d: (not d.split("/")[-3].startswith("Madz"), d))
        for d in walls:
            if "MadzOS" in d or len(opts) >= 8:
                continue
            imgs = sorted(glob.glob(d + "/*.png") + glob.glob(d + "/*.jpg"), key=os.path.getsize)
            if imgs:
                nm = d.split("/")[-3]
                madz = nm.startswith("Madz")
                opts.append(("file:" + imgs[-1], nm.replace("Madz", "") if madz else nm,
                             "Madz Silk" if madz else "Plasma", imgs[-1]))
        self.wall_tiles = {}
        for i, (key, title, sub, path) in enumerate(opts):
            t = Tile()
            tl = QtWidgets.QVBoxLayout(t)
            tl.setContentsMargins(10, 10, 10, 10)
            img = QtWidgets.QLabel()
            if key == "dynamic":
                pm = QtGui.QPixmap(232, 120)
                pm.fill(QtCore.Qt.GlobalColor.transparent)
                p = QtGui.QPainter(pm)
                p.drawPixmap(0, 0, load_thumb(f"{WALL}/3840x2160-day.jpg", 232, 120))
                p.drawPixmap(116, 0, load_thumb(f"{WALL}/3840x2160-night.jpg", 232, 120).copy(116, 0, 116, 120))
                p.end()
            else:
                pm = load_thumb(path, 232, 120)
            if key == "live":
                p = QtGui.QPainter(pm)
                p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                p.setBrush(QtGui.QColor(0, 0, 0, 140))
                p.setPen(QtCore.Qt.PenStyle.NoPen)
                p.drawRoundedRect(QtCore.QRectF(8, 8, 50, 20), 10, 10)
                p.setPen(QtGui.QColor("white"))
                f = QtGui.QFont("Inter")
                f.setPixelSize(11)
                f.setBold(True)
                p.setFont(f)
                p.drawText(QtCore.QRectF(8, 8, 50, 20), CENTER, "● LIVE")
                p.end()
            img.setPixmap(rounded(pm, 10))
            tl.addWidget(img, 0, CENTER)
            tl.addWidget(label(f"<b>{title}</b>  <span style='font-size:12px;color:#8a93a5'>{sub}</span>",
                               align=CENTER))
            t.clicked.connect(lambda k=key: self._pick_wall(k))
            self.wall_tiles[key] = t
            grid.addWidget(t, i // 3, i % 3)
        lay.addLayout(grid)
        lay.addStretch(1)
        self._mark_wall()
        return w

    def _mark_wall(self):
        for k, t in self.wall_tiles.items():
            t.set_selected(k == self.wallpaper)

    def _pick_wall(self, key):
        self.wallpaper = key
        self._mark_wall()
        apply_wallpaper(key)

    def page_ai(self):
        w, lay = self._page("Meet Madz AI", f"Runs right on this PC — private, free and works offline. "
                                            f"This PC has {self.ram} GB of memory.")
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(inner)
        grid.setSpacing(12)
        grid.setContentsMargins(4, 4, 12, 4)
        chat, code, fast = auto_models(self.ram)
        cards = [("auto", "✨  Auto (recommended)", f"Best fit for {self.ram} GB: {chat} chat · {code} code · "
                                                    f"{fast} instant replies", 0, "")]
        cards += [(m, t, d, r, s) for m, t, d, r, s in MODELS]
        self.ai_tiles = {}
        for i, (m, title, desc, need, size) in enumerate(cards):
            t = Tile()
            tl = QtWidgets.QVBoxLayout(t)
            tl.setContentsMargins(16, 12, 16, 12)
            tl.setSpacing(3)
            top = QtWidgets.QHBoxLayout()
            top.addWidget(label(title, "tileTitle"))
            top.addStretch(1)
            if size:
                top.addWidget(label(size, "small"))
            tl.addLayout(top)
            fits = need <= self.ram
            tl.addWidget(label(desc if fits else f"{desc} — needs {need} GB RAM", "small", wrap=True))
            t.setEnabled(fits)
            if not fits:
                t.setGraphicsEffect(QtWidgets.QGraphicsOpacityEffect(t, opacity=0.45))
            t.clicked.connect(lambda mm=m: self._pick_model(mm))
            self.ai_tiles[m] = t
            if i == 0:
                grid.addWidget(t, 0, 0, 1, 2)
            else:
                grid.addWidget(t, 1 + (i - 1) // 2, (i - 1) % 2)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        krow = QtWidgets.QHBoxLayout()
        krow.addWidget(label("NVIDIA cloud boost (optional)", "tileTitle"))
        self.key_edit = QtWidgets.QLineEdit()
        self.key_edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("nvapi-…  free key from build.nvidia.com")
        krow.addWidget(self.key_edit, 1)
        lay.addLayout(krow)
        self._mark_model()
        return w

    def _mark_model(self):
        for m, t in self.ai_tiles.items():
            t.set_selected(m == self.model)

    def _pick_model(self, m):
        self.model = m
        self._mark_model()

    def page_privacy(self):
        w, lay = self._page("Your data, your rules", "Madz OS has no ads, no account and no tracking. "
                                                     "Choose what may go online.")
        rows = [("local_ai", "Keep Madz AI on this PC",
                 "Chats never leave this computer. Turn off to allow NVIDIA cloud models when you add a key."),
                ("weather", "Location for weather",
                 "Madz Hub uses your approximate location (from your IP) to show local weather."),
                ("remote", "Phone remote",
                 "Control this PC from your phone over Wi-Fi, protected by a private pairing code."),
                ("updates", "Automatic updates",
                 "Keep Madz OS, apps and AI models fresh every day, with a snapshot before each update."),
                ("telemetry", "Share anonymous usage data",
                 "Help improve KDE Plasma. Never includes files, chats or anything personal.")]
        self.switches = {}
        for key, title, desc in rows:
            t = QtWidgets.QFrame()
            t.setObjectName("tile")
            h = QtWidgets.QHBoxLayout(t)
            h.setContentsMargins(18, 12, 18, 12)
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(title, "tileTitle"))
            col.addWidget(label(desc, "small", wrap=True))
            h.addLayout(col, 1)
            sw = Switch(self.privacy[key], self.accent)
            sw.toggled.connect(lambda on, k=key: self.privacy.__setitem__(k, on))
            self.switches[key] = sw
            h.addWidget(sw)
            lay.addWidget(t)
        lay.addStretch(1)
        return w

    def page_done(self):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.addStretch(1)
        self.done_avatar = QtWidgets.QLabel()
        self.done_avatar.setAlignment(CENTER)
        lay.addWidget(self.done_avatar)
        self.done_title = label("You're all set!", "title", align=CENTER)
        lay.addWidget(self.done_title)
        lay.addWidget(label("Madz OS is ready. Here's what you picked:", "sub", align=CENTER))
        lay.addSpacing(10)
        self.chips = QtWidgets.QHBoxLayout()
        self.chips.setSpacing(10)
        lay.addLayout(self.chips)
        lay.addSpacing(18)
        tour = QtWidgets.QPushButton("See what Madz can do  →")
        tour.setObjectName("link")
        tour.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        tour.clicked.connect(lambda: self.show_page(7))
        lay.addWidget(tour, 0, CENTER)
        lay.addStretch(2)
        self.fill_summary()
        return w

    def fill_summary(self):
        if not hasattr(self, "chips"):
            return
        while self.chips.count():
            it = self.chips.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        name = self.name_edit.text().strip() if hasattr(self, "name_edit") else self.name
        self.done_avatar.setPixmap(avatar_pixmap(self.preset, self.photo, name, 96))
        self.done_title.setText(f"You're all set{', ' + name.split()[0] if name else ''}!")
        walls = {"dynamic": "Dynamic", "live": "Madz Live", "aurora": "Aurora", "day": "Aurora Day",
                 "night": "Aurora Night"}
        model = "Auto" if self.model == "auto" else self.model
        on = [k for k, v in self.privacy.items() if v]
        chips = [f"🎨  {self.look.capitalize()} · {self.accent_name}",
                 f"🖼  {walls.get(self.wallpaper, Path(self.wallpaper[5:]).stem if self.wallpaper.startswith('file:') else self.wallpaper)}",
                 f"🧠  {model}",
                 f"🔒  {'Local AI' if 'local_ai' in on else 'Cloud allowed'}"]
        self.chips.addStretch(1)
        for c in chips:
            self.chips.addWidget(label(c, "chip"))
        self.chips.addStretch(1)

    def page_tour(self):
        w, lay = self._page("What Madz can do", "Everything is one click away in Start — or just ask Madz AI.")
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(10)
        for i, (icon, title, desc) in enumerate(TOUR):
            t = QtWidgets.QFrame()
            t.setObjectName("tile")
            h = QtWidgets.QHBoxLayout(t)
            h.setContentsMargins(12, 8, 12, 8)
            ic = QtWidgets.QLabel()
            ic.setPixmap(QtGui.QIcon(_icon(icon)).pixmap(38, 38))
            h.addWidget(ic)
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(label(title, "tileTitle"))
            col.addWidget(label(desc, "small"))
            h.addLayout(col, 1)
            grid.addWidget(t, i // 2, i % 2)
        lay.addLayout(grid)
        lay.addStretch(1)
        return w

    # ------------------------------------------------------------------ finish
    def skip(self):
        mark_shown()
        QtWidgets.QApplication.quit()

    def finish(self):
        self.next.setEnabled(False)
        self.next.setText("Setting up…")
        QtWidgets.QApplication.processEvents()
        name = self.name_edit.text().strip() or self.name
        apply_profile(name, self.preset, self.photo)
        apply_ai(self.model, self.key_edit.text().strip(), self.privacy["local_ai"], self.ram)
        apply_privacy(self.privacy)
        hero = self.look in ("knight", "swing")
        set_conf("desktop", "appearance", "dark" if hero else self.look)
        set_conf("desktop", "theme", self.look if hero else "silk")
        set_conf("desktop", "accent", self.accent_name)
        set_conf("desktop", "wallpaper", "file" if self.wallpaper.startswith("file:") else self.wallpaper)
        mark_shown()
        spawn(["notify-send", "-i", f"{ICONS}/madz-setup.svg", "Welcome to Madz OS",
               f"All set, {name.split()[0] if name else 'friend'}! Press Meta+Space to ask Madz anything."])
        QtWidgets.QApplication.quit()


# --------------------------------------------------------------------------- appliers

def mark_shown():
    if DRY:
        return
    MARK.parent.mkdir(parents=True, exist_ok=True)
    MARK.touch()


def apply_wallpaper(key: str) -> None:
    if key == "live":
        js = ("desktops().forEach(function(d){d.wallpaperPlugin='org.madz.livewallpaper';"
              "d.currentConfigGroup=['Wallpaper','org.madz.livewallpaper','General'];});")
        run(["qdbus6", "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript", js])
        set_conf("desktop", "wallpaper", "live")
        return
    paths = {"aurora": f"{WALL}/3840x2160.jpg", "day": f"{WALL}/3840x2160-day.jpg",
             "night": f"{WALL}/3840x2160-night.jpg"}
    if key == "dynamic":
        h = datetime.datetime.now().hour
        path = paths["day"] if 7 <= h < 19 else paths["night"]
    elif key.startswith("file:"):
        path = key[5:]
    else:
        path = paths[key]
    set_conf("desktop", "wallpaper", "file" if key.startswith("file:") else key)
    spawn(["plasma-apply-wallpaperimage", path])


def apply_profile(name: str, preset, photo: str | None) -> None:
    pm = avatar_pixmap(preset, photo, name, 512)
    face = HOME / ".face.icon"
    if DRY:
        log("would save avatar ->", face)
    else:
        pm.save(str(face), "PNG")
        try:
            shutil.copyfile(face, HOME / ".face")
        except OSError:
            pass
        # AccountsService: login screen + lock screen + Start menu pick these up.
        obj = f"/org/freedesktop/Accounts/User{os.getuid()}"
        run(["busctl", "call", "org.freedesktop.Accounts", obj, "org.freedesktop.Accounts.User",
             "SetIconFile", "s", str(face)])
        if name:
            run(["busctl", "call", "org.freedesktop.Accounts", obj, "org.freedesktop.Accounts.User",
                 "SetRealName", "s", name])
    if name:
        set_conf("ai", "user_name", name.split()[0])


def apply_ai(model: str, key: str, local_only: bool, ram: int) -> None:
    if key:
        f = USER_CONF.parent / "nvidia.key"
        if DRY:
            log("would save nvidia key ->", f)
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(key + "\n")
            f.chmod(0o600)
    set_conf("ai", "provider", "ollama" if local_only else "auto")
    if model == "auto":
        return  # madz-firstboot already picked chat/code/fast for this RAM
    set_conf("ai", "chat_model", model)
    # Pull in the background; waits (up to ~1h) for first-boot to finish installing Ollama.
    script = ("for i in $(seq 1 180); do ollama list >/dev/null 2>&1 && break; sleep 20; done; "
              f"notify-send -i {ICONS}/madz-ai.svg 'Madz AI' 'Downloading {model}…'; "
              f"ollama pull {shlex.quote(model)} >/dev/null 2>&1 && "
              f"notify-send -i {ICONS}/madz-ai.svg 'Madz AI' '{model} is ready. Say hi with Meta+Space!'")
    spawn(["sh", "-c", script])


def apply_privacy(pv: dict) -> None:
    set_conf("privacy", "weather", "yes" if pv["weather"] else "no")
    set_conf("privacy", "telemetry", "yes" if pv["telemetry"] else "no")
    run(["systemctl", "--user", "enable" if pv["remote"] else "disable", "--now", "madz-remote.service"])
    # KDE user feedback (Plasma telemetry): 0 = off
    run(["kwriteconfig6", "--file", "PlasmaUserFeedback", "--group", "Global", "--key", "FeedbackLevel",
         "16" if pv["telemetry"] else "0"])
    timer_on = run(["systemctl", "is-enabled", "--quiet", "madz-update.timer"]) == 0
    if pv["updates"] != timer_on and not is_live_session():
        spawn(["pkexec", "systemctl", "enable" if pv["updates"] else "disable", "--now", "madz-update.timer"])


# --------------------------------------------------------------------------- entry

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    force = "--force" in argv
    if not force:
        if MARK.exists():
            return 0
        if is_live_session():
            return 0  # live USB: offered from Start ("Madz Setup") instead of popping up
    page = 0
    windowed = None
    for a in argv:
        if a.startswith("--page="):
            page = int(a.split("=", 1)[1])
        if a.startswith("--windowed="):
            w, h = a.split("=", 1)[1].lower().split("x")
            windowed = QtCore.QSize(int(w), int(h))
    import madz_style
    madz_style.own_look()
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("Madz Setup")
    app.setDesktopFileName("madz-setup")
    s = Setup(page, windowed)
    if windowed:
        s.resize(windowed)
        s.show()
    else:
        s.showFullScreen()
    s.activateWindow()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
