#!/usr/bin/env python3
"""Unit tests for Madz Gaming Mode (no GameMode/Steam needed)."""
import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
import gaming  # noqa: E402
import voice_intents as vi  # noqa: E402


class GamingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_RUNTIME_DIR"] = self.tmp.name
        os.environ["HOME"] = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_kconfig_datetime(self):
        self.assertEqual(gaming.kconfig_datetime(datetime.datetime(2026, 12, 16, 9, 5, 0)), "2026,12,16,9,5,0")

    def test_runtime_branch(self):
        self.assertEqual(gaming.runtime_branch("org.freedesktop.Platform/x86_64/24.08\n"), "24.08")
        self.assertEqual(gaming.runtime_branch(""), "")

    def test_run_cmd_and_env(self):
        self.assertEqual(gaming.run_cmd(["steam"], True, True), ["gamemoderun", "mangohud", "steam"])
        self.assertEqual(gaming.run_cmd(["x"], False), ["x"])
        env = gaming.run_env({"PATH": "/bin"}, overlay=True)
        self.assertEqual(env["MANGOHUD"], "1")
        self.assertNotIn("MANGOHUD", gaming.run_env({}, overlay=False))

    def test_conf_roundtrip_defaults_on(self):
        self.assertTrue(all(gaming.load_conf().values()))
        gaming.save_conf({"overlay": False, "dnd": True, "unload_ai": False, "performance": True})
        c = gaming.load_conf()
        self.assertFalse(c["overlay"])
        self.assertTrue(c["dnd"]); self.assertFalse(c["unload_ai"])

    def test_inactive_without_hold(self):
        self.assertFalse(gaming.is_active())
        (gaming.state_dir() / "hold.pid").write_text("999999999")   # stale pid
        self.assertFalse(gaming.is_active())
        self.assertTrue(gaming.turn_off())
        self.assertFalse(gaming.status()["active"])

    def test_voice_intent(self):
        self.assertEqual((vi.parse("turn on gaming mode").kind, vi.parse("turn on gaming mode").arg), ("gaming", "on"))
        self.assertEqual(vi.parse("game mode off").arg, "off")
        self.assertEqual(vi.parse("gaming mode niruthu").arg, "off")
        self.assertEqual(vi.execute(vi.parse("gaming mode on"), dry_run=True), "Gaming mode on. Have fun!")


if __name__ == "__main__":
    unittest.main(verbosity=1)
