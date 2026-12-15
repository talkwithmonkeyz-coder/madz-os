"""Madz Pet — a cute mini desktop creature ("Madzu").

Roams the desktop; walks, runs, jumps, sleeps; follows the mouse when told;
wanders off to rest at random spots; reacts when you talk to it (Madz AI).

Runs as an XWayland (xcb) client so global cursor position and free window
placement work on KDE Plasma 6 Wayland. Drawn entirely with QPainter — no
sprite assets, fully offline.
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

SIZE = 128              # widget box (creature sits in the lower middle)
BODY = 52               # body radius-ish
FPS = 33                # ms per frame (~30 fps)
GROUND_MARGIN = 8       # gap above the panel / screen bottom

CYAN = QtGui.QColor("#00f0ff")
MAGENTA = QtGui.QColor("#ff2bd6")
DEEP = QtGui.QColor("#0b1b3a")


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
        self.resize(SIZE, SIZE)
        self.setMouseTracking(True)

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
        self.blink = 0
        self.squash = 0.0                        # landing squash
        self.say_text = ""
        self.say_until = 0
        self.rest_until = 0
        self.look = QtCore.QPointF(0, 0)         # pupil offset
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

    # ---- geometry ----
    def _place(self) -> None:
        self.move(int(self.x - SIZE / 2), int(self.y - SIZE + 12))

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
        if self.blink > 0:
            self.blink -= 1
        elif random.random() < 0.015:
            self.blink = 7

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
        # pupils track cursor
        c = self.cursor_global()
        dx = max(-1.0, min(1.0, (c.x() - self.x) / 300.0))
        dy = max(-1.0, min(1.0, (c.y() - self.y) / 300.0))
        self.look = QtCore.QPointF(dx * 4, dy * 3)

    # ---- speech ----
    def say(self, text: str, secs: float = 3.5) -> None:
        self.say_text = text
        self.say_until = self.t + int(secs * 1000 / FPS)

    # ---- painting ----
    def paintEvent(self, _e) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        cx = SIZE / 2
        feet_y = SIZE - 14
        walking = self.state in (PetBrain.WALK, PetBrain.RUN) and abs(self.vx) > 0.2
        running = self.state == PetBrain.RUN
        sleeping = self.state == PetBrain.SLEEP and abs(self.vx) < 0.2 and self.y >= self.ground - 1
        airborne = self.y < self.ground - 2

        # bob & squash/stretch
        bob = 0.0
        if walking:
            period = 8 if running else 14
            bob = -abs((self.t % period) - period / 2) * 0.6 + 2
        sx, sy = 1.0, 1.0
        if self.squash > 0:
            sx, sy = 1 + 0.35 * self.squash, 1 - 0.35 * self.squash
        elif airborne:
            sx, sy = 0.9, 1.12

        by = feet_y - BODY / 2 + bob
        bw, bh = BODY * sx, BODY * sy

        talking = bool(self.say_text) and self.t < self.say_until
        excited = talking or self.squash > 0.3

        # --- realistic puppy palette ---
        c_top = QtGui.QColor("#f9efd8")
        c_bot = QtGui.QColor("#e6cfa6")
        c_out = QtGui.QColor("#cbb084")
        ear_c = QtGui.QColor("#c79a66")
        ear_dk = QtGui.QColor("#a87c4d")
        muzzle = QtGui.QColor("#fdf6e6")
        nose_c = QtGui.QColor("#3a2a22")
        eye_c = QtGui.QColor("#2b1d15")
        pink = QtGui.QColor("#ff86ad")

        # ground shadow
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(0, 0, 0, 65))
        shw = BODY * (1.1 if not airborne else 0.6)
        p.drawEllipse(QtCore.QRectF(cx - shw / 2, feet_y + 1, shw, 9))

        # motion
        if walking:
            period = 6 if running else 10
            ph = (self.t % period) / period * 2 * math.pi
            amp = 8 if running else 5
        else:
            ph, amp = 0.0, 0.0
        swA = math.sin(ph) * amp
        swB = math.sin(ph + math.pi) * amp
        wag = math.sin(self.t * (0.8 if excited else (0.9 if walking else 0.33))) * (14 if excited else 9)
        lie = 14 if sleeping else 0
        lx = self.look.x() * self.face
        ly = self.look.y()

        p.save()
        if self.face < 0:
            p.translate(SIZE, 0)
            p.scale(-1, 1)

        bcy = feet_y - 24 + lie
        hx, hy = cx + 23, feet_y - 34 + lie * 1.4

        def cream_leg(hxp, footx, lift):
            p.setPen(QtGui.QPen(c_bot, 11, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
            p.drawLine(QtCore.QPointF(hxp, bcy + 6), QtCore.QPointF(footx, feet_y - 2 - lift))

        # tail (behind body), same cream so it merges
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        tail = QtGui.QPainterPath()
        tail.moveTo(cx - 24, bcy)
        tail.quadTo(cx - 36, bcy - 9 - wag * 0.3, cx - 33 + wag * 0.5, bcy - 20 - wag * 0.5)
        p.setPen(QtGui.QPen(c_bot, 11, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
        p.drawPath(tail)

        # far legs (behind body)
        if not sleeping:
            cream_leg(cx - 14, cx - 16 + swA, abs(swA) * 0.3)
            cream_leg(cx + 13, cx + 11 + swB, abs(swB) * 0.3)

        # --- single seamless body silhouette (overlapping cream fills, no seams) ---
        sil = QtGui.QPainterPath()
        sil.setFillRule(QtCore.Qt.FillRule.WindingFill)
        bodyh = 34 - lie * 0.5
        sil.addEllipse(QtCore.QRectF(cx - 32, bcy - bodyh / 2, 30, bodyh))         # haunch
        sil.addEllipse(QtCore.QRectF(cx - 16, bcy - bodyh / 2 - 1, 34, bodyh + 2))  # mid
        sil.addEllipse(QtCore.QRectF(cx + 2, bcy - bodyh / 2 + 2, 24, bodyh - 2))   # chest
        sil.addEllipse(QtCore.QRectF(cx + 8, bcy - 16, 22, 22))                     # neck filler
        sil.addEllipse(QtCore.QRectF(hx - 16, hy - 15, 32, 31))                     # head
        sil.addEllipse(QtCore.QRectF(hx + 2, hy - 2, 26, 19))                       # muzzle
        grad = QtGui.QLinearGradient(0, bcy - 20, 0, feet_y)
        grad.setColorAt(0, c_top)
        grad.setColorAt(1, c_bot)
        p.fillPath(sil, grad)

        # near legs (front), cream — merge with body
        if sleeping:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(c_bot)
            p.drawEllipse(QtCore.QRectF(cx - 12, feet_y - 8, 20, 8))
            p.drawEllipse(QtCore.QRectF(cx + 8, feet_y - 8, 20, 8))
        else:
            cream_leg(cx - 10, cx - 12 + swB, abs(swB) * 0.3)
            cream_leg(cx + 16, cx + 18 + swA, abs(swA) * 0.3)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(c_bot)
            for fx in (cx - 12 + swB, cx + 18 + swA):
                p.drawEllipse(QtCore.QPointF(fx, feet_y - 2), 6, 3.6)

        # soft belly shading for depth (clipped to silhouette)
        p.save()
        p.setClipPath(sil)
        sh = QtGui.QLinearGradient(0, bcy, 0, feet_y)
        sh.setColorAt(0, QtGui.QColor(0, 0, 0, 0))
        sh.setColorAt(1, QtGui.QColor(120, 90, 50, 55))
        p.fillRect(QtCore.QRectF(cx - 40, bcy - 20, 100, 70), sh)
        # back marking (soft brown patch)
        p.setBrush(QtGui.QColor(199, 154, 102, 150))
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.drawEllipse(QtCore.QRectF(cx - 22, bcy - bodyh / 2 - 1, 26, 16))
        p.restore()

        # subtle outline on the silhouette edge (soft, single colour)
        p.setPen(QtGui.QPen(c_out, 1.4))
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        p.drawPath(sil.simplified())

        # floppy ear (brown), hangs over the side of the head
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        ear = QtGui.QPainterPath()
        ear.moveTo(hx - 4, hy - 14)
        ear.cubicTo(hx - 22, hy - 16, hx - 23, hy + 6 + (3 if walking else 0), hx - 12, hy + 12)
        ear.cubicTo(hx - 8, hy + 4, hx - 4, hy - 2, hx - 2, hy - 10)
        ear.closeSubpath()
        p.setBrush(ear_dk)
        p.drawPath(ear)
        p.setBrush(ear_c)
        p.save()
        p.translate(1, -1)
        p.drawPath(ear)
        p.restore()

        # muzzle highlight
        p.setBrush(muzzle)
        p.drawEllipse(QtCore.QRectF(hx + 4, hy + 1, 24, 15))
        # nose
        p.setBrush(nose_c)
        p.drawEllipse(QtCore.QRectF(hx + 20, hy + 2, 9, 7))
        p.setBrush(QtGui.QColor(255, 255, 255, 110))
        p.drawEllipse(QtCore.QRectF(hx + 22, hy + 3, 3, 2.4))
        # mouth
        p.setPen(QtGui.QPen(nose_c, 1.8))
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        my = hy + 11
        path = QtGui.QPainterPath()
        path.moveTo(hx + 24, hy + 8)
        path.quadTo(hx + 20, my + 2, hx + 15, my)
        path.quadTo(hx + 11, my + 2, hx + 8, my - 2)
        p.drawPath(path)
        # tongue when excited/running
        if (excited or running) and not sleeping:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(pink)
            p.drawRoundedRect(QtCore.QRectF(hx + 15, my, 7, 9 + 2 * math.sin(self.t * 0.6)), 3, 3)

        # eye
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        exx, eyy = hx + 2, hy - 3
        if sleeping or self.blink > 3:
            p.setPen(QtGui.QPen(eye_c, 2.4))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            p.drawArc(QtCore.QRectF(exx - 7, eyy - 2, 14, 10), 20 * 16, 140 * 16)
        else:
            p.setBrush(QtGui.QColor("#ffffff"))
            p.drawEllipse(QtCore.QRectF(exx - 7, eyy - 8, 14, 16))
            p.setBrush(eye_c)
            p.drawEllipse(QtCore.QRectF(exx - 4 + lx, eyy - 4 + ly, 8, 9))
            p.setBrush(QtGui.QColor("#ffffff"))
            p.drawEllipse(QtCore.QRectF(exx - 2 + lx, eyy - 3 + ly, 3, 3))
        # eyebrow/marking patch over eye (soft)
        p.setBrush(QtGui.QColor(199, 154, 102, 120))
        p.drawEllipse(QtCore.QRectF(exx - 8, eyy - 12, 16, 9))

        # collar + tag
        p.setBrush(MAGENTA)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        col = QtGui.QPainterPath()
        col.moveTo(cx + 8, bcy - 12)
        col.quadTo(cx + 16, bcy - 2, cx + 22, bcy + 10)
        p.setPen(QtGui.QPen(MAGENTA, 6, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        p.drawPath(col)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor("#ffd23c"))
        p.drawEllipse(QtCore.QPointF(cx + 16, bcy + 6), 3.4, 3.4)

        # sleep Zzz
        if sleeping:
            p.setPen(QtGui.QPen(QtGui.QColor("#cfefff"), 2))
            p.setFont(QtGui.QFont("Inter", 9, QtGui.QFont.Weight.Bold))
            p.drawText(QtCore.QRectF(hx + 6, hy - 34, 40, 20),
                       QtCore.Qt.AlignmentFlag.AlignLeft, "z z")

        p.restore()

        # speech bubble (unflipped)
        if talking:
            self._bubble(p, self.say_text, cx, feet_y - 54)

    def _bubble(self, p: QtGui.QPainter, text: str, cx: float, top: float) -> None:
        p.setFont(QtGui.QFont("Inter", 8, QtGui.QFont.Weight.DemiBold))
        fm = p.fontMetrics()
        w = min(150, fm.horizontalAdvance(text) + 16)
        h = 22
        x = max(2, min(SIZE - w - 2, cx - w / 2))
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
