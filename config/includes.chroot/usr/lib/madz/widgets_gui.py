"""Madz Widgets 3 - desktop widgets.

Clock, Calendar, Weather, System and Madz AI widgets that sit on the desktop
under your windows. Each window is exactly its card: one solid surface with a 1px
outer border, no see-through layer around it. The set scales to the screen, snaps
to an even gap and never overlaps, and follows resolution changes. Drag to move
(positions are remembered), right-click to add or remove widgets. `madz-widgets --toggle` shows/hides them, `--reset` restores
the default layout. Config: ~/.config/madz/widgets.json
"""
from __future__ import annotations

import calendar
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, "/usr/lib/madz")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import madz_controls as mc  # noqa: E402
import madz_ui as ui  # noqa: E402
import screen_fit  # noqa: E402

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
S = 164                  # small widget, in design units (scaled to the screen by fit_scale)
GAP = 14
M = 2 * S + GAP          # medium widget width
RAD = 24
LEFT, RIGHT, CENTER, VCENTER = (Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight,
                                Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignVCenter)
PERF = Path("/run/madz/perf.json")


def px_size(size: tuple, k: float) -> tuple[int, int]:
    """Whole pixels, with a medium widget exactly as wide as two small ones plus the gap."""
    s = round(S * k)
    return (s if size[0] == S else 2 * s + round(GAP * k)), s


def light_pc() -> bool:
    """True on a low-end PC (madz-perf "light" tier): fewer repaints, same widgets."""
    try:
        return json.loads(PERF.read_text()).get("tier") == "light"
    except (OSError, ValueError, AttributeError):
        return False


HOME_WIPE = re.compile(r"\b(rm|find|shred)\b[^;&|]*\s[\"']?(~|\$HOME|\$\{HOME\}|/home(/[\w.-]+)?|/)[\"']?/?\.?\*?[\"']?(\s|$|[;&|])")


def dangerous(cmd: str) -> bool:
    """Commands the AI may suggest but this widget never runs: wiping the home folder, disk or system."""
    m = HOME_WIPE.search(cmd)
    if m and (m.group(1) != "find" or "-delete" in cmd or "rm" in cmd):
        return True
    try:
        import nexus_core as nx
        return nx.classify_shell(cmd)[0] == nx.BLOCKED
    except Exception:
        return True          # cannot check it: do not run it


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
    tick_ms = 0              # repeating timer; runs only while the widget is on screen
    app = ""                 # opened by a click (without dragging)

    def __init__(self, mgr: "Manager"):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnBottomHint | Qt.WindowType.NoDropShadowWindowHint)
        self.mgr = mgr
        self.k = 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)   # only for the rounded corners
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(f"Madz Widget - {self.title}")
        self.drag = None
        self.dragged = False
        self._card = None                                 # cached card surface
        self._path = ui.card_path(self.edge(), RAD)
        self._top = ui.top_offset(self._path)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.set_scale(mgr.k)

    def card(self) -> QRectF:
        return QRectF(0, 0, *self.size_)

    def edge(self) -> QRectF:
        """The border line, kept fully inside the window so it is never cut."""
        return self.card().adjusted(1, 1, -1, -1)

    def set_scale(self, k: float):
        self.k = k
        self._card = None
        w, h = px_size(self.size_, k)
        self.sx, self.sy = w / self.size_[0], h / self.size_[1]     # fill whole pixels exactly
        self.setFixedSize(w, h)
        self.update()

    def tick(self):
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        if self.tick_ms:
            self.tick()
            self.timer.start(self.tick_ms)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def surface(self) -> QtGui.QPixmap:
        """The card itself never changes, so it is painted once and reused."""
        dpr = self.devicePixelRatioF()
        if self._card is None or self._card.devicePixelRatio() != dpr:
            pm = QtGui.QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QtGui.QPainter(pm)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.scale(self.sx, self.sy)
            self.background(p, self.edge())
            p.end()
            self._card = pm
        return self._card

    def background(self, p: QtGui.QPainter, r: QRectF):
        ui.card(p, r, RAD)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.drawPixmap(0, 0, self.surface())
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        p.scale(self.sx, self.sy)
        self.draw(p, self.card())

    def draw(self, p: QtGui.QPainter, r: QRectF):
        pass

    def text(self, p, x, y, w, h, s, px, weight=400, color=None, align=LEFT, elide=False):
        p.setPen(color or ui.INK)
        p.setFont(ui.font(px, weight))
        if elide:
            s = p.fontMetrics().elidedText(s, Qt.TextElideMode.ElideRight, int(w))
        p.drawText(QRectF(x, y, w, h), align | VCENTER, s)

    # drag to move, click to open, right-click menu
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.press_at, self.dragged = e.globalPosition().toPoint(), False
        elif e.button() == Qt.MouseButton.RightButton:
            self.mgr.menu(self, e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.drag is None or not e.buttons() & Qt.MouseButton.LeftButton:
            return
        at = e.globalPosition().toPoint()
        if self.dragged or (at - self.press_at).manhattanLength() > 6:
            self.dragged = True
            self.move(at - self.drag)

    def mouseReleaseEvent(self, e):
        if self.drag is None or e.button() != Qt.MouseButton.LeftButton:
            return
        self.drag = None
        if self.dragged:
            self.mgr.dropped(self)
        else:
            self.clicked(e.position() / self.k)

    def clicked(self, at: QPointF):
        if self.app:
            mc.spawn(self.app)

    def extra_actions(self, menu: QtWidgets.QMenu):
        pass


# ------------------------------------------------------------------ Clock
class ClockWidget(DeskWidget):
    """Big time; the card's own outer border fills up once a minute as the seconds pass."""
    wid, title, app = "clock", "Clock", "org.kde.kclock || kclock"
    tick_ms = 1000

    def __init__(self, mgr):
        self.calm = light_pc()
        tz = os.environ.get("TZ") or ""
        if not tz:
            try:
                tz = os.path.realpath("/etc/localtime").split("zoneinfo/")[1]
            except IndexError:
                tz = time.tzname[0]
        self.city = tz.split("/")[-1].replace("_", " ") or "Local time"
        self.ampm = "AP" in QtCore.QLocale().timeFormat(QtCore.QLocale.FormatType.ShortFormat).upper()
        self.shown = None
        super().__init__(mgr)

    def now(self):
        return time.struct_time((2026, 12, 27, 10, 46, 38, 6, 361, 0)) if DEMO else time.localtime()

    def tick(self):
        t = self.now()
        # low-end PC: the border moves every 5 s instead of every second
        key = (t.tm_hour, t.tm_min, t.tm_sec // 5 if self.calm else t.tm_sec)
        if key != self.shown:
            self.shown = key
            self.update()

    def draw(self, p, r):
        t = self.now()
        self.text(p, 18, 18, r.width() - 36, 16, self.city, 12, 600, ui.INK2, elide=True)
        hour = (t.tm_hour % 12 or 12) if self.ampm else t.tm_hour
        s = f"{hour}:{t.tm_min:02d}" if self.ampm else f"{hour:02d}:{t.tm_min:02d}"
        f = ui.font(47, 600)
        f.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, -1.6)
        p.setFont(f)
        p.setPen(ui.INK)
        p.drawText(QRectF(16, 48, r.width() - 26, 58), LEFT | VCENTER, s)
        if self.ampm:
            self.text(p, 18, 18, r.width() - 36, 16, "AM" if t.tm_hour < 12 else "PM", 12, 700, ui.ACCENT, RIGHT)
        self.text(p, 18, 112, r.width() - 36, 16, time.strftime("%A", t), 13, 600)
        self.text(p, 18, 129, r.width() - 36, 16, time.strftime("%-d %B", t), 12, 500, ui.INK2)
        ui.trace(p, self._path, self._top, (t.tm_sec or 60) / 60, ui.ACCENT)


# ------------------------------------------------------------------ Calendar
class CalendarWidget(DeskWidget):
    """This month; scroll or click the arrows for other months, click the name to come back."""
    wid, title = "calendar", "Calendar"
    tick_ms = 30_000

    def __init__(self, mgr):
        self.offset = 0
        self.day = None
        self.wheel = 0
        super().__init__(mgr)

    def today(self):
        return datetime.date(2026, 12, 27) if DEMO else datetime.date.today()

    def tick(self):
        if self.day != self.today():
            self.day = self.today()
            self.offset = 0
            self.update()

    def month(self) -> tuple[int, int]:
        t = self.today()
        m = t.year * 12 + t.month - 1 + self.offset
        return m // 12, m % 12 + 1

    def turn(self, by: int):
        self.offset = max(-1200, min(1200, self.offset + by)) if by else 0
        self.update()

    def clicked(self, at):
        if at.y() < 36:
            self.turn(-1 if self.size_[0] - 50 <= at.x() < self.size_[0] - 28 else
                      1 if at.x() >= self.size_[0] - 28 else 0)

    def wheelEvent(self, e):
        self.wheel += e.angleDelta().y()
        while abs(self.wheel) >= 120:
            step = 120 if self.wheel > 0 else -120
            self.wheel -= step
            self.turn(-1 if step > 0 else 1)

    def draw(self, p, r):
        today = self.today()
        year, month = self.month()
        name = calendar.month_name[month] if year == today.year else f"{calendar.month_abbr[month]} {year}"
        self.text(p, 16, 13, 96, 18, name, 13.5, 700)
        p.setPen(QtGui.QPen(ui.INK2, 1.6, cap=Qt.PenCapStyle.RoundCap, join=Qt.PenJoinStyle.RoundJoin))
        for x, d in ((r.width() - 38, -1), (r.width() - 19, 1)):
            p.drawPolyline(QtGui.QPolygonF([QPointF(x - 2 * d, 18), QPointF(x + 2 * d, 22), QPointF(x - 2 * d, 26)]))
        cw = (r.width() - 24) / 7
        for i, d in enumerate("SMTWTFS"):
            self.text(p, 12 + i * cw, 36, cw, 12, d, 9.5, 700, ui.INK3, CENTER)
        weeks = calendar.Calendar(firstweekday=6).monthdayscalendar(year, month)
        rh = min(19.0, (r.height() - 52 - 11) / len(weeks))
        for wi, week in enumerate(weeks):
            for di, day in enumerate(week):
                if not day:
                    continue
                cell = QRectF(12 + di * cw, 51 + wi * rh, cw, rh)
                now = self.offset == 0 and day == today.day
                if now:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(ui.ACCENT)
                    if ui.KNIGHT:       # square-cut "today" plate
                        p.drawPath(ui.plate_path(QRectF(cell.center().x() - 9.5, cell.center().y() - 8.5, 19, 17), 6))
                    else:
                        p.drawEllipse(cell.center(), 9.2, 9.2)
                p.setPen(ui.ON_ACCENT if now else ui.INK2 if di in (0, 6) else ui.INK)
                p.setFont(ui.font(10.5, 700 if now else 500))
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter, str(day))


# ------------------------------------------------------------------ Weather
class WeatherFetch(QtCore.QThread):
    got = QtCore.pyqtSignal(object)

    def run(self):
        self.got.emit(DEMO_WEATHER if DEMO else mc.weather())


class WeatherWidget(DeskWidget):
    """Now, and the next hours as one silk thread that rises and falls with the temperature."""
    wid, title, app = "weather", "Weather", "kweather"
    size_ = (M, S)

    def __init__(self, mgr):
        self.data = None
        self.loading = True
        self.th = None
        super().__init__(mgr)
        self.again = QtCore.QTimer(self, singleShot=True)
        self.again.timeout.connect(self.fetch)
        self.fetch()

    def fetch(self):
        if self.th is not None and self.th.isRunning():
            return
        self.th = WeatherFetch(self)
        self.th.got.connect(self.got)
        self.th.start()

    def got(self, d):
        self.loading = False
        self.data = d
        # no internet yet: look again every minute, so it fills in soon after Wi-Fi connects
        self.again.start(30 * 60_000 if d or not mc.weather_allowed() else 60_000)
        self.update()

    def draw(self, p, r):
        d = self.data
        w = r.width()
        if not d:
            self.text(p, 18, 14, w - 36, 18, "Weather", 13.5, 600)
            ui.weather_icon(p, "partly", QRectF(w - 50, 14, 32, 32))
            msg = ("Getting your forecast…" if self.loading else
                   "Weather is off. Turn it on in Madz Setup › Privacy." if not mc.weather_allowed() else
                   "No internet right now. This fills in by itself when you connect.")
            p.setPen(ui.INK2)
            p.setFont(ui.font(12.5))
            p.drawText(QRectF(18, 62, w - 36, 60), Qt.TextFlag.TextWordWrap, msg)
            return
        self.text(p, 18, 14, 180, 18, d["place"], 13.5, 600, elide=True)
        self.text(p, 16, 32, 110, 46, f"{d['temp']}°", 40, 500)
        ui.weather_icon(p, d["kind"], QRectF(w - 48, 12, 30, 30))
        self.text(p, w - 208, 44, 190, 16, d["desc"], 12, 600, align=RIGHT, elide=True)
        self.text(p, w - 208, 60, 190, 16, f"{d['hi']}° high   {d['lo']}° low", 12, 500, ui.INK2, RIGHT)
        hours = (d.get("hours") or [])[:5]
        if len(hours) < 2:
            return
        lo, hi = min(h["temp"] for h in hours), max(h["temp"] for h in hours)
        colw = (w - 36) / len(hours)
        pts = [QPointF(18 + (i + 0.5) * colw, 125 - 17 * ((h["temp"] - lo) / (hi - lo) if hi > lo else 0.5))
               for i, h in enumerate(hours)]
        thread = QtGui.QPainterPath(QPointF(18, pts[0].y()))
        for a, b in zip([QPointF(18, pts[0].y())] + pts, pts + [QPointF(w - 18, pts[-1].y())]):
            mid = (a.x() + b.x()) / 2
            thread.cubicTo(QPointF(mid, a.y()), QPointF(mid, b.y()), b)
        g = QtGui.QLinearGradient(18, 0, w - 18, 0)
        g.setColorAt(0, ui.CYAN)
        g.setColorAt(1, ui.MAGENTA)
        p.setPen(QtGui.QPen(QtGui.QBrush(g), 2.4, cap=Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(thread)
        for i, (h, pt) in enumerate(zip(hours, pts)):
            x = 18 + i * colw
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ui.INK)
            p.drawEllipse(pt, 2.6, 2.6)
            self.text(p, x, pt.y() - 21, colw, 15, f"{h['temp']}°", 12, 600, align=CENTER)
            self.text(p, x, 136, colw, 14, h["label"], 10.5, 500, ui.INK2, CENTER)

    def extra_actions(self, menu):
        menu.addAction("Refresh Weather", lambda: (mc.CACHE.joinpath("weather.json").unlink(missing_ok=True),
                                                   self.fetch()))


# ------------------------------------------------------------------ System
class StatsWidget(DeskWidget):
    wid, title, app = "stats", "System", "plasma-systemmonitor"
    size_ = (M, S)

    def __init__(self, mgr):
        self.tick_ms = 4000 if light_pc() else 2000
        self.rings: list = []
        self.up = ""
        super().__init__(mgr)

    def read(self) -> tuple[str, list]:
        """(uptime, [(label, percent for the ring, text inside)])"""
        if DEMO:
            return "up 2h 14m", [("CPU", 23, "23%"), ("Memory", 41, "41%"), ("Disk", 37, "37%"), ("Battery", 86, "86%")]
        rings = [(n, v, f"{v}%") for n, v in (("CPU", mc.cpu_percent()), ("Memory", mc.mem_percent()[0]),
                                              ("Disk", mc.disk_percent()[0]))]
        bat, temp = mc.battery(), None
        if bat:
            rings.append(("Charging" if bat[1] else "Battery", bat[0], f"{bat[0]}%"))
        else:
            temp = mc.cpu_temp()
            if temp is not None:
                rings.append(("CPU heat", min(100, temp), f"{temp}°"))
            else:                    # desktops/VMs without a sensor: show something that is really there
                kb = mc.net_down_kb()
                rings.append(("Download", min(100, round(kb / 125)), f"{kb}K" if kb < 1000 else f"{kb / 1024:.1f}M"))
        return mc.uptime_text(), rings

    def tick(self):
        try:
            new = self.read()
        except Exception:
            return
        if new != (self.up, self.rings):     # nothing moved: no repaint
            self.up, self.rings = new
            self.update()

    def colour(self, label, pct):
        if label == "Battery":
            return ui.BAD if pct <= 15 else ui.WARN if pct <= 30 else ui.OK_
        if label in ("Charging", "Download"):
            return ui.OK_ if label == "Charging" else ui.CYAN
        return ui.BAD if pct >= 92 else ui.WARN if pct >= 80 else ui.ACCENT

    def draw(self, p, r):
        self.text(p, 18, 14, 160, 18, "System", 13.5, 600)
        self.text(p, r.width() - 178, 14, 160, 18, self.up, 12, 500, ui.INK2, RIGHT)
        cols, rad = (r.width() - 28) / 4, 29
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, (label, pct, inside) in enumerate(self.rings):
            c = QPointF(14 + cols * (i + 0.5), 84)
            box = QRectF(c.x() - rad, c.y() - rad, 2 * rad, 2 * rad)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QtGui.QPen(ui.TRACK, 5.5))
            p.drawEllipse(box)
            if pct:
                p.setPen(QtGui.QPen(self.colour(label, pct), 5.5, cap=Qt.PenCapStyle.RoundCap))
                p.drawArc(box, 90 * 16, -int(5760 * min(pct, 100) / 100))
            self.text(p, box.left(), c.y() - 10, 2 * rad, 20, inside, 13.5, 700, align=CENTER)
            self.text(p, c.x() - cols / 2, 126, cols, 16, label, 11.5, 500, ui.INK2, CENTER)


# ------------------------------------------------------------------ Madz AI
def pc_check() -> str:
    """Instant, offline answer for the 'PC check' chip."""
    mem, total = mc.mem_percent()
    disk, dtotal = mc.disk_percent()
    state = "Memory is nearly full, close an app or two." if mem >= 88 else \
        "Disk is nearly full, time to clean up." if disk >= 90 else "All good."
    return f"CPU {mc.cpu_percent()}%, memory {mem}% of {total:.0f} GB, disk {disk}% of {dtotal:.0f} GB. {state}"


class AskWorker(QtCore.QThread):
    done = QtCore.pyqtSignal(str)

    def __init__(self, prompt, parent=None):
        super().__init__(parent)
        self.prompt = prompt

    def quick(self) -> str | None:
        """Things Madz can do or answer at once, without waiting for the AI model."""
        if self.prompt == AIWidget.CHIPS[0]:
            return pc_check()
        try:
            import nexus_core as nx
            steps = nx.rule_plan(self.prompt)
        except Exception:
            return None
        if not steps or any(nx.classify(s).risk != nx.SAFE for s in steps):
            return None          # needs the AI, or a yes from the user first
        return " ".join((nx.execute_step(s) or s.say).strip() for s in steps) or "Done."

    def run(self):
        if DEMO:
            self.done.emit("Your CPU is cool at 23% and memory is 41% used. All good, Dev!")
            return
        try:
            out = self.quick()
        except Exception as e:
            out = f"That did not work: {str(e)[:80]}"
        if out:
            self.done.emit(out)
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


def ai_css(k: float) -> str:
    """Input, chips and answer in the card's own colours, at the widget's scale."""
    def c(q: QtGui.QColor, a: int | None = None) -> str:
        return f"rgba({q.red()},{q.green()},{q.blue()},{q.alpha() if a is None else a})"
    r = 3 if ui.KNIGHT else 9 if ui.SWING else 15
    px = lambda v: f"{max(1, round(v * k))}px"  # noqa: E731
    return f"""
QWidget {{ font-family: Inter; color: {c(ui.INK)}; background: transparent; }}
QLineEdit {{ background: {c(ui.TRACK)}; border: 1px solid {c(ui.CARD_EDGE)}; border-radius: {px(r)};
    padding: 0 {px(36)} 0 {px(12)}; font-size: {px(12.5)}; min-height: {px(30)}; max-height: {px(30)};
    selection-background-color: {c(ui.ACCENT, 110)}; }}
QLineEdit:focus {{ border: 1px solid {c(ui.ACCENT)}; }}
QPushButton {{ font-size: {px(11.5)}; font-weight: 600; border-radius: {px(min(r, 12))};
    padding: 0 {px(11)}; min-height: {px(24)}; max-height: {px(24)}; }}
QPushButton#chip {{ background: {c(ui.TRACK)}; border: 1px solid {c(ui.CARD_EDGE)}; }}
QPushButton#chip:hover, QPushButton#chip:focus {{ border-color: {c(ui.ACCENT)}; }}
QPushButton#run {{ background: {c(ui.ACCENT)}; border: 1px solid {c(ui.ACCENT)}; color: {c(ui.ON_ACCENT)}; }}
QLabel#answer {{ font-size: {px(12)}; color: {c(ui.INK2)}; }}
"""


class AIWidget(DeskWidget):
    """Ask or tell Madz. While it thinks, a light runs around the card's outer border."""
    wid, title = "ai", "Madz AI"
    size_ = (M, S)
    CHIPS = ("PC check", "Dark mode on" if ui.LIGHT else "Light mode on", "Screenshot")

    def __init__(self, mgr):
        self.worker = None
        self.cmd = ""
        self.full = ""
        self.run_at = 0.0
        super().__init__(mgr)
        self.spin = QtCore.QTimer(self, interval=100 if light_pc() else 40)
        self.spin.timeout.connect(self.spin_step)
        self.entry = QtWidgets.QLineEdit(self)
        self.entry.setPlaceholderText("Ask or tell Madz… Tamil, Tanglish, English")
        self.entry.returnPressed.connect(self.ask)
        self.entry.textChanged.connect(lambda _t: self.update())
        self.answer = QtWidgets.QLabel(self)
        self.answer.setObjectName("answer")
        self.answer.setWordWrap(True)
        self.answer.setTextFormat(Qt.TextFormat.PlainText)
        self.answer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.answer.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.chips = []
        for txt in self.CHIPS:
            b = QtWidgets.QPushButton(txt, self)
            b.setObjectName("chip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, t=txt: self.ask(t))
            self.chips.append(b)
        self.run_btn = QtWidgets.QPushButton("Run it", self)
        self.run_btn.setObjectName("run")
        self.run_btn.clicked.connect(self.run_cmd)
        self.run_btn.hide()
        self.full = self.tip()
        self.set_scale(self.k)

    def set_scale(self, k):
        super().set_scale(k)
        if not hasattr(self, "run_btn"):
            return
        self.setStyleSheet(ai_css(k))
        w = self.size_[0]
        self.entry.setGeometry(QtCore.QRect(round(16 * k), round(44 * k), round((w - 32) * k), round(32 * k)))
        self.answer.setGeometry(QtCore.QRect(round(18 * k), round(84 * k), round((w - 36) * k), round(34 * k)))
        x = round(16 * k)
        for b in (*self.chips, self.run_btn):
            b.ensurePolished()
            b.adjustSize()
            b.move(x, round(124 * k))
            x += b.width() + round(7 * k) if b is not self.run_btn else 0
        self.run_btn.move(self.chips[0].pos())
        self.say(self.full)

    def tip(self) -> str:
        if ai is not None and not DEMO:
            try:
                tips = ai.suggestions()
                if tips:
                    return tips[0]
            except Exception:
                pass
        return "Runs on your PC, private. Try “volume 40” or “firefox open pannu”."

    def say(self, text: str):
        """Two lines on the card; the whole answer is in the tooltip and one click away."""
        self.full = text
        one = " ".join(text.split())
        fm, width = self.answer.fontMetrics(), self.answer.width()
        fits = lambda s: fm.boundingRect(QtCore.QRect(0, 0, width, 9999),  # noqa: E731
                                         Qt.TextFlag.TextWordWrap, s).height() <= fm.lineSpacing() * 2 + 2
        shown = one
        while shown and not fits(shown + ("…" if shown != one else "")):
            shown = shown[:-4].rstrip()
        self.answer.setText(shown + ("…" if shown != one else ""))
        self.setToolTip(text if shown != one else "")

    def spin_step(self):
        self.run_at = (self.run_at + (0.022 if self.spin.interval() > 50 else 0.009)) % 1.0
        self.update()

    def draw(self, p, r):
        orb = QRectF(16, 13, 22, 22)
        g = QtGui.QLinearGradient(orb.topLeft(), orb.bottomRight())
        g.setColorAt(0, ui.CYAN)
        g.setColorAt(1, ui.MAGENTA)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(orb)
        ui.glyph(p, "sparkle", orb.adjusted(4, 4, -4, -4), ui.WHITE)
        self.text(p, 46, 15, 140, 18, "Madz AI", 13.5, 600)
        self.text(p, r.width() - 156, 15, 140, 18, "Thinking…" if self.spin.isActive() else "On this PC",
                  11.5, 500, ui.INK2, RIGHT)
        if self.spin.isActive():
            ui.trace(p, self._path, self.run_at, 0.22, ui.ACCENT, 2.4)

    def ask(self, text: str | None = None):
        q = (text or self.entry.text()).strip()
        if not q or (self.worker and self.worker.isRunning()):
            return
        self.entry.setText(q)
        self.show_run(False)
        self.say("")
        self.spin.start()
        self.worker = AskWorker(q, self)
        self.worker.done.connect(self.on_answer)
        self.worker.start()

    def show_run(self, on: bool):
        self.run_btn.setVisible(on)
        for b in self.chips:
            b.setVisible(not on)

    def on_answer(self, out: str):
        self.spin.stop()
        if out.startswith("cmd:"):
            self.cmd = out[4:].strip()
            self.say(f"I can do that with: {self.cmd}")
            self.show_run(True)
        else:
            self.cmd = ""
            self.entry.clear()
            self.say(out)
        self.update()

    def run_cmd(self):
        cmd, self.cmd = self.cmd, ""
        self.show_run(False)
        if not cmd:
            return
        if dangerous(cmd):
            self.say("That command looks destructive, so I blocked it.")
            return
        subprocess.Popen(["konsole", "--separate", "-e", "bash", "-c",
                          f"echo {shlex.quote('$ ' + cmd)}; {cmd}\necho; read -n1 -r -p 'Press any key to close…'"],
                         start_new_session=True)
        self.entry.clear()

    def clicked(self, at):
        if at.y() < 40 or 82 < at.y() < 122:
            mc.spawn("/usr/local/bin/jarvis")

    def extra_actions(self, menu):
        menu.addAction("Open Madz AI Terminal", lambda: mc.spawn("konsole --profile Madz -e madz"))


# ------------------------------------------------------------------ layout (pure functions, tested)
KINDS = {k.wid: k for k in (ClockWidget, CalendarWidget, WeatherWidget, StatsWidget, AIWidget)}
ORDER = ("clock", "calendar", "weather", "stats", "ai")
STACK = 4 * S + 3 * GAP          # height of the whole set in one column


def work_area(geo: QtCore.QRect) -> QtCore.QRect:
    """Where widgets may go: the screen minus the bars and room for the auto-hiding dock."""
    top = 16
    return geo.adjusted(18, top, -18, -(screen_fit.dock_height(geo.width(), geo.height()) + 26))


def fit_scale(geo: QtCore.QRect, text: float = 1.0) -> float:
    """One size for all widgets so the set fits this screen: smaller on a netbook, bigger on 4K."""
    a = work_area(geo)
    want = max(1.0, geo.height() / 1080) * text
    k = min(want, a.height() / STACK)
    k = max(k, min(want, 0.84 * text))       # stay readable: wrap to a second column instead
    k = min(k, a.width() / M, a.height() / S)
    one_column = k * STACK <= a.height() + 0.5
    k = int(k * 1000) / 1000
    while one_column and 4 * round(S * k) + 3 * round(GAP * k) > a.height():     # rounding must not add a column
        k -= 0.001
    return round(k, 3)


def sizes(k: float) -> dict:
    return {wid: px_size(c.size_, k) for wid, c in KINDS.items()}


def default_positions(geo: QtCore.QRect, enabled, k: float = 1.0) -> dict:
    """Columns from the top-right (keeps the left free for desktop icons)."""
    a, gap, dim = work_area(geo), round(GAP * k), sizes(k)
    s, m = px_size((S, S), k)[0], px_size((M, S), k)[0]
    right, y, half, pos = a.right() + 1, a.top(), None, {}
    for wid in (w for w in ORDER if w in enabled):
        w, h = dim[wid]
        if w == s and half is not None:                  # second small widget of a row
            pos[wid] = [right - s, half]
            half = None
            continue
        if y + h > a.bottom() + 1 and y > a.top():       # next column to the left
            right -= m + gap
            y = a.top()
        pos[wid] = [right - m, y]
        half = y if w == s else None
        y += h + gap
    return pos


def settle(rect: QtCore.QRect, others: list, area: QtCore.QRect, gap: int) -> QtCore.QPoint:
    """Where a dropped widget lands: on the screen, lined up with its neighbours, never on top of one."""
    w, h = rect.width(), rect.height()
    max_x, max_y = max(area.left(), area.right() + 1 - w), max(area.top(), area.bottom() + 1 - h)

    def clamp(x, y):
        return min(max(x, area.left()), max_x), min(max(y, area.top()), max_y)

    def free(x, y):
        me = QtCore.QRect(x, y, w, h).adjusted(-gap, -gap, gap, gap)
        return not any(me.intersects(o) for o in others)

    x0, y0 = clamp(rect.x(), rect.y())
    xs, ys = {area.left(), max_x}, {area.top(), max_y}
    for o in others:
        xs |= {o.left(), o.right() + 1 - w, o.right() + 1 + gap, o.left() - gap - w}
        ys |= {o.top(), o.bottom() + 1 - h, o.bottom() + 1 + gap, o.top() - gap - h}
    near = 14
    snap_x = min((x for x in xs if abs(x - x0) <= near), key=lambda x: abs(x - x0), default=x0)
    snap_y = min((y for y in ys if abs(y - y0) <= near), key=lambda y: abs(y - y0), default=y0)
    spots = [clamp(snap_x, snap_y), (x0, y0)]
    spots += sorted({clamp(x, y) for x in xs | {x0} for y in ys | {y0}},
                    key=lambda c: (c[0] - x0) ** 2 + (c[1] - y0) ** 2)
    for x, y in spots:
        if free(x, y):
            return QtCore.QPoint(x, y)
    return QtCore.QPoint(x0, y0)             # screen completely full


# ------------------------------------------------------------------ manager
class Manager(QtCore.QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = self.load()
        self.widgets: dict[str, DeskWidget] = {}
        self.visible = not self.cfg.get("hidden", False)
        self.k = 1.0
        self.relayout = QtCore.QTimer(self, singleShot=True, interval=350)
        self.relayout.timeout.connect(self.arrange)
        self.screen = None
        app.primaryScreenChanged.connect(self.watch_screen)
        self.watch_screen()
        self.k = self.scale()

    # ---- screen
    def watch_screen(self, *_):
        scr = QtGui.QGuiApplication.primaryScreen()
        if scr is None or scr is self.screen:
            return
        if self.screen is not None:
            try:
                self.screen.availableGeometryChanged.disconnect(self.screen_changed)
            except (TypeError, RuntimeError):      # that monitor is already gone
                pass
        self.screen = scr
        scr.availableGeometryChanged.connect(self.screen_changed)
        self.relayout.start()

    def screen_changed(self, *_):
        self.relayout.start()

    def geo(self) -> QtCore.QRect:
        return QtGui.QGuiApplication.primaryScreen().availableGeometry()

    def scale(self) -> float:
        try:
            import madz_style
            text = madz_style.text_scale()
        except Exception:
            text = 1.0
        return fit_scale(self.geo(), text)

    # ---- config: only widgets the user moved are stored, as a share of the free space, so they
    # land in the same corner on any screen. (Older configs held raw pixels: start fresh.)
    def load(self) -> dict:
        cfg = {}
        try:
            cfg = json.loads(CONF.read_text())
        except (OSError, ValueError):
            pass
        if not isinstance(cfg, dict):
            cfg = {}
        en = cfg.get("enabled")
        return {"v": 3, "enabled": [k for k in ORDER if k in en] if isinstance(en, list) else list(ORDER),
                "hidden": bool(cfg.get("hidden")),
                "at": dict(cfg.get("at") or {}) if cfg.get("v") == 3 else {}}

    def save(self):
        self.cfg["enabled"] = [k for k in ORDER if k in self.widgets]
        self.cfg["hidden"] = not self.visible
        try:
            CONF.parent.mkdir(parents=True, exist_ok=True)
            CONF.write_text(json.dumps(self.cfg, indent=1))
        except OSError:
            pass

    # ---- layout
    def build(self):
        for wid in self.cfg["enabled"]:
            self.widgets[wid] = KINDS[wid](self)
        self.arrange()
        if self.visible:
            self.show_all()

    def arrange(self):
        """Size and place everything for the current screen."""
        self.k = self.scale()
        geo = self.geo()
        area, gap, dim = work_area(geo), round(GAP * self.k), sizes(self.k)
        pos = default_positions(geo, list(self.widgets), self.k)
        placed: list = []
        order = sorted(self.widgets, key=lambda w: w not in self.cfg["at"])      # the user's own spots first
        for wid in order:
            w = self.widgets[wid]
            if w.k != self.k:
                w.set_scale(self.k)
            x, y = pos[wid]
            at = self.cfg["at"].get(wid)
            if at:
                x = area.left() + round(at[0] * max(0, area.width() - dim[wid][0]))
                y = area.top() + round(at[1] * max(0, area.height() - dim[wid][1]))
            rect = QtCore.QRect(x, y, *dim[wid])
            grown = rect.adjusted(1 - gap, 1 - gap, gap - 1, gap - 1)
            if at or any(grown.intersects(o) for o in placed):
                rect.moveTopLeft(settle(rect, placed, area, gap))
            w.move(rect.topLeft())
            placed.append(rect)

    def dropped(self, w: DeskWidget):
        area, gap = work_area(self.geo()), round(GAP * self.k)
        others = [QtCore.QRect(o.pos(), o.size()) for o in self.widgets.values() if o is not w]
        pt = settle(QtCore.QRect(w.pos(), w.size()), others, area, gap)
        w.move(pt)
        # keep the rest exactly where they are now, also after a restart
        for wid, o in self.widgets.items():
            fx = (o.x() - area.left()) / max(1, area.width() - o.width())
            fy = (o.y() - area.top()) / max(1, area.height() - o.height())
            self.cfg["at"][wid] = [round(fx, 5), round(fy, 5)]
        self.save()

    def add(self, wid):
        if wid in self.widgets or wid not in KINDS:
            return
        self.widgets[wid] = KINDS[wid](self)
        self.arrange()
        if self.visible:
            self.widgets[wid].show()
        self.save()

    def remove(self, wid):
        w = self.widgets.pop(wid, None)
        self.cfg["at"].pop(wid, None)
        if w:
            w.close()
            w.deleteLater()
        self.arrange()
        self.save()

    def show_all(self):
        self.visible = True
        for w in self.widgets.values():
            w.show()

    def hide_all(self):
        self.visible = False
        for w in self.widgets.values():
            w.hide()

    def toggle(self):
        self.hide_all() if self.visible else self.show_all()
        self.save()

    def reset(self):
        self.cfg["at"] = {}
        for wid in ORDER:
            if wid not in self.widgets:
                self.widgets[wid] = KINDS[wid](self)
        self.arrange()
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
            a.toggled.connect(lambda on, k=wid: self.add(k) if on else self.remove(k))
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
        elif msg == "reload":            # new colours: start over in place (same process, no gap)
            QtCore.QTimer.singleShot(250, lambda: os.execv(sys.executable, [sys.executable, *sys.argv[:1]]))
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
    cmd = next((a[2:] for a in argv[1:] if a in ("--toggle", "--show", "--hide", "--reset", "--reload", "--quit")), "")
    sys.excepthook = lambda *e: traceback.print_exception(*e)   # one failed action must not close the widgets
    ui.own_look()
    app = QtWidgets.QApplication(argv)
    if send(cmd or "ping"):
        return 0
    if cmd in ("quit", "reload"):
        return 0
    app.setApplicationName("Madz Widgets")
    app.setDesktopFileName("madz-widgets")
    app.setQuitOnLastWindowClosed(False)
    try:
        import madz_style
        madz_style.polish(app)               # menus and tooltips match the cards
        app.setStyleSheet(madz_style.menu_qss())
    except Exception:
        pass
    mgr = Manager(app)
    if cmd == "reset":
        mgr.cfg.update(enabled=list(ORDER), at={})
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
