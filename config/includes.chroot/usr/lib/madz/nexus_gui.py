"""Madz NEXUS HUD: the animated face of the NEXUS control core (PyQt6).

Left: the living core -- tick rings that react to voice, counter-rotating armour
segments, orbiting nodes, a particle vortex, a radar sweep, electric arcs and the
angular NEXUS visor. Right: what you asked, what NEXUS will do (step cards with
risk badges), an authorization bar for risky steps, and the command line.

Two moods:
  OVERDRIVE  crimson / ember, aggressive, arcs + glitch (default)
  SENTINEL   azure / violet, calm (matches Madz Silk)
Toggle with the mode button or Ctrl+M.
"""
from __future__ import annotations

import math
import os
import random
import shutil
import subprocess
import threading
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import (QColor, QConicalGradient, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath,
                         QPen, QPolygonF, QRadialGradient)
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

import madz_style as S  # Madz Design System (responsive sizing)
import nexus_core as core

MODES = {
    "overdrive": {"a": QColor(255, 42, 66), "b": QColor(255, 128, 36), "c": QColor(255, 210, 200),
                  "bg": QColor(10, 5, 8, 238), "dim": QColor(255, 80, 90), "name": "OVERDRIVE"},
    "sentinel": {"a": QColor(61, 155, 255), "b": QColor(139, 92, 246), "c": QColor(214, 236, 255),
                 "bg": QColor(5, 9, 20, 238), "dim": QColor(90, 160, 255), "name": "SENTINEL"},
}
if S.knight():  # Madz Knight: Sentinel runs on amber signal light instead of blue
    MODES["sentinel"] = {"a": QColor(255, 184, 28), "b": QColor(255, 122, 26), "c": QColor(255, 236, 200),
                         "bg": QColor(8, 8, 10, 240), "dim": QColor(255, 196, 90), "name": "SENTINEL"}
if S.swing():  # Madz Swing: Sentinel runs crimson with electric-blue rings
    MODES["sentinel"] = {"a": QColor(232, 38, 58), "b": QColor(47, 107, 255), "c": QColor(255, 220, 226),
                         "bg": QColor(6, 10, 26, 240), "dim": QColor(255, 90, 105), "name": "SENTINEL"}
ENERGY = {"idle": 0.32, "listening": 0.75, "thinking": 0.92, "acting": 1.0, "confirm": 0.85, "done": 0.5,
          "error": 0.6}
STATE_TEXT = {"idle": "STANDING BY", "listening": "LISTENING", "thinking": "ANALYSING", "acting": "EXECUTING",
              "confirm": "AUTHORIZATION REQUIRED", "done": "COMPLETE", "error": "FAULT"}
MONO = "JetBrains Mono"

_clock_offset = [None]   # demo renders drive time explicitly


def now() -> float:
    return _clock_offset[0] if _clock_offset[0] is not None else time.monotonic()


def alpha(c: QColor, a: float) -> QColor:
    q = QColor(c)
    q.setAlphaF(max(0.0, min(1.0, a)))
    return q


def mix(c1: QColor, c2: QColor, t: float) -> QColor:
    return QColor(int(c1.red() + (c2.red() - c1.red()) * t), int(c1.green() + (c2.green() - c1.green()) * t),
                  int(c1.blue() + (c2.blue() - c1.blue()) * t))


# --------------------------------------------------------------------------- the core

class Core(QWidget):
    def __init__(self, hud: "Hud"):
        super().__init__(hud)
        self.hud = hud
        self.energy = 0.3
        rnd = random.Random(7)
        self.parts = [[rnd.uniform(0, 6.283), rnd.uniform(0.55, 1.35), rnd.uniform(0.2, 1.0), rnd.uniform(0.6, 2.2)]
                      for _ in range(170)]
        self.arcs: list[list[QPointF]] = []
        self.arc_t = 0.0
        self.rnd = random.Random(42)

    def spectrum(self, i: int, n: int, t: float) -> float:
        x = i / n * 6.283
        v = (math.sin(x * 3 + t * 4.1) + math.sin(x * 7 - t * 6.3) * 0.6 + math.sin(x * 13 + t * 9.7) * 0.35)
        return (v / 1.95 + 1) / 2

    def paintEvent(self, _):
        m = MODES[self.hud.mode]
        st = self.hud.state
        t = now()
        target = ENERGY.get(st, 0.4)
        self.energy += (target - self.energy) * 0.08
        e = self.energy
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        c = QPointF(w / 2, h / 2 - 10)
        R = min(w, h) * 0.40
        A, B, C = m["a"], m["b"], m["c"]
        if st == "confirm":
            A = mix(A, QColor(255, 30, 40), 0.5 + 0.5 * math.sin(t * 8))
        if st == "error":
            A = QColor(255, 60, 60)
        od = self.hud.mode == "overdrive"

        # 1. ambient glow
        g = QRadialGradient(c, R * 1.45)
        g.setColorAt(0, alpha(A, 0.30 * e + 0.08))
        g.setColorAt(0.45, alpha(B, 0.10 * e))
        g.setColorAt(1, alpha(A, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, R * 1.45, R * 1.45)

        # 2. dotted hex lattice inside
        p.setBrush(alpha(A, 0.10 + 0.08 * e))
        step = 16
        for yy in range(int(-R), int(R), step):
            off = (yy // step) % 2 * step / 2
            for xx in range(int(-R), int(R), step):
                x = xx + off
                d = math.hypot(x, yy)
                if d < R * 0.92:
                    fade = 1 - d / R
                    p.setBrush(alpha(A, (0.05 + 0.18 * e) * fade))
                    p.drawEllipse(QPointF(c.x() + x, c.y() + yy), 1.1, 1.1)

        # 3. radar sweep
        cg = QConicalGradient(c, -(t * 70 * (0.6 + e)) % 360)
        cg.setColorAt(0, alpha(A, 0.38 * e))
        cg.setColorAt(0.12, alpha(A, 0.0))
        cg.setColorAt(1, alpha(A, 0.0))
        p.setBrush(cg)
        p.drawEllipse(c, R * 0.92, R * 0.92)

        # 4. particle vortex (inward while thinking, outward while acting)
        p.setPen(Qt.PenStyle.NoPen)
        for prt in self.parts:
            ang0, rad0, sz, sp = prt
            flow = {"thinking": -0.35, "acting": 0.25, "listening": -0.1}.get(st, 0.0)
            rr = ((rad0 + flow * t * sp * 0.25) % 0.9 + 0.45) * R
            ang = ang0 + t * sp * (0.25 + e * 0.9) * (1 if prt[1] > 0.9 else -1)
            x, y = c.x() + math.cos(ang) * rr, c.y() + math.sin(ang) * rr * 0.98
            a = (0.25 + 0.6 * e) * (1 - abs(rr / R - 0.9))
            p.setBrush(alpha(C if sz > 0.85 else A, a))
            p.drawEllipse(QPointF(x, y), sz * 1.6, sz * 1.6)

        # 5. spectrum tick ring
        n = 144
        rot = t * 6
        for i in range(n):
            ang = math.radians(i * 360 / n + rot)
            amp = self.spectrum(i, n, t) * (0.2 + 0.8 * (e if st in ("listening", "acting", "thinking") else e * 0.4))
            r0 = R * 1.02
            r1 = r0 + 4 + amp * R * 0.16
            major = i % 12 == 0
            pen = QPen(alpha(C if major else A, 0.35 + 0.6 * amp), 2.2 if major else 1.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(c.x() + math.cos(ang) * r0, c.y() + math.sin(ang) * r0),
                       QPointF(c.x() + math.cos(ang) * r1, c.y() + math.sin(ang) * r1))

        # 6. armour segments (counter-rotating)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k, (rad, width, count, speed, col) in enumerate((
                (0.93, 5.0, 6, -22, A), (0.82, 2.0, 3, 35, B), (0.74, 9.0, 8, 14, A), (0.62, 1.5, 2, -60, C))):
            pen = QPen(alpha(col, 0.55 + 0.4 * e), width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            rect = QRectF(c.x() - R * rad, c.y() - R * rad, 2 * R * rad, 2 * R * rad)
            span = 360 / count
            gap = span * (0.38 if k != 2 else 0.55)
            start = t * speed * (0.5 + e)
            for s in range(count):
                p.drawArc(rect, int((start + s * span) * 16), int((span - gap) * 16))
        # chromatic ghost ring (overdrive glitch)
        if od and (int(t * 7) % 9 == 0 or st == "confirm"):
            for dx, col in ((-3, QColor(0, 220, 255)), (3, B)):
                p.setPen(QPen(alpha(col, 0.35), 2))
                p.drawEllipse(QPointF(c.x() + dx, c.y()), R * 0.93, R * 0.93)

        # 7. orbiting nodes on a dashed orbit
        pen = QPen(alpha(A, 0.35), 1, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.drawEllipse(c, R * 0.69, R * 0.69)
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(3):
            ang = t * (0.9 + e) + k * 2.094
            pt = QPointF(c.x() + math.cos(ang) * R * 0.69, c.y() + math.sin(ang) * R * 0.69)
            gg = QRadialGradient(pt, 10)
            gg.setColorAt(0, alpha(C, 0.95))
            gg.setColorAt(0.4, alpha(A, 0.6))
            gg.setColorAt(1, alpha(A, 0))
            p.setBrush(gg)
            p.drawEllipse(pt, 10, 10)

        # 8. electric arcs (overdrive, busy)
        if od and st in ("thinking", "acting", "confirm", "listening"):
            if t - self.arc_t > 0.07:
                self.arc_t = t
                self.arcs = []
                for _ in range(self.rnd.randint(1, 3)):
                    a0 = self.rnd.uniform(0, 6.283)
                    a1 = a0 + self.rnd.uniform(0.5, 1.6)
                    pts = []
                    for j in range(9):
                        f = j / 8
                        aa = a0 + (a1 - a0) * f
                        rr = R * (0.6 + 0.3 * math.sin(f * 3.14)) + self.rnd.uniform(-10, 10)
                        pts.append(QPointF(c.x() + math.cos(aa) * rr, c.y() + math.sin(aa) * rr))
                    self.arcs.append(pts)
            for pts in self.arcs:
                for wdt, a in ((5, 0.18), (1.6, 0.9)):
                    p.setPen(QPen(alpha(C if wdt < 2 else A, a), wdt))
                    p.drawPolyline(QPolygonF(pts))

        # 9. faceplate: angular hexagon frame
        p.setBrush(Qt.BrushStyle.NoBrush)
        hexr = R * 0.47
        poly = QPolygonF([QPointF(c.x() + math.cos(math.radians(60 * i + 30)) * hexr,
                                  c.y() + math.sin(math.radians(60 * i + 30)) * hexr) for i in range(6)])
        fill = QRadialGradient(c, hexr)
        fill.setColorAt(0, alpha(A, 0.28 + 0.2 * e))
        fill.setColorAt(1, alpha(QColor(0, 0, 0), 0.55))
        p.setBrush(fill)
        p.setPen(QPen(alpha(A, 0.8), 2))
        p.drawPolygon(poly)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(alpha(C, 0.35), 1))
        inner = QPolygonF([QPointF(c.x() + (pt.x() - c.x()) * 0.84, c.y() + (pt.y() - c.y()) * 0.84) for pt in poly])
        p.drawPolygon(inner)

        # 10. the visor: an angular slit that widens with energy, with a scanning pupil
        open_ = 0.14 + 0.22 * e + (0.05 * math.sin(t * 20) if st == "listening" else 0)
        if st == "done":
            open_ *= 0.7
        blink = (t % 6.0) < 0.12 and st == "idle"
        if blink:
            open_ = 0.02
        vw, vh = hexr * 1.25, hexr * open_
        vis = QPainterPath()
        vis.moveTo(c.x() - vw / 2, c.y())
        vis.lineTo(c.x() - vw * 0.18, c.y() - vh)
        vis.lineTo(c.x() + vw * 0.18, c.y() - vh)
        vis.lineTo(c.x() + vw / 2, c.y())
        vis.lineTo(c.x() + vw * 0.18, c.y() + vh * 0.75)
        vis.lineTo(c.x() - vw * 0.18, c.y() + vh * 0.75)
        vis.closeSubpath()
        for spread, a in ((22, 0.10), (12, 0.18), (5, 0.35)):
            p.setPen(QPen(alpha(A, a * (0.6 + e)), spread))
            p.drawPath(vis)
        lg = QLinearGradient(c.x() - vw / 2, 0, c.x() + vw / 2, 0)
        lg.setColorAt(0, alpha(A, 0.9))
        lg.setColorAt(0.5, alpha(C, 1.0))
        lg.setColorAt(1, alpha(A, 0.9))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(lg)
        p.drawPath(vis)
        px = c.x() + math.sin(t * (1.2 + 2.5 * e)) * vw * 0.26
        pr = vh * 0.9 + 3
        pg = QRadialGradient(QPointF(px, c.y()), pr)
        pg.setColorAt(0, QColor(255, 255, 255, 255))
        pg.setColorAt(0.35, alpha(C, 0.9))
        pg.setColorAt(1, alpha(A, 0))
        p.setBrush(pg)
        p.drawEllipse(QPointF(px, c.y()), pr, pr)
        # overdrive: two hard brow blades over the visor -> the intense, locked-on look
        if od:
            tilt = 8 + 10 * e
            top = c.y() - vh - 7
            for sgn in (-1, 1):
                blade = QPolygonF([QPointF(c.x() + sgn * vw * 0.05, top + 3),
                                   QPointF(c.x() + sgn * vw * 0.50, top - tilt),
                                   QPointF(c.x() + sgn * vw * 0.47, top - tilt - 9),
                                   QPointF(c.x() + sgn * vw * 0.07, top - 8)])
                p.setBrush(alpha(A, 0.85))
                p.setPen(QPen(alpha(C, 0.5), 1))
                p.drawPolygon(blade)

        # 11. state caption
        f = QFont(MONO, 10)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 4)
        p.setFont(f)
        txt = STATE_TEXT.get(st, st.upper())
        if st in ("thinking", "acting"):
            txt += "." * (int(t * 3) % 4)
        p.setPen(alpha(C, 0.9))
        p.drawText(QRectF(0, c.y() + R * 1.24, w, 22), Qt.AlignmentFlag.AlignHCenter, txt)
        f2 = QFont(MONO, 8)
        f2.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
        p.setFont(f2)
        p.setPen(alpha(A, 0.75))
        p.drawText(QRectF(0, c.y() + R * 1.24 + 22, w, 18), Qt.AlignmentFlag.AlignHCenter,
                   f"CORE {int(e * 100):03d}%  //  {m['name']}")


# --------------------------------------------------------------------------- the step list

class Steps(QWidget):
    def __init__(self, hud: "Hud"):
        super().__init__(hud)
        self.hud = hud
        self.steps: list[core.Step] = []
        self.born: dict[int, float] = {}

    def set_steps(self, steps):
        for i in range(len(self.steps), len(steps)):
            self.born[i] = now() + 0.09 * (i - len(self.steps))
        self.steps = list(steps)

    def paintEvent(self, _):
        m = MODES[self.hud.mode]
        A, C = m["a"], m["c"]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = now()
        y = 2
        rowh = 50
        fm_title = QFont("Inter", 11)
        fm_title.setWeight(QFont.Weight.DemiBold)
        fm_small = QFont(MONO, 8)
        for i, s in enumerate(self.steps):
            k = max(0.0, min(1.0, (t - self.born.get(i, 0)) / 0.35))
            k = 1 - (1 - k) ** 3
            if k <= 0:
                continue
            x0 = 18 * (1 - k)
            r = QRectF(x0, y, self.width() - 4 - x0, rowh - 8)
            col = {"done": QColor(80, 230, 160), "failed": QColor(255, 90, 90), "blocked": QColor(255, 60, 60),
                   "skipped": QColor(150, 150, 160), "running": A}.get(s.status, alpha(C, 0.55))
            bg = QPainterPath()
            bg.addRoundedRect(r, 10, 10)
            p.fillPath(bg, alpha(A if s.status == "running" else QColor(255, 255, 255),
                                 (0.16 if s.status == "running" else 0.04) * k))
            p.setPen(QPen(alpha(col, 0.55 * k), 1))
            p.drawPath(bg)
            # status glyph
            gc = QPointF(r.left() + 22, r.center().y())
            p.setBrush(Qt.BrushStyle.NoBrush)
            if s.status == "running":
                p.setPen(QPen(alpha(A, k), 2.4))
                p.drawArc(QRectF(gc.x() - 9, gc.y() - 9, 18, 18), int(-t * 720 * 16) % (360 * 16), 250 * 16)
            else:
                p.setPen(QPen(alpha(col, k), 2))
                p.drawEllipse(gc, 9, 9)
                p.setPen(QPen(alpha(col, k), 2.2))
                if s.status == "done":
                    p.drawPolyline(QPolygonF([QPointF(gc.x() - 4, gc.y()), QPointF(gc.x() - 1, gc.y() + 3.5),
                                              QPointF(gc.x() + 4.5, gc.y() - 3.5)]))
                elif s.status in ("failed", "blocked"):
                    p.drawLine(QPointF(gc.x() - 3.5, gc.y() - 3.5), QPointF(gc.x() + 3.5, gc.y() + 3.5))
                    p.drawLine(QPointF(gc.x() + 3.5, gc.y() - 3.5), QPointF(gc.x() - 3.5, gc.y() + 3.5))
                elif s.status == "skipped":
                    p.drawLine(QPointF(gc.x() - 4, gc.y()), QPointF(gc.x() + 4, gc.y()))
                else:
                    p.setFont(fm_small)
                    p.drawText(QRectF(gc.x() - 9, gc.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, str(i + 1))
            # label + result
            p.setFont(fm_title)
            p.setPen(alpha(QColor(240, 240, 245), k))
            label = s.say or s.tool
            if s.tool == "shell":
                label = "$ " + str(s.args.get("cmd", ""))
            fm = QFontMetrics(fm_title)
            p.drawText(QRectF(r.left() + 42, r.top() + 4, r.width() - 140, 20), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(label, Qt.TextElideMode.ElideRight, int(r.width() - 140)))
            p.setFont(fm_small)
            p.setPen(alpha(QColor(200, 200, 210), 0.65 * k))
            sub = (s.result or s.why or s.tool).replace("\n", "  ·  ")
            p.drawText(QRectF(r.left() + 42, r.top() + 22, r.width() - 140, 16), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(fm_small).elidedText(sub, Qt.TextElideMode.ElideRight, int(r.width() - 140)))
            # risk badge
            bcol = {"safe": QColor(80, 230, 160), "confirm": QColor(255, 190, 60), "blocked": QColor(255, 60, 60)}[
                s.risk]
            badge = QRectF(r.right() - 86, r.center().y() - 10, 76, 20)
            bp = QPainterPath()
            bp.addRoundedRect(badge, 10, 10)
            p.fillPath(bp, alpha(bcol, 0.14 * k))
            p.setPen(QPen(alpha(bcol, 0.8 * k), 1))
            p.drawPath(bp)
            f = QFont(MONO, 7)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
            p.setFont(f)
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, s.risk.upper())
            y += rowh
        self.setMinimumHeight(max(60, y))


# --------------------------------------------------------------------------- worker

class Worker(QThread):
    plan_sig = pyqtSignal(object)
    step_sig = pyqtSignal(int, object)
    say_sig = pyqtSignal(str)
    think_sig = pyqtSignal(bool)
    confirm_sig = pyqtSignal(object)
    done_sig = pyqtSignal(object)

    def __init__(self, text: str, dry_run: bool, auto_approve: bool):
        super().__init__()
        self.text, self.dry_run, self.auto_approve = text, dry_run, auto_approve
        self.answer = threading.Event()
        self.approved = False

    def run(self):
        w = self

        class H(core.Hooks):
            def plan(self, plan): w.plan_sig.emit(plan)
            def step(self, i, step): w.step_sig.emit(i, step)
            def say(self, text): w.say_sig.emit(text)
            def thinking(self, on): w.think_sig.emit(on)

            def confirm(self, step):
                w.answer.clear()
                w.confirm_sig.emit(step)
                w.answer.wait()
                return w.approved
        try:
            res = core.run(self.text, H(), dry_run=self.dry_run, auto_approve=self.auto_approve,
                           max_rounds=int(core.load_nexus_config().get("max_rounds", 4)))
        except Exception as e:  # noqa: BLE001
            res = core.Plan(self.text, reply=f"Fault: {e}")
        self.done_sig.emit(res)


class Listener(QThread):
    heard = pyqtSignal(str)

    def run(self):
        text = ""
        try:
            import importlib.machinery
            import importlib.util
            ld = importlib.machinery.SourceFileLoader("madz_voice", "/usr/local/bin/madz-voice")
            spec = importlib.util.spec_from_loader("madz_voice", ld)
            mv = importlib.util.module_from_spec(spec)
            ld.exec_module(mv)
            wav = mv.record(5)
            text = mv.transcribe(wav) if wav else ""
        except Exception:
            text = ""
        self.heard.emit(text)


# --------------------------------------------------------------------------- window

STYLE = """
QLineEdit {{ background: rgba(255,255,255,10); border: 1px solid {a50}; border-radius: 20px;
            padding: 11px 18px; color: #F4F4F8; font-family: 'Inter'; font-size: 14px;
            selection-background-color: {a}; }}
QLineEdit:focus {{ border: 1px solid {a}; background: rgba(255,255,255,16); }}
QPushButton {{ background: {a20}; border: 1px solid {a80}; border-radius: 18px; color: #FFFFFF;
              padding: 8px 16px; font-family: 'Inter'; font-weight: 600; }}
QPushButton:hover {{ background: {a50}; }}
QPushButton#deny {{ background: rgba(255,255,255,8); border: 1px solid rgba(255,255,255,60); }}
QPushButton#icon {{ min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; padding: 0;
                   border-radius: 20px; font-size: 16px; }}
"""


def rgba(c: QColor, a: int) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{a})"


class Hud(QWidget):
    def __init__(self, mode: str = "overdrive", dry_run: bool = False, auto_approve: bool = False):
        super().__init__()
        self.mode = mode if mode in MODES else "overdrive"
        self.state = "idle"
        self.dry_run, self.auto_approve = dry_run, auto_approve
        self.request = ""
        self.reply = ""
        self.reply_t = 0.0
        self.pending: core.Step | None = None
        self.worker: Worker | None = None
        self.opened = now()
        self.cfg = core.load_nexus_config()

        self.setWindowTitle("Madz NEXUS")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        S.fit(self, 1180, 680, center=False)  # responsive: never bigger than the screen

        self.core = Core(self)
        self.steps = Steps(self)
        self.input = QLineEdit(self)
        self.input.setPlaceholderText("Tell NEXUS what to do…  e.g.  “firefox open pannu, apram volume 40”")
        self.input.returnPressed.connect(self.submit)
        self.mic = QPushButton("🎙", self)
        self.mic.setObjectName("icon")
        self.mic.setToolTip("Speak (5 seconds)")
        self.mic.clicked.connect(self.listen)
        self.modebtn = QPushButton("◐", self)
        self.modebtn.setObjectName("icon")
        self.modebtn.setToolTip("Overdrive / Sentinel (Ctrl+M)")
        self.modebtn.clicked.connect(self.toggle_mode)
        self.close_btn = QPushButton("✕", self)
        self.close_btn.setObjectName("icon")
        self.close_btn.clicked.connect(self.close)
        self.ok_btn = QPushButton("AUTHORIZE", self)
        self.ok_btn.clicked.connect(lambda: self.answer(True))
        self.no_btn = QPushButton("DENY", self)
        self.no_btn.setObjectName("deny")
        self.no_btn.clicked.connect(lambda: self.answer(False))
        self.ok_btn.hide()
        self.no_btn.hide()

        row = QHBoxLayout()
        row.addWidget(self.mic)
        row.addWidget(self.input, 1)
        row.addWidget(self.modebtn)
        self.bottom = row
        self.restyle()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)   # 30 fps is smooth for the glow; 60 fps doubled CPU on software-drawn screens
        self.layout_children()

    # ---- layout / style
    def restyle(self):
        a = MODES[self.mode]["a"]
        self.setStyleSheet(STYLE.format(a=rgba(a, 255), a20=rgba(a, 50), a50=rgba(a, 120), a80=rgba(a, 200)))

    def resizeEvent(self, _):
        self.layout_children()

    def layout_children(self):
        w, h = self.width(), self.height()
        cw = int(w * 0.44)
        self.core.setGeometry(10, 40, cw, h - 60)
        rx = cw + 20
        rw = w - rx - 34
        self.right = QRectF(rx, 0, rw, h)
        self.steps.setGeometry(rx, 250, rw, h - 250 - 140)
        self.ok_btn.setGeometry(int(rx + rw - 250), h - 136, 120, 38)
        self.no_btn.setGeometry(int(rx + rw - 122), h - 136, 110, 38)
        self.mic.setGeometry(rx, h - 76, 40, 40)
        self.input.setGeometry(rx + 50, h - 78, rw - 100, 44)
        self.modebtn.setGeometry(int(rx + rw - 42), h - 76, 40, 40)
        self.close_btn.setGeometry(w - 92, 34, 40, 40)

    def toggle_mode(self):
        self.mode = "sentinel" if self.mode == "overdrive" else "overdrive"
        self.restyle()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
        elif e.key() == Qt.Key.Key_M and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.toggle_mode()

    def mousePressEvent(self, e):
        self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if getattr(self, "_drag", None) is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None

    def tick(self):
        # in the background (window not focused) the animation slows right down to save CPU
        want = 33 if self.isActiveWindow() or self.state not in ("idle", "done") else 120
        if self.timer.interval() != want:
            self.timer.setInterval(want)
        self.update()
        self.core.update()
        self.steps.update()

    # ---- painting the frame + text
    def paintEvent(self, _):
        m = MODES[self.mode]
        A, B, C = m["a"], m["b"], m["c"]
        t = now()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        k = min(1.0, (t - self.opened) / 0.45)
        k = 1 - (1 - k) ** 3
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(6, 6, w - 12, h - 12), 28, 28)
        p.fillPath(frame, alpha(m["bg"], m["bg"].alphaF() * k))
        bg = QRadialGradient(QPointF(w * 0.22, h * 0.5), w * 0.6)
        bg.setColorAt(0, alpha(A, 0.10))
        bg.setColorAt(1, alpha(A, 0))
        p.fillPath(frame, bg)
        # scanlines
        p.setClipPath(frame)
        p.setPen(QPen(QColor(255, 255, 255, 6), 1))
        for yy in range(8, h, 3):
            p.drawLine(0, yy, w, yy)
        sy = (t * 120) % (h + 200) - 100
        sg = QLinearGradient(0, sy - 60, 0, sy)
        sg.setColorAt(0, alpha(A, 0))
        sg.setColorAt(1, alpha(A, 0.08))
        p.fillRect(QRectF(0, sy - 60, w, 60), sg)
        p.setClipping(False)
        # border
        lg = QLinearGradient(0, 0, w, h)
        lg.setColorAt(0, alpha(A, 0.9))
        lg.setColorAt(0.5, alpha(B, 0.35))
        lg.setColorAt(1, alpha(A, 0.7))
        p.setPen(QPen(lg, 1.4))
        p.drawPath(frame)
        # HUD brackets
        p.setPen(QPen(alpha(A, 0.95), 2.4))
        for x, y, dx, dy in ((22, 22, 1, 1), (w - 22, 22, -1, 1), (22, h - 22, 1, -1), (w - 22, h - 22, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + 26 * dx, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + 26 * dy))
        # divider
        rx = self.right.left()
        dg = QLinearGradient(0, 60, 0, h - 60)
        dg.setColorAt(0, alpha(A, 0))
        dg.setColorAt(0.5, alpha(A, 0.5))
        dg.setColorAt(1, alpha(A, 0))
        p.setPen(QPen(dg, 1))
        p.drawLine(QPointF(rx - 8, 60), QPointF(rx - 8, h - 60))

        # header
        f = QFont(MONO, 20)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 8)
        p.setFont(f)
        p.setPen(alpha(C, 0.97))
        p.drawText(QRectF(rx, 30, 500, 34), Qt.AlignmentFlag.AlignVCenter, "MADZ NEXUS")
        f = QFont(MONO, 8)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
        p.setFont(f)
        p.setPen(alpha(A, 0.9))
        clock = time.strftime("%H:%M:%S")
        p.drawText(QRectF(rx, 64, 700, 18), Qt.AlignmentFlag.AlignVCenter,
                   f"CONTROL CORE  ·  {m['name']}  ·  {clock}  ·  {'DRY RUN' if self.dry_run else 'LIVE'}")
        # request + reply
        y = 104
        if self.request:
            f = QFont(MONO, 8)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            p.setFont(f)
            p.setPen(alpha(A, 0.85))
            p.drawText(QRectF(rx, y, 200, 16), Qt.AlignmentFlag.AlignVCenter, "YOU")
            f = QFont("Inter", 13)
            p.setFont(f)
            p.setPen(QColor(235, 235, 240))
            fm = QFontMetrics(f)
            p.drawText(QRectF(rx, y + 16, self.right.width(), 24), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText("“" + self.request + "”", Qt.TextElideMode.ElideRight,
                                     int(self.right.width())))
            y += 50
        if self.reply:
            f = QFont(MONO, 8)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            p.setFont(f)
            p.setPen(alpha(A, 0.85))
            p.drawText(QRectF(rx, y, 200, 16), Qt.AlignmentFlag.AlignVCenter, "NEXUS")
            n = int((t - self.reply_t) * 70)
            shown = self.reply[:n]
            caret = "▌" if n < len(self.reply) or int(t * 2) % 2 else ""
            f = QFont("Inter", 12)
            f.setWeight(QFont.Weight.Medium)
            p.setFont(f)
            p.setPen(alpha(C, 0.95))
            p.drawText(QRectF(rx, y + 18, self.right.width(), 64),
                       int(Qt.AlignmentFlag.AlignTop) | int(Qt.TextFlag.TextWordWrap), shown + caret)
        if not self.request and not self.reply:
            f = QFont("Inter", 12)
            p.setFont(f)
            p.setPen(alpha(C, 0.75))
            p.drawText(QRectF(rx, y, self.right.width(), 120), int(Qt.TextFlag.TextWordWrap),
                       "Say it like you'd say it to a friend, boss. English, Tanglish, both.\n\n"
                       "•  firefox open pannu, apram volume 40\n•  dark mode podu and play music\n"
                       "•  my pc eppadi irukku?\n•  install vlc  (asks before touching the system)")
        # step header
        if self.steps.steps:
            f = QFont(MONO, 8)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
            p.setFont(f)
            p.setPen(alpha(A, 0.85))
            done = sum(s.status == "done" for s in self.steps.steps)
            p.drawText(QRectF(rx, 228, 600, 18), Qt.AlignmentFlag.AlignVCenter,
                       f"EXECUTION PLAN  ·  {done}/{len(self.steps.steps)}")
        # authorization bar
        if self.pending is not None:
            bar = QRectF(rx, h - 146, self.right.width(), 58)
            bp = QPainterPath()
            bp.addRoundedRect(bar, 14, 14)
            pulse = 0.5 + 0.5 * math.sin(t * 7)
            p.fillPath(bp, QColor(255, 40, 50, int(26 + 30 * pulse)))
            p.setPen(QPen(QColor(255, 70, 80, int(140 + 110 * pulse)), 1.6))
            p.drawPath(bp)
            f = QFont(MONO, 8)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            p.setFont(f)
            p.setPen(QColor(255, 120, 120))
            p.drawText(QRectF(bar.left() + 16, bar.top() + 8, bar.width() - 290, 16), Qt.AlignmentFlag.AlignVCenter,
                       "⚠ AUTHORIZATION REQUIRED")
            f = QFont(MONO, 10)
            p.setFont(f)
            p.setPen(QColor(255, 235, 235))
            lab = ("$ " + str(self.pending.args.get("cmd"))) if self.pending.tool == "shell" else self.pending.say
            p.drawText(QRectF(bar.left() + 16, bar.top() + 28, bar.width() - 290, 22), Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(f).elidedText(lab, Qt.TextElideMode.ElideRight, int(bar.width() - 290)))

    # ---- actions
    def submit(self, text: str | None = None):
        text = (text if isinstance(text, str) else self.input.text()).strip()
        if not text or (self.worker and self.worker.isRunning()):
            return
        self.input.clear()
        self.request = text
        self.set_reply("")
        self.steps.set_steps([])
        self.steps.steps = []
        self.state = "thinking"
        self.worker = Worker(text, self.dry_run, self.auto_approve)
        self.worker.plan_sig.connect(self.on_plan)
        self.worker.step_sig.connect(self.on_step)
        self.worker.say_sig.connect(self.set_reply)
        self.worker.think_sig.connect(lambda on: setattr(self, "state", "thinking" if on else "acting"))
        self.worker.confirm_sig.connect(self.on_confirm)
        self.worker.done_sig.connect(self.on_done)
        self.worker.start()

    def set_reply(self, text: str):
        if text != self.reply:
            self.reply, self.reply_t = text, now()

    def on_plan(self, plan):
        cur = self.steps.steps
        self.steps.set_steps(cur + [s for s in plan.steps if s not in cur])
        self.state = "acting"

    def on_step(self, i, step):
        if i < len(self.steps.steps):
            self.steps.steps[i] = step
        self.state = "acting"

    def on_confirm(self, step):
        self.pending = step
        self.state = "confirm"
        self.ok_btn.show()
        self.no_btn.show()
        self.ok_btn.setFocus()

    def answer(self, ok: bool):
        if self.worker:
            self.worker.approved = ok
            self.worker.answer.set()
        self.pending = None
        self.ok_btn.hide()
        self.no_btn.hide()
        self.state = "acting"

    def on_done(self, plan):
        self.state = "error" if any(s.status == "failed" for s in plan.steps) else "done"
        self.set_reply(plan.reply)
        if self.cfg.get("voice", "on") == "on" and shutil.which("madz-say") and not self.dry_run:
            subprocess.Popen(["madz-say", plan.reply[:400]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        QTimer.singleShot(4000, lambda: setattr(self, "state", "idle") if self.state in ("done", "error") else None)

    def listen(self):
        self.state = "listening"
        self.set_reply("Listening, boss…")
        self.listener = Listener()
        self.listener.heard.connect(self.on_heard)
        self.listener.start()

    def on_heard(self, text: str):
        if text:
            self.submit(text)
        else:
            self.state = "idle"
            self.set_reply("Didn't catch that. Try again, or type it.")


def run(text: str = "", mode: str | None = None, dry_run: bool = False, auto_approve: bool = False,
        listen: bool = False) -> int:
    S.own_look()
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Madz NEXUS")
    app.setDesktopFileName("madz-nexus")
    app.setFont(QFont("Inter", 11))
    cfg = core.load_nexus_config()
    hud = Hud(mode or cfg.get("mode", "overdrive"), dry_run=dry_run,
              auto_approve=auto_approve or cfg.get("auto_approve") == "yes")
    scr = app.primaryScreen().availableGeometry()
    hud.move(scr.center().x() - hud.width() // 2, scr.center().y() - hud.height() // 2)
    hud.show()
    hud.input.setFocus()
    if text:
        QTimer.singleShot(350, lambda: hud.submit(text))
    elif listen:
        QTimer.singleShot(350, hud.listen)
    return app.exec()


# --------------------------------------------------------------------------- scripted demo (previews / CI)

def render_demo(out_dir: str, fps: int = 30, mode: str = "overdrive", size=(1180, 680)) -> int:
    """Render a scripted run to PNG frames, without touching the system. Used for previews."""
    os.makedirs(out_dir, exist_ok=True)
    S.own_look()
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Inter", 11))
    _clock_offset[0] = 0.0
    hud = Hud(mode)
    hud.resize(*size)
    hud.timer.stop()
    S = core.Step
    script = []   # (time, callable)

    def at(ts, fn):
        script.append((ts, fn))

    def setst(s):
        return lambda: setattr(hud, "state", s)

    req1 = "firefox open pannu, apram volume 40 and set a 5 minute timer"
    p1 = core.make_plan(req1, use_ai=False)
    at(0.0, setst("idle"))
    at(1.6, setst("listening"))
    at(1.6, lambda: hud.set_reply("Listening, boss…"))
    at(3.6, lambda: (setattr(hud, "request", req1), hud.set_reply(""), setattr(hud, "state", "thinking")))
    at(4.6, lambda: (hud.steps.set_steps(p1.steps), setattr(hud, "state", "acting")))
    for i, s in enumerate(p1.steps):
        at(5.0 + i * 0.9, (lambda s=s: setattr(s, "status", "running")))
        at(5.6 + i * 0.9, (lambda s=s: (setattr(s, "status", "done"),
                                        setattr(s, "result", {"app.open": "Opening Firefox.", "volume": "Volume 40%.",
                                                              "timer": "Timer set for 5 min."}[s.tool]))))
    at(8.0, lambda: (setattr(hud, "state", "done"),
                     hud.set_reply("Mudinjiduchu boss. 3 la 3 steps complete.")))
    req2 = "vlc install pannu"
    s2 = [core.classify(S("shell", {"cmd": "sudo apt-get install -y vlc"}, "Install VLC")),
          core.classify(S("app.open", {"name": "vlc"}, "Open VLC"))]
    at(10.5, lambda: (setattr(hud, "request", req2), hud.steps.set_steps([]), setattr(hud.steps, "steps", []),
                      hud.set_reply(""), setattr(hud, "state", "thinking")))
    at(11.8, lambda: (hud.steps.set_steps(s2), hud.set_reply("VLC install panren boss. Admin rights venum, "
                                                             "authorize pannu.")))
    at(12.6, lambda: (setattr(hud, "pending", s2[0]), setattr(hud, "state", "confirm"), hud.ok_btn.show(),
                      hud.no_btn.show()))
    at(15.2, lambda: (setattr(hud, "pending", None), hud.ok_btn.hide(), hud.no_btn.hide(),
                      setattr(s2[0], "status", "running"), setattr(hud, "state", "acting")))
    at(16.6, lambda: (setattr(s2[0], "status", "done"), setattr(s2[0], "result", "vlc 3.0.21 installed"),
                      setattr(s2[1], "status", "running")))
    at(17.2, lambda: (setattr(s2[1], "status", "done"), setattr(s2[1], "result", "Opening VLC media player.")))
    at(17.6, lambda: (setattr(hud, "state", "done"), hud.set_reply("VLC ready boss. 2 la 2 steps complete.")))
    at(19.0, lambda: hud.toggle_mode())
    at(19.0, lambda: (setattr(hud, "request", "my pc eppadi irukku?"), hud.steps.set_steps([]),
                      setattr(hud.steps, "steps", []), hud.set_reply(""), setattr(hud, "state", "thinking")))
    s3 = [core.classify(S("system.status", {}, "System status"))]
    at(20.0, lambda: (hud.steps.set_steps(s3), setattr(s3[0], "status", "running"), setattr(hud, "state", "acting")))
    at(20.8, lambda: (setattr(s3[0], "status", "done"),
                      setattr(s3[0], "result", "cpu 9%  ·  ram 5.1/16 GB  ·  disk 212 GB free  ·  battery 84%")))
    at(21.2, lambda: (setattr(hud, "state", "done"),
                      hud.set_reply("PC semma healthy ah irukku boss: CPU 9%, RAM 5 GB used out of 16, "
                                    "212 GB free, battery 84%.")))
    total = 24.0
    script.sort(key=lambda x: x[0])
    si = 0
    frames = int(total * fps)
    for f in range(frames):
        ts = f / fps
        while si < len(script) and script[si][0] <= ts:
            script[si][1]()
            si += 1
        _clock_offset[0] = ts
        img = hud.grab()
        img.save(os.path.join(out_dir, f"f{f:05d}.png"))
        app.processEvents()
    _clock_offset[0] = None
    return frames

