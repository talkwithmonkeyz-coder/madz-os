"""Madz Hub - a glanceable macOS-style dashboard.

Clock, weather, system vitals, an AI tip, and one-tap launchers. Opens with
Meta+H. Everything is best-effort and offline-safe.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, "/usr/lib/madz")
try:
    import madz_ai as ai
except Exception:
    ai = None

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

import madz_style as S  # noqa: E402  Madz Design System

P = S.palette()
CSS = S.qss() + f"""
#clock {{ font-size:56px; font-weight:300; letter-spacing:-2px; }}
#date {{ color:{P['text2']}; font-size:14px; font-weight:500; }}
#greet {{ font-size:20px; font-weight:700; }}
#big {{ font-size:22px; font-weight:600; }}
#tip {{ color:{P['text2']}; font-size:13px; line-height:150%; }}
#pct {{ color:{P['text2']}; font-size:12px; font-weight:600; }}
QPushButton#launch {{ border-radius:12px; padding:12px 6px; font-weight:600; font-size:13px; }}
"""


def read_cpu():
    def snap():
        with open("/proc/stat") as f:
            p = f.readline().split()[1:]
        p = list(map(int, p))
        idle = p[3] + p[4]
        return sum(p), idle
    t1, i1 = snap(); time.sleep(0.12); t2, i2 = snap()
    dt = t2 - t1
    return 0 if dt <= 0 else int(100 * (1 - (i2 - i1) / dt))


def read_mem():
    m = {}
    for ln in open("/proc/meminfo"):
        k, v = ln.split(":")[0], ln.split()[1]
        m[k] = int(v)
    total = m["MemTotal"]; avail = m.get("MemAvailable", m["MemFree"])
    return int(100 * (total - avail) / total), total // 1024 // 1024


def read_disk():
    s = os.statvfs("/")
    used = (s.f_blocks - s.f_bfree) * s.f_frsize
    total = s.f_blocks * s.f_frsize
    return int(100 * used / total), total // (1024**3)


def weather_allowed() -> bool:
    """Madz Setup > Privacy > 'Location for weather' ([privacy] weather = no turns it off)."""
    import configparser
    cp = configparser.ConfigParser()
    cp.read(os.path.expanduser("~/.config/madz/madz.conf"))
    return cp.get("privacy", "weather", fallback="yes").lower() not in ("no", "off", "false", "0")


class Weather(QtCore.QThread):
    got = QtCore.pyqtSignal(str)

    def run(self):
        try:
            req = urllib.request.Request("https://wttr.in/?format=%c+%t+%l",
                                         headers={"User-Agent": "curl/8"})
            self.got.emit(urllib.request.urlopen(req, timeout=6).read().decode().strip())
        except Exception:
            self.got.emit("—  (offline)")


def greeting() -> str:
    h = time.localtime().tm_hour
    part = "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"
    name = (os.environ.get("USER") or "").capitalize()
    try:
        import pwd
        name = (pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0] or name).split()[0]
    except Exception:
        pass
    return f"{part}, {name}" if name else part


class Hub(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Dialog)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        m = S.frameless_margin()
        self.resize(580 + 2 * m, 500 + 2 * m)

        card = QtWidgets.QFrame(); card.setObjectName("card"); S.shadow(card)
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(m, m, m, m); outer.addWidget(card)
        g = QtWidgets.QGridLayout(card); g.setContentsMargins(24, 22, 24, 24); g.setSpacing(12)

        # greeting header
        hello = QtWidgets.QLabel(greeting()); hello.setObjectName("greet")
        g.addWidget(hello, 0, 0, 1, 2)
        g.setRowStretch(5, 1)

        # clock tile
        ct = self._tile(); cl = QtWidgets.QVBoxLayout(ct); cl.setContentsMargins(18, 14, 18, 16)
        self.clock = QtWidgets.QLabel(); self.clock.setObjectName("clock")
        self.date = QtWidgets.QLabel(); self.date.setObjectName("date")
        cl.addWidget(self.clock); cl.addWidget(self.date)
        g.addWidget(ct, 1, 0)

        # weather tile
        wt = self._tile(); wl = QtWidgets.QVBoxLayout(wt); wl.setContentsMargins(18, 14, 18, 16)
        wl.addWidget(self._h("WEATHER")); self.weather = QtWidgets.QLabel("…"); self.weather.setObjectName("big")
        self.weather.setWordWrap(True); wl.addWidget(self.weather); wl.addStretch(1)
        g.addWidget(wt, 1, 1)

        # vitals tile
        vt = self._tile(); vl = QtWidgets.QVBoxLayout(vt); vl.setContentsMargins(18, 14, 18, 16); vl.setSpacing(10)
        vl.addWidget(self._h("SYSTEM"))
        self.cpu = self._bar(vl, "CPU"); self.mem = self._bar(vl, "Memory"); self.dsk = self._bar(vl, "Disk")
        g.addWidget(vt, 2, 0, 1, 2)

        # AI tip tile
        tt = self._tile(); tl = QtWidgets.QVBoxLayout(tt); tl.setContentsMargins(18, 14, 18, 16)
        tl.addWidget(self._h("MADZ AI")); self.tip = QtWidgets.QLabel("…"); self.tip.setObjectName("tip")
        self.tip.setWordWrap(True); tl.addWidget(self.tip); tl.addStretch(1)
        g.addWidget(tt, 3, 0, 1, 2)

        # quick launchers
        qrow = QtWidgets.QHBoxLayout()
        for label, cmd in (("Spotlight", "madz-spotlight"), ("Voice", "madz-voice"),
                           ("Terminal", "konsole --profile Madz -e madz"),
                           ("Time Machine", "konsole -e madz-timemachine list"),
                           ("Settings", "systemsettings")):
            b = QtWidgets.QPushButton(label); b.setObjectName("launch")
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, c=cmd: (subprocess.Popen(c, shell=True, start_new_session=True), self.close()))
            qrow.addWidget(b)
        g.addLayout(qrow, 4, 0, 1, 2)

        self.tick(); self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(2000)
        if weather_allowed():
            self.w = Weather(); self.w.got.connect(self.weather.setText); self.w.start()
        else:
            self.weather.setText("Off  (Privacy: location)")
        if ai is not None:
            try:
                tips = ai.suggestions()
                self.tip.setText("• " + "\n• ".join(tips[:3]) if tips else "All systems nominal.")
            except Exception:
                self.tip.setText("All systems nominal.")
        self.center()

    def _tile(self):
        t = QtWidgets.QFrame(); t.setObjectName("tile"); return t

    def _h(self, txt):
        lbl = QtWidgets.QLabel(txt); lbl.setObjectName("h"); return lbl

    def _bar(self, lay, name):
        row = QtWidgets.QHBoxLayout(); row.setSpacing(12)
        lab = QtWidgets.QLabel(name); lab.setObjectName("muted")
        lab.setMinimumWidth(lab.fontMetrics().horizontalAdvance("Memory") + S.GAP["tight"])
        bar = QtWidgets.QProgressBar(); bar.setTextVisible(False)
        pct = QtWidgets.QLabel("0%"); pct.setObjectName("pct"); pct.setFixedWidth(36)
        pct.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        bar.valueChanged.connect(lambda v, p=pct: p.setText(f"{v}%"))
        row.addWidget(lab); row.addWidget(bar, 1); row.addWidget(pct); lay.addLayout(row); return bar

    def tick(self):
        self.clock.setText(time.strftime("%H:%M"))
        self.date.setText(time.strftime("%A, %d %B"))
        try:
            self.cpu.setValue(read_cpu()); m, _ = read_mem(); self.mem.setValue(m)
            d, _ = read_disk(); self.dsk.setValue(d)
        except Exception:
            pass

    def center(self):
        scr = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.move(scr.center().x() - self.width() // 2, scr.center().y() - self.height() // 2)

    def keyPressEvent(self, e):
        if e.key() == QtCore.Qt.Key.Key_Escape:
            self.close()


def run() -> int:
    S.own_look()
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Hub")
    app.setDesktopFileName("madz-hub")
    app.setWindowIcon(QtGui.QIcon(S.icon_path("madz-hub")))
    S.polish(app)
    w = Hub(); w.show(); w.activateWindow(); w.raise_()
    return app.exec()
