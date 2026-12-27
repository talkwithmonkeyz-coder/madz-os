"""Fit the dock to the screen, also when the resolution changes later.

The desktop layout sizes the dock once, at the first login. A laptop plugged into a
4K TV, or a VM window that is resized, then kept a dock that was far too big or small.
The Control Center daemon calls apply() at login and after every screen change.

A dock height the user picked is never touched: we only move docks that still have a
height we set ourselves (or the first-login default).
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

STATE = Path.home() / ".config" / "madz" / "screen-fit.json"

# Same formula in the first-login layout script (tests/test_widgets.py keeps them equal)
DOCK_JS = ("function madzDock(w, h) { return Math.round(Math.max(40, Math.min("
           "Math.max(40, h * 0.062), Math.max(64, h * 0.042), w / 21))); }")


def dock_height(w: int, h: int) -> int:
    """Dock thickness for a w x h screen (logical px): 40 on a netbook, 64 on Full HD, 91 on 4K."""
    return int(max(40, min(max(40, h * 0.062), max(64, h * 0.042), w / 21)) + 0.5)


def script(ours: list[int]) -> str:
    """Plasma script: resize our docks; prints the heights we set, so we recognise them next time."""
    return DOCK_JS + """
var ours = %s, set = [];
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
print(JSON.stringify(set));
""" % json.dumps(ours)


def apply(tries: int = 1) -> bool:
    try:
        ours = [int(x) for x in json.loads(STATE.read_text())]
    except (OSError, ValueError, TypeError):
        ours = []
    for i in range(tries):
        try:
            r = subprocess.run(["busctl", "--user", "--timeout=5", "--json=short", "call", "org.kde.plasmashell",
                                "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "s", script(ours)],
                               capture_output=True, text=True, timeout=8)
            if r.returncode == 0:
                done = json.loads(json.loads(r.stdout)["data"][0].strip() or "[]")
                if done:
                    STATE.parent.mkdir(parents=True, exist_ok=True)
                    STATE.write_text(json.dumps(sorted(set(done))))
                return True
        except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
            pass
        if i + 1 < tries:
            time.sleep(3)
    return False
