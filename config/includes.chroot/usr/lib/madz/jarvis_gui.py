"""Madz AI HUD - a translucent, neon, frameless assistant window for Madz OS (PyQt6)."""
from __future__ import annotations

import html
import re
import shutil
import subprocess

from PyQt6.QtCore import QPoint, QPropertyAnimation, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                             QVBoxLayout, QWidget)

import madz_ai as ai


def wants_screen(text: str) -> bool:
    try:
        from vision import wants_screen as ws
    except ImportError:
        return False
    return ws(text)

CMD_RE = re.compile(r"```(?:bash|sh|shell)\n(.*?)```", re.S)

import madz_style as S  # Madz Design System

P = S.palette()
ACCENT, VIOLET = P["accent"], S.BRAND["violet"]
CYAN, MAGENTA = ACCENT, VIOLET          # kept for older callers
DARK = S.look() in ("dark", "knight", "swing")  # Knight + Swing are dark looks too
ONLINE = f"<span style='color:{P['success']}'>●</span>&nbsp; Online · on-device"
BG = (16, 18, 26, 236) if DARK else (252, 253, 255, 240)
if S.knight():
    BG = (11, 12, 15, 242)
elif S.swing():
    BG = (9, 14, 34, 242)

STYLE = S.qss() + f"""
QTextBrowser {{ background: transparent; border: none; font-size: 14px; }}
QLineEdit {{ background:{P['field']}; border:1px solid {P['tile_border']}; border-radius: 22px;
            padding: 12px 18px; font-size: 14px; }}
QLineEdit:focus {{ border:1px solid {ACCENT}; }}
QPushButton#run {{ background:{P['accent_soft']}; border:1px solid {P['accent_line']}; border-radius: 12px;
                  padding: 9px 14px; font-weight: 600; text-align:left; }}
QPushButton#run:hover {{ background:{P['accent_hover']}; }}
QPushButton#flat {{ background: transparent; border: none; color:{P['text3']}; font-size: 16px; padding:6px 10px; }}
QPushButton#flat:hover {{ background:{P['tile_hover']}; color:{P['text']}; border-radius: 14px; }}
QLabel#title {{ font-size: 17px; font-weight: 700; letter-spacing: -0.2px; }}
QLabel#status {{ color:{P['text3']}; font-size: 12px; }}
"""



def _pet(act, say="", secs=3.0):
    """Madzu, the desktop robot, acts out what Madz AI is doing (no-op without the pet)."""
    try:
        import madz_pet_link as pet
        pet.react(act, say, secs)
    except Exception:  # noqa: BLE001
        pass

class Worker(QThread):
    chunk = pyqtSignal(str)
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, messages: list[dict]):
        super().__init__()
        self.messages = messages

    def run(self) -> None:
        parts = []
        _pet("think", "", 30)
        try:
            for c in ai.chat_stream(self.messages):
                parts.append(c)
                self.chunk.emit(c)
            out = ai.strip_thinking("".join(parts))
            _pet("talk", out.strip()[:140], 6)
            self.done.emit(out)
        except ai.AIError as e:
            _pet("surprised", "AI not ready", 3)
            self.failed.emit(str(e))


class Orb(QWidget):
    """Animated arc-reactor style orb: pulses while Madz AI is thinking."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(54, 54)
        self.phase, self.busy = 0.0, False
        t = QTimer(self)
        t.timeout.connect(self.tick)
        t.start(33)

    def tick(self) -> None:
        self.phase = (self.phase + (0.12 if self.busy else 0.03)) % 6.283
        self.update()

    def paintEvent(self, _):
        import math

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.rect().center()
        glow = 0.6 + 0.4 * math.sin(self.phase * (3 if self.busy else 1))
        a, b = QColor(ACCENT), QColor(VIOLET)
        halo = QRadialGradient(c.toPointF(), 27)
        halo.setColorAt(0.55, QColor(a.red(), a.green(), a.blue(), int(90 * glow)))
        halo.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, 27, 27)
        core = QRadialGradient(c.toPointF() + QPoint(-5, -6).toPointF(), 22)
        core.setColorAt(0, QColor(255, 255, 255, 235))
        core.setColorAt(0.35, a)
        core.setColorAt(1, b)
        p.setBrush(core)
        p.drawEllipse(c, 15, 15)
        if self.busy:
            p.setPen(QPen(QColor(255, 255, 255, 200), 2, cap=Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            start = int(self.phase * 57.3 * 16)
            p.drawArc(self.rect().adjusted(5, 5, -5, -5), start, 90 * 16)


class Hud(QWidget):
    def __init__(self, persona_fn):
        super().__init__()
        self.cfg = ai.load_config()
        self.persona_fn = persona_fn
        self.messages = [{"role": "system", "content": persona_fn(self.cfg)}]
        self.messages += ai.load_history("jarvis", 12)
        self.pending_cmd: str | None = None
        self.live = ""
        self.drag: QPoint | None = None

        self.setWindowTitle(self.cfg["assistant_name"])
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        S.fit(self, 560, 720, center=False)  # responsive: never bigger than the screen
        self.setStyleSheet(STYLE)

        top = QHBoxLayout()
        self.orb = Orb()
        title = QLabel(self.cfg["assistant_name"])
        title.setObjectName("title")
        self.status = QLabel(ONLINE)
        self.status.setObjectName("status")
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addStretch(1)
        col.addWidget(title)
        col.addWidget(self.status)
        col.addStretch(1)
        nexus = QPushButton("⚡ NEXUS")
        nexus.setToolTip("Hand this over to Madz NEXUS: it plans and carries out the whole task (Meta+X)")
        nexus.clicked.connect(self.to_nexus)
        close = QPushButton("✕")
        close.setObjectName("flat")
        close.clicked.connect(self.close)
        eye = QPushButton("👁")
        eye.setObjectName("flat")
        eye.setToolTip("Madz Vision: ask about your screen (Meta+Shift+V)")
        eye.clicked.connect(lambda: self.look(self.input.text().strip()))
        top.addWidget(self.orb)
        top.addLayout(col, 1)
        top.addWidget(nexus)
        top.addWidget(eye)
        top.addWidget(close)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.input = QLineEdit()
        self.input.setPlaceholderText(f"Ask {self.cfg['assistant_name']} anything…   (Enter to send)")
        self.input.returnPressed.connect(self.send)
        self.run_btn = QPushButton("▶ Run suggested command")
        self.run_btn.setObjectName("run")
        self.run_btn.hide()
        self.run_btn.clicked.connect(self.run_cmd)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 22)
        lay.setSpacing(12)
        lay.addLayout(top)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.run_btn)
        lay.addWidget(self.input)

        self.transcript: list[str] = []
        tips = ai.suggestions()
        greet = f"Hello {self.cfg['user_name']}. All systems online."
        if tips:
            greet += "<br>" + "<br>".join("• " + html.escape(t) for t in tips)
        self.add("assistant", greet, raw=True)
        self.fade_in()

    # ---- visuals
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        r = self.rect().adjusted(2, 2, -2, -2).toRectF()
        path.addRoundedRect(r, 24, 24)
        p.fillPath(path, QColor(*BG))
        # soft brand glow in the top corner, like light through glass
        glow = QRadialGradient(r.topLeft() + QPoint(70, 40).toPointF(), 260)
        a = QColor(ACCENT)
        glow.setColorAt(0, QColor(a.red(), a.green(), a.blue(), 38 if DARK else 26))
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillPath(path, glow)
        p.setPen(QPen(QColor(255, 255, 255, 26) if DARK else QColor(15, 23, 42, 28), 1))
        p.drawPath(path)

    def fade_in(self):
        self.setWindowOpacity(0.0)
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(380)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def mousePressEvent(self, e):
        self.drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            self.move(e.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, _):
        self.drag = None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()

    # ---- chat
    def fmt(self, text: str) -> str:
        t = html.escape(text)
        t = re.sub(r"```(\w*)\n(.*?)```",
                   lambda m: f"<table width='100%' cellpadding='10' style='background:{P['field']};"
                             f"border-radius:10px'><tr><td><pre style='margin:0;font-family:JetBrains Mono;"
                             f"font-size:12px'>{m.group(2)}</pre></td></tr></table>", t, flags=re.S)
        t = re.sub(r"`([^`]+)`", rf"<code style='font-family:JetBrains Mono;color:{ACCENT}'>\1</code>", t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return t.replace("\n", "<br>")

    def bubble(self, role: str, body: str) -> str:
        if role == "user":   # right-aligned accent bubble, like Messages
            return (f"<table align='right' cellpadding='10' style='margin:8px 0 8px 60px;background:{ACCENT};"
                    f"border-radius:16px'><tr><td style='color:#FFFFFF'>{body}</td></tr></table><br clear='all'>")
        return (f"<table cellpadding='10' style='margin:8px 60px 8px 0;background:{P['tile_hover']};"
                f"border-radius:16px'><tr><td>{body}</td></tr></table><br clear='all'>")

    def render(self):
        self.view.setHtml("".join(self.transcript))
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def add(self, role: str, text: str, raw: bool = False):
        self.transcript.append(self.bubble(role, text if raw else self.fmt(text)))
        self.render()

    def send(self):
        q = self.input.text().strip()
        if not q:
            return
        self.input.clear()
        self.run_btn.hide()
        if wants_screen(q):
            self.add("user", q)
            self.look(q)
            return
        self.add("user", q)
        self.messages[0] = {"role": "system", "content": self.persona_fn(self.cfg)}  # refresh live facts
        self.messages.append({"role": "user", "content": q})
        self.live = ""
        self.transcript.append("")
        self.orb.busy = True
        self.status.setText("Thinking…")
        self.worker = Worker(list(self.messages))
        self.worker.chunk.connect(self.on_chunk)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_fail)
        self.worker.start()

    def look(self, question: str = ""):
        """Hand over to Madz Vision: hide the HUD so it is not in the screenshot, then open the panel."""
        self.input.clear()
        self.add("assistant", "👁 Opening Madz Vision on your screen…")
        self.hide()
        args = ["/usr/local/bin/madz-vision"] + ([question] if question else [])
        QTimer.singleShot(250, lambda: (subprocess.Popen(args), QTimer.singleShot(5000, self.show)))

    def on_chunk(self, c: str):
        self.live += c
        self.transcript[-1] = self.bubble("assistant", self.fmt(ai.strip_thinking(self.live) or "…"))
        self.render()

    def on_done(self, text: str):
        self.orb.busy = False
        self.status.setText(ONLINE)
        self.messages.append({"role": "assistant", "content": text})
        ai.save_history("jarvis", [m for m in self.messages if m["role"] != "system"])
        self.transcript[-1] = self.bubble("assistant", self.fmt(text))
        self.render()
        m = CMD_RE.search(text)
        if m:
            self.pending_cmd = m.group(1).strip()
            self.run_btn.setText(f"▶ Run:  {self.pending_cmd[:60]}")
            self.run_btn.show()
        if self.cfg.get("voice") == "on" and shutil.which("espeak-ng"):
            spoken = CMD_RE.sub("", text)[:600]
            subprocess.Popen(["espeak-ng", "-v", "en-us+m3", "-s", "165", spoken])

    def on_fail(self, err: str):
        self.orb.busy = False
        self.status.setText("○ Offline")
        self.transcript[-1] = self.bubble("assistant", f"<span style='color:{P['danger']}'>{html.escape(err)}</span>"
                                          .replace("\n", "<br>"))
        self.render()

    def to_nexus(self):
        q = self.input.text().strip()
        subprocess.Popen(["madz-nexus"] + ([q] if q else []), start_new_session=True)
        self.close()

    def run_cmd(self):
        if not self.pending_cmd:
            return
        cmd = self.pending_cmd
        self.run_btn.hide()
        if cmd.lstrip().startswith("sudo "):
            cmd = "pkexec " + cmd.lstrip()[5:]
        proc = subprocess.run(cmd, shell=True, executable="/bin/bash", capture_output=True, text=True, timeout=600)
        out = (proc.stdout + proc.stderr).strip()[-4000:] or "(no output)"
        self.add("assistant", f"```\n$ {self.pending_cmd}\n{out}\n```")
        self.messages.append({"role": "user", "content": f"I ran `{self.pending_cmd}`. Output:\n{out}"})
        self.pending_cmd = None


def run(persona_fn) -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Madz AI")
    app.setDesktopFileName("madz-jarvis")
    S.polish(app)
    hud = Hud(persona_fn)
    scr = app.primaryScreen().availableGeometry()
    hud.move(scr.right() - hud.width() - 24, scr.top() + 48)
    hud.show()
    return app.exec()
