"""Madz Pet — a cute mini desktop creature ("Madzu").

Roams the desktop; walks, runs, jumps, sleeps; follows the mouse when told;
wanders off to rest at random spots; reacts when you talk to it (Madz AI).

Madzu is drawn from a high-quality rendered puppy sprite
(/usr/share/madz/pet/madzu.png) and brought to life with transform-based
animation: breathing, bob while walking, squash/stretch on jumps and landings,
horizontal flip to face the way it moves, a nap tilt + Zzz, and speech bubbles.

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

W, H = 168, 190         # widget box; feet near the bottom, headroom for bubble
SPRITE_H = 132          # rendered puppy height (px) at scale 1.0
FPS = 33                # ms per frame (~30 fps)
GROUND_MARGIN = 8       # gap above the panel / screen bottom
FEET = H - 14           # feet y inside the widget

SPRITE_PATH = "/usr/share/madz/pet/madzu.png"

CYAN = QtGui.QColor("#00f0ff")
MAGENTA = QtGui.QColor("#ff2bd6")


class PetBrain:
    """Decides what Madzu does next when left alone."""

    IDLE, WALK, RUN, JUMP, SLEEP, FOLLOW, REST = range(7)


class Pet(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.WindowStaysOnTopHint
            | QtCore.Qt.WindowType.Tool
            | QtCore.Qt.WindowType.BypassWindowManagerHint
        )
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.resize(W, H)
        self.setMouseTracking(True)

        # load the puppy sprite, scaled smoothly to SPRITE_H tall
        self.sprite = self._load_sprite()

        scr = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.scr = scr
        self.ground = scr.y() + scr.height() - GROUND_MARGIN
        self.x = float(scr.x() + scr.width() // 2)
        self.y = float(self.ground)              # feet y
        self.vx = 0.0
        self.vy = 0.0
        self.face = 1                            # 1 right, -1 left
        self.state = PetBrain.IDLE
        self.follow = False
        self.target_x: float | None = None
        self.t = 0                               # frame counter
        self.squash = 0.0                        # landing squash
        self.say_text = ""
        self.say_until = 0
        self.rest_until = 0
        self.dragging = False
        self.drag_last = QtCore.QPoint()

        self.anim = QtCore.QTimer(self)
        self.anim.timeout.connect(self.tick)
        self.anim.start(FPS)
        self.brain = QtCore.QTimer(self)
        self.brain.timeout.connect(self.think)
        self.brain.start(2600)

        self._place()
        QtCore.QTimer.singleShot(600, lambda: self.say("Hi! Naan Madzu 🐾"))

    def _load_sprite(self) -> QtGui.QPixmap:
        pm = QtGui.QPixmap(SPRITE_PATH)
        if pm.isNull():
            # fallback: a simple golden circle so the pet still shows
            pm = QtGui.QPixmap(110, SPRITE_H)
            pm.fill(QtCore.Qt.GlobalColor.transparent)
            q = QtGui.QPainter(pm)
            q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            q.setPen(QtCore.Qt.PenStyle.NoPen)
            q.setBrush(QtGui.QColor("#d98a3c"))
            q.drawEllipse(10, SPRITE_H - 100, 90, 90)
            q.end()
            return pm
        return pm.scaledToHeight(
            SPRITE_H, QtCore.Qt.TransformationMode.SmoothTransformation
        )

    # ---- geometry ----
    def _place(self) -> None:
        self.move(int(self.x - W / 2), int(self.y - FEET))

    def cursor_global(self) -> QtCore.QPoint:
        return QtGui.QCursor.pos()

    # ---- decision making ----
    def think(self) -> None:
        if self.dragging or self.state == PetBrain.SLEEP and self.t < self.rest_until:
            return
        if self.follow:
            return
        now = self.t
        if self.state == PetBrain.REST and now < self.rest_until:
            return
        roll = random.random()
        if roll < 0.22:
            self.state = PetBrain.SLEEP
            self.rest_until = now + random.randint(120, 300)
            self.vx = 0
            self.say(random.choice(["Zzz…", "Konjam rest 😴", "Sleepy…"]))
        elif roll < 0.42:
            # wander to a random spot and rest there
            self.target_x = random.uniform(self.scr.x() + 60, self.scr.x() + self.scr.width() - 60)
            self.state = PetBrain.WALK
        elif roll < 0.6:
            self.target_x = random.uniform(self.scr.x() + 60, self.scr.x() + self.scr.width() - 60)
            self.state = PetBrain.RUN
        elif roll < 0.72:
            self.jump()
        else:
            self.state = PetBrain.IDLE
            self.vx = 0
            if roll > 0.9:
                self.say(random.choice(["👀", "Hmm?", "La la la~", "😊"]))

    def jump(self) -> None:
        if self.y >= self.ground - 1:
            self.vy = -11.5
            if self.state in (PetBrain.IDLE, PetBrain.SLEEP):
                self.state = PetBrain.WALK

    # ---- per-frame update ----
    def tick(self) -> None:
        self.t += 1
        if not self.dragging:
            self._behave()
            self._physics()
        self._place()
        self.update()

    def _behave(self) -> None:
        speed = 0.0
        if self.follow:
            tx = self.cursor_global().x()
            dist = tx - self.x
            if abs(dist) > 24:
                speed = 3.4 if abs(dist) > 260 else 2.0
                self.state = PetBrain.RUN if abs(dist) > 260 else PetBrain.WALK
                self.face = 1 if dist > 0 else -1
                self.vx = speed * self.face
                if abs(dist) > 24 and self.y >= self.ground - 1 and random.random() < 0.01:
                    self.jump()
            else:
                self.vx = 0
                self.state = PetBrain.IDLE
        elif self.state in (PetBrain.WALK, PetBrain.RUN) and self.target_x is not None:
            dist = self.target_x - self.x
            if abs(dist) < 6:
                self.vx = 0
                self.target_x = None
                self.state = PetBrain.REST
                self.rest_until = self.t + random.randint(60, 160)
            else:
                speed = 3.2 if self.state == PetBrain.RUN else 1.7
                self.face = 1 if dist > 0 else -1
                self.vx = speed * self.face
        elif self.state not in (PetBrain.JUMP,):
            self.vx *= 0.8

    def _physics(self) -> None:
        self.x += self.vx
        # gravity
        self.vy += 0.9
        self.y += self.vy
        if self.y >= self.ground:
            if self.vy > 6:
                self.squash = min(1.0, self.vy / 14.0)
            self.y = self.ground
            self.vy = 0
        if self.squash > 0:
            self.squash *= 0.78
            if self.squash < 0.02:
                self.squash = 0.0
        # keep on screen
        lo, hi = self.scr.x() + 30, self.scr.x() + self.scr.width() - 30
        if self.x < lo:
            self.x = lo
            self.face = 1
            self.target_x = None
        if self.x > hi:
            self.x = hi
            self.face = -1
            self.target_x = None

    # ---- speech ----
    def say(self, text: str, secs: float = 3.5) -> None:
        self.say_text = text
        self.say_until = self.t + int(secs * 1000 / FPS)

    # ---- painting ----
    def paintEvent(self, _e) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        cx = W / 2
        feet_y = FEET
        walking = self.state in (PetBrain.WALK, PetBrain.RUN) and abs(self.vx) > 0.2
        running = self.state == PetBrain.RUN
        sleeping = (
            self.state == PetBrain.SLEEP
            and abs(self.vx) < 0.2
            and self.y >= self.ground - 1
        )
        airborne = self.y < self.ground - 2
        talking = bool(self.say_text) and self.t < self.say_until

        # vertical bob while walking/running
        bob = 0.0
        if walking:
            period = 8 if running else 14
            bob = -abs((self.t % period) - period / 2) * 0.9

        # squash / stretch + gentle breathing
        sx, sy = 1.0, 1.0
        if self.squash > 0:                     # landing: flatten
            sx, sy = 1 + 0.30 * self.squash, 1 - 0.30 * self.squash
        elif airborne:                          # mid-air: stretch up
            sx, sy = 0.92, 1.12
        else:
            breathe = 0.02 * math.sin(self.t * (0.18 if sleeping else 0.12))
            sy *= 1 + breathe
            sx *= 1 - breathe * 0.5

        # ground shadow (smaller when airborne)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(0, 0, 0, 70))
        shw = self.sprite.width() * (0.74 if not airborne else 0.42)
        p.drawEllipse(QtCore.QRectF(cx - shw / 2, feet_y - 1, shw, 11))

        # the puppy sprite, anchored at the feet (bottom-centre)
        pm = self.sprite
        sw, sh = pm.width(), pm.height()
        p.save()
        p.translate(cx, feet_y + bob)
        if sleeping:
            p.rotate(10 * self.face)            # cosy nap tilt
            sy *= 0.97
        elif airborne and self.vy < 0:
            p.rotate(-5 * self.face)            # slight lean on the way up
        p.scale(self.face * sx, sy)
        p.drawPixmap(
            QtCore.QRectF(-sw / 2, -sh, sw, sh),
            pm,
            QtCore.QRectF(0, 0, sw, sh),
        )
        p.restore()

        # sleep Zzz above the head
        if sleeping:
            p.setPen(QtGui.QPen(QtGui.QColor("#cfefff")))
            p.setFont(QtGui.QFont("Inter", 11, QtGui.QFont.Weight.Bold))
            p.drawText(
                QtCore.QRectF(cx + 8, feet_y - sh - 6, 46, 22),
                QtCore.Qt.AlignmentFlag.AlignLeft,
                "z Z",
            )

        # speech bubble
        if talking:
            self._bubble(p, self.say_text, cx, feet_y - sh - 2)

    def _bubble(self, p: QtGui.QPainter, text: str, cx: float, top: float) -> None:
        p.setFont(QtGui.QFont("Inter", 8, QtGui.QFont.Weight.DemiBold))
        fm = p.fontMetrics()
        w = min(154, fm.horizontalAdvance(text) + 16)
        h = 22
        x = max(2, min(W - w - 2, cx - w / 2))
        y = max(2, top - h)
        p.setPen(QtGui.QPen(QtGui.QColor("#00f0ff"), 1.4))
        p.setBrush(QtGui.QColor(10, 18, 30, 235))
        p.drawRoundedRect(QtCore.QRectF(x, y, w, h), 8, 8)
        p.setPen(QtGui.QColor("#eafcff"))
        p.drawText(QtCore.QRectF(x, y, w, h), QtCore.Qt.AlignmentFlag.AlignCenter, text)

    # ---- interaction ----
    def mousePressEvent(self, e) -> None:
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            self.dragging = True
            self.drag_last = e.globalPosition().toPoint()
            self.state = PetBrain.IDLE
            self.vy = 0
        elif e.button() == QtCore.Qt.MouseButton.RightButton:
            self.menu(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e) -> None:
        if self.dragging:
            g = e.globalPosition().toPoint()
            d = g - self.drag_last
            self.x += d.x()
            self.y += d.y()
            self.drag_last = g
            self._place()

    def mouseReleaseEvent(self, e) -> None:
        if self.dragging:
            self.dragging = False
            self.vy = 0  # drop with gravity
            self.say(random.choice(["Wheee!", "😵", "Okay okay!"]), 1.6)

    def mouseDoubleClickEvent(self, _e) -> None:
        self.talk()

    def menu(self, pos) -> None:
        m = QtWidgets.QMenu()
        act_follow = m.addAction("🛑 Stop following" if self.follow else "🧲 Follow my mouse")
        act_come = m.addAction("👋 Come here")
        act_sleep = m.addAction("😴 Sleep")
        act_talk = m.addAction("💬 Talk to Madzu")
        m.addSeparator()
        act_hide = m.addAction("🙈 Hide")
        act_quit = m.addAction("❌ Quit")
        chosen = m.exec(pos)
        if chosen == act_follow:
            self.set_follow(not self.follow)
        elif chosen == act_come:
            self.come()
        elif chosen == act_sleep:
            self.sleep()
        elif chosen == act_talk:
            self.talk()
        elif chosen == act_hide:
            self.hide()
            QtCore.QTimer.singleShot(8000, self.show)
        elif chosen == act_quit:
            QtWidgets.QApplication.quit()

    # ---- commands (also callable by AI) ----
    def set_follow(self, on: bool) -> None:
        self.follow = on
        self.say("Follow pandren! 🧲" if on else "Okay, free-a suthuren~")

    def come(self) -> None:
        self.target_x = float(self.cursor_global().x())
        self.state = PetBrain.RUN

    def sleep(self) -> None:
        self.state = PetBrain.SLEEP
        self.rest_until = self.t + 300
        self.vx = 0
        self.say("Zzz… 😴")

    def wake(self) -> None:
        self.state = PetBrain.IDLE
        self.rest_until = 0
        self.say("Ezhunthiten! 😄")

    def do_action(self, action: str) -> bool:
        a = action.strip().lower()
        table = {
            "follow": lambda: self.set_follow(True),
            "stop": lambda: self.set_follow(False),
            "unfollow": lambda: self.set_follow(False),
            "come": self.come,
            "sleep": self.sleep,
            "wake": self.wake,
            "jump": self.jump,
            "dance": self._dance,
            "hide": lambda: (self.hide(), QtCore.QTimer.singleShot(6000, self.show)),
        }
        fn = table.get(a)
        if fn:
            fn()
            return True
        return False

    def _dance(self) -> None:
        self.say("💃🕺")
        for i, _ in enumerate(range(6)):
            QtCore.QTimer.singleShot(i * 180, self.jump)

    def talk(self) -> None:
        text, ok = QtWidgets.QInputDialog.getText(self, "Talk to Madzu", "Sollu Madzu kitta:")
        if ok and text.strip():
            self.respond(text.strip())

    def respond(self, text: str) -> None:
        reply = self._ai_reply(text)
        # AI may embed an action tag
        action = None
        low = reply.lower()
        for key in ("act:", "action:"):
            if key in low:
                idx = low.index(key) + len(key)
                action = reply[idx:].split()[0].strip(".,!") if reply[idx:].split() else None
                reply = reply[: low.index(key)].strip()
                break
        if action and self.do_action(action):
            if reply:
                self.say(reply)
            return
        # quick built-in intents (works offline too)
        t = text.lower()
        if any(w in t for w in ("follow", "varu", "va ")):
            self.set_follow(True)
            return
        if any(w in t for w in ("sleep", "thoongu", "rest")):
            self.sleep()
            return
        if any(w in t for w in ("stop", "venam", "ni po")):
            self.set_follow(False)
            return
        self.say(reply or "😊")

    def _ai_reply(self, text: str) -> str:
        if ai is None:
            return random.choice(["😊", "Super!", "Sari da!", "Hehe 🐾", "Naan ketten!"])
        try:
            cfg = ai.load_config()
            msgs = [
                {"role": "system", "content":
                 "You are Madzu, a tiny cute desktop pet on Madz OS. Reply in ONE very short, "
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


def run() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")  # XWayland: global cursor + free placement
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Pet")
    app.setDesktopFileName("madz-pet")
    app.setQuitOnLastWindowClosed(True)
    w = Pet()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())
