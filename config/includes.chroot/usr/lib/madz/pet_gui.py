"""Madz Pet — Madzu, the 3D robot face of Madz AI.

Roams the desktop; walks, runs, jumps, lies down to sleep; follows the mouse
when told. Above all it is the face of Madz AI: tell Madzu to do something
("open firefox and set volume 40", "wifi off pannu", "enna time?") and it
carries it out on the PC through Madz NEXUS, acting it out as it goes
(thinking, pointing at the app it opens, happy when done, surprised on error).
NEXUS, the voice assistant (Hey Madz), Spotlight and the Madz AI HUD also make
Madzu act while they work, through madz_pet_link (a local Unix socket).

Madzu is the animated Madz Kavasam robot (madzu.glb, 17 artist-made clips):
a frameless, translucent, always-on-top window hosts a QtWebEngine view that
renders it with Three.js (/usr/share/madz/pet/3d/). Qt drives the behaviour and
tells the 3D scene which clip to play. If QtWebEngine is unavailable, Madzu
falls back to an animated sprite so the pet always works.

Runs as an XWayland (xcb) client so global cursor position and free window
placement work on KDE Plasma 6 Wayland.
"""
from __future__ import annotations

import json
import math
import os
import random
import re
import sys
import threading

sys.path.insert(0, "/usr/lib/madz")
try:
    import madz_ai as ai
except Exception:
    ai = None

from PyQt6 import QtCore, QtGui, QtNetwork, QtWidgets  # noqa: E402

# optional 3D backend
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
    HAVE_WEB = True
except Exception:
    HAVE_WEB = False

W, H = 340, 340         # window box
FPS = 33
GROUND_MARGIN = 6
FEET = int(H * 0.84)    # feet y inside the window
SCENE_URL = "file:///usr/share/madz/pet/3d/pet3d.html"   # Madz Kavasam robot GLB + its own animation clips
SPRITE_PATH = "/usr/share/madz/pet/madzu.png"


class _Bridge(QtCore.QObject):
    """Carries a worker thread's result back to the UI thread."""
    reply = QtCore.pyqtSignal(str, str)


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
        self.busy = False          # a request is being carried out
        self.pending = None        # (act, text, secs, point_at_x): do it once Madzu arrives
        self.dash = False          # running to a task spot: much faster than roaming
        self._bridge = _Bridge(); self._bridge.reply.connect(self._on_reply)
        self._start_link()
        self._place()
        QtCore.QTimer.singleShot(1500, lambda: self.act("hi", "Hi! Naan Madzu 🤖 Enna venum sollu!", 4))

    def cursor_global(self):
        return QtGui.QCursor.pos()

    # ---- decisions ----
    def think(self):
        if self.dragging or (self.state == PetBrain.SLEEP and self.t < self.rest_until):
            return
        if self.dash or self.pending or self.busy:     # on a job for the user: no roaming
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
            speed = 11.0 if self.dash else (3.2 if self.state == PetBrain.RUN else 1.7)
            if abs(dist) < max(8, speed):
                self.vx = 0; self.target_x = None; self.dash = False
                self.state = PetBrain.REST; self.rest_until = self.t + random.randint(60, 160)
                if self.pending:
                    name, text, secs, at = self.pending; self.pending = None
                    self.face = 1 if at >= self.x else -1
                    self.act(name, text, secs)
            else:
                self.face = 1 if dist > 0 else -1
                self.vx = speed * self.face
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

    # ---- the face of Madz AI ----
    def spot(self, where):
        """Screen x Madzu stands at to act on the dock / the tray, and the x it points at."""
        g = self.scr
        if where == "tray":            # Madz top bar: status icons at the right end
            at = g.x() + g.width() - 40
            return max(g.x() + 60, at - 170), at
        at = g.x() + g.width() // 2     # dock: bottom centre
        side = -1 if self.x < at else 1
        return at + side * 190, at

    def act(self, name, text="", secs=3.0, go=None):
        """Play a reaction clip (think/point/happy/hi/...) and optionally say something.
        With go="dock"/"tray", Madzu first runs there and does it on arrival."""
        secs = max(1.0, min(float(secs or 3), 30.0))
        if go in ("dock", "tray") and not self.dragging:
            x, at = self.spot(go)
            if self.state == PetBrain.SLEEP:
                self.state = PetBrain.IDLE
            if abs(x - self.x) > 30:
                self.pending = (name, text, secs, at)
                self.target_x = float(x); self.state = PetBrain.RUN; self.dash = True
                self.follow = False
                return
            self.face = 1 if at >= self.x else -1
        if name == "sleep":
            self.sleep(); name = None
        elif name == "jump":
            self.jump(); name = None
        elif name == "dance":
            self.state = PetBrain.REST; self.vx = 0; self.target_x = None
            self.rest_until = self.t + int(secs * 1000 / FPS)
        elif name and name != "idle":
            # stop and face the user while acting (wakes Madzu up too)
            if self.state == PetBrain.SLEEP:
                self.state = PetBrain.IDLE
            if self.state in (PetBrain.WALK, PetBrain.RUN, PetBrain.IDLE, PetBrain.REST, PetBrain.SLEEP):
                self.state = PetBrain.REST; self.vx = 0; self.target_x = None
                self.rest_until = self.t + int(secs * 1000 / FPS)
        if name:
            self._render_act(name, secs)
        if text:
            self.say(text, min(max(secs, 2.5), 9.0))

    def _render_act(self, name, secs):
        pass  # sprite fallback has no clips

    def _start_link(self):
        """Local socket where NEXUS / voice / Spotlight / Madz AI ask Madzu to act (madz_pet_link)."""
        try:
            import madz_pet_link as pet
            path = pet.socket_path()
            os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        except Exception:
            return
        QtNetwork.QLocalServer.removeServer(path)
        self.server = QtNetwork.QLocalServer(self)
        self.server.setSocketOptions(QtNetwork.QLocalServer.SocketOption.UserAccessOption)
        if not self.server.listen(path):
            return
        self.server.newConnection.connect(self._on_link)

    def _on_link(self):
        while self.server.hasPendingConnections():
            c = self.server.nextPendingConnection()
            c.readyRead.connect(lambda c=c: self._read_link(c))
            c.disconnected.connect(c.deleteLater)

    def _read_link(self, c):
        while c.canReadLine():
            try:
                m = json.loads(bytes(c.readLine()).decode("utf-8", "replace"))
                self.act(m.get("act"), str(m.get("say") or ""), m.get("secs") or 3, m.get("go"))
                if m.get("act") in ("happy", "surprised"):
                    self.busy = False
            except (ValueError, AttributeError):
                pass

    def _on_reply(self, act, text):
        self.busy = False
        if act or text:
            self.act(act or None, text, max(3.0, min(9.0, len(text) / 14)))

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
            "jump": self.jump, "dance": lambda: self.act("dance", "💃🕺", 6),
            "hide": lambda: (self.hide(), QtCore.QTimer.singleShot(6000, self.show)),
        }
        fn = table.get(a)
        if fn:
            fn(); return True
        return False

    def talk(self):
        self.act("hi", "", 2)
        text, ok = QtWidgets.QInputDialog.getText(
            self, "Madzu — Madz AI", "Enna pannanum? (e.g. open firefox, volume 40, wifi off, enna time?)")
        if ok and text.strip():
            self.respond(text.strip())

    def _voice(self):
        """Push-to-talk: madz-voice listens and runs the command; Madzu acts it out via the link."""
        self.act("think", "Kekkuren… 🎤", 6)
        QtCore.QProcess.startDetached("madz-voice", [])

    PET_CMDS = [
        (r"\b(follow|pin ?thodar|pinnadi va|kooda va)\b", "follow"),
        (r"\b(stop following|unfollow|follow venam|ni po)\b", "stop"),
        (r"^(come|come here|inga va|va da|va)\b", "come"),
        (r"\b(sleep|thoongu|thungu|go to sleep)\b", "sleep"),
        (r"\b(wake up|ezhunthiru|ezhundhiru)\b", "wake"),
        (r"^(jump|kudhi|kuthi)\b", "jump"),
        (r"^(dance|aadu|aadu da|dance pannu)\b", "dance"),
        (r"^(hide|olinjiko)\b", "hide"),
        (r"^(hi|hello|hey|vanakkam|hai)( madzu)?[!. ]*$", "hi"),
    ]

    def respond(self, text):
        """Do what the user asked: pet tricks right here, everything else on the PC via NEXUS."""
        t = text.lower().strip()
        for pat, action in self.PET_CMDS:
            if re.search(pat, t):
                if action == "hi":
                    self.act("hi", random.choice(["Vanakkam! 👋", "Hi boss! 👋", "Hello! Enna pannalam?"]), 3)
                elif action == "dance":
                    self.act("dance", "💃🕺", 6)
                else:
                    self.do_action(action)
                return
        if self.busy:
            self.act("wink", "Wait boss, oru vela panitu iruken…", 3); return
        self.busy = True
        self.act("think", "Hmm… 🤔", 30)
        threading.Thread(target=self._carry_out, args=(text,), daemon=True).start()

    def _carry_out(self, text):
        """Worker thread. NEXUS plans + runs the steps and makes Madzu act via the socket."""
        try:
            import nexus_core as nx
        except Exception:
            nx = None
        if nx is not None:
            try:
                import voice_intents as vi
                confirm = vi._confirm
            except Exception:
                confirm = None

            class Hooks(nx.Hooks):
                def confirm(self, step):
                    lab = step.args.get("cmd") if step.tool == "shell" else step.say
                    return bool(confirm) and confirm(f"Madzu wants to:\n\n{lab}\n\n({step.why}) Allow it?")
            try:
                plan = nx.run(text, Hooks())
                linked = getattr(self, "server", None) is not None and self.server.isListening()
                ok = not any(s.status in ("failed", "blocked") for s in plan.steps)
                # NEXUS already told Madzu the outcome over the link; only report here without it
                self._bridge.reply.emit("" if linked else ("happy" if ok else "surprised"),
                                        "" if linked else (plan.reply or "Done boss!"))
                return
            except Exception:
                pass
        reply = self._ai_reply(text)
        self._bridge.reply.emit("talk", reply)

    def _ai_reply(self, text):
        if ai is None:
            return random.choice(["😊", "Super!", "Sari da!", "Hehe 🐾", "Naan ketten!"])
        try:
            msgs = [
                {"role": "system", "content":
                 "You are Madzu, the cute 3D robot face of Madz AI on Madz OS. Reply in ONE short, "
                 "warm, playful line (<=14 words), matching the user's language (Tamil/Tanglish/"
                 "English). No markdown."},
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
        a_talk = m.addAction("💬 Ask Madzu to do anything…")
        a_voice = m.addAction("🎤 Speak to Madzu (voice)"); m.addSeparator()
        a_hide = m.addAction("🙈 Hide"); a_quit = m.addAction("❌ Quit")
        c = m.exec(pos)
        if c == a_follow: self.set_follow(not self.follow)
        elif c == a_come: self.come()
        elif c == a_sleep: self.sleep()
        elif c == a_talk: self.talk()
        elif c == a_voice: self._voice()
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

    def _render_act(self, name, secs):
        self._js(f"window.madzu&&madzu.act&&madzu.act('{name}',{float(secs)})")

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
