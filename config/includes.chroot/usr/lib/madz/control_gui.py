"""Madz Control Center - macOS-style quick toggles from the top bar.

Wi-Fi, Bluetooth, Airplane mode, VPN, Focus (Do Not Disturb), Dark Mode,
Night Light, display brightness, sound, Now Playing and one-tap actions.
Opened from the top-bar Control Center icon or Meta+A. Stays resident (hidden)
so it opens instantly; `madz-control` toggles it.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, "/usr/lib/madz")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import madz_controls as mc  # noqa: E402
import madz_ui as ui  # noqa: E402
import screen_fit  # noqa: E402

from PyQt6 import QtCore, QtGui, QtNetwork, QtWidgets  # noqa: E402

Qt = QtCore.Qt
QRectF, QPointF = QtCore.QRectF, QtCore.QPointF
SERVER = f"madz-control-{os.getuid()}"
DEMO = os.environ.get("MADZ_CC_DEMO") == "1"   # sample state for previews/screenshots
MODULE = QtGui.QColor(255, 255, 255, 22)
OFF = QtGui.QColor(255, 255, 255, 40)


def demo_state() -> dict:
    return {"wifi_on": True, "wifi": "Madz Home 5G", "wired": None, "vpn": False, "airplane": False,
            "bt": True, "focus": False, "dark": True, "night": False, "vol": 64, "muted": False,
            "bright": 78, "media": {"playing": True, "artist": "A.R. Rahman", "title": "Jai Ho"},
            "theme": ui.THEME}


def read_state() -> dict:
    if DEMO:
        return demo_state()
    st = mc.network()
    st["bt"] = mc.bluetooth_on()
    st["focus"] = mc.focus_on()
    st["dark"] = mc.dark_mode_on()
    st["night"] = mc.night_light_on()
    st["theme"] = mc.theme_name()
    st["vol"], st["muted"] = mc.volume()
    st["bright"] = mc.brightness()
    st["media"] = mc.media()
    return st


class StateWorker(QtCore.QThread):
    got = QtCore.pyqtSignal(dict)

    def run(self):
        try:
            self.got.emit(read_state())
        except Exception:
            self.got.emit({})


class Job(QtCore.QRunnable):
    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args

    def run(self):
        if DEMO:
            return
        try:
            self.fn(*self.args)
        except Exception:
            pass


def run_bg(fn, *args):
    QtCore.QThreadPool.globalInstance().start(Job(fn, *args))


# ------------------------------------------------------------------ building blocks
class Module(QtWidgets.QWidget):
    """A rounded light module on the dark Control Center panel."""
    radius = 16

    def paint_bg(self, p):
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        path = ui.shape_path(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius)
        p.fillPath(path, MODULE)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 18), 1))
        p.drawPath(path)


def circle(p, center: QPointF, rad: float, icon: str, on: bool, on_color=ui.BLUE):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(on_color if on else OFF)
    p.drawEllipse(center, rad, rad)
    s = rad * 1.05
    ui.glyph(p, icon, QRectF(center.x() - s / 2, center.y() - s / 2, s, s), ui.WHITE)


class Connectivity(Module):
    toggled = QtCore.pyqtSignal(str)
    details = QtCore.pyqtSignal(str)
    ROWS = (("wifi", "wifi", "Wi-Fi"), ("bt", "bluetooth", "Bluetooth"),
            ("airplane", "airplane", "Airplane Mode"), ("vpn", "vpn", "VPN"))

    def __init__(self):
        super().__init__()
        self.state = {}
        self.setFixedSize(156, 196)

    def sub(self, key):
        s = self.state
        if key == "wifi":
            if not s.get("wifi_on"):
                return "Off"
            return s.get("wifi") or (f"Wired: {s['wired']}" if s.get("wired") else "Not connected")
        if key == "bt":
            return "On" if s.get("bt") else "Off"
        if key == "airplane":
            return "On" if s.get("airplane") else "Off"
        return "Connected" if s.get("vpn") else "Not connected"

    def on(self, key):
        return bool(self.state.get("wifi_on" if key == "wifi" else key))

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        self.paint_bg(p)
        for i, (key, icon, title) in enumerate(self.ROWS):
            y = 12 + i * 45
            icon_name = "lock" if icon == "vpn" else icon
            circle(p, QPointF(28, y + 16), 15, icon_name, self.on(key),
                   ui.ORANGE if key == "airplane" else ui.BLUE)
            p.setPen(ui.WHITE)
            p.setFont(ui.font(12.5, 600))
            p.drawText(QRectF(50, y + 1, 100, 16), Qt.AlignmentFlag.AlignVCenter, title)
            p.setPen(ui.DIM)
            p.setFont(ui.font(11))
            sub = p.fontMetrics().elidedText(self.sub(key), Qt.TextElideMode.ElideRight, 100)
            p.drawText(QRectF(50, y + 17, 102, 15), Qt.AlignmentFlag.AlignVCenter, sub)

    def mousePressEvent(self, e):
        i = int((e.position().y() - 10) // 45)
        if 0 <= i < len(self.ROWS):
            key = self.ROWS[i][0]
            (self.details if key == "vpn" else self.toggled).emit(key)


class FocusTile(Module):
    clicked = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.on = False
        self.setFixedSize(156, 60)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        self.paint_bg(p)
        circle(p, QPointF(28, 30), 15, "moon", self.on, (ui.BLUE if ui.KNIGHT else ui.MAGENTA if ui.SWING else QtGui.QColor("#5e5ce6")))
        p.setPen(ui.WHITE)
        p.setFont(ui.font(12.5, 600))
        p.drawText(QRectF(50, 13, 100, 16), Qt.AlignmentFlag.AlignVCenter, "Focus")
        p.setPen(ui.DIM)
        p.setFont(ui.font(11))
        p.drawText(QRectF(50, 29, 100, 15), Qt.AlignmentFlag.AlignVCenter,
                   "Do Not Disturb" if self.on else "Off")

    def mousePressEvent(self, _):
        self.clicked.emit()


class SquareTile(Module):
    clicked = QtCore.pyqtSignal()

    def __init__(self, icon, label, color=ui.BLUE):
        super().__init__()
        self.icon, self.label, self.color, self.on = icon, label, color, False
        self.setFixedSize(73, 60)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        self.paint_bg(p)
        circle(p, QPointF(self.width() / 2, 23), 13, self.icon, self.on, self.color)
        p.setPen(ui.WHITE)
        p.setFont(ui.font(10, 500))
        p.drawText(QRectF(0, 40, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.label)

    def mousePressEvent(self, _):
        self.clicked.emit()


class ThemeModule(Module):
    """Theme switch: Madz Silk (glass) / Madz Knight (noir armour) / Madz Swing (crimson + web)."""
    picked = QtCore.pyqtSignal(str)
    CHOICES = (("silk", "Silk", "sparkle"), ("knight", "Knight", "shield"), ("swing", "Swing", "web"))
    COLOURS = {"silk": ("#3D9BFF", "#FFFFFF"), "knight": ("#FFB81C", "#0A0B0D"), "swing": ("#E8263A", "#FFFFFF")}

    def __init__(self):
        super().__init__()
        self.current = ui.THEME
        self.setFixedHeight(52)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def seg(self, i: int) -> QRectF:
        n = len(self.CHOICES)
        w = (self.width() - 78 - 6 * (n - 1) - 8) / n
        return QRectF(78 + i * (w + 6), 10, w, self.height() - 20)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        self.paint_bg(p)
        p.setPen(ui.WHITE)
        p.setFont(ui.font(12.5, 600))
        p.drawText(QRectF(14, 9, 80, 16), Qt.AlignmentFlag.AlignVCenter, "Theme")
        p.setPen(ui.DIM)
        p.setFont(ui.font(11))
        p.drawText(QRectF(14, 26, 64, 15), Qt.AlignmentFlag.AlignVCenter,
                   dict((k, lab) for k, lab, _i in self.CHOICES).get(self.current, "Silk"))
        for i, (key, label, icon) in enumerate(self.CHOICES):
            r = self.seg(i)
            on = key == self.current
            path = ui.shape_path(r, 9)
            if on:
                bg, fgc = self.COLOURS[key]
                p.fillPath(path, QtGui.QColor(bg))
                fg = QtGui.QColor(fgc)
            else:
                p.fillPath(path, OFF)
                fg = ui.WHITE
            s = 13
            ui.glyph(p, icon, QRectF(r.left() + 7, r.center().y() - s / 2, s, s), fg)
            p.setPen(fg)
            p.setFont(ui.font(11, 700 if on else 500))
            p.drawText(r.adjusted(24, 0, -2, 0), Qt.AlignmentFlag.AlignVCenter, label)

    def mousePressEvent(self, e):
        for i, (key, _l, _i) in enumerate(self.CHOICES):
            if self.seg(i).contains(e.position()) and key != self.current:
                self.current = key
                self.update()
                self.picked.emit(key)


class MacSlider(QtWidgets.QWidget):
    """Thick capsule slider with the glyph inside, like macOS Control Center."""
    changed = QtCore.pyqtSignal(int)
    icon_clicked = QtCore.pyqtSignal()

    def __init__(self, icon):
        super().__init__()
        self.icon, self.value, self.enabled_ = icon, 50, True
        self.setFixedHeight(26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_value(self, v):
        self.enabled_ = v is not None
        self.value = 0 if v is None else max(0, min(100, int(v)))
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        h = r.height()
        track = ui.shape_path(r, h / 2)
        p.fillPath(track, QtGui.QColor(255, 255, 255, 30))
        if self.enabled_:
            fw = h + (r.width() - h) * self.value / 100
            p.save()
            p.setClipPath(track)
            fill = ui.shape_path(QRectF(r.left(), r.top(), fw, h), h / 2)
            if ui.KNIGHT or ui.SWING:
                g = QtGui.QLinearGradient(r.topLeft(), QPointF(r.left() + fw, r.top()))
                g.setColorAt(0, QtGui.QColor(ui.MAGENTA))
                g.setColorAt(1, QtGui.QColor(ui.BLUE))
                p.fillPath(fill, g)
            else:
                p.fillPath(fill, QtGui.QColor(255, 255, 255, 235))
            p.restore()
            knob = QPointF(r.left() + fw - h / 2, r.center().y())
            p.setPen(QtGui.QPen(QtGui.QColor(0, 0, 0, 40), 1))
            p.setBrush(QtGui.QColor("#ffffff") if not ui.KNIGHT else QtGui.QColor("#ECEDEF"))
            if ui.KNIGHT:
                p.drawRect(QRectF(knob.x() - 3, r.top() + 1, 6, h - 2))
            else:
                p.drawEllipse(knob, h / 2 - 1, h / 2 - 1)
        s = h * 0.62
        col = QtGui.QColor(60, 64, 76) if self.enabled_ and self.value > 3 else ui.WHITE
        ui.glyph(p, self.icon, QRectF(r.left() + (h - s) / 2, r.top() + (h - s) / 2, s, s), col)
        if not self.enabled_:
            p.setPen(ui.DIM)
            p.setFont(ui.font(11))
            p.drawText(r.adjusted(h + 4, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "Not available on this display")

    def _set_from(self, x):
        if not self.enabled_:
            return
        h = self.height()
        v = round(100 * (x - h / 2) / max(1, self.width() - h))
        self.set_value(v)
        self.changed.emit(self.value)

    def mousePressEvent(self, e):
        if e.position().x() < self.height():
            self.icon_clicked.emit()
            return
        self._set_from(e.position().x())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._set_from(e.position().x())


class SliderModule(Module):
    def __init__(self, title, icon):
        super().__init__()
        self.title = title
        self.slider = MacSlider(icon)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(12, 28, 12, 11)
        lay.addWidget(self.slider)
        self.setFixedHeight(68)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        self.paint_bg(p)
        p.setPen(ui.WHITE)
        p.setFont(ui.font(12.5, 600))
        p.drawText(QRectF(13, 8, 200, 16), Qt.AlignmentFlag.AlignVCenter, self.title)


class MediaModule(Module):
    action = QtCore.pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.media = None
        self.setFixedHeight(64)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        self.paint_bg(p)
        art = QRectF(10, 10, 44, 44)
        g = QtGui.QLinearGradient(art.topLeft(), art.bottomRight())
        g.setColorAt(0, ui.CYAN)
        g.setColorAt(1, ui.MAGENTA)
        path = QtGui.QPainterPath()
        path.addRoundedRect(art, 9, 9)
        p.fillPath(path, g if self.media else QtGui.QBrush(QtGui.QColor(255, 255, 255, 30)))
        ui.glyph(p, "note", art.adjusted(12, 12, -12, -12), ui.WHITE)
        tw = self.width() - 64 - 96
        m = self.media
        p.setPen(ui.WHITE)
        p.setFont(ui.font(12.5, 600))
        title = m["title"] if m else "Not Playing"
        p.drawText(QRectF(64, 13, tw, 18), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, int(tw)))
        p.setPen(ui.DIM)
        p.setFont(ui.font(11))
        sub = (m.get("artist") or "Media") if m else "Music and video controls"
        p.drawText(QRectF(64, 32, tw, 16), Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, int(tw)))
        col = ui.WHITE if m else QtGui.QColor(255, 255, 255, 90)
        x0 = self.width() - 92
        for i, name in enumerate(("previous", "pause" if m and m["playing"] else "play", "next")):
            s = 16 if i == 1 else 14
            ui.glyph(p, name, QRectF(x0 + i * 30 + (16 - s) / 2, 32 - s / 2, s, s), col)

    def mousePressEvent(self, e):
        x0 = self.width() - 92
        i = int((e.position().x() - x0 + 7) // 30)
        if 0 <= i < 3:
            self.action.emit(("previous", "play-pause", "next")[i])


class ActionButton(QtWidgets.QWidget):
    clicked = QtCore.pyqtSignal()

    def __init__(self, icon, tip):
        super().__init__()
        self.icon = icon
        self.hover = False
        self.setToolTip(tip)
        # share the row evenly: 6 buttons always fit the 320px module width
        self.setMinimumSize(40, 44)
        self.setMaximumSize(56, 44)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        path = QtGui.QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        p.fillPath(path, QtGui.QColor(255, 255, 255, 44 if self.hover else 22))
        s = 19
        ui.glyph(p, self.icon, QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s), ui.WHITE)

    def mousePressEvent(self, _):
        self.clicked.emit()


# ------------------------------------------------------------------ the panel
class ControlCenter(QtWidgets.QWidget):
    WIDTH = 344

    def __init__(self):
        # A normal frameless tool window (not Qt.Popup): popup grabs are unreliable for
        # XWayland clients on Plasma Wayland. It hides itself when it loses focus.
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Madz Control Center")
        self.state: dict = {}
        self.hidden_at = 0.0
        self.shown_at = 0.0
        self.worker = None

        g = QtWidgets.QGridLayout(self)
        g.setContentsMargins(12, 12, 12, 12)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(8)

        self.conn = Connectivity()
        self.conn.toggled.connect(self.toggle)
        self.conn.details.connect(self.details)
        g.addWidget(self.conn, 0, 0, 3, 1)

        self.focus = FocusTile()
        self.focus.clicked.connect(lambda: self.toggle("focus"))
        g.addWidget(self.focus, 0, 1, 1, 2)
        self.dark = SquareTile("darkmode", "Dark Mode", (ui.BLUE if ui.KNIGHT else ui.MAGENTA if ui.SWING else QtGui.QColor("#5e5ce6")))
        self.dark.clicked.connect(lambda: self.toggle("dark"))
        self.night = SquareTile("nightlight", "Night Light", ui.ORANGE)
        self.night.clicked.connect(lambda: self.toggle("night"))
        sq = QtWidgets.QHBoxLayout()
        sq.setSpacing(10)
        sq.addWidget(self.dark)
        sq.addWidget(self.night)
        g.addLayout(sq, 1, 1, 1, 2)
        self.mirror = SquareTile("screenshot", "Screenshot", ui.BLUE)
        self.mirror.clicked.connect(lambda: self.launch("spectacle -r"))
        self.widgets_tile = SquareTile("widgets", "Widgets", ui.CYAN)
        self.widgets_tile.on = True
        self.widgets_tile.clicked.connect(lambda: self.launch("/usr/local/bin/madz-widgets --toggle", close=False))
        sq2 = QtWidgets.QHBoxLayout()
        sq2.setSpacing(10)
        sq2.addWidget(self.mirror)
        sq2.addWidget(self.widgets_tile)
        g.addLayout(sq2, 2, 1, 1, 2)

        self.display = SliderModule("Display", "brightness")
        self.display.slider.changed.connect(lambda v: self.debounce("bright", v))
        self.theme = ThemeModule()
        self.theme.picked.connect(self.pick_theme)
        g.addWidget(self.theme, 3, 0, 1, 3)

        g.addWidget(self.display, 4, 0, 1, 3)
        self.sound = SliderModule("Sound", "speaker")
        self.sound.slider.changed.connect(lambda v: self.debounce("vol", v))
        self.sound.slider.icon_clicked.connect(lambda: self.toggle("mute"))
        g.addWidget(self.sound, 5, 0, 1, 3)

        self.media = MediaModule()
        self.media.action.connect(self.media_action)
        g.addWidget(self.media, 6, 0, 1, 3)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        for icon, tip, cmd in (("sparkle", "Ask Madz AI", "/usr/local/bin/madz-spotlight"),
                               ("mic", "Talk to Madz (voice)", "/usr/local/bin/madz-voice"),
                               ("access", "Help & accessibility (Meta+F1)", "/usr/local/bin/madz-easy"),
                               ("lock", "Lock Screen", "loginctl lock-session"),
                               ("power", "Shut Down, Restart, Log Out",
                                "qdbus6 org.kde.LogoutPrompt /LogoutPrompt promptAll"),
                               ("gear", "System Settings", "systemsettings")):
            b = ActionButton(icon, tip)
            b.clicked.connect(lambda c=cmd: self.launch(c))
            row.addWidget(b)
        g.addLayout(row, 7, 0, 1, 3)

        self.pending: dict = {}
        self.debounce_timer = QtCore.QTimer(self, singleShot=True, interval=90)
        self.debounce_timer.timeout.connect(self.apply_pending)
        self.poll = QtCore.QTimer(self, interval=4000)
        self.poll.timeout.connect(self.refresh)
        self.setFixedWidth(self.WIDTH)
        self.adjustSize()
        self.apply(demo_state() if DEMO else {})

    # ---- drawing
    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        ui.glass(p, QRectF(self.rect()).adjusted(1, 1, -1, -1), 22, QtGui.QColor(20, 22, 30, 246))

    # ---- state
    def refresh(self):
        if self.worker and self.worker.isRunning():
            return
        self.worker = StateWorker()
        self.worker.got.connect(self.apply)
        self.worker.start()

    def apply(self, st: dict):
        if not st:
            return
        self.state.update(st)
        s = self.state
        self.conn.state = s
        self.conn.update()
        self.focus.on = bool(s.get("focus"))
        self.focus.update()
        self.dark.on = bool(s.get("dark"))
        self.dark.update()
        self.night.on = bool(s.get("night"))
        self.night.update()
        if s.get("theme") in ("silk", "knight", "swing"):
            self.theme.current = s["theme"]
            self.theme.update()
        if "bright" not in self.pending:
            self.display.slider.set_value(s.get("bright"))
        if "vol" not in self.pending:
            self.sound.slider.icon = "mute" if s.get("muted") or not s.get("vol") else "speaker"
            self.sound.slider.set_value(s.get("vol"))
        self.media.media = s.get("media")
        self.media.update()

    def toggle(self, key: str):
        s = self.state
        if key == "wifi":
            s["wifi_on"] = not s.get("wifi_on")
            run_bg(mc.set_wifi, s["wifi_on"])
        elif key == "bt":
            s["bt"] = not s.get("bt")
            run_bg(mc.set_bluetooth, s["bt"])
        elif key == "airplane":
            s["airplane"] = not s.get("airplane")
            if s["airplane"]:
                s["wifi_on"] = s["bt"] = False
            else:
                s["wifi_on"] = True
            run_bg(mc.set_airplane, s["airplane"])
        elif key == "focus":
            s["focus"] = not s.get("focus")
            run_bg(mc.set_focus, s["focus"])
        elif key == "dark":
            s["dark"] = not s.get("dark")
            run_bg(mc.set_dark_mode, s["dark"])
        elif key == "night":
            s["night"] = not s.get("night")
            run_bg(mc.set_night_light, s["night"])
        elif key == "mute":
            s["muted"] = not s.get("muted")
            run_bg(mc.toggle_mute)
        self.apply(dict(s))
        QtCore.QTimer.singleShot(1500, self.refresh)

    def pick_theme(self, name: str):
        self.state["theme"] = name
        if not DEMO:
            run_bg(mc.set_theme, name)

    def details(self, key: str):
        if key == "vpn":
            self.launch("/usr/local/bin/madz-vpn")
        else:
            self.toggle(key)

    def debounce(self, key, v):
        self.pending[key] = v
        if key == "vol":
            self.sound.slider.icon = "mute" if v == 0 else "speaker"
        self.debounce_timer.start()

    def apply_pending(self):
        pend, self.pending = self.pending, {}
        if "bright" in pend:
            self.state["bright"] = pend["bright"]
            run_bg(mc.set_brightness, pend["bright"])
        if "vol" in pend:
            self.state["vol"], self.state["muted"] = pend["vol"], pend["vol"] == 0
            run_bg(mc.set_volume, pend["vol"])

    def media_action(self, action):
        m = self.state.get("media")
        if m and action == "play-pause":
            m["playing"] = not m["playing"]
            self.media.update()
        run_bg(mc.media_cmd, action)
        QtCore.QTimer.singleShot(700, self.refresh)

    def launch(self, cmd: str, close: bool = True):
        if not DEMO:
            mc.spawn(cmd)
        if close:
            self.hide()

    # ---- show / hide
    def place(self):
        scr = QtGui.QGuiApplication.screenAt(QtGui.QCursor.pos()) or QtGui.QGuiApplication.primaryScreen()
        geo = scr.availableGeometry()
        self.move(max(geo.left(), geo.right() - self.width() - 8), geo.top() + 6)

    def open(self):
        self.shown_at = time.monotonic()
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.activateWindow()
        ui.blur_behind(self, ui.card_path(QRectF(self.rect()).adjusted(1, 1, -1, -1), 22))
        self.refresh()
        self.poll.start()

    def toggle_visible(self):
        if self.isVisible():
            self.hide()
        elif time.monotonic() - self.hidden_at > 1.2:   # the click that closed us was on the bar icon
            self.open()

    def changeEvent(self, e):
        # click outside (focus moves elsewhere) closes it, like a macOS menu-bar panel
        if (e.type() == QtCore.QEvent.Type.ActivationChange and self.isVisible()
                and not self.isActiveWindow() and time.monotonic() - self.shown_at > 0.4):
            QtCore.QTimer.singleShot(120, self._hide_if_inactive)
        super().changeEvent(e)

    def _hide_if_inactive(self):
        if self.isVisible() and not self.isActiveWindow() and not QtWidgets.QApplication.activePopupWidget():
            self.hide()

    def hideEvent(self, e):
        self.hidden_at = time.monotonic()
        self.poll.stop()
        super().hideEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.hide()


# ------------------------------------------------------------------ single instance
def send(cmd: str) -> bool:
    sock = QtNetwork.QLocalSocket()
    sock.connectToServer(SERVER)
    if not sock.waitForConnected(400):
        return False
    sock.write(cmd.encode())
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


def run(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")   # XWayland: free positioning on Plasma Wayland
    daemon = "--daemon" in argv
    ui.own_look()
    app = QtWidgets.QApplication(argv)
    if send("quit" if "--quit" in argv else ("ping" if daemon else "toggle")):
        return 0
    if "--quit" in argv:
        return 0
    app.setApplicationName("Madz Control Center")
    app.setDesktopFileName("madz-control")
    app.setQuitOnLastWindowClosed(False)
    cc = ControlCenter()

    server = QtNetwork.QLocalServer()
    QtNetwork.QLocalServer.removeServer(SERVER)
    server.listen(SERVER)

    def on_conn():
        c = server.nextPendingConnection()
        if not c:
            return

        def ready():
            msg = bytes(c.readAll()).decode().strip()
            if msg == "toggle":
                cc.toggle_visible()
            elif msg == "quit":
                app.quit()
        c.readyRead.connect(ready)
    server.newConnection.connect(on_conn)

    # keep the dock in proportion when the resolution or the monitor changes
    fit = QtCore.QTimer(app, singleShot=True, interval=1500)
    fit.timeout.connect(lambda: run_bg(screen_fit.apply, 8))
    watched: set = set()

    def watch(scr=None):
        if scr is not None and scr not in watched:
            watched.add(scr)
            scr.geometryChanged.connect(lambda _g: fit.start())
        fit.start()
    for scr in app.screens():
        watch(scr)
    app.screenAdded.connect(watch)
    app.screenRemoved.connect(lambda s: (watched.discard(s), fit.start()))

    if not daemon:
        cc.open()
    return app.exec()
