"""Madz UI never breaks: every app on small laptops, big screens, HiDPI and Bigger text.

For each screen below, every Madz app window is built offscreen at the size it
really opens at, and checked for: window larger than the screen, a control
spilling outside the window, clipped/truncated labels, squashed buttons.
Run: QT_QPA_PLATFORM=offscreen python3 tests/test_ui_layout.py [app ...]
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCREENS = [  # (label, width, height, dpr, text scale)
    ("netbook 1024x600", 1024, 600, 1.0, 1.0),
    ("laptop 1366x768", 1366, 768, 1.0, 1.0),
    ("full HD 1920x1080", 1920, 1080, 1.0, 1.0),
    ("4K at 200%", 3840 // 2, 2160 // 2, 2.0, 1.0),
    ("laptop + Biggest text", 1366, 768, 1.0, 1.5),
    # Madz Knight theme (sharper corners, heavier type): smallest screen + biggest text
    ("Knight netbook 1024x600", 1024, 600, 1.0, 1.0, "knight"),
    ("Knight laptop + Biggest text", 1366, 768, 1.0, 1.5, "knight"),
    # Madz Swing theme (rounded web-line panels)
    ("Swing netbook 1024x600", 1024, 600, 1.0, 1.0, "swing"),
    ("Swing 4K + Bigger text", 1920, 1080, 2.0, 1.25, "swing"),
]


def run(apps):
    """All screens, a few at a time (each is its own process)."""
    failed = {}
    with ThreadPoolExecutor(max(2, min(4, os.cpu_count() or 2))) as pool:
        for part in pool.map(lambda s: one_screen(apps, *s), SCREENS):
            failed.update(part)
    return failed


def one_screen(apps, label, w, h, dpr, ts, *theme):
    failed = {}
    cfg = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({"synchronousWindowSystemEvents": False, "windowFrameMargins": False,
               "screens": [{"name": "madz", "x": 0, "y": 0, "width": w, "height": h,
                            "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": dpr}]}, cfg)
    cfg.close()
    # fake HOME keeps the apps away from real config, but keep pip --user packages visible
    import site
    env = dict(os.environ, PYTHONUSERBASE=os.environ.get("PYTHONUSERBASE", site.getuserbase()),
               QT_QPA_PLATFORM=f"offscreen:configfile={cfg.name}",
               MADZ_TEXT_SCALE=str(ts), HOME=tempfile.mkdtemp(), QT_LOGGING_RULES="*.warning=false",
               MADZ_THEME=(theme[0] if theme else "silk"))
    p = subprocess.run([sys.executable, str(HERE / "ui_harness.py"), "--check", *apps],
                       env=env, capture_output=True, text=True, timeout=900)
    line = next((ln for ln in p.stdout.splitlines() if ln.startswith("MADZ-UI-JSON ")), None)
    if line is None:
        failed[label] = {"harness": [f"exit {p.returncode}: {p.stderr[-1500:]}"]}
        return failed
    res = {k: v for k, v in json.loads(line[13:]).items() if v}
    print(f"{label}: {len(apps) - len(res) if apps else '?'} ok, {len(res)} with problems")
    if res:
        failed[label] = res
    return failed


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    names = sys.argv[1:]
    if not names:
        import ui_harness
        names = list(ui_harness.APPS)
    bad = run(names)
    for scr, apps in bad.items():
        for app, probs in apps.items():
            for pr in probs[:12]:
                print(f"  [{scr}] {app}: {pr}")
    sys.exit(1 if bad else 0)
