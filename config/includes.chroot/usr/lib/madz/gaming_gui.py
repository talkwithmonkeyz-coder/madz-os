"""Madz Game Center - the one-click Gaming Mode panel (Meta+G toggles directly)."""
from __future__ import annotations

import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/madz")
import gaming  # noqa: E402
import madz_style as S  # noqa: E402  Madz Design System

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

CSS = """
* { font-family:'Inter','Noto Sans',sans-serif; color:#eaf2ff; }
#card { background:rgba(12,15,26,0.95); border:1px solid rgba(255,255,255,0.12); border-radius:22px; }
#tile { background:rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.07); border-radius:16px; }
#title { font-size:22px; font-weight:800; }
#sub { color:#8fa1bd; font-size:13px; }
#h { color:#7f8ca3; font-size:12px; font-weight:700; letter-spacing:1px; }
#k { color:#9fb2cc; font-size:13px; }
#v { font-size:13px; font-weight:700; }
#big { border-radius:60px; font-size:17px; font-weight:800; min-width:120px; min-height:120px;
       max-width:120px; max-height:120px; }
#big[on="false"] { background:rgba(255,255,255,0.06); border:2px solid rgba(0,240,255,0.45); color:#bfefff; }
#big[on="true"]  { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #00f0ff,stop:1 #ff2bd6);
                   border:2px solid rgba(255,255,255,0.55); color:#0b0e18; }
QCheckBox { font-size:13px; spacing:8px; }
QCheckBox::indicator { width:18px; height:18px; border-radius:5px; border:1px solid rgba(255,255,255,0.3); }
QCheckBox::indicator:checked { background:#00c8ff; border:1px solid #00c8ff; }
QPushButton#app { background:rgba(0,200,255,0.10); border:1px solid rgba(0,200,255,0.25);
                  border-radius:12px; padding:9px 12px; font-weight:700; }
QPushButton#app:hover { background:rgba(0,200,255,0.20); }
"""

OPTIONS = [
    ("performance", "Max performance (GameMode + CPU governor + power profile)"),
    ("dnd", "Mute notifications (Do Not Disturb)"),
    ("overlay", "FPS overlay (MangoHud: Shift+F12 to hide)"),
    ("unload_ai", "Free GPU/RAM: unload Madz AI models"),
]


class GameCenter(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Dialog)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        S.fit(self, 560, 600, center=False)  # responsive: never bigger than the screen

        card = QtWidgets.QFrame(); card.setObjectName("card")
        outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(card)
        v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(24, 22, 24, 22); v.setSpacing(14)

        head = QtWidgets.QHBoxLayout()
        ic = QtWidgets.QLabel(); ic.setPixmap(QtGui.QIcon("/usr/share/madz/icons/madz-gaming.svg").pixmap(46, 46))
        head.addWidget(ic)
        tl = QtWidgets.QVBoxLayout(); tl.setSpacing(0)
        t = QtWidgets.QLabel("Madz Gaming Mode"); t.setObjectName("title")
        self.sub = QtWidgets.QLabel(); self.sub.setObjectName("sub")
        tl.addStretch(1); tl.addWidget(t); tl.addWidget(self.sub); tl.addStretch(1)
        head.addLayout(tl, 1)
        v.addLayout(head)

        # big toggle + live status
        row = QtWidgets.QHBoxLayout(); row.setSpacing(16)
        self.big = QtWidgets.QPushButton(); self.big.setObjectName("big")
        self.big.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.big.clicked.connect(self.flip)
        row.addWidget(self.big, 0, QtCore.Qt.AlignmentFlag.AlignVCenter)
        st = self._tile(); sg = QtWidgets.QGridLayout(st); sg.setVerticalSpacing(6)
        sg.addWidget(self._lbl("STATUS", "h"), 0, 0, 1, 2)
        self.vals = {}
        for i, (key, name) in enumerate((("gamemode", "GameMode"), ("governor", "CPU governor"),
                                         ("power", "Power profile"), ("dnd", "Notifications"),
                                         ("overlay", "FPS overlay")), start=1):
            sg.addWidget(self._lbl(name, "k"), i, 0)
            self.vals[key] = self._lbl("…", "v"); sg.addWidget(self.vals[key], i, 1)
        row.addWidget(st, 1)
        v.addLayout(row)

        # options
        ot = self._tile(); ol = QtWidgets.QVBoxLayout(ot)
        ol.addWidget(self._lbl("WHEN GAMING MODE IS ON", "h"))
        conf = gaming.load_conf()
        self.boxes = {}
        for key, text in OPTIONS:
            b = QtWidgets.QCheckBox(text); b.setChecked(conf.get(key, True))
            b.toggled.connect(self.save); ol.addWidget(b); self.boxes[key] = b
        v.addWidget(ot)

        # launchers
        lt = self._tile(); ll = QtWidgets.QVBoxLayout(lt)
        ll.addWidget(self._lbl("PLAY", "h"))
        lr = QtWidgets.QHBoxLayout()
        apps = gaming.installed_launchers() or gaming.LAUNCHERS
        for label, app_id, icon in apps:
            b = QtWidgets.QPushButton(QtGui.QIcon.fromTheme(icon), " " + label); b.setObjectName("app")
            b.clicked.connect(lambda _c, a=app_id: self.launch(a))
            lr.addWidget(b)
        ll.addLayout(lr)
        tip = QtWidgets.QLabel("Steam: right-click a game > Properties > Launch options: "
                               "<b>gamemoderun mangohud %command%</b>  ·  "
                               "any game: <b>madz-game run &lt;command&gt;</b>")
        tip.setObjectName("sub"); tip.setWordWrap(True); ll.addWidget(tip)
        v.addWidget(lt)

        self.refresh()
        self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(1500)
        self.center()

    # ------------------------------------------------------------------ ui bits
    def _tile(self):
        t = QtWidgets.QFrame(); t.setObjectName("tile"); return t

    def _lbl(self, txt, name):
        lbl = QtWidgets.QLabel(txt); lbl.setObjectName(name); return lbl

    def center(self):
        scr = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.move(scr.center().x() - self.width() // 2, scr.center().y() - self.height() // 2)

    def keyPressEvent(self, e):
        if e.key() == QtCore.Qt.Key.Key_Escape:
            self.close()

    # ------------------------------------------------------------------ actions
    def save(self):
        gaming.save_conf({k: b.isChecked() for k, b in self.boxes.items()})

    def flip(self):
        self.save()
        self.big.setEnabled(False)
        QtWidgets.QApplication.processEvents()
        gaming.toggle()
        self.big.setEnabled(True)
        self.refresh()

    def launch(self, app_id):
        cmd = ["flatpak", "run", app_id] if "." in app_id else [app_id]
        subprocess.Popen(cmd, start_new_session=True)
        self.close()

    def refresh(self):
        s = gaming.status()
        on = s["active"]
        self.big.setText("ON" if on else "OFF")
        self.big.setProperty("on", "true" if on else "false")
        self.big.style().unpolish(self.big); self.big.style().polish(self.big)
        if on and s["since"]:
            mins = int((time.time() - s["since"]) // 60)
            self.sub.setText(f"Active for {mins} min · Meta+G to toggle")
        else:
            self.sub.setText("One click: max FPS, zero distractions · Meta+G")
        self.vals["gamemode"].setText(s["gamemode"])
        self.vals["governor"].setText(s["governor"])
        self.vals["power"].setText(s["power"])
        self.vals["dnd"].setText("muted" if s["dnd"] else "on")
        self.vals["overlay"].setText(("on" if s["overlay"] else "off") if s["mangohud"] else "not installed")
        cyan = "#00f0ff"
        for key, good in (("gamemode", s["gamemode"] == "active"), ("governor", s["governor"] == "performance"),
                          ("power", s["power"] == "performance"), ("dnd", s["dnd"])):
            self.vals[key].setStyleSheet(f"color:{cyan if good else '#eaf2ff'}")


def run() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Gaming")
    app.setDesktopFileName("madz-gaming")
    app.setWindowIcon(QtGui.QIcon("/usr/share/madz/icons/madz-gaming.svg"))
    w = GameCenter(); w.show(); w.activateWindow(); w.raise_()
    return app.exec()
