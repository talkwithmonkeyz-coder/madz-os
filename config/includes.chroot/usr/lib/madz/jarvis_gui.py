"""Madz AI HUD - a translucent, neon, frameless assistant window for Madz OS (PyQt6)."""
from __future__ import annotations

import html
import re
import shutil
import subprocess

from PyQt6.QtCore import QPoint, QPropertyAnimation, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                             QVBoxLayout, QWidget)

import madz_ai as ai


def wants_screen(text: str) -> bool:
    try:
        from vision import wants_screen as ws
    except ImportError:
        return False
    return ws(text)

CYAN, MAGENTA, BG = "#00F0FF", "#FF2BD6", (6, 10, 24, 225)
CMD_RE = re.compile(r"```(?:bash|sh|shell)\n(.*?)```", re.S)

STYLE = f"""
QWidget {{ color: #D8F7FF; font-family: 'Inter', 'Noto Sans'; font-size: 14px; }}
QTextBrowser {{ background: transparent; border: none; }}
QLineEdit {{ background: rgba(0, 240, 255, 18); border: 1px solid rgba(0,240,255,120);
            border-radius: 18px; padding: 10px 16px; selection-background-color: {MAGENTA}; }}
QLineEdit:focus {{ border: 1px solid {CYAN}; background: rgba(0,240,255,30); }}
QPushButton {{ background: rgba(255,43,214,40); border: 1px solid {MAGENTA}; border-radius: 14px;
              padding: 6px 14px; color: white; font-weight: 600; }}
QPushButton:hover {{ background: rgba(255,43,214,90); }}
QPushButton#flat {{ background: transparent; border: none; color: {CYAN}; font-size: 18px; }}
QLabel#title {{ color: {CYAN}; font-family: 'JetBrains Mono'; font-size: 13px; letter-spacing: 4px; }}
QLabel#status {{ color: rgba(216,247,255,140); font-size: 11px; }}
"""


class Worker(QThread):
    chunk = pyqtSignal(str)
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, messages: list[dict]):
        super().__init__()
        self.messages = messages

    def run(self) -> None:
        parts = []
        try:
            for c in ai.chat_stream(self.messages):
                parts.append(c)
                self.chunk.emit(c)
            self.done.emit(ai.strip_thinking("".join(parts)))
        except ai.AIError as e:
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
        g = QRadialGradient(c.toPointF(), 26)
        g.setColorAt(0, QColor(0, 240, 255, int(230 * glow)))
        g.setColorAt(0.45, QColor(0, 140, 255, int(120 * glow)))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(g)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(c, 26, 26)
        pen = QPen(QColor(MAGENTA if self.busy else CYAN), 2)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        start = int(self.phase * 57.3 * 16)
        p.drawArc(self.rect().adjusted(6, 6, -6, -6), start, 100 * 16)
        p.drawArc(self.rect().adjusted(6, 6, -6, -6), start + 180 * 16, 100 * 16)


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
        self.resize(560, 720)
        self.setStyleSheet(STYLE)

        top = QHBoxLayout()
        self.orb = Orb()
        title = QLabel(self.cfg["assistant_name"].upper() + "  //  MADZ OS")
        title.setObjectName("title")
        self.status = QLabel("online")
        self.status.setObjectName("status")
        col = QVBoxLayout()
        col.addWidget(title)
        col.addWidget(self.status)
        close = QPushButton("✕")
        close.setObjectName("flat")
        close.clicked.connect(self.close)
        eye = QPushButton("👁")
        eye.setObjectName("flat")
        eye.setToolTip("Madz Vision: ask about your screen (Meta+Shift+V)")
        eye.clicked.connect(lambda: self.look(self.input.text().strip()))
        top.addWidget(self.orb)
        top.addLayout(col, 1)
        top.addWidget(eye)
        top.addWidget(close)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.input = QLineEdit()
        self.input.setPlaceholderText(f"Ask {self.cfg['assistant_name']} anything…   (Enter to send)")
        self.input.returnPressed.connect(self.send)
        self.run_btn = QPushButton("▶ Run suggested command")
        self.run_btn.hide()
        self.run_btn.clicked.connect(self.run_cmd)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 22)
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
        path.addRoundedRect(self.rect().adjusted(2, 2, -2, -2).toRectF(), 26, 26)
        p.fillPath(path, QColor(*BG))
        pen = QPen(QColor(CYAN), 1.4)
        pen.setColor(QColor(0, 240, 255, 150))
        p.setPen(pen)
        p.drawPath(path)
        # HUD corner ticks
        p.setPen(QPen(QColor(MAGENTA), 2))
        w, h = self.width(), self.height()
        for x, y, dx, dy in ((14, 14, 1, 1), (w - 14, 14, -1, 1), (14, h - 14, 1, -1), (w - 14, h - 14, -1, -1)):
            p.drawLine(x, y, x + 18 * dx, y)
            p.drawLine(x, y, x, y + 18 * dy)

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
                   lambda m: f"<pre style='background:rgba(0,240,255,0.08);border-left:3px solid {MAGENTA};"
                             f"padding:8px;font-family:JetBrains Mono'>{m.group(2)}</pre>", t, flags=re.S)
        t = re.sub(r"`([^`]+)`", r"<code style='color:#7CFFCB'>\1</code>", t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return t.replace("\n", "<br>")

    def bubble(self, role: str, body: str) -> str:
        if role == "user":
            return (f"<p align='right' style='margin:10px 0'><span style='color:{MAGENTA};font-size:11px'>YOU</span>"
                    f"<br>{body}</p>")
        return (f"<p style='margin:10px 0'><span style='color:{CYAN};font-size:11px;letter-spacing:2px'>"
                f"{html.escape(self.cfg['assistant_name'].upper())}</span><br>{body}</p>")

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
        self.status.setText("thinking…")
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
        self.status.setText("online")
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
        self.status.setText("offline")
        self.transcript[-1] = self.bubble("assistant", f"<span style='color:#FF6B8B'>{html.escape(err)}</span>"
                                          .replace("\n", "<br>"))
        self.render()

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
    app.setFont(QFont("Inter", 11))
    hud = Hud(persona_fn)
    scr = app.primaryScreen().availableGeometry()
    hud.move(scr.right() - hud.width() - 24, scr.top() + 48)
    hud.show()
    return app.exec()
