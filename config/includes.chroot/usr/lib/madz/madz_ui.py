"""Shared macOS-style drawing for Madz widgets and Control Center.

Self-drawn glyphs (no icon theme needed), the glass material, and fonts, so the
look is identical on every machine and in previews.
"""
from __future__ import annotations

import math
import shutil
import subprocess

from PyQt6 import QtCore, QtGui, QtWidgets

QPointF, QRectF = QtCore.QPointF, QtCore.QRectF
Qt = QtCore.Qt



def own_look() -> None:
    """Call before QApplication(): Madz apps draw themselves, so keep the system style out.

    Kvantum (the desktop's Qt style) blurs the whole rectangle of every translucent window,
    which showed up as a see-through square layer around rounded Madz cards.
    """
    QtWidgets.QApplication.setStyle("Fusion")


BLUE = QtGui.QColor("#0a84ff")      # macOS system blue (toggle on)
KNIGHT = False
SWING = False
try:  # Madz Silk tokens: follow the user's accent (madz-theme) everywhere
    import madz_style as _S
    CYAN = QtGui.QColor(_S.accent())             # Madz accent (azure by default)
    MAGENTA = QtGui.QColor(_S.BRAND["violet"])   # Silk second colour (was neon magenta)
    KNIGHT = _S.knight()
    SWING = _S.swing()
    if KNIGHT:  # Madz Knight: amber signal light replaces system blue, ember replaces violet
        BLUE = QtGui.QColor(_S.accent())
        MAGENTA = QtGui.QColor(_S.KNIGHT["ember"])
    elif SWING:  # Madz Swing: crimson accent, electric blue support
        BLUE = QtGui.QColor(_S.accent())
        MAGENTA = QtGui.QColor(_S.SWING["blue"])
except Exception:  # noqa: BLE001  standalone preview without madz_style
    CYAN = QtGui.QColor("#3d9bff")
    MAGENTA = QtGui.QColor("#8b5cf6")
RED = QtGui.QColor("#ff453a")
ORANGE = QtGui.QColor("#ff9f0a")
GREEN = QtGui.QColor("#30d158")
YELLOW = QtGui.QColor("#ffd60a")
WHITE = QtGui.QColor("#ffffff")
DIM = QtGui.QColor(235, 240, 255, 150)
GLASS = QtGui.QColor(30, 32, 42, 214)
GLASS_EDGE = QtGui.QColor(255, 255, 255, 34)
TODAY = RED                          # calendar "today" + month name
STEEL = QtGui.QColor("#c8d0dc")
if KNIGHT:
    TODAY = QtGui.QColor(BLUE)
THEME = "knight" if KNIGHT else "swing" if SWING else "silk"
if KNIGHT:
    GLASS = QtGui.QColor(12, 13, 16, 236)
    GLASS_EDGE = QtGui.QColor(176, 186, 201, 46)
elif SWING:
    GLASS = QtGui.QColor(10, 16, 40, 238)
    GLASS_EDGE = QtGui.QColor(140, 170, 255, 52)
    ORANGE = QtGui.QColor(BLUE)      # clock second hand / night light follow the crimson accent


def plate_path(r: QRectF, cut: float) -> QtGui.QPainterPath:
    """Armour plate: a rectangle with chamfered top-left / bottom-right corners."""
    c = max(2.0, min(cut, r.width() / 4, r.height() / 4))
    path = QtGui.QPainterPath()
    path.moveTo(r.left() + c, r.top())
    path.lineTo(r.right(), r.top())
    path.lineTo(r.right(), r.bottom() - c)
    path.lineTo(r.right() - c, r.bottom())
    path.lineTo(r.left(), r.bottom())
    path.lineTo(r.left(), r.top() + c)
    path.closeSubpath()
    return path


def shape_path(r: QRectF, radius: float) -> QtGui.QPainterPath:
    """Rounded rect (Silk) or chamfered plate (Knight) for any painted surface."""
    if KNIGHT:
        return plate_path(r, radius * 0.6)
    if SWING:
        radius = max(4.0, radius * 0.65)
    path = QtGui.QPainterPath()
    path.addRoundedRect(r, radius, radius)
    return path


def web_strands(p: QtGui.QPainter, r: QRectF, origin: QPointF, reach: float, alpha: int = 22) -> None:
    """Fine web-strand linework (radial threads + connecting arcs) spreading from a corner."""
    p.save()
    p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, alpha), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    n = 7
    angles = [math.radians(180 + 90 * i / (n - 1)) for i in range(n)]   # fan towards bottom-left
    for a in angles:
        p.drawLine(origin, QPointF(origin.x() + math.cos(a) * reach, origin.y() - math.sin(a) * reach))
    for k in range(1, 5):
        rad = reach * k / 4.6
        pts = [QPointF(origin.x() + math.cos(a) * rad, origin.y() - math.sin(a) * rad) for a in angles]
        path = QtGui.QPainterPath(pts[0])
        for a0, b0 in zip(pts, pts[1:]):   # threads sag slightly towards the centre
            mid = QPointF((a0.x() + b0.x()) / 2, (a0.y() + b0.y()) / 2)
            ctrl = QPointF(mid.x() + (origin.x() - mid.x()) * 0.12, mid.y() + (origin.y() - mid.y()) * 0.12)
            path.quadTo(ctrl, b0)
        p.drawPath(path)
    p.restore()


def _swing_panel(p: QtGui.QPainter, r: QRectF, radius: float, grad) -> None:
    rad = max(6.0, radius * 0.65)
    path = QtGui.QPainterPath()
    path.addRoundedRect(r, rad, rad)
    g = QtGui.QLinearGradient(r.topLeft(), QPointF(r.left() + r.width() * 0.4, r.bottom()))
    g.setColorAt(0, QtGui.QColor(22, 34, 76, 244))
    g.setColorAt(0.5, QtGui.QColor(12, 19, 48, 244))
    g.setColorAt(1, QtGui.QColor(6, 10, 28, 248))
    p.fillPath(path, g)
    if grad:
        t = QtGui.QLinearGradient(r.topLeft(), r.bottomRight())
        c0 = QtGui.QColor(grad[0])
        c0.setAlpha(40)
        t.setColorAt(0, c0)
        t.setColorAt(1, QtGui.QColor(0, 0, 0, 0))
        p.fillPath(path, t)
    glow = QtGui.QRadialGradient(QPointF(r.right(), r.top()), r.width() * 0.7)
    glow.setColorAt(0, QtGui.QColor(232, 38, 58, 40))
    glow.setColorAt(1, QtGui.QColor(232, 38, 58, 0))
    p.fillPath(path, glow)
    p.save()
    p.setClipPath(path)
    web_strands(p, r, QPointF(r.right(), r.top()), min(r.width(), r.height()) * 0.9, 20)
    p.restore()
    p.setPen(QtGui.QPen(GLASS_EDGE, 1))
    p.drawPath(path)
    red = QtGui.QColor(BLUE)
    red.setAlpha(230)
    p.setPen(QtGui.QPen(red, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(r.left() + rad, r.top() + 1), QPointF(r.left() + min(r.width() * 0.3, 110), r.top() + 1))
    blue = QtGui.QColor(47, 107, 255, 150)
    p.setPen(QtGui.QPen(blue, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(r.right() - min(r.width() * 0.22, 80), r.bottom() - 1), QPointF(r.right() - rad, r.bottom() - 1))


def _knight_plate(p: QtGui.QPainter, r: QRectF, radius: float, grad) -> None:
    path = plate_path(r, radius * 0.7)
    g = QtGui.QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QtGui.QColor(28, 31, 37, 244))
    g.setColorAt(0.45, QtGui.QColor(17, 19, 23, 244))
    g.setColorAt(1, QtGui.QColor(9, 10, 12, 248))
    p.fillPath(path, g)
    if grad:  # keep a whisper of the widget's own mood colour (weather, AI)
        t = QtGui.QLinearGradient(r.topLeft(), r.bottomRight())
        c0 = QtGui.QColor(grad[0])
        c0.setAlpha(46)
        t.setColorAt(0, c0)
        t.setColorAt(1, QtGui.QColor(0, 0, 0, 0))
        p.fillPath(path, t)
    # brushed-metal micro lines
    p.save()
    p.setClipPath(path)
    pen = QtGui.QPen(QtGui.QColor(255, 255, 255, 7), 1)
    p.setPen(pen)
    y = r.top() + 3
    while y < r.bottom():
        p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        y += 3
    p.restore()
    p.setPen(QtGui.QPen(GLASS_EDGE, 1))
    p.drawPath(path)
    # amber signal edge along the top + chamfer
    c = max(2.0, min(radius * 0.7, r.width() / 4, r.height() / 4))
    amber = QtGui.QColor(BLUE)
    amber.setAlpha(210)
    p.setPen(QtGui.QPen(amber, 2))
    p.drawLine(QPointF(r.left(), r.top() + c), QPointF(r.left() + c, r.top()))
    p.drawLine(QPointF(r.left() + c, r.top()), QPointF(r.left() + min(r.width() * 0.32, 120), r.top()))


# ---- desktop card surface (widgets). One opaque material with a crisp 1px outer border: no
# blur, no shadow and no see-through margin, so cards can sit edge to edge without a halo.
def _css(c: str) -> QtGui.QColor:
    """'#RRGGBB' or 'rgba(r,g,b,a)' -> QColor."""
    if c.startswith("rgba"):
        r, g, b, a = (float(x) for x in c[5:-1].split(","))
        return QtGui.QColor(int(r), int(g), int(b), round(a * 255))
    return QtGui.QColor(c)


try:
    LOOK = _S.look()
    _P = _S.palette(LOOK)
except Exception:  # noqa: BLE001  standalone preview without madz_style
    LOOK, _P = "dark", {"text": "#F3F5FA", "text2": "#A6AEC0", "text3": "#8A92A6", "accent": "#3D9BFF",
                        "success": "#34D399", "warning": "#FBBF24", "danger": "#F87171", "on_accent": "#FFFFFF"}
LIGHT = LOOK in ("light", "hc")
INK, INK2, INK3 = _css(_P["text"]), _css(_P["text2"]), _css(_P["text3"])
ACCENT, ON_ACCENT = _css(_P["accent"]), _css(_P["on_accent"])
OK_, WARN, BAD = _css(_P["success"]), _css(_P["warning"]), _css(_P["danger"])
CARD_TOP, CARD_BOT = {"light": ("#FFFFFF", "#F5F7FB"), "hc": ("#FFFFFF", "#FFFFFF")}.get(LOOK, ("#191C25", "#11131A"))
CARD_EDGE = {"light": QtGui.QColor(15, 23, 42, 40), "hc": QtGui.QColor(0, 0, 0)}.get(LOOK, QtGui.QColor(255, 255, 255, 38))
TRACK = QtGui.QColor(15, 23, 42, 22) if LIGHT else QtGui.QColor(255, 255, 255, 24)


def card_path(r: QRectF, radius: float = 22) -> QtGui.QPainterPath:
    """The visible outline of a desktop card in the active theme."""
    if KNIGHT:
        return plate_path(r, radius * 0.7)
    if SWING:
        radius = max(6.0, radius * 0.65)
    path = QtGui.QPainterPath()
    path.addRoundedRect(r, radius, radius)
    return path


def card(p: QtGui.QPainter, r: QRectF, radius: float = 22) -> None:
    if KNIGHT or SWING:
        glass(p, r, radius)
        return
    path = card_path(r, radius)
    g = QtGui.QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QtGui.QColor(CARD_TOP))
    g.setColorAt(1, QtGui.QColor(CARD_BOT))
    p.fillPath(path, g)
    p.setPen(QtGui.QPen(CARD_EDGE, 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def top_offset(path: QtGui.QPainterPath) -> float:
    """How far along the outline its top-centre point is (0..1)."""
    b = path.boundingRect()
    top = QPointF(b.center().x(), b.top())
    return min((i / 400 for i in range(400)),
               key=lambda t: (path.pointAtPercent(t) - top).manhattanLength())


def trace(p: QtGui.QPainter, path: QtGui.QPainterPath, start: float, frac: float, color: QtGui.QColor,
          width: float = 2.0) -> None:
    """Light up part of a card's outer border: `frac` of its length, clockwise from `start` (0..1)."""
    if frac <= 0:
        return
    n = max(2, int(96 * min(1.0, frac)))
    pts = [path.pointAtPercent((start + min(1.0, frac) * i / n) % 1.0) for i in range(n + 1)]
    p.setPen(QtGui.QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline(QtGui.QPolygonF(pts))


def font(px: float, weight: int = 400) -> QtGui.QFont:
    f = QtGui.QFont("Inter")
    f.setPixelSize(max(1, int(px)))
    f.setWeight(QtGui.QFont.Weight(weight))
    f.setStyleStrategy(QtGui.QFont.StyleStrategy.PreferAntialias)
    return f


def glass(p: QtGui.QPainter, r: QRectF, radius: float = 22, color: QtGui.QColor | None = None,
          grad: tuple[str, str] | None = None) -> None:
    """Rounded macOS material: fill + hairline edge + soft top highlight.
    Under Madz Knight it becomes a chamfered gunmetal armour plate with an amber edge."""
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if KNIGHT:
        _knight_plate(p, r, radius, grad)
        p.restore()
        return
    if SWING:
        _swing_panel(p, r, radius, grad)
        p.restore()
        return
    path = QtGui.QPainterPath()
    path.addRoundedRect(r, radius, radius)
    if grad:
        g = QtGui.QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QtGui.QColor(grad[0]))
        g.setColorAt(1, QtGui.QColor(grad[1]))
        p.fillPath(path, g)
    else:
        p.fillPath(path, color or GLASS)
    hl = QtGui.QLinearGradient(r.topLeft(), QPointF(r.left(), r.top() + r.height() * 0.5))
    hl.setColorAt(0, QtGui.QColor(255, 255, 255, 20))
    hl.setColorAt(1, QtGui.QColor(255, 255, 255, 0))
    p.fillPath(path, hl)
    p.setPen(QtGui.QPen(GLASS_EDGE, 1))
    p.drawPath(path)
    p.restore()


def blur_region(path: QtGui.QPainterPath, dpr: float = 1.0) -> list[int]:
    """x,y,w,h list (device pixels) covering only the inside of `path`, for KWin's blur hint."""
    scaled = QtGui.QTransform.fromScale(dpr, dpr).map(path)
    region = QtGui.QRegion(scaled.toFillPolygon().toPolygon())
    box = region.boundingRect()
    out: list[list[int]] = []
    for y in range(box.top(), box.bottom() + 1):       # panels are convex: one span per pixel row
        row = region.intersected(QtCore.QRect(box.left(), y, box.width(), 1)).boundingRect()
        if row.isEmpty():
            continue
        if out and out[-1][0] == row.x() and out[-1][2] == row.width():
            out[-1][3] += 1
        else:
            out.append([row.x(), y, row.width(), 1])
    return [v for r in out for v in r]


def blur_behind(widget: QtWidgets.QWidget, path: QtGui.QPainterPath) -> None:
    """Ask KWin to blur what is behind an X11 window, but only inside its visible shape.

    (The region used to be "0" = the whole window rectangle, which left a frosted
    square sticking out around every rounded panel.)
    """
    if not shutil.which("xprop"):
        return
    region = blur_region(path, widget.devicePixelRatioF())
    if not region:
        return
    try:
        subprocess.Popen(["xprop", "-id", str(int(widget.winId())), "-f", "_KDE_NET_WM_BLUR_BEHIND_REGION",
                          "32c", "-set", "_KDE_NET_WM_BLUR_BEHIND_REGION", ",".join(map(str, region))],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def _pts(r: QRectF, pts) -> QtGui.QPolygonF:
    return QtGui.QPolygonF([QPointF(r.left() + x * r.width(), r.top() + y * r.height()) for x, y in pts])


def glyph(p: QtGui.QPainter, name: str, r: QRectF, color: QtGui.QColor = WHITE) -> None:
    """Draw a small line/fill icon named `name` inside rect r."""
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    w, h = r.width(), r.height()
    cx, cy = r.center().x(), r.center().y()
    pen = QtGui.QPen(color, max(1.5, w * 0.095), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                     Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def fill(poly):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawPolygon(poly)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "wifi":
        base = QPointF(cx, r.top() + h * 0.82)
        for rad in (0.46, 0.31, 0.16):
            rr = rad * w
            p.drawArc(QRectF(base.x() - rr, base.y() - rr, 2 * rr, 2 * rr), 45 * 16, 90 * 16)
        p.setBrush(color)
        p.drawEllipse(base, w * 0.04, w * 0.04)
    elif name == "bluetooth":
        path = QtGui.QPainterPath(QPointF(cx - w * 0.2, cy - h * 0.18))
        path.lineTo(cx + w * 0.18, cy + h * 0.18)
        path.lineTo(cx, cy + h * 0.38)
        path.lineTo(cx, cy - h * 0.38)
        path.lineTo(cx + w * 0.18, cy - h * 0.18)
        path.lineTo(cx - w * 0.2, cy + h * 0.18)
        p.drawPath(path)
    elif name == "airplane":
        fill(_pts(r, [(0.5, 0.06), (0.57, 0.16), (0.57, 0.40), (0.94, 0.60), (0.94, 0.69), (0.57, 0.58),
                      (0.57, 0.79), (0.70, 0.88), (0.70, 0.95), (0.5, 0.90), (0.30, 0.95), (0.30, 0.88),
                      (0.43, 0.79), (0.43, 0.58), (0.06, 0.69), (0.06, 0.60), (0.43, 0.40), (0.43, 0.16)]))
    elif name == "moon":
        outer = QtGui.QPainterPath()
        outer.addEllipse(QRectF(r.left() + w * 0.14, r.top() + h * 0.14, w * 0.72, h * 0.72))
        cut = QtGui.QPainterPath()
        cut.addEllipse(QRectF(r.left() + w * 0.36, r.top() + h * 0.02, w * 0.64, h * 0.64))
        p.setPen(Qt.PenStyle.NoPen)
        p.fillPath(outer.subtracted(cut), color)
    elif name == "darkmode":
        c = QRectF(r.left() + w * 0.14, r.top() + h * 0.14, w * 0.72, h * 0.72)
        p.drawEllipse(c)
        half = QtGui.QPainterPath()
        half.moveTo(c.center())
        half.arcTo(c, 90, -180)
        half.closeSubpath()
        p.fillPath(half, color)
    elif name in ("sun", "brightness"):
        rr = w * (0.18 if name == "sun" else 0.15)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy), rr, rr)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(cx + math.cos(a) * w * 0.30, cy + math.sin(a) * h * 0.30),
                       QPointF(cx + math.cos(a) * w * 0.42, cy + math.sin(a) * h * 0.42))
    elif name == "nightlight":
        hy = r.top() + h * 0.66
        p.drawLine(QPointF(r.left() + w * 0.1, hy), QPointF(r.right() - w * 0.1, hy))
        sun = QtGui.QPainterPath()
        sun.moveTo(cx - w * 0.2, hy)
        sun.arcTo(QRectF(cx - w * 0.2, hy - w * 0.2, w * 0.4, w * 0.4), 180, -180)
        sun.closeSubpath()
        p.fillPath(sun, color)
        for a in (-150, -120, -90, -60, -30):
            ra = math.radians(a)
            p.drawLine(QPointF(cx + math.cos(ra) * w * 0.30, hy + math.sin(ra) * w * 0.30),
                       QPointF(cx + math.cos(ra) * w * 0.40, hy + math.sin(ra) * w * 0.40))
        p.drawLine(QPointF(r.left() + w * 0.28, r.top() + h * 0.82), QPointF(r.right() - w * 0.28, r.top() + h * 0.82))
    elif name in ("speaker", "mute"):
        fill(_pts(r, [(0.12, 0.38), (0.30, 0.38), (0.50, 0.18), (0.50, 0.82), (0.30, 0.62), (0.12, 0.62)]))
        if name == "speaker":
            for rad in (0.16, 0.30):
                rr = rad * w
                p.drawArc(QRectF(r.left() + w * 0.5 - rr, cy - rr, 2 * rr, 2 * rr), -45 * 16, 90 * 16)
        else:
            p.drawLine(QPointF(r.left() + w * 0.64, cy - h * 0.13), QPointF(r.left() + w * 0.90, cy + h * 0.13))
            p.drawLine(QPointF(r.left() + w * 0.64, cy + h * 0.13), QPointF(r.left() + w * 0.90, cy - h * 0.13))
    elif name == "screenshot":
        a, b = 0.14, 0.86
        for (x, y, dx, dy) in ((a, a, 1, 1), (b, a, -1, 1), (a, b, 1, -1), (b, b, -1, -1)):
            px, py = r.left() + x * w, r.top() + y * h
            p.drawLine(QPointF(px, py), QPointF(px + dx * w * 0.2, py))
            p.drawLine(QPointF(px, py), QPointF(px, py + dy * h * 0.2))
        p.drawEllipse(QPointF(cx, cy), w * 0.12, w * 0.12)
    elif name == "sparkle":
        def star(x, y, s):
            path = QtGui.QPainterPath(QPointF(x, y - s))
            path.quadTo(x, y, x + s, y)
            path.quadTo(x, y, x, y + s)
            path.quadTo(x, y, x - s, y)
            path.quadTo(x, y, x, y - s)
            p.fillPath(path, color)
        p.setPen(Qt.PenStyle.NoPen)
        star(cx - w * 0.06, cy + h * 0.06, w * 0.34)
        star(cx + w * 0.28, cy - h * 0.26, w * 0.14)
    elif name == "lock":
        body = QRectF(r.left() + w * 0.2, r.top() + h * 0.44, w * 0.6, h * 0.44)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(body, w * 0.08, w * 0.08)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - w * 0.19, r.top() + h * 0.12, w * 0.38, h * 0.62), 0, 180 * 16)
    elif name == "gear":
        p.setPen(QtGui.QPen(color, w * 0.14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(cx + math.cos(a) * w * 0.26, cy + math.sin(a) * h * 0.26),
                       QPointF(cx + math.cos(a) * w * 0.42, cy + math.sin(a) * h * 0.42))
        p.setPen(QtGui.QPen(color, w * 0.12))
        p.drawEllipse(QPointF(cx, cy), w * 0.22, w * 0.22)
    elif name == "access":   # universal accessibility figure (Madz Easy)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, r.top() + h * 0.17), w * 0.09, w * 0.09)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(r.left() + w * 0.16, r.top() + h * 0.36), QPointF(r.right() - w * 0.16, r.top() + h * 0.36))
        p.drawLine(QPointF(cx, r.top() + h * 0.36), QPointF(cx, r.top() + h * 0.62))
        p.drawLine(QPointF(cx, r.top() + h * 0.62), QPointF(cx - w * 0.16, r.top() + h * 0.9))
        p.drawLine(QPointF(cx, r.top() + h * 0.62), QPointF(cx + w * 0.16, r.top() + h * 0.9))
    elif name == "widgets":
        s = w * 0.32
        for (x, y) in ((0.12, 0.12), (0.56, 0.12), (0.12, 0.56), (0.56, 0.56)):
            p.drawRoundedRect(QRectF(r.left() + x * w, r.top() + y * h, s, s), s * 0.28, s * 0.28)
    elif name == "play":
        fill(_pts(r, [(0.26, 0.14), (0.86, 0.5), (0.26, 0.86)]))
    elif name == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(r.left() + w * 0.22, r.top() + h * 0.16, w * 0.18, h * 0.68), 2, 2)
        p.drawRoundedRect(QRectF(r.left() + w * 0.60, r.top() + h * 0.16, w * 0.18, h * 0.68), 2, 2)
    elif name in ("next", "previous"):
        pts = [(0.08, 0.2), (0.48, 0.5), (0.08, 0.8)]
        pts2 = [(0.48, 0.2), (0.88, 0.5), (0.48, 0.8)]
        if name == "previous":
            pts = [(1 - x, y) for x, y in pts]
            pts2 = [(1 - x, y) for x, y in pts2]
        fill(_pts(r, pts))
        fill(_pts(r, pts2))
    elif name == "note":
        p.setBrush(color)
        p.drawEllipse(QPointF(r.left() + w * 0.3, r.top() + h * 0.74), w * 0.13, h * 0.11)
        p.drawEllipse(QPointF(r.left() + w * 0.72, r.top() + h * 0.64), w * 0.13, h * 0.11)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(r.left() + w * 0.42, r.top() + h * 0.72), QPointF(r.left() + w * 0.42, r.top() + h * 0.22))
        p.drawLine(QPointF(r.left() + w * 0.84, r.top() + h * 0.62), QPointF(r.left() + w * 0.84, r.top() + h * 0.12))
        p.drawLine(QPointF(r.left() + w * 0.42, r.top() + h * 0.22), QPointF(r.left() + w * 0.84, r.top() + h * 0.12))
    elif name == "mic":
        p.setBrush(color)
        p.drawRoundedRect(QRectF(cx - w * 0.13, r.top() + h * 0.08, w * 0.26, h * 0.5), w * 0.13, w * 0.13)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - w * 0.27, r.top() + h * 0.22, w * 0.54, h * 0.5), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, r.top() + h * 0.72), QPointF(cx, r.top() + h * 0.9))
    elif name == "power":
        p.drawArc(QRectF(cx - w * 0.32, cy - h * 0.28, w * 0.64, h * 0.64), 125 * 16, 290 * 16)
        p.drawLine(QPointF(cx, r.top() + h * 0.1), QPointF(cx, cy))
    elif name == "web":   # Madz Swing: web strands
        for k in range(6):
            a = math.radians(k * 30)
            p.drawLine(QPointF(cx - math.cos(a) * w * 0.42, cy - math.sin(a) * h * 0.42),
                       QPointF(cx + math.cos(a) * w * 0.42, cy + math.sin(a) * h * 0.42))
        p.setPen(QtGui.QPen(color, max(1.0, w * 0.06)))
        for rr in (0.18, 0.32):
            p.drawPolygon(QtGui.QPolygonF([QPointF(cx + math.cos(math.radians(k * 30)) * w * rr,
                                                   cy + math.sin(math.radians(k * 30)) * h * rr) for k in range(12)]))
    elif name == "shield":   # Madz Knight: angular armour crest
        fill(_pts(r, [(0.5, 0.06), (0.9, 0.2), (0.84, 0.62), (0.5, 0.94), (0.16, 0.62), (0.1, 0.2)]))
    elif name == "send":
        p.drawLine(QPointF(cx, r.bottom() - h * 0.18), QPointF(cx, r.top() + h * 0.2))
        p.drawLine(QPointF(cx - w * 0.24, r.top() + h * 0.44), QPointF(cx, r.top() + h * 0.2))
        p.drawLine(QPointF(cx + w * 0.24, r.top() + h * 0.44), QPointF(cx, r.top() + h * 0.2))
    p.restore()


def weather_icon(p: QtGui.QPainter, kind: str, r: QRectF) -> None:
    """Coloured weather symbol: sun, moon, partly, partly-night, cloud, rain, thunder, snow, fog."""
    p.save()
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    w, h = r.width(), r.height()

    def cloud(rect: QRectF, col=QtGui.QColor("#9FB1CC") if LIGHT else QtGui.QColor(245, 247, 252)):
        path = QtGui.QPainterPath()
        x, y, cw, ch = rect.left(), rect.top(), rect.width(), rect.height()
        path.addRoundedRect(QRectF(x, y + ch * 0.45, cw, ch * 0.55), ch * 0.27, ch * 0.27)
        path.addEllipse(QRectF(x + cw * 0.14, y + ch * 0.22, cw * 0.42, ch * 0.62))
        path.addEllipse(QRectF(x + cw * 0.38, y, cw * 0.48, ch * 0.78))
        p.fillPath(path.simplified(), col)

    def sun(c: QPointF, rad: float):
        p.setPen(QtGui.QPen(YELLOW, max(1.5, rad * 0.22), cap=Qt.PenCapStyle.RoundCap))
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(c.x() + math.cos(a) * rad * 1.35, c.y() + math.sin(a) * rad * 1.35),
                       QPointF(c.x() + math.cos(a) * rad * 1.75, c.y() + math.sin(a) * rad * 1.75))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(YELLOW)
        p.drawEllipse(c, rad, rad)

    def moon(rect: QRectF):
        o = QtGui.QPainterPath()
        o.addEllipse(rect)
        c = QtGui.QPainterPath()
        c.addEllipse(rect.translated(rect.width() * 0.32, -rect.height() * 0.18))
        p.fillPath(o.subtracted(c), QtGui.QColor("#D9A928" if LIGHT else "#f5f0d0"))

    p.setPen(Qt.PenStyle.NoPen)
    if kind == "sun":
        sun(r.center(), w * 0.22)
    elif kind == "moon":
        moon(QRectF(r.left() + w * 0.15, r.top() + h * 0.15, w * 0.7, h * 0.7))
    elif kind in ("partly", "partly-night"):
        if kind == "partly":
            sun(QPointF(r.left() + w * 0.62, r.top() + h * 0.36), w * 0.16)
        else:
            moon(QRectF(r.left() + w * 0.40, r.top() + h * 0.06, w * 0.48, h * 0.48))
        cloud(QRectF(r.left() + w * 0.04, r.top() + h * 0.40, w * 0.72, h * 0.46))
    elif kind == "cloud":
        cloud(QRectF(r.left() + w * 0.06, r.top() + h * 0.22, w * 0.88, h * 0.58))
    elif kind in ("rain", "thunder", "snow"):
        cloud(QRectF(r.left() + w * 0.06, r.top() + h * 0.08, w * 0.88, h * 0.56))
        if kind == "rain":
            p.setPen(QtGui.QPen(QtGui.QColor("#5ac8fa"), max(1.5, w * 0.07), cap=Qt.PenCapStyle.RoundCap))
            for i in range(3):
                x = r.left() + w * (0.28 + i * 0.22)
                p.drawLine(QPointF(x, r.top() + h * 0.72), QPointF(x - w * 0.06, r.top() + h * 0.92))
        elif kind == "thunder":
            p.setBrush(YELLOW)
            p.drawPolygon(_pts(r, [(0.52, 0.60), (0.36, 0.82), (0.50, 0.82), (0.42, 0.98), (0.66, 0.74),
                                   (0.52, 0.74), (0.60, 0.60)]))
        else:
            p.setBrush(QtGui.QColor("#7FA3D8") if LIGHT else WHITE)
            for i in range(3):
                p.drawEllipse(QPointF(r.left() + w * (0.28 + i * 0.22), r.top() + h * (0.80 + (i % 2) * 0.08)),
                              w * 0.05, w * 0.05)
    elif kind == "fog":
        p.setPen(QtGui.QPen(QtGui.QColor(235, 240, 250), max(1.5, w * 0.08), cap=Qt.PenCapStyle.RoundCap))
        for i, (a, b) in enumerate(((0.15, 0.85), (0.25, 0.9), (0.1, 0.7), (0.3, 0.85))):
            y = r.top() + h * (0.25 + i * 0.17)
            p.drawLine(QPointF(r.left() + w * a, y), QPointF(r.left() + w * b, y))
    p.restore()
