"""Build every Madz app window offscreen (no system changes) for layout tests and previews.

    QT_QPA_PLATFORM=offscreen python3 tests/ui_harness.py OUTDIR [app ...]   # PNG previews

Each builder returns the top-level widget(s) exactly as the app shows them,
with the slow/system bits (AI engine, audio, webcam, nmcli, weather) stubbed.
"""
from __future__ import annotations

import os
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
LIB = ROOT / "usr/lib/madz"
sys.path.insert(0, str(LIB))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("HOME", tempfile.mkdtemp())
os.environ["MADZ_SETUP_DRY"] = "1"
os.environ["MADZ_UI_BUILD"] = "1"

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

TIPS = ["Disk 71% full: run 'madz clean' to free 4.2 GB", "2 updates ready (Firefox, kernel)", "Battery healthy · 92%"]


_APP: list = []


def _app():
    if not _APP:
        _APP.append(QtWidgets.QApplication.instance() or QtWidgets.QApplication(["madz-ui-test"]))
        import madz_style as S
        S.polish(_APP[0])
    return _APP[0]


def _ai():
    import madz_ai as ai
    ai.suggestions = lambda *a, **k: list(TIPS)
    return ai


def b_hub():
    import hub_gui as m
    m.mc.weather_allowed = lambda: False
    w = m.Hub()
    w.weather.setText("28°  Partly cloudy\nChennai")
    return [w]


def b_spotlight():
    import spotlight_gui as m
    w = m.Spotlight()
    w.box.setText("fire")
    w.refresh()
    return [w]


def b_jarvis():
    _ai()
    import jarvis_gui as m
    w = m.Hud(lambda cfg: "persona")
    w.fade_in = lambda: None
    w.add("user", "en laptop la disk full aagudhu, enna pannalam?")
    w.add("assistant", "Unga **/home** la 4.2 GB cache irukku. Idha clean pannalam:\n```bash\nmadz clean --cache\n```")
    return [w]


def b_hackpad():
    import hackpad_gui as m
    return [m.Hackpad()]


def b_vpn():
    import vpn_gui as m
    m.VpnPanel.update_ip = lambda self: self.ip.setText("Public IP: 203.0.113.24 · Chennai, IN")
    return [m.VpnPanel()]


def b_update():
    import update_gui as m
    m.updater.check = lambda *a, **k: {"installed": "2.0", "channel": "stable", "auto": True, "error": "", "checked": "16 Dec 18:20", "reboot_required": False, "last_update": {}, "madz": {"version": "2.1", "channel": "stable", "notes": "Madz Silk 2.1: pixel-perfect, responsive UI everywhere.", "url": "", "size": 4200000}, "apt": 12, "flatpak": 3, "total": 16}
    m.run_gui(["madz-update"])
    return list(m.LAST_WINDOW)


def b_face():
    import face_gui as m
    m.run_gui(["madz-faceunlock"])
    return list(m.LAST_WINDOW)


def b_welcome():
    import welcome_gui as m
    import madz_style as S
    w = m.Setup()
    S.fit(w, 1100, 720)   # real app opens fullscreen; preview it as a big window
    return [w]


def b_gaming():
    import gaming_gui as m
    return [m.GameCenter()]


def b_captions():
    import captions_gui as m
    m.CaptionBar.restart = lambda self: None
    args = types.SimpleNamespace(lang="ta", to="en", source="system", save=False, model="small")
    w = m.CaptionBar(args)
    w.orig.setText("Indha meeting la naama next quarter plan pathi pesalam.")
    w.trans.setText("In this meeting let's talk about next quarter's plan.")
    w.bar.setVisible(True)
    w.reflow()
    return [w]


def b_phone():
    import phone_gui as m
    return [m.PhoneLink()]


def b_vision():
    _ai()
    import vision_gui as m
    return [m.VisionPanel(mode="full", question="idhu enna error?", shot=None, auto_ask=False)]


def b_easy():
    import easy_gui as m
    return [m.Easy("help", "")]


def b_nexus():
    import nexus_gui as m
    return [m.Hud("sentinel", dry_run=True)]


def b_control():
    import control_gui as m
    return [m.ControlCenter()]


def b_widgets():
    import widgets_gui as m
    # no network in tests; previews (MADZ_WIDGETS_DEMO=1) get the sample forecast
    m.WeatherFetch.run = (lambda self: self.got.emit(m.DEMO_WEATHER)) if m.DEMO else (lambda self: None)
    mgr = m.Manager(QtWidgets.QApplication.instance())
    mgr.visible = True
    mgr.build()
    return list(getattr(mgr, "widgets", {}).values()) if isinstance(getattr(mgr, "widgets", None), dict) \
        else list(getattr(mgr, "widgets", []) or [])


APPS = {
    "hub": b_hub, "spotlight": b_spotlight, "jarvis": b_jarvis, "hackpad": b_hackpad, "vpn": b_vpn,
    "update": b_update, "face": b_face, "welcome": b_welcome, "gaming": b_gaming, "captions": b_captions,
    "phone": b_phone, "vision": b_vision, "easy": b_easy, "nexus": b_nexus, "control": b_control,
    "widgets": b_widgets,
}


def build(name):
    _app()
    ws = APPS[name]()
    for w in ws:
        w.show()
    settle()
    return ws


def settle(ms=120, rounds=40):
    """Let every window finish its layout. A busy CI runner can give a wall-clock wait only a few
    event-loop turns, so also flush pending layout requests and run a minimum number of rounds."""
    app = QtWidgets.QApplication.instance()
    end = QtCore.QTime.currentTime().addMSecs(ms)
    n = 0
    while n < rounds or QtCore.QTime.currentTime() < end:
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
        app.processEvents()
        QtCore.QThread.msleep(5)
        n += 1


# ------------------------------------------------------------------ layout checks
def problems(top: QtWidgets.QWidget, tol: int = 2) -> list[str]:
    """What looks broken in a window: text that is clipped or a control that spills outside the window."""
    out = []
    win = top.rect()
    scr = top.screen().availableGeometry() if top.screen() else None
    if scr is not None and (top.width() > scr.width() + tol or top.height() > scr.height() + tol):
        out.append(f"window {top.width()}x{top.height()} bigger than screen {scr.width()}x{scr.height()}")
    if top.layout() is not None:
        need = top.minimumSizeHint()
        if need.width() > top.width() + tol or need.height() > top.height() + tol:
            out.append(f"content squeezed: needs {need.width()}x{need.height()}, window is {top.width()}x{top.height()}")
    for w in top.findChildren(QtWidgets.QWidget):
        if not w.isVisibleTo(top) or w.width() <= 1 or w.height() <= 1:
            continue
        # inside a scroll area: clipping is by design (it scrolls)
        p, scrolled = w.parentWidget(), False
        while p is not None and p is not top:
            if isinstance(p, QtWidgets.QAbstractScrollArea):
                scrolled = True
                break
            p = p.parentWidget()
        name = f"{type(w).__name__}#{w.objectName() or '-'}"
        txt = ""
        if isinstance(w, (QtWidgets.QLabel, QtWidgets.QAbstractButton)):
            txt = (w.text() or "").replace("\n", " ")[:40]
        if not scrolled:
            r = QtCore.QRect(w.mapTo(top, QtCore.QPoint(0, 0)), w.size())
            if not win.adjusted(-tol, -tol, tol, tol).contains(r):
                out.append(f"{name} '{txt}' outside window ({r.x()},{r.y()} {r.width()}x{r.height()} in {win.width()}x{win.height()})")
        if isinstance(w, QtWidgets.QLabel) and w.text() and w.pixmap() is None or (
                isinstance(w, QtWidgets.QLabel) and w.text() and w.pixmap() is not None and w.pixmap().isNull()):
            if "<" in w.text() and w.textFormat() != QtCore.Qt.TextFormat.PlainText:
                continue  # rich text measures differently; skip
            if w.wordWrap():
                need = w.heightForWidth(w.width())
                if need > 0 and w.height() + tol < need:
                    out.append(f"{name} '{txt}' cut off: {w.height()}px tall, needs {need}px")
            else:
                need = w.sizeHint().width()
                if w.width() + tol < need and not w.hasScaledContents():
                    out.append(f"{name} '{txt}' truncated: {w.width()}px wide, needs {need}px")
        elif isinstance(w, QtWidgets.QPushButton) and w.text():
            need = w.minimumSizeHint().width()
            if w.width() + tol < need:
                out.append(f"{name} '{txt}' squashed: {w.width()}px wide, needs {need}px")
    # siblings drawn on top of each other (overlapping text/buttons)
    seen = set()
    for parent in [top] + top.findChildren(QtWidgets.QWidget):
        if not parent.isVisibleTo(top) and parent is not top:
            continue
        kids = [c for c in parent.children() if isinstance(c, QtWidgets.QWidget) and c.isVisibleTo(top)
                and not c.isWindow() and c.width() > 2 and c.height() > 2
                and not c.testAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                and not isinstance(c, (QtWidgets.QScrollBar, QtWidgets.QSizeGrip, QtWidgets.QRubberBand))
                and type(c).__name__ not in ("QWidget",) or (isinstance(c, QtWidgets.QWidget) and c.isVisibleTo(top)
                and isinstance(c, (QtWidgets.QLabel, QtWidgets.QAbstractButton, QtWidgets.QLineEdit)))]
        if isinstance(parent, QtWidgets.QStackedWidget) or parent.layout() is None:
            continue   # free-positioned children (custom painted widgets) may overlap on purpose
        for i, a in enumerate(kids):
            for b in kids[i + 1:]:
                inter = a.geometry().intersected(b.geometry())
                if inter.width() > tol and inter.height() > tol and (id(a), id(b)) not in seen:
                    seen.add((id(a), id(b)))
                    ta = getattr(a, "text", lambda: "")() if hasattr(a, "text") else ""
                    tb = getattr(b, "text", lambda: "")() if hasattr(b, "text") else ""
                    out.append(f"overlap: {type(a).__name__} '{str(ta)[:24]}' and {type(b).__name__} '{str(tb)[:24]}' "
                               f"({inter.width()}x{inter.height()})")
    return out


def snap(name, out_dir, bg=None):
    ws = build(name)
    os.makedirs(out_dir, exist_ok=True)
    loop = QtCore.QEventLoop()                 # let background loaders (demo weather etc.) land first
    QtCore.QTimer.singleShot(600, loop.quit)
    loop.exec()
    for i, w in enumerate(ws[:6]):
        pm = w.grab()
        if bg:
            img = QtGui.QImage(bg).scaled(max(1600, pm.width() + 160), max(900, pm.height() + 160),
                                          QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                          QtCore.Qt.TransformationMode.SmoothTransformation)
            p = QtGui.QPainter(img)
            p.drawPixmap((img.width() - pm.width()) // 2, (img.height() - pm.height()) // 2, pm)
            p.end()
            img.save(os.path.join(out_dir, f"{name}{'-' + str(i) if i else ''}.png"))
        else:
            pm.save(os.path.join(out_dir, f"{name}{'-' + str(i) if i else ''}.png"))
    for w in ws:
        w.close()


def check(names) -> dict:
    """{app: [problems]} for the current screen/text scale."""
    res = {}
    for n in names:
        try:
            ws = build(n)
            probs = []
            for w in ws:
                probs += [f"{type(w).__name__}: {p}" for p in problems(w)]
            res[n] = probs
            for w in ws:
                w.close()
        except Exception as e:
            res[n] = [f"crashed: {type(e).__name__}: {e}"]
    return res


if __name__ == "__main__" and sys.argv[1:2] == ["--check"]:
    import json
    print("MADZ-UI-JSON " + json.dumps(check(sys.argv[2:] or list(APPS))))
    sys.exit(0)

if __name__ == "__main__":
    out = sys.argv[1]
    names = sys.argv[2:] or list(APPS)
    bg = os.environ.get("MADZ_PREVIEW_BG")
    for n in names:
        try:
            snap(n, out, bg)
            print("ok", n)
        except Exception as e:  # keep going so one broken app does not hide the rest
            import traceback
            traceback.print_exc()
            print("FAIL", n, e)
