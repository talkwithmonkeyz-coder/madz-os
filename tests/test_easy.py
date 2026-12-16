"""Unit tests for Madz Easy (easy.py): comfort switches + plain-language help. No Qt, no KDE needed."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
os.environ["MADZ_HELP_JSON"] = str(ROOT / "usr/share/madz/help/tasks.json")
import easy  # noqa: E402
import voice_intents as vi  # noqa: E402

DATA = easy.load_help()


def dry():
    return easy.Runner(dry=True)


class HelpCatalogue(unittest.TestCase):
    def test_every_task_is_complete_and_bilingual(self):
        cats = {c["id"] for c in DATA["categories"]}
        ids = set()
        for t in DATA["tasks"]:
            self.assertNotIn(t["id"], ids, "duplicate id " + t["id"]); ids.add(t["id"])
            self.assertIn(t["category"], cats, t["id"])
            for k in ("title", "title_ta", "steps", "steps_ta", "keywords"):
                self.assertTrue(t.get(k), f"{t['id']} missing {k}")
            self.assertTrue(any("஀" <= ch <= "௿" for ch in t["title_ta"]), t["id"] + " title_ta not Tamil")
            act = t["action"]
            self.assertIn(act["type"], ("switch", "kcm", "run", "terminal", "fix"), t["id"])
            self.assertTrue(act.get("label") and act.get("label_ta"), t["id"])
            if act["type"] == "switch":
                self.assertIn(act["id"], easy.SWITCH_IDS, t["id"])
            if act["type"] == "fix":
                easy.run_fixer(act["id"], dry())  # raises KeyError for an unknown fixer
        self.assertGreaterEqual(len(DATA["tasks"]), 30)

    def test_search_understands_plain_words(self):
        cases = {"net varala": "fix_internet", "connect wifi": "connect_wifi", "no sound": "fix_sound",
                 "தமிழ்": "tamil_typing", "printer": "printer", "pen drive": "usb", "password": "password",
                 "screenshot": "screenshot", "install whatsapp": "install_app", "computer is slow": "fix_slow",
                 "deleted file": "trash", "wallpaper change": "wallpaper", "bluetooth headphones": "bluetooth"}
        for q, want in cases.items():
            got = [t["id"] for t in easy.search(q, DATA)]
            self.assertTrue(got, q)
            self.assertEqual(got[0], want, f"{q!r} -> {got[:3]}")

    def test_empty_search_lists_tasks(self):
        self.assertTrue(easy.search("", DATA))


class Switches(unittest.TestCase):
    def test_all_switches_have_words_and_tamil(self):
        for s in easy.SWITCHES:
            self.assertIn(s.id, easy.SWITCH_WORDS, s.id)
            self.assertTrue(any("஀" <= ch <= "௿" for ch in s.title_ta), s.id)

    def test_every_switch_turns_on_and_off(self):
        for s in easy.SWITCHES:
            for on in (True, False):
                msg = easy.set_switch(s.id, on, dry())
                self.assertIn("on" if on else "off", msg)

    def test_big_text_scales_fonts_and_reverts(self):
        r = dry()
        easy.set_switch("big_text", True, r)
        self.assertEqual(easy.text_scale(), 1.25)
        self.assertTrue(easy.is_on("big_text"))
        self.assertEqual(easy._font_pt(easy.kread("kdeglobals", "General", "font")), 12)  # 10pt * 1.25
        easy.set_switch("huge_text", True, r)
        self.assertTrue(easy.is_on("huge_text")); self.assertFalse(easy.is_on("big_text"))
        self.assertEqual(easy._font_pt(easy.kread("kdeglobals", "General", "font")), 15)
        easy.set_switch("big_text", False, r)
        self.assertEqual(easy.text_scale(), 1.0)
        self.assertEqual(easy._font_pt(easy.kread("kdeglobals", "General", "font")), 10)

    def test_effects_load_live(self):
        r = dry()
        easy.set_switch("zoom", True, r)
        self.assertTrue(easy.is_on("zoom"))
        self.assertTrue(any("loadEffect" in " ".join(c) and c[-1] == "zoom" for c in r.log))
        easy.set_switch("color_filter", True, r, mode="tritanopia")
        self.assertEqual(easy.kread("kwinrc", "Effect-colorblindnesscorrection", "Mode"), "2")
        easy.set_switch("zoom", False, r)
        self.assertFalse(easy.is_on("zoom"))

    def test_keyboard_helpers_and_cursor(self):
        r = dry()
        easy.set_switch("sticky_keys", True, r)
        self.assertTrue(easy.is_on("sticky_keys"))
        easy.set_switch("big_cursor", True, r)
        self.assertTrue(easy.is_on("big_cursor"))
        self.assertTrue(any(c[0] == "plasma-apply-cursortheme" and "48" in c for c in r.log))
        easy.apply_preset("reset", r)
        for sid in ("sticky_keys", "big_cursor", "big_text", "zoom"):
            self.assertFalse(easy.is_on(sid), sid)

    def test_input_methods(self):
        r = dry()
        easy.set_switch("tamil_typing", True, r)
        self.assertTrue(easy.is_on("tamil_typing")); self.assertFalse(easy.is_on("osk"))
        prof = Path(os.environ["HOME"]) / ".config/fcitx5/profile"
        self.assertIn("m17n_ta_phonetic", prof.read_text())
        easy.set_switch("osk", True, r)
        self.assertTrue(easy.is_on("osk")); self.assertFalse(easy.is_on("tamil_typing"))
        easy.set_switch("osk", False, r)

    def test_presets_only_use_known_switches(self):
        for name, d in easy.PRESETS.items():
            for sid in d:
                self.assertIn(sid, easy.SWITCH_IDS, f"{name}:{sid}")
        out = easy.apply_preset("easy", dry())
        self.assertEqual(len(out), 4)
        easy.apply_preset("reset", dry())


class PlainRequests(unittest.TestCase):
    def test_switch_for(self):
        cases = {"text periya pannu": ("big_text", True), "make the text bigger": ("big_text", True),
                 "make text smaller": ("big_text", False), "பெரிய எழுத்து": ("big_text", True),
                 "zoom on": ("zoom", True), "night light off": ("night_light", False),
                 "turn on screen reader": ("screen_reader", True), "tamil la type panna venum": ("tamil_typing", True),
                 "i am colour blind": ("color_filter", True), "kann valikkudhu": ("night_light", True)}
        for q, want in cases.items():
            self.assertEqual(easy.switch_for(q), want, q)
        self.assertIsNone(easy.switch_for("what is the weather"))
        self.assertIsNone(easy.switch_for("zoomcar booking"))

    def test_voice_routes(self):
        self.assertEqual(vi.parse("text periya pannu").kind, "access")
        self.assertEqual(vi.parse("open zoom").kind, "open_app")       # the Zoom app, not the magnifier
        self.assertEqual(vi.parse("how do i connect wifi").kind, "help")
        self.assertEqual(vi.parse("wifi eppadi connect pannanum").kind, "help")
        self.assertEqual(vi.parse("volume up").kind, "volume")
        i = vi.parse("night light on")
        self.assertIn("would turn night_light on", vi.execute(i, dry_run=True))


class StyleFollowsComfort(unittest.TestCase):
    def test_madz_style_scales_and_high_contrast(self):
        import importlib
        os.environ["MADZ_TEXT_SCALE"] = "1.5"
        os.environ["MADZ_LOOK"] = "hc"
        import madz_style
        S = importlib.reload(madz_style)
        try:
            self.assertEqual(S.TYPE["body"], 21)
            self.assertEqual(S.look(), "hc")
            self.assertEqual(S.palette()["text"], "#000000")
            self.assertIn("font-size:21px", S.qss())
        finally:
            del os.environ["MADZ_TEXT_SCALE"]; del os.environ["MADZ_LOOK"]
            importlib.reload(madz_style)


if __name__ == "__main__":
    unittest.main(verbosity=1)
