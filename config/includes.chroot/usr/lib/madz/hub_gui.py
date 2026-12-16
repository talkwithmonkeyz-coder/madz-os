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

CSS = """
* { font-family:'Inter','Noto Sans',sans-serif; color:#eaf2ff; }
#card { background:rgba(16,20,30,0.93); border:1px solid rgba(255,255,255,0.12); border-radius:22px; }
#tile { background:rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.07); border-radius:16px; }
#clock { font-size:52px; font-weight:800; }
#date { color:#9fb2cc; font-size:15px; }
#h { color:#7f8ca3; font-size:12px; font-weight:700; letter-spacing:1px; }
#big { font-size:26px; font-weight:700; }
#tip { color:#bfe9ff; font-size:14px; }
QProgressBar { background:rgba(255,255,255,0.08); border:none; border-radius:6px; height:10px; text-align:center; }
QProgressBar::chunk { background:#00c8ff; border-radius:6px; }
QPushButton { background:rgba(0,200,255,0.10); border:1px solid rgba(0,200,255,0.25); border-radius:12px; padding:10px; font-weight:700; }
QPushButton:hover { background:rgba(0,200,255,0.20); }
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


class Hub(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Dialog)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        self.resize(560, 560)

        card = QtWidgets.QFrame(); card.setObjectName("card")
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(card)
        g = QtWidgets.QGridLayout(card); g.setContentsMargins(22, 22, 22, 22); g.setSpacing(14)

        # clock tile
        ct = self._tile(); cl = QtWidgets.QVBoxLayout(ct)
        self.clock = QtWidgets.QLabel(); self.clock.setObjectName("clock")
        self.date = QtWidgets.QLabel(); self.date.setObjectName("date")
        cl.addWidget(self.clock); cl.addWidget(self.date)
        g.addWidget(ct, 0, 0)

        # weather tile
        wt = self._tile(); wl = QtWidgets.QVBoxLayout(wt)
        wl.addWidget(self._h("WEATHER")); self.weather = QtWidgets.QLabel("…"); self.weather.setObjectName("big")
        self.weather.setWordWrap(True); wl.addWidget(self.weather); wl.addStretch(1)
        g.addWidget(wt, 0, 1)

        # vitals tile
        vt = self._tile(); vl = QtWidgets.QVBoxLayout(vt)
        vl.addWidget(self._h("SYSTEM"))
        self.cpu = self._bar(vl, "CPU"); self.mem = self._bar(vl, "Memory"); self.dsk = self._bar(vl, "Disk")
        g.addWidget(vt, 1, 0, 1, 2)

        # AI tip tile
        tt = self._tile(); tl = QtWidgets.QVBoxLayout(tt)
        tl.addWidget(self._h("MADZ AI")); self.tip = QtWidgets.QLabel("…"); self.tip.setObjectName("tip")
        self.tip.setWordWrap(True); tl.addWidget(self.tip); tl.addStretch(1)
        g.addWidget(tt, 2, 0, 1, 2)

        # quick launchers
        qrow = QtWidgets.QHBoxLayout()
        for label, cmd in (("Spotlight", "madz-spotlight"), ("Voice", "madz-voice"),
                           ("Terminal", "konsole --profile Madz -e madz"),
                           ("Time Machine", "konsole -e madz-timemachine list"),
                           ("Settings", "systemsettings")):
            b = QtWidgets.QPushButton(label)
            b.clicked.connect(lambda _c, c=cmd: (subprocess.Popen(c, shell=True, start_new_session=True), self.close()))
            qrow.addWidget(b)
        g.addLayout(qrow, 3, 0, 1, 2)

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
        row = QtWidgets.QHBoxLayout(); lab = QtWidgets.QLabel(name); lab.setFixedWidth(70)
        bar = QtWidgets.QProgressBar(); bar.setTextVisible(False)
        row.addWidget(lab); row.addWidget(bar, 1); lay.addLayout(row); return bar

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
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Hub")
    app.setDesktopFileName("madz-hub")
    app.setWindowIcon(QtGui.QIcon("/usr/share/madz/icons/madz-hub.svg"))
    w = Hub(); w.show(); w.activateWindow(); w.raise_()
    return app.exec()
