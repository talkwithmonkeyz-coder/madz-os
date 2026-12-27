"""Madz Live Captions - floating glass caption bar (Meta+Alt+C).

Shows live subtitles for whatever plays on the PC (YouTube, movies, Meet/Zoom/
WhatsApp calls) and, optionally, a translation right under it. Hover the bar
for controls: spoken language, translate-to, source (system / mic / both),
pause, transcripts folder, bigger/smaller text, close. Drag it anywhere.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import traceback

sys.path.insert(0, "/usr/lib/madz")
import captions_engine as ce  # noqa: E402
from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

Qt = QtCore.Qt

sys.path.insert(0, "/usr/lib/madz")
import madz_style as S  # noqa: E402  Madz Design System

P = S.palette("dark")      # captions always sit on a dark scrim, like TV subtitles: best contrast on any video
CSS = S.qss("dark") + f"""
#card {{ background: rgba(12,14,20,0.86); border:1px solid {P['border']}; border-radius:{S.RADIUS['lg']}px; }}
#orig {{ color:#FFFFFF; }}
#partial {{ color:{P['text2']}; }}
#trans {{ color:#9CCBFF; }}
#status {{ color:{P['text3']}; font-size:{S.TYPE['caption']}px; }}
#bar QComboBox, #bar QToolButton {{ background:{P['tile']}; border:1px solid {P['tile_border']};
  border-radius:{S.RADIUS['sm']}px; padding:4px 10px; font-size:{S.TYPE['caption']}px; min-height:24px; }}
#bar QToolButton {{ min-width:28px; }}
#bar QToolButton:hover, #bar QComboBox:hover {{ background:{P['tile_hover']}; }}
#live {{ color:{P['danger']}; font-size:{S.TYPE['overline']}px; font-weight:700; letter-spacing:1px; }}
"""


class Bridge(QtCore.QObject):
    partial = QtCore.pyqtSignal(str)
    final = QtCore.pyqtSignal(object)
    translated = QtCore.pyqtSignal(object)
    status = QtCore.pyqtSignal(str)


class Worker(threading.Thread):
    def __init__(self, bridge: Bridge, opts: dict):
        super().__init__(daemon=True)
        self.b = bridge
        self.opts = opts
        self.stop = threading.Event()
        self.cap: ce.LiveCaptioner | None = None

    def run(self) -> None:
        try:
            self.b.status.emit("Loading offline speech engine...")
            t = ce.Transcriber(self.opts["model"], self.opts["lang"], progress=self.b.status.emit)
            self.cap = ce.LiveCaptioner(
                t, on_partial=self.b.partial.emit, on_final=self.b.final.emit,
                translator=ce.Translator(self.opts["to"]), on_translation=self.b.translated.emit)
            src = {"system": "what you hear", "mic": "your mic", "both": "call (you + them)"}[self.opts["source"]]
            self.b.status.emit(f"Listening to {src} · {t.backend} {t.name} · offline")
            for chunk in ce.capture(self.opts["source"], stop=self.stop):
                self.cap.feed(chunk)
            if not self.stop.is_set():
                self.b.status.emit("Audio stopped. Is PipeWire running? (pactl info)")
        except Exception as exc:  # pragma: no cover - shown to the user
            traceback.print_exc()
            self.b.status.emit(f"Captions error: {exc}")


class CaptionBar(QtWidgets.QWidget):
    def __init__(self, args):
        super().__init__()
        self.args = args
        self.font_px = int(ce.load_settings().get("captions_font", "26") or 26)
        self.writer = ce.TranscriptWriter(enabled=bool(args.save))
        self.history: list[ce.Line] = []
        self.worker: Worker | None = None
        self.bridge = Bridge()
        self.bridge.partial.connect(self.on_partial)
        self.bridge.final.connect(self.on_final)
        self.bridge.translated.connect(self.on_translated)
        self.bridge.status.connect(lambda s: self.status.setText(s))

        self.setWindowTitle("Madz Captions")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QtWidgets.QFrame(objectName="card")
        outer.addWidget(card)
        lay = QtWidgets.QVBoxLayout(card)
        lay.setContentsMargins(24, 12, 24, 14)
        lay.setSpacing(6)

        self.bar = QtWidgets.QWidget(objectName="bar")
        hb = QtWidgets.QHBoxLayout(self.bar)
        hb.setContentsMargins(0, 0, 0, 2)
        live = QtWidgets.QLabel("● LIVE CC", objectName="live")
        hb.addWidget(live)
        self.lang = self._combo(ce.LANGS, args.lang, "Spoken language")
        self.to = self._combo({k: ("Translate: " + v if k != "off" else v) for k, v in ce.TARGETS.items()}, args.to, "Translate to")
        self.src = self._combo({"system": "🔊 System audio", "mic": "🎙 Mic", "both": "📞 Call (both)"}, args.source, "What to caption")
        for c in (self.lang, self.to, self.src):
            hb.addWidget(c)
            c.currentIndexChanged.connect(self.restart)
        hb.addStretch(1)
        for label, tip, fn in (("A−", "Smaller text", lambda: self.zoom(-2)), ("A+", "Bigger text", lambda: self.zoom(2)),
                               ("⏸", "Pause / resume", self.toggle_pause), ("📄", "Open transcripts", self.open_folder),
                               ("✕", "Close (Meta+Alt+C)", self.close)):
            b = QtWidgets.QToolButton(text=label, toolTip=tip)
            b.clicked.connect(fn)
            hb.addWidget(b)
            if label == "⏸":
                self.pause_btn = b
        lay.addWidget(self.bar)

        self.orig = QtWidgets.QLabel("", objectName="orig", wordWrap=True)
        self.partial = QtWidgets.QLabel("", objectName="partial", wordWrap=True)
        self.trans = QtWidgets.QLabel("", objectName="trans", wordWrap=True)
        self.status = QtWidgets.QLabel("", objectName="status")
        for w in (self.orig, self.partial, self.trans):
            w.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
            lay.addWidget(w)
        lay.addWidget(self.status)
        self.apply_font()
        self.bar.setVisible(False)
        self.hide_bar = QtCore.QTimer(self, singleShot=True, interval=2500, timeout=lambda: (self.bar.setVisible(False), self.reflow()))

        scr = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1100, int(scr.width() * 0.86)), 160)
        self.reflow()
        self.restart()

    def reflow(self) -> None:
        """Grow/shrink to fit the caption lines (never clip text), stay centred near the bottom of the screen."""
        scr = (self.screen() or QtGui.QGuiApplication.primaryScreen()).availableGeometry()
        w = min(1100, int(scr.width() * 0.86))
        lay = self.layout()
        h = lay.heightForWidth(w) if lay is not None and lay.hasHeightForWidth() else self.sizeHint().height()
        h = min(max(h, 96), int(scr.height() * 0.45))
        self.resize(w, h)
        self.move(scr.x() + (scr.width() - w) // 2, scr.y() + scr.height() - h - S.GAP["page"])

    def _combo(self, items: dict, current: str, tip: str) -> QtWidgets.QComboBox:
        c = QtWidgets.QComboBox(toolTip=tip)
        c.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        for k, v in items.items():
            c.addItem(v, k)
        if c.findData(current) < 0:
            c.addItem(current, current)
        c.setCurrentIndex(c.findData(current))
        return c

    def apply_font(self) -> None:
        f = QtGui.QFont()
        f.setPixelSize(self.font_px)
        f.setWeight(QtGui.QFont.Weight.DemiBold)
        for w in (self.orig, self.trans):
            w.setFont(f)
        f2 = QtGui.QFont(f)
        f2.setPixelSize(max(12, int(self.font_px * 0.85)))
        f2.setWeight(QtGui.QFont.Weight.Normal)
        self.partial.setFont(f2)

    def zoom(self, d: int) -> None:
        self.font_px = max(14, min(64, self.font_px + d))
        ce.save_setting("captions_font", str(self.font_px))
        self.apply_font()
        self.reflow()

    # ---- worker
    def restart(self) -> None:
        opts = {"lang": self.lang.currentData(), "to": self.to.currentData(),
                "source": self.src.currentData(), "model": self.args.model}
        for k, key in (("lang", "captions_language"), ("to", "captions_translate"), ("source", "captions_source")):
            if getattr(self.args, k) != opts[k]:
                ce.save_setting(key, opts[k])
                setattr(self.args, k, opts[k])
        if self.worker:
            self.worker.stop.set()
        self.trans.setVisible(opts["to"] != "off")
        self.worker = Worker(self.bridge, opts)
        self.worker.start()

    def toggle_pause(self) -> None:
        cap = self.worker and self.worker.cap
        if cap:
            cap.paused = not cap.paused
            self.pause_btn.setText("▶" if cap.paused else "⏸")
            self.status.setText("Paused" if cap.paused else "Listening...")

    def open_folder(self) -> None:
        ce.TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["xdg-open", str(ce.TRANSCRIPTS)])

    # ---- captions
    def on_partial(self, text: str) -> None:
        self.partial.setText(ce.wrap_caption(text, 80, 2))
        self.reflow()

    def on_final(self, line: ce.Line) -> None:
        self.history.append(line)
        self.writer.add(line)
        recent = " ".join(ln.text for ln in self.history[-3:])
        self.orig.setText(ce.wrap_caption(recent, 80, 2))
        self.partial.setText("")
        lang = ce.LANGS.get(line.lang, line.lang)
        if lang and not self.status.text().startswith(("Captions error", "Paused")):
            self.status.setText(f"Hearing: {lang} · offline · transcript saved")
        self.reflow()

    def on_translated(self, line: ce.Line) -> None:
        self.writer.flush()
        recent = " ".join(ln.translation for ln in self.history[-2:] if ln.translation)
        self.trans.setText(ce.wrap_caption(recent, 80, 2))
        self.reflow()

    # ---- window behaviour
    def enterEvent(self, e):
        self.hide_bar.stop()
        self.bar.setVisible(True)
        self.reflow()

    def leaveEvent(self, e):
        self.hide_bar.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()

    def closeEvent(self, e):
        if self.worker:
            self.worker.stop.set()
        self.writer.flush()
        super().closeEvent(e)
        QtWidgets.QApplication.quit()


def run(args) -> int:
    S.own_look()
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Captions")
    app.setDesktopFileName("madz-captions")
    import signal
    signal.signal(signal.SIGTERM, lambda *a: app.quit())
    tick = QtCore.QTimer(interval=300, timeout=lambda: None)  # lets Python see SIGTERM
    tick.start()
    w = CaptionBar(args)
    w.show()
    rc = app.exec()
    w.writer.flush()
    return rc
