"""Madz Vision panel - press Meta+Shift+V and ask Madz AI about anything on your screen (PyQt6).

The panel hides itself, takes a screenshot (full screen, region or window),
shows it as a thumbnail and answers with a local vision model. Follow-up
questions keep the same screenshot. Suggested commands get a Run button.
"""
from __future__ import annotations

import html
import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QTextBrowser, QVBoxLayout, QWidget)

import madz_ai as ai
import vision
import madz_style as S  # Madz Design System (Silk)
from jarvis_gui import ACCENT, BG, DARK, STYLE, Orb

P = S.palette()
CYAN = MAGENTA = ACCENT   # Silk: one accent colour
_A = QColor(ACCENT)


def _acc(alpha: int) -> QColor:
    return QColor(_A.red(), _A.green(), _A.blue(), alpha)

EXTRA_STYLE = f"""
QPushButton#chip {{ background:{P['tile']}; border:1px solid {P['tile_border']}; border-radius: 12px;
                   padding: 5px 10px; font-size: 12px; font-weight: 500; }}
QPushButton#chip:hover {{ background:{P['accent_soft']}; border-color:{P['accent_line']}; }}
QPushButton#tool {{ background: transparent; border: 1px solid {P['tile_border']}; border-radius: 12px;
                   padding: 4px 10px; font-size: 12px; font-weight: 500; }}
QPushButton#tool:hover {{ border-color:{P['accent_line']}; background:{P['tile_hover']}; }}
QLabel#privacy {{ color:{P['text3']}; font-size: 11px; }}
QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
QScrollBar::handle:vertical {{ background:{P['tile_border']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical, QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {{ background: none; height: 0; }}
"""


class Worker(QThread):
    """Reads the screenshot (OCR + resize) once, then streams the model's answer."""
    ready = pyqtSignal(str)        # ocr text
    chunk = pyqtSignal(str)
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, panel: "VisionPanel", question: str):
        super().__init__()
        self.panel, self.question = panel, question

    def run(self) -> None:
        p = self.panel
        try:
            if p.image_b64 is None:
                p.ocr_text = vision.ocr(p.shot) if p.use_ocr else ""
                p.image_b64 = vision.prepare(p.shot)
                self.ready.emit(p.ocr_text)
            if not p.history and not p.first_q:
                p.first_q = self.question or vision.default_question(p.ocr_text)
            else:
                p.history.append({"role": "user", "content": self.question})
            msgs = vision.build_messages(p.first_q, p.image_b64, p.ocr_text, p.history)
            parts = []
            for c in vision.ask_stream(msgs, p.cfg):
                parts.append(c)
                self.chunk.emit(c)
            self.done.emit(ai.strip_thinking("".join(parts)))
        except ai.AIError as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001 - show anything else in the panel, never crash
            self.failed.emit(f"{type(e).__name__}: {e}")


class Thumb(QLabel):
    """Rounded screenshot preview with a neon scan line while Madz is looking."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(190)
        self.pix: QPixmap | None = None
        self.scan, self.busy = 0.0, False
        t = QTimer(self)
        t.timeout.connect(self.tick)
        t.start(30)

    def tick(self):
        if self.busy:
            self.scan = (self.scan + 0.018) % 1.0
            self.update()

    def set_image(self, path: Path | None):
        self.pix = QPixmap(str(path)) if path else None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(r, 16, 16)
        p.fillPath(clip, QColor(0, 0, 0, 90) if DARK else QColor(15, 23, 42, 18))
        if self.pix and not self.pix.isNull():
            p.save()
            p.setClipPath(clip)
            scaled = self.pix.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            p.drawPixmap(x, y, scaled)
            if self.busy:
                yy = r.top() + r.height() * self.scan
                g = QLinearGradient(0, yy - 26, 0, yy)
                g.setColorAt(0, _acc(0))
                g.setColorAt(1, _acc(90))
                p.fillRect(QRectF(r.left(), yy - 26, r.width(), 26), g)
                p.setPen(QPen(QColor(CYAN), 2))
                p.drawLine(int(r.left()), int(yy), int(r.right()), int(yy))
            p.restore()
        else:
            p.setPen(QColor(P['text3']))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "no capture yet")
        p.setPen(QPen(QColor(255, 255, 255, 26) if DARK else QColor(15, 23, 42, 28), 1))
        p.drawPath(clip)


class VisionPanel(QWidget):
    def __init__(self, mode: str = "full", question: str = "", shot: Path | None = None, auto_ask: bool = True):
        super().__init__()
        self.cfg = ai.load_config()
        self.mode = mode
        self.use_ocr = self.cfg.get("vision_ocr", "yes").lower() in ("yes", "on", "true", "1")
        self.shot: Path | None = shot
        self.image_b64: str | None = None
        self.ocr_text = ""
        self.first_q = ""
        self.history: list[dict] = []
        self.transcript: list[str] = []
        self.live = ""
        self.pending_cmd: str | None = None
        self.last_answer = ""
        self.speak = self.cfg.get("voice") == "on"
        self.worker: Worker | None = None
        self.drag = None

        self.setWindowTitle("Madz Vision")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        S.fit(self, 500, 760, center=False)  # responsive: never bigger than the screen
        self.setStyleSheet(STYLE + EXTRA_STYLE)

        top = QHBoxLayout()
        self.orb = Orb()
        title = QLabel("Madz Vision")
        title.setObjectName("title")
        self.status = QLabel("ready")
        self.status.setObjectName("status")
        col = QVBoxLayout()
        col.addWidget(title)
        col.addWidget(self.status)
        close = QPushButton("✕")
        close.setObjectName("flat")
        close.clicked.connect(self.close)
        top.addWidget(self.orb)
        top.addLayout(col, 1)
        top.addWidget(close)

        self.thumb = Thumb()

        tools = QHBoxLayout()
        for label, slot in (("⟳ Full screen", lambda: self.recapture("full")),
                            ("▭ Region", lambda: self.recapture("region")),
                            ("◱ Window", lambda: self.recapture("window"))):
            b = QPushButton(label)
            b.setObjectName("tool")
            b.clicked.connect(slot)
            tools.addWidget(b)
        tools.addStretch(1)
        self.voice_btn = QPushButton("🔊" if self.speak else "🔈")
        self.voice_btn.setObjectName("tool")
        self.voice_btn.setToolTip("Speak answers")
        self.voice_btn.clicked.connect(self.toggle_voice)
        tools.addWidget(self.voice_btn)

        chips = QGridLayout()
        chips.setSpacing(6)
        for i, (label, q) in enumerate(vision.QUICK):
            b = QPushButton(label)
            b.setObjectName("chip")
            b.clicked.connect(lambda _=False, q=q, label=label: self.ask(q, shown=label))
            chips.addWidget(b, i // 3, i % 3)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)

        acts = QHBoxLayout()
        self.run_btn = QPushButton("▶ Run")
        self.run_btn.hide()
        self.run_btn.clicked.connect(self.run_cmd)
        self.copy_btn = QPushButton("⧉ Copy")
        self.copy_btn.setObjectName("tool")
        self.copy_btn.hide()
        self.copy_btn.clicked.connect(self.copy_answer)
        self.term_btn = QPushButton("⌨ Madz Terminal")
        self.term_btn.setObjectName("tool")
        self.term_btn.setToolTip("Continue fixing this in the Madz AI Terminal")
        self.term_btn.hide()
        self.term_btn.clicked.connect(self.open_terminal)
        acts.addWidget(self.run_btn, 1)
        acts.addWidget(self.copy_btn)
        acts.addWidget(self.term_btn)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Screen pathi kelu…  e.g. idhu enna error? / how do I fix this?")
        self.input.returnPressed.connect(lambda: self.ask(self.input.text()))
        local = not (self.cfg.get("vision_cloud", "no").lower() in ("yes", "on", "true", "1"))
        priv = QLabel("🔒 screenshot stays on this PC · local AI" if local else "☁ cloud vision on (vision_cloud = yes)")
        priv.setObjectName("privacy")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)
        lay.addLayout(top)
        lay.addWidget(self.thumb)
        lay.addLayout(tools)
        lay.addLayout(chips)
        lay.addWidget(self.view, 1)
        lay.addLayout(acts)
        lay.addWidget(self.input)
        lay.addWidget(priv)

        self.pending_question = question
        self.auto_ask = auto_ask

    # ---- window chrome (same look as the Jarvis HUD)
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect().adjusted(2, 2, -2, -2)), 26, 26)
        p.fillPath(path, QColor(*BG))
        p.setPen(QPen(QColor(255, 255, 255, 26) if DARK else QColor(15, 23, 42, 28), 1))
        p.drawPath(path)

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

    def closeEvent(self, e):
        vision.cleanup()
        super().closeEvent(e)

    def place(self):
        scr = (QGuiApplication.screenAt(self.cursor().pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(scr.right() - self.width() - 24, scr.top() + max(24, (scr.height() - self.height()) // 2))

    # ---- capture
    def start(self):
        """Called once the event loop runs: capture first (panel hidden), then show."""
        if self.shot is None:
            self.shot = vision.capture(self.mode)
        self.place()
        self.show()
        self.raise_()
        self.activateWindow()
        if not self.shot:
            self.add("assistant", "<span style='color:#FF6B8B'>Screen capture aagala. Spectacle installed-ah nu "
                     "check pannunga, illa <code>madz-vision --file pic.png</code> try pannunga.</span>", raw=True)
            return
        self.thumb.set_image(self.shot)
        if self.pending_question or self.auto_ask:
            self.ask(self.pending_question, shown=self.pending_question or "⚡ Quick look")
        else:
            self.status.setText("captured · ask anything about it")

    def recapture(self, mode: str):
        if self.worker and self.worker.isRunning():
            return
        self.hide()
        QTimer.singleShot(350, lambda: self._grab(mode))

    def _grab(self, mode: str):
        shot = vision.capture(mode)
        self.show()
        self.raise_()
        if not shot:
            self.status.setText("capture cancelled")
            return
        self.mode, self.shot = mode, shot
        self.image_b64, self.ocr_text, self.first_q, self.history = None, "", "", []
        self.transcript = []
        self.thumb.set_image(shot)
        self.run_btn.hide()
        self.render()
        self.status.setText("new capture · ask anything about it")

    # ---- chat
    def bubble(self, role: str, body: str) -> str:
        if role == "user":
            return (f"<p align='right' style='margin:8px 0'><span style='color:{P['text3']};font-size:11px'>You</span>"
                    f"<br>{body}</p>")
        return (f"<p style='margin:8px 0'><span style='color:{ACCENT};font-size:11px;font-weight:600'>"
                f"Madz Vision</span><br>{body}</p>")

    def fmt(self, text: str) -> str:
        import re

        t = html.escape(text)
        t = re.sub(r"```(\w*)\n(.*?)```",
                   lambda m: f"<pre style='background:{P['tile']};border-left:3px solid {ACCENT};"
                             f"padding:8px;font-family:JetBrains Mono;white-space:pre-wrap'>{m.group(2)}</pre>", t, flags=re.S)
        t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return t.replace("\n", "<br>")

    def render(self):
        self.view.setHtml("".join(self.transcript))
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def add(self, role: str, text: str, raw: bool = False):
        self.transcript.append(self.bubble(role, text if raw else self.fmt(text)))
        self.render()

    def ask(self, question: str, shown: str | None = None):
        question = (question or "").strip()
        if not self.shot or (self.worker and self.worker.isRunning()):
            return
        if not question and (self.history or self.first_q):
            return
        self.input.clear()
        self.run_btn.hide()
        self.add("user", html.escape(shown or question), raw=True)
        self.live = ""
        self.transcript.append(self.bubble("assistant", "<i>looking…</i>"))
        self.render()
        self.orb.busy = self.thumb.busy = True
        self.status.setText("reading your screen…" if self.image_b64 is None else "thinking…")
        self.worker = Worker(self, question)
        self.worker.ready.connect(lambda _t: self.status.setText("thinking…"))
        self.worker.chunk.connect(self.on_chunk)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_fail)
        self.worker.start()

    def on_chunk(self, c: str):
        self.live += c
        self.transcript[-1] = self.bubble("assistant", self.fmt(ai.strip_thinking(self.live) or "…"))
        self.render()

    def on_done(self, text: str):
        self.orb.busy = self.thumb.busy = False
        self.status.setText("done · ask a follow-up")
        self.history.append({"role": "assistant", "content": text})
        self.last_answer = text
        self.transcript[-1] = self.bubble("assistant", self.fmt(text))
        self.render()
        self.copy_btn.show()
        self.term_btn.show()
        cmd = vision.suggested_command(text)
        if cmd:
            self.pending_cmd = cmd
            self.run_btn.setText(f"▶ Run:  {cmd[:30]}…" if len(cmd) > 30 else f"▶ Run:  {cmd}")
            self.run_btn.setToolTip(cmd)
            self.run_btn.show()
        if self.speak:
            subprocess.Popen(["madz-say", vision.CMD_RE.sub("", text)[:600]],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def on_fail(self, err: str):
        self.orb.busy = self.thumb.busy = False
        self.status.setText("vision offline")
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
        if not self.history:
            self.first_q = ""   # let the first question be asked again
        self.transcript[-1] = self.bubble("assistant", f"<span style='color:#FF6B8B'>{html.escape(err)}</span>"
                                          .replace("\n", "<br>"))
        self.render()

    # ---- actions
    def run_cmd(self):
        if not self.pending_cmd:
            return
        cmd = self.pending_cmd
        self.run_btn.hide()
        run = "pkexec " + cmd.lstrip()[5:] if cmd.lstrip().startswith("sudo ") else cmd
        try:
            proc = subprocess.run(run, shell=True, executable="/bin/bash", capture_output=True, text=True, timeout=600)
            out = (proc.stdout + proc.stderr).strip()[-3000:] or "(no output)"
        except subprocess.TimeoutExpired:
            out = "(timed out after 10 minutes)"
        self.add("assistant", f"```\n$ {cmd}\n{out}\n```")
        self.history.append({"role": "user", "content": f"I ran `{cmd}`. Output:\n{out}"})
        self.pending_cmd = None

    def copy_answer(self):
        QApplication.clipboard().setText(self.last_answer)
        self.status.setText("copied")

    def toggle_voice(self):
        self.speak = not self.speak
        self.voice_btn.setText("🔊" if self.speak else "🔈")

    def open_terminal(self):
        """Hand the problem to the Madz AI Terminal (agent that can edit files and run commands)."""
        task = (f"On my screen: {self.first_q}\nMadz Vision said:\n{self.last_answer}\n"
                f"Screen text:\n{self.ocr_text[:1500]}\nHelp me fix this step by step.")
        f = vision.runtime_dir() / "handoff.txt"
        f.write_text(task)
        term = shutil.which("konsole")
        if term:
            subprocess.Popen([term, "-e", "bash", "-c", f'madz "$(cat {f})"; exec bash'])


def run(mode: str = "full", question: str = "", shot: Path | None = None, auto_ask: bool = True) -> int:
    S.own_look()
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Madz Vision")
    app.setDesktopFileName("madz-vision")
    app.setFont(QFont("Inter", 11))
    panel = VisionPanel(mode, question, shot, auto_ask)
    QTimer.singleShot(0, panel.start)
    return app.exec()
