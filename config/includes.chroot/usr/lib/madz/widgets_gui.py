"""Madz Widgets - macOS-style desktop widgets.

Clock, Calendar, Weather, System and Madz AI widgets that sit on the desktop
under your windows. Drag to move (positions are remembered), right-click to add
or remove widgets. `madz-widgets --toggle` shows/hides them, `--reset` restores
the default layout. Config: ~/.config/madz/widgets.json
"""
from __future__ import annotations

import calendar
import html
import datetime
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/usr/lib/madz")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import madz_controls as mc  # noqa: E402
import madz_ui as ui  # noqa: E402

try:
    import madz_ai as ai
except Exception:
    ai = None

from PyQt6 import QtCore, QtGui, QtNetwork, QtWidgets  # noqa: E402

Qt = QtCore.Qt
QRectF, QPointF = QtCore.QRectF, QtCore.QPointF
CONF = Path.home() / ".config" / "madz" / "widgets.json"
SERVER = f"madz-widgets-{os.getuid()}"
DEMO = os.environ.get("MADZ_WIDGETS_DEMO") == "1"   # sample data for previews
S = 164                  # small widget (macOS "small")
GAP = 16
M = 2 * S + GAP          # medium widget width
PAD = 12                 # transparent margin for the soft shadow
DANGER = re.compile(r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)|\bmkfs\b|\bdd\s+if=|:\(\)\{|>\s*/dev/sd|\bchmod\s+-R\s+777\s+/")

DEMO_WEATHER = {"place": "Chennai", "temp": 29, "feels": 33, "desc": "Partly cloudy", "kind": "partly",
                "hi": 31, "lo": 24, "updated": 0,
                "hours": [{"label": "13:00", "kind": "sun", "temp": 30}, {"label": "16:00", "kind": "partly", "temp": 31},
                          {"label": "19:00", "kind": "cloud", "temp": 28}, {"label": "22:00", "kind": "rain", "temp": 26},
                          {"label": "01:00", "kind": "moon", "temp": 25}]}


# ------------------------------------------------------------------ base widget
class DeskWidget(QtWidgets.QWidget):
    wid = "base"
    title = "Widget"
    size_ = (S, S)

    def __init__(self, mgr: "Manager"):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnBottomHint | Qt.WindowType.NoDropShadowWindowHint)
        self.mgr = mgr
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(f"Madz Widget - {self.title}")
        self.setFixedSize(self.size_[0] + 2 * PAD, self.size_[1] + 2 * PAD)
        self.drag = None

    def card(self) -> QRectF:
        return QRectF(PAD, PAD, self.size_[0], self.size_[1])

    def background(self, p: QtGui.QPainter, r: QRectF):
        ui.glass(p, r, 22, grad=("#2c2e38", "#1b1c24"))

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        r = self.card()
        for i in range(PAD, 0, -2):            # soft drop shadow
            path = QtGui.QPainterPath()
            path.addRoundedRect(r.adjusted(-i / 2, -i / 2 + 3, i / 2, i / 2 + 3), 22 + i / 2, 22 + i / 2)
            p.fillPath(path, QtGui.QColor(0, 0, 0, int(26 * (1 - i / PAD)) + 2))
        self.background(p, r)
        self.draw(p, r)

    def draw(self, p: QtGui.QPainter, r: QRectF):
        pass

    # drag to move, right-click menu
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        elif e.button() == Qt.MouseButton.RightButton:
            self.mgr.menu(self, e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None
            pos = self.pos()
            self.move(round(pos.x() / 4) * 4, round(pos.y() / 4) * 4)
            self.mgr.save()

    def extra_actions(self, menu: QtWidgets.QMenu):
        pass


# ------------------------------------------------------------------ Clock
class ClockWidget(DeskWidget):
    wid, title = "clock", "Clock"

    def __init__(self, mgr):
        super().__init__(mgr)
        self.timer = QtCore.QTimer(self, interval=1000)
        self.timer.timeout.connect(self.update)
        self.timer.start()
        tz = os.environ.get("TZ") or ""
        if not tz:
            try:
                tz = os.path.realpath("/etc/localtime").split("zoneinfo/")[1]
            except IndexError:
                tz = time.tzname[0]
        self.city = tz.split("/")[-1].replace("_", " ")[:3].upper() or "LOC"

    def background(self, p, r):
        ui.glass(p, r, 22, grad=("#f4f5f8", "#dcdfe6"))

    def draw(self, p, r):
        c = r.center()
        rad = r.width() * 0.43
        p.setPen(Qt.PenStyle.NoPen)
        face = QtGui.QRadialGradient(c, rad)
        face.setColorAt(0, QtGui.QColor("#24262e"))
        face.setColorAt(1, QtGui.QColor("#16171c"))
        p.setBrush(face)
        p.drawEllipse(c, rad, rad)
        for i in range(60):                                  # ticks
            a = math.radians(i * 6 - 90)
            major = i % 5 == 0
            r1 = rad * (0.86 if major else 0.90)
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 230 if major else 90), 1.6 if major else 0.8,
                                cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(c.x() + math.cos(a) * r1, c.y() + math.sin(a) * r1),
                       QPointF(c.x() + math.cos(a) * rad * 0.95, c.y() + math.sin(a) * rad * 0.95))
        p.setFont(ui.font(rad * 0.2, 600))
        p.setPen(ui.WHITE)
        for n in range(1, 13):
            a = math.radians(n * 30 - 90)
            pt = QPointF(c.x() + math.cos(a) * rad * 0.68, c.y() + math.sin(a) * rad * 0.68)
            p.drawText(QRectF(pt.x() - 12, pt.y() - 9, 24, 18), Qt.AlignmentFlag.AlignCenter, str(n))
        p.setPen(ui.ORANGE)
        p.setFont(ui.font(rad * 0.15, 700))
        p.drawText(QRectF(c.x() - 30, c.y() - rad * 0.42, 60, 14), Qt.AlignmentFlag.AlignCenter, self.city)
        t = time.localtime()

        def hand(angle, length, width, color, tail=0.0):
            a = math.radians(angle - 90)
            p.setPen(QtGui.QPen(color, width, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(c.x() - math.cos(a) * tail, c.y() - math.sin(a) * tail),
                       QPointF(c.x() + math.cos(a) * length, c.y() + math.sin(a) * length))
        hand((t.tm_hour % 12 + t.tm_min / 60) * 30, rad * 0.50, 5, ui.WHITE)
        hand((t.tm_min + t.tm_sec / 60) * 6, rad * 0.78, 3.6, ui.WHITE)
        hand(t.tm_sec * 6, rad * 0.84, 1.3, ui.ORANGE, rad * 0.16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ui.ORANGE)
        p.drawEllipse(c, 3.2, 3.2)
        p.setBrush(QtGui.QColor("#16171c"))
        p.drawEllipse(c, 1.3, 1.3)


# ------------------------------------------------------------------ Calendar
class CalendarWidget(DeskWidget):
    wid, title = "calendar", "Calendar"

    def __init__(self, mgr):
        super().__init__(mgr)
        self.timer = QtCore.QTimer(self, interval=60_000)
        self.timer.timeout.connect(self.update)
        self.timer.start()
        self.today = datetime.date.today()

    def draw(self, p, r):
        today = self.today if DEMO else datetime.date.today()
        x, y = r.left() + 14, r.top() + 12
        p.setPen(ui.TODAY)
        p.setFont(ui.font(11.5, 700))
        p.drawText(QRectF(x, y, 90, 15), Qt.AlignmentFlag.AlignVCenter, today.strftime("%B").upper())
        p.setPen(ui.DIM)
        p.setFont(ui.font(11, 600))
        p.drawText(QRectF(r.right() - 74, y, 60, 15), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   today.strftime("%a %-d"))
        cw = (r.width() - 24) / 7
        gy = y + 21
        p.setFont(ui.font(9.5, 700))
        for i, d in enumerate("SMTWTFS"):
            p.setPen(QtGui.QColor(255, 255, 255, 110))
            p.drawText(QRectF(r.left() + 12 + i * cw, gy, cw, 12), Qt.AlignmentFlag.AlignCenter, d)
        cal = calendar.Calendar(firstweekday=6)
        weeks = cal.monthdayscalendar(today.year, today.month)
        rh = min(17.5, (r.bottom() - gy - 22) / len(weeks))
        for wi, week in enumerate(weeks):
            for di, day in enumerate(week):
                if not day:
                    continue
                cell = QRectF(r.left() + 12 + di * cw, gy + 16 + wi * rh, cw, rh)
                if day == today.day:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(ui.TODAY)
                    if ui.KNIGHT:  # square-cut "today" plate, black on amber
                        p.drawPath(ui.plate_path(QRectF(cell.center().x() - rh * 0.55, cell.center().y() - rh * 0.5,
                                                        rh * 1.1, rh), rh * 0.4))
                        p.setPen(QtGui.QColor("#0A0B0D"))
                    else:
                        p.drawEllipse(cell.center(), rh * 0.52, rh * 0.52)
                        p.setPen(ui.WHITE)
                    p.setFont(ui.font(10.5, 700))
                else:
                    p.setPen(QtGui.QColor(255, 255, 255, 140 if di in (0, 6) else 225))
                    p.setFont(ui.font(10.5, 500))
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter, str(day))


# ------------------------------------------------------------------ Weather
class WeatherFetch(QtCore.QThread):
    got = QtCore.pyqtSignal(object)

    def run(self):
        self.got.emit(DEMO_WEATHER if DEMO else mc.weather())


GRADS = {
    "sun": ("#2f7fe0", "#5fb6f2"), "partly": ("#3f78c4", "#79a9d6"), "cloud": ("#566a80", "#8297ad"),
    "rain": ("#3b4a60", "#5f7189"), "thunder": ("#2c3345", "#4a556b"), "snow": ("#6d7f96", "#a3b3c6"),
    "fog": ("#69778a", "#97a3b3"), "moon": ("#0d1733", "#25356a"), "partly-night": ("#121d3c", "#2c3b66"),
}


class WeatherWidget(DeskWidget):
    wid, title = "weather", "Weather"
    size_ = (M, S)

    def __init__(self, mgr):
        super().__init__(mgr)
        self.data = None
        self.loading = True
        self.timer = QtCore.QTimer(self, interval=30 * 60_000)
        self.timer.timeout.connect(self.fetch)
        self.timer.start()
        self.fetch()

    def fetch(self):
        self.th = WeatherFetch()
        self.th.got.connect(self.got)
        self.th.start()

    def got(self, d):
        self.loading = False
        self.data = d
        self.update()

    def background(self, p, r):
        if not self.data:   # waiting/offline: calm night-blue glass, not a flat grey slab
            ui.glass(p, r, 22, grad=GRADS["partly-night"])
            return
        kind = self.data.get("kind", "cloud")
        ui.glass(p, r, 22, grad=GRADS.get(kind, GRADS["cloud"]))

    def draw(self, p, r):
        d = self.data
        x, y = r.left() + 16, r.top() + 13
        if not d:
            p.setPen(ui.WHITE)
            p.setFont(ui.font(15, 600))
            p.drawText(QRectF(x, y, r.width() - 32, 22), Qt.AlignmentFlag.AlignVCenter, "Weather")
            p.setPen(QtGui.QColor(255, 255, 255, 200))
            p.setFont(ui.font(12))
            msg = ("Loading…" if self.loading else
                   "Turned off in Madz Setup › Privacy" if not mc.weather_allowed() else
                   "Offline. Connect to the internet and it updates by itself.")
            p.setFont(ui.font(40, 300))
            p.setPen(QtGui.QColor(255, 255, 255, 120))
            p.drawText(QRectF(x - 2, y + 16, 140, 50), Qt.AlignmentFlag.AlignVCenter, "—°")
            p.setPen(QtGui.QColor(255, 255, 255, 190))
            p.setFont(ui.font(12))
            p.drawText(QRectF(x, r.top() + 92, r.width() - 32, r.height() - 100), Qt.TextFlag.TextWordWrap, msg)
            ui.weather_icon(p, "partly-night", QRectF(r.right() - 48, y, 30, 30))
            if self.loading:   # skeleton bars hint at the forecast row while it loads
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QtGui.QColor(255, 255, 255, 30))
                colw = (r.width() - 32) / 6
                for i in range(6):
                    p.drawRoundedRect(QRectF(x + i * colw + colw / 2 - 12, r.top() + 116, 24, 24), 8, 8)
            return
        p.setPen(ui.WHITE)
        p.setFont(ui.font(13.5, 600))
        p.drawText(QRectF(x, y, 200, 18), Qt.AlignmentFlag.AlignVCenter, d["place"])
        p.setFont(ui.font(40, 300))
        p.drawText(QRectF(x - 2, y + 16, 140, 50), Qt.AlignmentFlag.AlignVCenter, f"{d['temp']}°")
        ui.weather_icon(p, d["kind"], QRectF(r.right() - 48, y, 30, 30))
        p.setFont(ui.font(12, 600))
        p.drawText(QRectF(r.right() - 186, y + 34, 170, 16),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, d["desc"])
        p.drawText(QRectF(r.right() - 186, y + 50, 170, 16),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"H:{d['hi']}°  L:{d['lo']}°")
        hours = d.get("hours") or []
        if hours:
            p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 50), 1))
            p.drawLine(QPointF(x, r.top() + 84), QPointF(r.right() - 16, r.top() + 84))
            colw = (r.width() - 32) / len(hours)
            for i, h in enumerate(hours):
                cx = x + i * colw
                p.setPen(QtGui.QColor(255, 255, 255, 215))
                p.setFont(ui.font(11, 600))
                p.drawText(QRectF(cx, r.top() + 90, colw, 14), Qt.AlignmentFlag.AlignCenter, h["label"][:2])
                ui.weather_icon(p, h["kind"], QRectF(cx + colw / 2 - 11, r.top() + 107, 22, 22))
                p.setPen(ui.WHITE)
                p.setFont(ui.font(12.5, 600))
                p.drawText(QRectF(cx, r.top() + 133, colw, 16), Qt.AlignmentFlag.AlignCenter, f"{h['temp']}°")

    def extra_actions(self, menu):
        menu.addAction("Refresh Weather", lambda: (mc.CACHE.joinpath("weather.json").unlink(missing_ok=True),
                                                   self.fetch()))


# ------------------------------------------------------------------ System
class StatsWidget(DeskWidget):
    wid, title = "stats", "System"
    size_ = (M, S)

    def __init__(self, mgr):
        super().__init__(mgr)
        self.vals = {"cpu": 0, "mem": 0, "disk": 0, "extra": None}
        self.extra_kind = "battery"
        self.timer = QtCore.QTimer(self, interval=2000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.tick()

    def tick(self):
        if DEMO:
            self.vals = {"cpu": 23, "mem": 41, "disk": 37, "extra": (86, True)}
            self.extra_kind = "battery"
            self.mem_total, self.disk_total, self.up = 15.5, 476, "up 2h 14m"
        else:
            try:
                self.vals["cpu"] = mc.cpu_percent()
                self.vals["mem"], self.mem_total = mc.mem_percent()
                self.vals["disk"], self.disk_total = mc.disk_percent()
                bat = mc.battery()
                if bat:
                    self.extra_kind, self.vals["extra"] = "battery", bat
                else:
                    self.extra_kind, self.vals["extra"] = "temp", mc.cpu_temp()
                self.up = mc.uptime_text()
            except Exception:
                pass
        self.update()

    def ring(self, p, c: QPointF, rad, pct, color, label, text):
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 28), 7, cap=Qt.PenCapStyle.RoundCap))
        p.drawEllipse(c, rad, rad)
        if pct:
            p.setPen(QtGui.QPen(color, 7, cap=Qt.PenCapStyle.RoundCap))
            p.drawArc(QRectF(c.x() - rad, c.y() - rad, 2 * rad, 2 * rad), 90 * 16, -int(360 * 16 * min(pct, 100) / 100))
        p.setPen(ui.WHITE)
        p.setFont(ui.font(13, 700))
        p.drawText(QRectF(c.x() - rad, c.y() - 9, 2 * rad, 18), Qt.AlignmentFlag.AlignCenter, text)
        p.setPen(ui.DIM)
        p.setFont(ui.font(11, 600))
        p.drawText(QRectF(c.x() - rad - 10, c.y() + rad + 9, 2 * rad + 20, 14), Qt.AlignmentFlag.AlignCenter, label)

    def draw(self, p, r):
        x, y = r.left() + 16, r.top() + 13
        p.setPen(ui.WHITE)
        p.setFont(ui.font(13.5, 600))
        p.drawText(QRectF(x, y, 160, 18), Qt.AlignmentFlag.AlignVCenter, "System")
        p.setPen(ui.DIM)
        p.setFont(ui.font(11, 500))
        p.drawText(QRectF(r.right() - 176, y, 160, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   getattr(self, "up", ""))
        v = self.vals
        cols = (r.width() - 32) / 4
        cy = r.top() + 78
        rad = 27
        self.ring(p, QPointF(x + cols * 0.5, cy), rad, v["cpu"], ui.CYAN, "CPU", f"{v['cpu']}%")
        self.ring(p, QPointF(x + cols * 1.5, cy), rad, v["mem"], ui.MAGENTA, "Memory", f"{v['mem']}%")
        self.ring(p, QPointF(x + cols * 2.5, cy), rad, v["disk"], ui.STEEL if ui.KNIGHT else ui.GREEN, "Disk", f"{v['disk']}%")
        ex = v["extra"]
        if self.extra_kind == "battery" and ex:
            self.ring(p, QPointF(x + cols * 3.5, cy), rad, ex[0], ui.YELLOW if ex[0] > 20 else ui.RED,
                      "Charging" if ex[1] else "Battery", f"{ex[0]}%")
        else:
            t = ex if isinstance(ex, int) else None
            self.ring(p, QPointF(x + cols * 3.5, cy), rad, min(100, t or 0), ui.ORANGE, "CPU Temp",
                      f"{t}°" if t is not None else "–")

    def mouseDoubleClickEvent(self, _):
        mc.spawn("plasma-systemmonitor")


# ------------------------------------------------------------------ Madz AI
class AskWorker(QtCore.QThread):
    done = QtCore.pyqtSignal(str)

    def __init__(self, prompt):
        super().__init__()
        self.prompt = prompt

    def run(self):
        if DEMO:
            self.done.emit("Your CPU is cool at 23% and memory is 41% used. All good, Dev!")
            return
        if ai is None:
            self.done.emit("Madz AI is not installed on this system.")
            return
        try:
            sysmsg = (ai.control_brief() + "\n" if hasattr(ai, "control_brief") else "")
            sysmsg += ("You are Madz AI in a small desktop widget. Answer in at most two short sentences. "
                       "If the user wants an ACTION on this computer, reply with exactly one line "
                       "'cmd: <bash>'. Understand Tamil/Tanglish/English, reply in the same language.")
            msgs = [{"role": "system", "content": sysmsg}, {"role": "user", "content": self.prompt}]
            self.done.emit(ai.strip_thinking(ai.chat(msgs, purpose="fast")).strip() or "…")
        except Exception as e:
            self.done.emit(f"Madz AI is getting ready ({str(e)[:60]}). Try again in a minute.")


AI_CSS = """
QLineEdit { background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.16); border-radius: 15px;
            padding: 5px 36px 5px 12px; color: #ffffff; font-family: Inter; font-size: 12.5px;
            selection-background-color: #0a84ff; }
QLineEdit:focus { border: 1px solid rgba(0,216,255,0.65); }
QPushButton#chip { background: rgba(255,255,255,0.09); border: 1px solid rgba(255,255,255,0.12); border-radius: 11px;
                   padding: 3px 10px; color: #dfe8ff; font-family: Inter; font-size: 11px; font-weight: 600; }
QPushButton#chip:hover { background: rgba(0,216,255,0.22); }
QPushButton#run { background: #0a84ff; border: none; border-radius: 11px; padding: 3px 10px; color: white;
                  font-family: Inter; font-size: 11px; font-weight: 700; }
QLabel#answer { color: rgba(240,245,255,0.92); font-family: Inter; font-size: 12px; }
"""


if ui.KNIGHT:  # Madz Knight: square-cut fields, amber signal instead of system blue
    AI_CSS = (AI_CSS.replace("border-radius: 15px", "border-radius: 3px").replace("border-radius: 11px", "border-radius: 2px")
              .replace("#0a84ff; border: none", "#FFB81C; border: none").replace("color: white;", "color: #0A0B0D;")
              .replace("selection-background-color: #0a84ff", "selection-background-color: rgba(255,184,28,0.45)")
              .replace("rgba(0,216,255,0.65)", "rgba(255,184,28,0.75)").replace("rgba(0,216,255,0.22)", "rgba(255,184,28,0.22)")
              .replace("color: #dfe8ff", "color: #E6E8EC"))

if ui.SWING:  # Madz Swing: crimson send button, electric-blue focus
    AI_CSS = (AI_CSS.replace("#0a84ff; border: none", "#E8263A; border: none")
              .replace("selection-background-color: #0a84ff", "selection-background-color: rgba(232,38,58,0.45)")
              .replace("rgba(0,216,255,0.65)", "rgba(47,107,255,0.85)").replace("rgba(0,216,255,0.22)", "rgba(232,38,58,0.25)"))


class AIWidget(DeskWidget):
    wid, title = "ai", "Madz AI"
    size_ = (M, S)
    CHIPS = ("RAM check", "Clean up disk", "Dark mode on")

    def __init__(self, mgr):
        super().__init__(mgr)
        self.setStyleSheet(AI_CSS)
        self.worker = None
        self.cmd = ""
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(PAD + 14, PAD + 42, PAD + 14, PAD + 12)
        lay.setSpacing(7)
        self.entry = QtWidgets.QLineEdit()
        self.entry.setPlaceholderText("Ask anything… Tamil, Tanglish, English")
        self.entry.returnPressed.connect(self.ask)
        lay.addWidget(self.entry)
        self.answer = QtWidgets.QLabel(self.tip())
        self.answer.setObjectName("answer")
        self.answer.setWordWrap(True)
        self.answer.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.answer.setFixedHeight(34)
        lay.addWidget(self.answer)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.chips = []
        for txt in self.CHIPS:
            b = QtWidgets.QPushButton(txt)
            b.setObjectName("chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, t=txt: self.ask(t))
            row.addWidget(b)
            self.chips.append(b)
        self.run_btn = QtWidgets.QPushButton("▶ Run")
        self.run_btn.setObjectName("run")
        self.run_btn.clicked.connect(self.run_cmd)
        self.run_btn.hide()
        row.addWidget(self.run_btn)
        row.addStretch(1)
        lay.addLayout(row)

    def tip(self) -> str:
        if ai is not None and not DEMO:
            try:
                tips = ai.suggestions()
                if tips:
                    return tips[0]
            except Exception:
                pass
        return "Hi! I run locally on your PC. Ask me or tell me what to do."

    def background(self, p, r):
        ui.glass(p, r, 22, grad=("#1a1f3d", "#2b1840"))
        glow = QtGui.QRadialGradient(QPointF(r.right() - 30, r.top() + 10), r.width() * 0.6)
        hot = (255, 150, 30) if ui.KNIGHT else (232, 38, 58) if ui.SWING else (217, 70, 239)
        glow.setColorAt(0, QtGui.QColor(*hot, 46))
        glow.setColorAt(1, QtGui.QColor(*hot, 0))
        path = ui.shape_path(r, 22)
        p.fillPath(path, glow)
        glow2 = QtGui.QRadialGradient(QPointF(r.left() + 20, r.bottom()), r.width() * 0.5)
        glow2.setColorAt(0, QtGui.QColor(255, 184, 28, 30) if ui.KNIGHT else QtGui.QColor(61, 155, 255, 40))
        glow2.setColorAt(1, QtGui.QColor(61, 155, 255, 0))
        p.fillPath(path, glow2)

    def draw(self, p, r):
        x, y = r.left() + 14, r.top() + 12
        orb = QRectF(x, y, 22, 22)
        g = QtGui.QLinearGradient(orb.topLeft(), orb.bottomRight())
        g.setColorAt(0, ui.CYAN)
        g.setColorAt(1, ui.MAGENTA)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(orb)
        ui.glyph(p, "sparkle", orb.adjusted(4, 4, -4, -4), ui.WHITE)
        p.setPen(ui.WHITE)
        p.setFont(ui.font(13.5, 600))
        p.drawText(QRectF(x + 30, y + 2, 140, 18), Qt.AlignmentFlag.AlignVCenter, "Madz AI")
        p.setPen(ui.DIM)
        p.setFont(ui.font(10.5, 600))
        p.drawText(QRectF(r.right() - 150, y + 2, 136, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   "● local · private")
        e = self.entry.geometry()                        # send arrow inside the input
        b = QRectF(e.right() - 26, e.top() + (e.height() - 22) / 2, 22, 22)
        p.setBrush(ui.BLUE if self.entry.text() else QtGui.QColor(255, 255, 255, 40))
        p.drawEllipse(b)
        ui.glyph(p, "send", b.adjusted(5, 5, -5, -5), ui.WHITE)

    def ask(self, text: str | None = None):
        q = (text or self.entry.text()).strip()
        if not q or (self.worker and self.worker.isRunning()):
            return
        self.entry.setText(q)
        self.answer.setText("Thinking…")
        self.run_btn.hide()
        self.worker = AskWorker(q)
        self.worker.done.connect(self.on_answer)
        self.worker.start()

    def on_answer(self, out: str):
        if out.startswith("cmd:"):
            self.cmd = out[4:].strip()
            self.answer.setText(f"I can do that: <code>{html.escape(self.cmd[:90])}</code>")
            self.answer.setTextFormat(Qt.TextFormat.RichText)
            self.run_btn.show()
        else:
            self.cmd = ""
            self.answer.setTextFormat(Qt.TextFormat.PlainText)
            fm = self.answer.fontMetrics()
            self.answer.setText(fm.elidedText(out.replace("\n", " "), Qt.TextElideMode.ElideRight,
                                              self.answer.width() * 2 - 20))
        self.update()

    def run_cmd(self):
        cmd = self.cmd
        if not cmd:
            return
        if DANGER.search(cmd):
            self.answer.setText("That command looks destructive, so I blocked it.")
            self.run_btn.hide()
            return
        safe = cmd.replace("'", "'\\''")
        subprocess.Popen(["konsole", "--separate", "-e", "sh", "-c",
                          f"echo '$ {safe}'; {cmd}; echo; read -n1 -r -p 'Press any key to close…'"],
                         start_new_session=True)
        self.run_btn.hide()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.childAt(e.position().toPoint()) is None:
            # clicking the send arrow asks; anywhere else drags
            g = self.entry.geometry()
            if QtCore.QRect(g.right() - 30, g.top(), 30, g.height()).contains(e.position().toPoint()):
                self.ask()
                return
        super().mousePressEvent(e)

    def extra_actions(self, menu):
        menu.addAction("Open Madz AI Terminal", lambda: mc.spawn("konsole --profile Madz -e madz"))


# ------------------------------------------------------------------ manager
KINDS = {k.wid: k for k in (ClockWidget, CalendarWidget, WeatherWidget, StatsWidget, AIWidget)}
ORDER = ("clock", "calendar", "weather", "stats", "ai")


def default_positions(geo: QtCore.QRect, enabled) -> dict:
    """macOS-style stack in columns from the top-right (keeps the left free for desktop icons
    and the bottom free for the dock)."""
    top, bottom = geo.top() + 18, geo.bottom() - 92
    col_right = geo.right() - 24
    x_right, y = col_right, top
    pos, half = {}, None
    for wid in ORDER:
        if wid not in enabled:
            continue
        w, h = KINDS[wid].size_
        if w == S and half is not None:                       # second small widget of a row
            pos[wid] = [half[0] + S + GAP - PAD, half[1] - PAD]
            half = None
            continue
        if y + h > bottom:                                    # next column to the left
            x_right -= M + GAP
            y = top
        x = x_right - M
        pos[wid] = [x - PAD, y - PAD]
        half = (x, y) if w == S else None
        y += h + GAP
    return pos


class Manager(QtCore.QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = self.load()
        self.widgets: dict[str, DeskWidget] = {}
        self.visible = not self.cfg.get("hidden", False)

    def load(self) -> dict:
        try:
            return json.loads(CONF.read_text())
        except (OSError, ValueError):
            return {"enabled": list(ORDER), "pos": {}}

    def save(self):
        self.cfg["pos"] = {k: [w.x(), w.y()] for k, w in self.widgets.items()}
        self.cfg["enabled"] = [k for k in ORDER if k in self.widgets]
        self.cfg["hidden"] = not self.visible
        try:
            CONF.parent.mkdir(parents=True, exist_ok=True)
            CONF.write_text(json.dumps(self.cfg, indent=1))
        except OSError:
            pass

    def geo(self) -> QtCore.QRect:
        return QtGui.QGuiApplication.primaryScreen().availableGeometry()

    def build(self):
        enabled = [k for k in self.cfg.get("enabled", ORDER) if k in KINDS]
        defaults = default_positions(self.geo(), enabled)
        for wid in enabled:
            self.add(wid, self.cfg.get("pos", {}).get(wid) or defaults[wid])
        if self.visible:
            self.show_all()

    def add(self, wid, pos=None):
        if wid in self.widgets:
            return
        w = KINDS[wid](self)
        if pos is None:
            pos = default_positions(self.geo(), [k for k in ORDER if k in self.widgets or k == wid])[wid]
        w.move(*pos)
        self.widgets[wid] = w
        if self.visible:
            self.show_one(w)

    def show_one(self, w):
        w.show()
        ui.blur_behind(w)

    def remove(self, wid):
        w = self.widgets.pop(wid, None)
        if w:
            w.close()
            w.deleteLater()
        self.save()

    def show_all(self):
        self.visible = True
        for w in self.widgets.values():
            self.show_one(w)

    def hide_all(self):
        self.visible = False
        for w in self.widgets.values():
            w.hide()

    def toggle(self):
        self.hide_all() if self.visible else self.show_all()
        self.save()

    def reset(self):
        pos = default_positions(self.geo(), list(ORDER))
        for wid in ORDER:
            if wid not in self.widgets:
                self.add(wid, pos[wid])
            self.widgets[wid].move(*pos[wid])
        self.show_all()
        self.save()

    def menu(self, w: DeskWidget, at: QtCore.QPoint):
        m = QtWidgets.QMenu()
        w.extra_actions(m)
        if not m.isEmpty():
            m.addSeparator()
        edit = m.addMenu("Edit Widgets")
        for wid in ORDER:
            a = edit.addAction(KINDS[wid].title)
            a.setCheckable(True)
            a.setChecked(wid in self.widgets)
            a.toggled.connect(lambda on, k=wid: self.add(k) or self.save() if on else self.remove(k))
        m.addAction(f"Remove “{w.title}”", lambda: self.remove(w.wid))
        m.addAction("Reset Layout", self.reset)
        m.addSeparator()
        m.addAction("Hide Widgets", lambda: (self.hide_all(), self.save()))
        m.exec(at)

    def command(self, msg: str):
        if msg == "toggle":
            self.toggle()
        elif msg == "show":
            self.show_all()
            self.save()
        elif msg == "hide":
            self.hide_all()
            self.save()
        elif msg == "reset":
            self.reset()
        elif msg == "quit":
            self.app.quit()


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
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")   # XWayland: keep-below + free positioning on Plasma Wayland
    cmd = next((a[2:] for a in argv[1:] if a in ("--toggle", "--show", "--hide", "--reset", "--quit")), "")
    app = QtWidgets.QApplication(argv)
    if send(cmd or "ping"):
        return 0
    if cmd == "quit":
        return 0
    app.setApplicationName("Madz Widgets")
    app.setDesktopFileName("madz-widgets")
    app.setQuitOnLastWindowClosed(False)
    mgr = Manager(app)
    if cmd == "reset":
        mgr.cfg = {"enabled": list(ORDER), "pos": {}}
    if cmd in ("toggle", "show"):
        mgr.visible = True
    elif cmd == "hide":
        mgr.visible = False
    mgr.build()
    mgr.save()

    server = QtNetwork.QLocalServer()
    QtNetwork.QLocalServer.removeServer(SERVER)
    server.listen(SERVER)

    def on_conn():
        c = server.nextPendingConnection()
        if c:
            c.readyRead.connect(lambda c=c: mgr.command(bytes(c.readAll()).decode().strip()))
    server.newConnection.connect(on_conn)
    return app.exec()
