"""Fit the dock and the top-bar clock to the screen, also when the resolution changes later.

The desktop layout sizes the dock once, at the first login. A laptop plugged into a
4K TV, or a VM window that is resized, then kept a dock that was far too big or small.
The Control Center daemon calls apply() at login and after every screen change.

Plasma turns the clock's font size into pixels with the monitor's *physical* DPI, so one fixed
size is huge on a small laptop panel and unreadable on a TV. We pick the size that gives 14 px.

A dock height or clock font the user picked is never touched: we only move docks that still have a
height we set ourselves (or the first-login default).
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from pathlib import Path

CLOCK_PX = 14
STATE = Path.home() / ".config" / "madz" / "screen-fit.json"

# Same formula in the first-login layout script (tests/test_widgets.py keeps them equal)
DOCK_JS = ("function madzDock(w, h) { return Math.round(Math.max(40, Math.min("
           "Math.max(40, h * 0.062), Math.max(64, h * 0.042), w / 21))); }")


def dock_height(w: int, h: int) -> int:
    """Dock thickness for a w x h screen (logical px): 40 on a netbook, 64 on Full HD, 91 on 4K."""
    return int(max(40, min(max(40, h * 0.062), max(64, h * 0.042), w / 21)) + 0.5)


def clock_points(w: float, h: float, mm_w: float, mm_h: float) -> int:
    """Font size that Plasma's clock turns into 14 px on a w x h (logical px) screen of this size in mm."""
    dpi = math.hypot(w, h) / math.hypot(mm_w, mm_h) * 25.4 if mm_w > 0 and mm_h > 0 else 100
    return max(1, int(CLOCK_PX * 72 / dpi + 0.5))


def screens() -> list[dict]:
    """[{x, y, pt}] for every active monitor."""
    try:
        r = subprocess.run(["kscreen-doctor", "-j"], capture_output=True, text=True, timeout=8)
        found = []
        for o in json.loads(r.stdout)["outputs"]:
            if o.get("enabled") and o.get("connected"):
                k, mm = float(o.get("scale") or 1), o.get("sizeMM") or {}
                found.append({"x": o["pos"]["x"], "y": o["pos"]["y"],
                              "pt": clock_points(o["size"]["width"] / k, o["size"]["height"] / k,
                                                 mm.get("width", 0), mm.get("height", 0))})
        return found
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return []


def script(ours: list[int], clocks: list[int] = [], monitors: list[dict] = []) -> str:
    """Plasma script: resize our docks and clocks; prints what we set, so we recognise it next time."""
    return DOCK_JS + """
var ours = %s, clocks = %s, monitors = %s, set = [], points = [];
panels().forEach(function (p) {
    if (p.location != "bottom" || !p.floating) return;
    var g = screenGeometry(p.screen);
    if (!g || g.width < 100) return;
    var want = madzDock(g.width, g.height);
    if (p.height != want) {
        if (ours.indexOf(p.height) < 0 && p.height != Math.round(gridUnit * 3.6)) return;
        p.height = want;
    }
    set.push(want);
});
monitors.forEach(function (m) {
    panels().forEach(function (p) {
        var g = screenGeometry(p.screen);
        if (p.location != "top" || !g || g.x != m.x || g.y != m.y) return;
        p.widgets("org.kde.plasma.digitalclock").forEach(function (c) {
            c.currentConfigGroup = ["Appearance"];
            if (String(c.readConfig("autoFontAndSize", "true")) != "false") return;
            var now = Number(c.readConfig("fontSize", "10"));
            if (now != m.pt) {
                if (now != 10 && clocks.indexOf(now) < 0) return;
                c.writeConfig("fontSize", String(m.pt));
                c.reloadConfig();
            }
            points.push(m.pt);
        });
    });
});
print(JSON.stringify({dock: set, clock: points}));
""" % (json.dumps(ours), json.dumps(clocks), json.dumps(monitors))


def apply(tries: int = 1) -> bool:
    try:
        old = json.loads(STATE.read_text())
        ours, clocks = [int(x) for x in old["dock"]], [int(x) for x in old["clock"]]
    except (OSError, ValueError, TypeError, KeyError):
        ours, clocks = [], []
    for i in range(tries):
        try:
            r = subprocess.run(["busctl", "--user", "--timeout=5", "--json=short", "call", "org.kde.plasmashell",
                                "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "s", script(ours, clocks, screens())],
                               capture_output=True, text=True, timeout=8)
            if r.returncode == 0:
                done = json.loads(json.loads(r.stdout)["data"][0].strip() or "{}")
                if done.get("dock") or done.get("clock"):
                    STATE.parent.mkdir(parents=True, exist_ok=True)
                    STATE.write_text(json.dumps({k: sorted(set(done.get(k) or [])) for k in ("dock", "clock")}))
                return True
        except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
            pass
        if i + 1 < tries:
            time.sleep(3)
    return False
