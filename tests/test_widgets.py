"""Desktop widgets: no see-through layer, no overlap, right size on every screen, and they work.

Run: QT_QPA_PLATFORM=offscreen python3 tests/test_widgets.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["HOME"] = tempfile.mkdtemp()
os.environ.pop("MADZ_WIDGETS_DEMO", None)
ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))

from PyQt6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

import madz_controls as mc  # noqa: E402
import madz_ui as ui  # noqa: E402
import screen_fit  # noqa: E402
import widgets_gui as wg  # noqa: E402

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["t"])
Qt, QPoint, QRect = QtCore.Qt, QtCore.QPoint, QtCore.QRect
SCREENS = [(1024, 600), (1280, 720), (1280, 800), (1366, 768), (1440, 900), (1600, 900), (1920, 1080), (1920, 1200),
           (2560, 1080), (2560, 1440), (3440, 1440), (3840, 2160), (1080, 1920), (800, 1280)]
FORECAST = dict(wg.DEMO_WEATHER, updated=9e12)
RAN = []
wg.subprocess = type("NoRun", (), {"Popen": staticmethod(lambda *a, **k: RAN.append(a))})   # never run commands here
wg.WeatherFetch.run = lambda self: self.got.emit(None)          # no network in tests


def rects(pos, k):
    dim = wg.sizes(k)
    return {w: QRect(*pos[w], *dim[w]) for w in pos}


class FakeGeo(wg.Manager):
    size = (1366, 768)

    def geo(self):
        return QRect(0, 27, self.size[0], self.size[1] - 27)


class Layout(unittest.TestCase):
    def test_every_screen(self):
        for text in (1.0, 1.25, 1.5):
            for w, h in SCREENS:
                geo = QRect(0, 27, w, h - 27)
                k = wg.fit_scale(geo, text)
                rs = rects(wg.default_positions(geo, wg.ORDER, k), k)
                area, gap = wg.work_area(geo), round(wg.GAP * k)
                for n, r in rs.items():
                    self.assertTrue(area.contains(r), f"{n} off screen on {w}x{h} text {text}: {r} not in {area}")
                    for m, o in rs.items():
                        if n < m:
                            grown = r.adjusted(-gap + 1, -gap + 1, gap - 1, gap - 1)
                            self.assertFalse(grown.intersects(o), f"{n}/{m} too close on {w}x{h} text {text}")
                self.assertGreaterEqual(k, 0.8, f"unreadably small on {w}x{h}")

    def test_common_laptops_use_one_column(self):
        for w, h in ((1366, 768), (1280, 800), (1920, 1080), (3840, 2160)):
            geo = QRect(0, 27, w, h - 27)
            k = wg.fit_scale(geo)
            rs = rects(wg.default_positions(geo, wg.ORDER, k), k)
            self.assertEqual(len({r.right() for r in rs.values()} - {rs["clock"].right()}), 1, f"{w}x{h}")

    def test_dropped_widget_never_overlaps(self):
        area, gap = QRect(18, 43, 1330, 640), 14
        others = [QRect(1006, 43, 342, 164), QRect(1006, 221, 342, 164), QRect(1006, 399, 342, 164)]
        for x in range(-200, 1500, 85):
            for y in range(-200, 900, 85):
                r = QRect(x, y, 342, 164)
                r.moveTopLeft(wg.settle(r, others, area, gap))
                self.assertTrue(area.contains(r), (x, y, r))
                for o in others:
                    self.assertFalse(r.adjusted(1 - gap, 1 - gap, gap - 1, gap - 1).intersects(o), (x, y, r, o))

    def test_dock_formula_same_in_layout_script(self):
        js = (ROOT / "usr/share/plasma/look-and-feel/org.madz.desktop/contents/layouts"
              / "org.kde.plasma.desktop-layout.js").read_text()
        one = lambda s: re.sub(r"\s+", "", s)  # noqa: E731
        self.assertIn(one(screen_fit.DOCK_JS), one(js))
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        out = subprocess.run([node, "-e", screen_fit.DOCK_JS + f"console.log(JSON.stringify({json.dumps(SCREENS)}"
                              ".map(function(s){return madzDock(s[0], s[1])})))"], capture_output=True, text=True)
        self.assertEqual(json.loads(out.stdout), [screen_fit.dock_height(*s) for s in SCREENS], out.stderr)

    def test_clock_is_readable_on_every_monitor(self):
        for w, h, mm in ((1920, 1080, (310, 174)), (1366, 768, (344, 193)), (1920, 1080, (531, 299)),
                         (3840, 2160, (1210, 680)), (1920, 1080, (1210, 680)), (1280, 800, (0, 0))):
            dpi = w / mm[0] * 25.4 if mm[0] else 100
            px = round(screen_fit.clock_points(w, h, *mm) / 72 * dpi)      # what Plasma's clock does
            self.assertTrue(12 <= px <= 16, (w, h, mm, px))

    def test_clock_script_respects_the_user(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")

        def run(size, ours, auto="false"):
            js = (f"var gridUnit=18, C={{autoFontAndSize:'{auto}',fontSize:'{size}'}};"
                  "var c={readConfig:function(k){return C[k]},writeConfig:function(k,v){C[k]=v},reloadConfig:function(){}};"
                  "function panels(){return [{location:'top',screen:0,widgets:function(){return [c]}}]}"
                  "function screenGeometry(){return {x:0,y:0,width:1920,height:1080}} var print=function(){}; "
                  + screen_fit.script([], ours, [{"x": 0, "y": 0, "pt": 6}]) + ";console.log(C.fontSize)")
            return int(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(run(10, []), 6)                 # our default
        self.assertEqual(run(20, [20]), 6)               # we set 20 on the old monitor
        self.assertEqual(run(15, [20]), 15)              # the user's own choice stays
        self.assertEqual(run(10, [], "true"), 10)

    def test_dock_script_respects_the_user(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")

        def run(height, ours, floating=True):
            js = (f"var gridUnit=18; var P=[{{location:'bottom',floating:{json.dumps(floating)},screen:0,height:{height}}}];"
                  "function panels(){return P} function screenGeometry(){return {width:3840,height:2160}}"
                  "var print=function(s){}; " + screen_fit.script(ours) + ";console.log(P[0].height)")
            return int(subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(run(65, []), 91)        # untouched default
        self.assertEqual(run(48, [48]), 91)      # we set 48 on the old screen
        self.assertEqual(run(120, [48]), 120)    # the user's own choice stays
        self.assertEqual(run(65, [], False), 65)


class Look(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(Path.home() / ".config", ignore_errors=True)
        self.m = FakeGeo(app)
        self.m.build()
        app.processEvents()

    def tearDown(self):
        for w in self.m.widgets.values():
            w.close()

    def test_window_is_exactly_the_card(self):
        """The complaint: a see-through frame around each widget. Everything inside the rounded outline is
        solid, everything outside it is fully clear, and the outline reaches all four window edges."""
        for w in self.m.widgets.values():
            img = w.grab().toImage()
            W, H = img.width(), img.height()
            for x, y in ((W // 2, 2), (W // 2, H - 3), (2, H // 2), (W - 3, H // 2), (W // 2, H // 2)):
                self.assertEqual(QtGui.qAlpha(img.pixel(x, y)), 255, f"{w.wid}: see-through at {x},{y}")
            for x, y in ((0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1)):
                self.assertEqual(QtGui.qAlpha(img.pixel(x, y)), 0, f"{w.wid}: corner {x},{y} not clear")

    def test_no_blur_layer(self):
        src = (ROOT / "usr/lib/madz/widgets_gui.py").read_text()
        self.assertNotIn("blur_behind", src)
        for f in (ROOT / "usr/lib/madz").glob("*_gui.py"):       # Kvantum would blur the whole window rectangle
            s = f.read_text()
            made = [m.start() for m in re.finditer(r"^\s+app = .*QApplication\(", s, re.M)]
            self.assertTrue(made, f.name)
            self.assertIn("own_look()", s[max(0, made[-1] - 80):made[-1]], f.name)

    def test_control_center_blur_stays_inside(self):
        path = ui.card_path(QtCore.QRectF(1, 1, 342, 554), 22)
        reg = ui.blur_region(path)
        boxes = [reg[i:i + 4] for i in range(0, len(reg), 4)]
        self.assertGreater(len(boxes), 4)
        hit = lambda x, y: any(bx <= x < bx + bw and by <= y < by + bh for bx, by, bw, bh in boxes)  # noqa: E731
        self.assertFalse(hit(3, 3) or hit(340, 3) or hit(3, 552) or hit(340, 552))
        self.assertTrue(hit(170, 270) and hit(3, 270) and hit(170, 3))


class Works(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(Path.home() / ".config", ignore_errors=True)
        self.spawned = []
        self.real_spawn, mc.spawn = mc.spawn, self.spawned.append
        self.m = FakeGeo(app)
        self.m.build()
        app.processEvents()

    def tearDown(self):
        mc.spawn = self.real_spawn
        for w in self.m.widgets.values():
            w.close()

    def click(self, w, x, y):
        QtTest.QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=QPoint(round(x * w.k), round(y * w.k)))

    def test_click_opens_the_app(self):
        for wid, want in (("clock", "kclock"), ("weather", "kweather"), ("stats", "plasma-systemmonitor"),
                          ("ai", "jarvis")):
            self.spawned.clear()
            self.click(self.m.widgets[wid], 60, 20)
            self.assertTrue(self.spawned and want in self.spawned[0], (wid, self.spawned))

    def test_calendar_months(self):
        c = self.m.widgets["calendar"]
        y, m = c.month()
        self.click(c, wg.S - 19, 22)
        self.assertEqual(c.month(), (y + (m == 12), m % 12 + 1))
        self.click(c, wg.S - 38, 22)
        self.click(c, wg.S - 38, 22)
        self.assertEqual(c.month(), (y - (m == 1), (m - 2) % 12 + 1))
        self.click(c, 40, 22)
        self.assertEqual(c.month(), (y, m))
        for off in range(-14, 14):                 # 4, 5 and 6 week months all paint
            c.offset = off
            c.grab()

    def test_stats_live_values(self):
        s = self.m.widgets["stats"]
        s.tick()
        self.assertEqual([r[0] for r in s.rings[:3]], ["CPU", "Memory", "Disk"])
        self.assertEqual(len(s.rings), 4)
        self.assertNotIn("–", [r[2] for r in s.rings])          # never an empty ring
        self.assertGreater(s.rings[1][1], 0)

    def test_weather_states(self):
        w = self.m.widgets["weather"]
        w.got(None)
        self.assertEqual(w.again.interval(), 60_000)            # offline: try again soon
        w.grab()
        w.got(FORECAST)
        self.assertEqual(w.again.interval(), 30 * 60_000)
        w.grab()
        for hours in ([], FORECAST["hours"][:1], [dict(h, temp=20) for h in FORECAST["hours"]]):
            w.got(dict(FORECAST, hours=hours))
            w.grab()

    def wait_answer(self, a):
        end = QtCore.QDeadlineTimer(8000)
        while a.worker.isRunning() and not end.hasExpired():
            QtTest.QTest.qWait(20)
        QtTest.QTest.qWait(20)

    def test_ai_instant_chip_and_errors(self):
        a = self.m.widgets["ai"]
        a.chips[0].click()
        self.assertTrue(a.spin.isActive())
        self.wait_answer(a)
        self.assertFalse(a.spin.isActive())
        self.assertRegex(a.full, r"CPU \d+%, memory \d+%")
        real = wg.ai.chat
        try:
            wg.ai.chat = lambda *x, **k: "word " * 200
            a.ask("explain something long please")
            self.wait_answer(a)
            self.assertTrue(a.answer.text().endswith("…") and len(a.toolTip()) > 500)
            wg.ai.chat = lambda *x, **k: "cmd: rm -rf ~/"
            a.ask("explain something else please")
            self.wait_answer(a)
            self.assertTrue(a.run_btn.isVisibleTo(a))
            a.run_btn.click()
            self.assertIn("blocked", a.full)
            self.assertFalse(a.run_btn.isVisibleTo(a))
            self.assertEqual(RAN, [])
        finally:
            wg.ai.chat = real

    def test_dangerous_commands_never_run(self):
        for c in ("rm -rf ~/", "rm -rf ~", "rm -rf ~/*", "rm -fr $HOME/", "rm -r -f /home/dev", "rm -rf /", "sudo rm -rf /*",
                  "cd /tmp && rm -rf ~/ && ls", "find ~ -delete", "mkfs.ext4 /dev/sda1", "dd if=a of=/dev/sda",
                  "rm -rf \"$HOME\""):
            self.assertTrue(wg.dangerous(c), c)
        for c in ("rm -rf ~/Downloads/old", "ls ~", "find ~ -name '*.iso'", "du -sh ~/*", "firefox"):
            self.assertFalse(wg.dangerous(c), c)

    def test_drag_is_remembered_on_another_screen(self):
        w = self.m.widgets["ai"]
        w.move(5, 5)
        self.m.dropped(w)
        area = wg.work_area(self.m.geo())
        self.assertEqual((w.x(), w.y()), (area.left(), area.top()))
        for o in self.m.widgets.values():
            o.close()
        self.m = FakeGeo(app)
        self.m.size = (3840, 2160)
        self.m.build()
        area = wg.work_area(self.m.geo())
        w = self.m.widgets["ai"]
        self.assertEqual((w.x(), w.y()), (area.left(), area.top()))
        rs = [QRect(o.pos(), o.size()) for o in self.m.widgets.values()]
        for i, r in enumerate(rs):
            self.assertTrue(area.contains(r))
            self.assertFalse(any(r.intersects(o) for o in rs[i + 1:]))

    def test_resolution_change_relayouts(self):
        for size in SCREENS:
            self.m.size = size
            self.m.arrange()
            area = wg.work_area(self.m.geo())
            for w in self.m.widgets.values():
                self.assertTrue(area.contains(QRect(w.pos(), w.size())), (size, w.wid))
            a = self.m.widgets["ai"]
            for b in a.chips:
                self.assertLessEqual(b.geometry().right(), a.width() - 8, size)

    def test_old_config_is_upgraded(self):
        for o in self.m.widgets.values():
            o.close()
        wg.CONF.parent.mkdir(parents=True, exist_ok=True)
        wg.CONF.write_text(json.dumps({"enabled": ["clock", "ai"], "pos": {"clock": [900, 24]}, "hidden": False}))
        self.m = FakeGeo(app)
        self.m.build()
        self.assertEqual(list(self.m.widgets), ["clock", "ai"])
        self.assertEqual(self.m.cfg["at"], {})
        for bad in ("[]", "{", '{"enabled": 3, "v": 3, "at": null}'):
            wg.CONF.write_text(bad)
            self.assertEqual(FakeGeo(app).cfg["enabled"], list(wg.ORDER))

    def test_remove_add_toggle_reset(self):
        self.m.remove("weather")
        self.assertNotIn("weather", self.m.widgets)
        self.m.add("weather")
        self.assertTrue(self.m.widgets["weather"].isVisible())
        self.m.toggle()
        self.assertFalse(any(w.isVisible() or w.timer.isActive() for w in self.m.widgets.values()))
        self.m.toggle()
        self.assertTrue(self.m.widgets["clock"].timer.isActive())
        self.assertFalse(self.m.widgets["weather"].timer.isActive())
        self.m.remove("ai")
        self.m.reset()
        self.assertEqual(set(self.m.widgets), set(wg.ORDER))

    def test_idle_repaints_are_cheap(self):
        """Painting one second of all widgets must stay far below one frame."""
        for w in self.m.widgets.values():
            w.grab()
        t = QtCore.QElapsedTimer()
        t.start()
        for _ in range(20):
            for w in self.m.widgets.values():
                w.grab()
        self.assertLess(t.elapsed() / 20, 60)


if __name__ == "__main__":
    unittest.main()
