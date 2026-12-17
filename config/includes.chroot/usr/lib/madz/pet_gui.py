"""Madz Pet — a cute mini desktop creature ("Madzu").

Roams the desktop; walks, runs, jumps, sleeps; follows the mouse when told;
wanders off to rest at random spots; reacts when you talk to it (Madz AI).

Madzu is a real 3D robot companion (Muse): a frameless, translucent, always-on-top window hosts
a QtWebEngine view that renders the Three.js puppy (/usr/share/madz/pet/3d/)
with true articulated movement (legs actually walk/run, body bobs, ears flop,
tail wags). Qt drives the behaviour (roaming, mouse-follow, talk) and tells the
3D scene which action to play. If QtWebEngine is unavailable, Madzu falls back
to an animated sprite so the pet always works.

Runs as an XWayland (xcb) client so global cursor position and free window
placement work on KDE Plasma 6 Wayland.
"""
from __future__ import annotations

import math
import os
import random
import sys

sys.path.insert(0, "/usr/lib/madz")
try:
    import madz_ai as ai
except Exception:
    ai = None

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

# optional 3D backend
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
    HAVE_WEB = True
except Exception:
    HAVE_WEB = False

W, H = 300, 300         # window box
FPS = 33
GROUND_MARGIN = 6
FEET = int(H * 0.84)    # feet y inside the window
SCENE_URL = "file:///usr/share/madz/pet/robot/madzu.html"   # Dev's robot artwork (walk/sit/dance/wave) animated; 3d/ = Muse GLB robot
SPRITE_PATH = "/usr/share/madz/pet/madzu.png"


class PetBrain:
    IDLE, WALK, RUN, JUMP, SLEEP, FOLLOW, REST = range(7)


class Behaviour:
    """Shared brain/physics/interaction. Mixed into a QWidget subclass that
    provides _place(), _render_say(text), _render_tick(), and sizing."""

    def init_behaviour(self) -> None:
        scr = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.scr = scr
        self.ground = scr.y() + scr.height() - GROUND_MARGIN
        self.x = float(scr.x() + scr.width() // 2)
        self.y = float(self.ground)
        self.vx = 0.0; self.vy = 0.0
        self.face = 1
        self.state = PetBrain.IDLE
        self.follow = False
        self.target_x = None
        self.t = 0
        self.squash = 0.0
        self.say_text = ""; self.say_until = 0
        self.rest_until = 0
        self.dragging = False
        self.drag_last = QtCore.QPoint()

        self.anim = QtCore.QTimer(self); self.anim.timeout.connect(self.tick); self.anim.start(FPS)
        self.brain = QtCore.QTimer(self); self.brain.timeout.connect(self.think); self.brain.start(2600)
        self._place()
        QtCore.QTimer.singleShot(900, lambda: self.say("Hi! Naan Madzu 🤖"))

    def cursor_global(self):
        return QtGui.QCursor.pos()

    # ---- decisions ----
    def think(self):
        if self.dragging or (self.state == PetBrain.SLEEP and self.t < self.rest_until):
            return
        if self.follow:
            return
        if self.state == PetBrain.REST and self.t < self.rest_until:
            return
        roll = random.random()
        lo, hi = self.scr.x() + 70, self.scr.x() + self.scr.width() - 70
        if roll < 0.22:
            self.state = PetBrain.SLEEP; self.rest_until = self.t + random.randint(120, 300)
            self.vx = 0; self.say(random.choice(["Zzz…", "Konjam rest 😴", "Sleepy…"]))
        elif roll < 0.42:
            self.target_x = random.uniform(lo, hi); self.state = PetBrain.WALK
        elif roll < 0.6:
            self.target_x = random.uniform(lo, hi); self.state = PetBrain.RUN
        elif roll < 0.72:
            self.jump()
        else:
            self.state = PetBrain.IDLE; self.vx = 0
            if roll > 0.9:
                self.say(random.choice(["👀", "Hmm?", "La la la~", "😊"]))

    def jump(self):
        if self.y >= self.ground - 1:
            self.vy = -11.5
            if self.state in (PetBrain.IDLE, PetBrain.SLEEP):
                self.state = PetBrain.WALK

    # ---- per-frame ----
    def tick(self):
        self.t += 1
        if not self.dragging:
            self._behave(); self._physics()
        self._place()
        self._render_tick()

    def _behave(self):
        if self.follow:
            tx = self.cursor_global().x(); dist = tx - self.x
            if abs(dist) > 26:
                far = abs(dist) > 260
                self.state = PetBrain.RUN if far else PetBrain.WALK
                self.face = 1 if dist > 0 else -1
                self.vx = (3.4 if far else 2.0) * self.face
                if self.y >= self.ground - 1 and random.random() < 0.01:
                    self.jump()
            else:
                self.vx = 0; self.state = PetBrain.IDLE
        elif self.state in (PetBrain.WALK, PetBrain.RUN) and self.target_x is not None:
            dist = self.target_x - self.x
            if abs(dist) < 8:
                self.vx = 0; self.target_x = None
                self.state = PetBrain.REST; self.rest_until = self.t + random.randint(60, 160)
            else:
                self.face = 1 if dist > 0 else -1
                self.vx = (3.2 if self.state == PetBrain.RUN else 1.7) * self.face
        elif self.state != PetBrain.JUMP:
            self.vx *= 0.82

    def _physics(self):
        self.x += self.vx
        self.vy += 0.9; self.y += self.vy
        if self.y >= self.ground:
            if self.vy > 6:
                self.squash = min(1.0, self.vy / 14.0)
            self.y = self.ground; self.vy = 0
        if self.squash > 0:
            self.squash *= 0.78
            if self.squash < 0.02:
                self.squash = 0.0
        lo, hi = self.scr.x() + 40, self.scr.x() + self.scr.width() - 40
        if self.x < lo:
            self.x = lo; self.face = 1; self.target_x = None
        if self.x > hi:
            self.x = hi; self.face = -1; self.target_x = None

    def say(self, text, secs=3.5):
        self.say_text = text; self.say_until = self.t + int(secs * 1000 / FPS)
        self._render_say(text, secs)

    # ---- commands (also callable by AI) ----
    def set_follow(self, on):
        self.follow = on
        self.say("Follow pandren! 🧲" if on else "Okay, free-a suthuren~")

    def come(self):
        self.target_x = float(self.cursor_global().x()); self.state = PetBrain.RUN

    def sleep(self):
        self.state = PetBrain.SLEEP; self.rest_until = self.t + 300; self.vx = 0; self.say("Zzz… 😴")

    def wake(self):
        self.state = PetBrain.IDLE; self.rest_until = 0; self.say("Ezhunthiten! 😄")

    def do_action(self, action):
        a = action.strip().lower()
        table = {
            "follow": lambda: self.set_follow(True),
            "stop": lambda: self.set_follow(False),
            "unfollow": lambda: self.set_follow(False),
            "come": self.come, "sleep": self.sleep, "wake": self.wake,
            "jump": self.jump, "dance": self._dance,
            "hide": lambda: (self.hide(), QtCore.QTimer.singleShot(6000, self.show)),
        }
        fn = table.get(a)
        if fn:
            fn(); return True
        return False

    def _dance(self):
        self.say("💃🕺")
        for i in range(6):
            QtCore.QTimer.singleShot(i * 180, self.jump)

    def talk(self):
        text, ok = QtWidgets.QInputDialog.getText(self, "Talk to Madzu", "Sollu Madzu kitta:")
        if ok and text.strip():
            self.respond(text.strip())

    def respond(self, text):
        reply = self._ai_reply(text)
        action = None; low = reply.lower()
        for key in ("act:", "action:"):
            if key in low:
                idx = low.index(key) + len(key)
                rest = reply[idx:].split()
                action = rest[0].strip(".,!") if rest else None
                reply = reply[: low.index(key)].strip(); break
        if action and self.do_action(action):
            if reply:
                self.say(reply)
            return
        t = text.lower()
        if any(w in t for w in ("follow", "varu", "va ")):
            self.set_follow(True); return
        if any(w in t for w in ("sleep", "thoongu", "rest")):
            self.sleep(); return
        if any(w in t for w in ("stop", "venam", "ni po")):
            self.set_follow(False); return
        self.say(reply or "😊")

    def _ai_reply(self, text):
        if ai is None:
            return random.choice(["😊", "Super!", "Sari da!", "Hehe 🐾", "Naan ketten!"])
        try:
            msgs = [
                {"role": "system", "content":
                 "You are Madzu, a tiny cute AI robot companion on Madz OS. Reply in ONE very short, "
                 "warm, playful line (<=8 words), matching the user's language (Tamil/Tanglish/"
                 "English). If the user clearly asks you to follow/stop/come/sleep/jump/dance/hide, "
                 "append a tag like ' act:follow'. No markdown."},
                {"role": "user", "content": text},
            ]
            out = ai.chat(msgs, purpose="fast")
            out = ai.strip_thinking(out).strip() if hasattr(ai, "strip_thinking") else out.strip()
            return out[:120] or "😊"
        except Exception:
            return random.choice(["😊", "Sari da!", "Hehe 🐾"])

    # ---- mouse (shared) ----
    def on_press(self, e):
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            self.dragging = True; self.drag_last = e.globalPosition().toPoint()
            self.state = PetBrain.IDLE; self.vy = 0
        elif e.button() == QtCore.Qt.MouseButton.RightButton:
            self.menu(e.globalPosition().toPoint())

    def on_move(self, e):
        if self.dragging:
            g = e.globalPosition().toPoint(); d = g - self.drag_last
            self.x += d.x(); self.y += d.y(); self.drag_last = g; self._place()

    def on_release(self, e):
        if self.dragging:
            self.dragging = False; self.vy = 0
            self.say(random.choice(["Wheee!", "😵", "Okay okay!"]), 1.6)

    def menu(self, pos):
        m = QtWidgets.QMenu()
        a_follow = m.addAction("🛑 Stop following" if self.follow else "🧲 Follow my mouse")
        a_come = m.addAction("👋 Come here"); a_sleep = m.addAction("😴 Sleep")
        a_talk = m.addAction("💬 Talk to Madzu"); m.addSeparator()
        a_hide = m.addAction("🙈 Hide"); a_quit = m.addAction("❌ Quit")
        c = m.exec(pos)
        if c == a_follow: self.set_follow(not self.follow)
        elif c == a_come: self.come()
        elif c == a_sleep: self.sleep()
        elif c == a_talk: self.talk()
        elif c == a_hide: self.hide(); QtCore.QTimer.singleShot(8000, self.show)
        elif c == a_quit: QtWidgets.QApplication.quit()

    def js_action(self):
        """Map the Qt state to a 3D scene action name."""
        if self.y < self.ground - 2:
            return "jump"
        if self.state == PetBrain.SLEEP and abs(self.vx) < 0.2:
            return "sleep"
        if self.state == PetBrain.REST and abs(self.vx) < 0.2:
            return "sit"
        if self.state == PetBrain.RUN and abs(self.vx) > 0.2:
            return "run"
        if self.state == PetBrain.WALK and abs(self.vx) > 0.2:
            return "walk"
        if self.follow and abs(self.vx) > 0.2:
            return "run" if self.state == PetBrain.RUN else "walk"
        return "idle"


class PetWeb(Behaviour, QtWidgets.QWidget):
    """3D Madzu: frameless translucent window hosting a QtWebEngine scene."""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.WindowStaysOnTopHint
            | QtCore.Qt.WindowType.Tool
            | QtCore.Qt.WindowType.BypassWindowManagerHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(W, H)

        self.view = QWebEngineView(self)
        self.view.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.view.page().setBackgroundColor(QtCore.Qt.GlobalColor.transparent)
        self.view.setStyleSheet("background:transparent")
        self.view.setGeometry(0, 0, W, H)
        self.view.load(QtCore.QUrl(SCENE_URL))

        # transparent overlay catches mouse (the web view would eat it otherwise)
        self.overlay = QtWidgets.QWidget(self)
        self.overlay.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.overlay.setGeometry(0, 0, W, H)
        self.overlay.setMouseTracking(True)
        self.overlay.mousePressEvent = self.on_press
        self.overlay.mouseMoveEvent = self.on_move
        self.overlay.mouseReleaseEvent = self.on_release
        self.overlay.mouseDoubleClickEvent = lambda e: self.talk()
        self.overlay.raise_()

        self._ready = False
        self._last_push = None
        self.view.loadFinished.connect(self._on_loaded)

        self.init_behaviour()

    def _on_loaded(self, ok):
        self._ready = bool(ok)

    def _place(self):
        self.move(int(self.x - W / 2), int(self.y - FEET))

    def _js(self, code):
        if self._ready:
            self.view.page().runJavaScript(code)

    def _render_say(self, text, secs):
        safe = text.replace("\\", "\\\\").replace("'", "\\'")
        self._js(f"window.madzu&&madzu.speak('{safe}',{float(secs)})")

    def _render_tick(self):
        act = self.js_action()
        key = (act, self.face)
        if key != self._last_push:
            self._last_push = key
            self._js(f"window.madzu&&madzu.setState('{act}',{self.face})")
        # eyes follow the mouse when it is near
        try:
            c = self.cursor_global()
            dx = max(-1.0, min(1.0, (c.x() - self.x) / 260.0))
            dy = max(-1.0, min(1.0, (c.y() - (self.y - 110)) / 260.0))
            near = abs(c.x() - self.x) < 500 and abs(c.y() - self.y) < 400
            look = (round(dx, 1), round(dy, 1)) if near else None
            if look and look != getattr(self, "_last_look", None):
                self._last_look = look
                self._js(f"window.madzu&&madzu.look&&madzu.look({look[0]},{look[1]})")
        except Exception:
            pass


class PetSprite(Behaviour, QtWidgets.QWidget):
    """Fallback: animated 2D sprite pet (used when QtWebEngine is unavailable)."""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.WindowStaysOnTopHint
            | QtCore.Qt.WindowType.Tool
            | QtCore.Qt.WindowType.BypassWindowManagerHint)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(W, H)
        self.setMouseTracking(True)
        self.sprite = QtGui.QPixmap(SPRITE_PATH)
        if not self.sprite.isNull():
            self.sprite = self.sprite.scaledToHeight(150, QtCore.Qt.TransformationMode.SmoothTransformation)
        self.init_behaviour()

    def _place(self):
        self.move(int(self.x - W / 2), int(self.y - FEET))

    def _render_say(self, text, secs):
        pass  # drawn in paintEvent from say_text

    def _render_tick(self):
        self.update()

    def mousePressEvent(self, e): self.on_press(e)
    def mouseMoveEvent(self, e): self.on_move(e)
    def mouseReleaseEvent(self, e): self.on_release(e)
    def mouseDoubleClickEvent(self, e): self.talk()

    def paintEvent(self, _e):
        if self.sprite.isNull():
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        cx = W / 2; feet = FEET
        walking = self.state in (PetBrain.WALK, PetBrain.RUN) and abs(self.vx) > 0.2
        running = self.state == PetBrain.RUN
        airborne = self.y < self.ground - 2
        sleeping = self.state == PetBrain.SLEEP and abs(self.vx) < 0.2 and not airborne
        talking = bool(self.say_text) and self.t < self.say_until
        bob = -abs((self.t % (8 if running else 14)) - (8 if running else 14) / 2) * 0.9 if walking else 0
        sx, sy = 1.0, 1.0
        if self.squash > 0: sx, sy = 1 + 0.3 * self.squash, 1 - 0.3 * self.squash
        elif airborne: sx, sy = 0.92, 1.12
        pm = self.sprite; sw, sh = pm.width(), pm.height()
        p.setPen(QtCore.Qt.PenStyle.NoPen); p.setBrush(QtGui.QColor(0, 0, 0, 70))
        p.drawEllipse(QtCore.QRectF(cx - sw * 0.4, feet - 1, sw * 0.8, 11))
        p.save(); p.translate(cx, feet + bob)
        if sleeping: p.rotate(10 * self.face); sy *= 0.97
        p.scale(self.face * sx, sy)
        p.drawPixmap(QtCore.QRectF(-sw / 2, -sh, sw, sh), pm, QtCore.QRectF(0, 0, sw, sh))
        p.restore()
        if talking:
            p.setFont(QtGui.QFont("Inter", 8, QtGui.QFont.Weight.DemiBold))
            fm = p.fontMetrics(); w = min(W - 8, fm.horizontalAdvance(self.say_text) + 16); h = 22
            x = max(2, min(W - w - 2, cx - w / 2)); y = max(2, feet - sh - h)
            p.setPen(QtGui.QPen(QtGui.QColor("#00f0ff"), 1.4)); p.setBrush(QtGui.QColor(10, 18, 30, 235))
            p.drawRoundedRect(QtCore.QRectF(x, y, w, h), 8, 8)
            p.setPen(QtGui.QColor("#eafcff"))
            p.drawText(QtCore.QRectF(x, y, w, h), QtCore.Qt.AlignmentFlag.AlignCenter, self.say_text)


def run() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    # software-GL flags so WebGL renders even without a GPU driver
    os.environ.setdefault(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        "--ignore-gpu-blocklist --enable-webgl --enable-unsafe-swiftshader")  # real GPU when present, software fallback otherwise
    if HAVE_WEB:
        QtWidgets.QApplication.setAttribute(QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Pet")
    app.setDesktopFileName("madz-pet")
    app.setQuitOnLastWindowClosed(True)
    w = PetWeb() if HAVE_WEB else PetSprite()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())
