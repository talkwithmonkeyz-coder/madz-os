"""Tests for the Madz OS self-updater (updater.py) against a fake GitHub."""
import hashlib
import http.server
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "config/includes.chroot"
ROOT = Path(tempfile.mkdtemp())
os.environ["MADZ_ROOT"] = str(ROOT)


def tarball(files: dict, pkgs: str = "") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        items = {f"config/includes.chroot/{k}": v for k, v in files.items()}
        if pkgs:
            items["config/package-lists/madz.list.chroot"] = pkgs
        for name, data in items.items():
            b = data.encode()
            ti = tarfile.TarInfo("madz-os-x/" + name)
            ti.size = len(b)
            ti.mode = 0o755 if "/bin/" in name else 0o644
            tf.addfile(ti, io.BytesIO(b))
    return buf.getvalue()


class GH(http.server.BaseHTTPRequestHandler):
    tag = "v1.1"
    trees = {}

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.endswith("/releases/latest"):
            body = json.dumps({"tag_name": GH.tag, "name": "Madz OS 1.1 Pulse", "body": "## New\n- stuff"}).encode()
        elif self.path.endswith("/commits/main"):
            body = json.dumps({"sha": "b" * 40, "commit": {"message": "Rolling fix\n\nmore"}}).encode()
        elif "/tar.gz/" in self.path:
            body = GH.trees[self.path.rsplit("/", 1)[1]]
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), GH)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["MADZ_UPDATE_API"] = os.environ["MADZ_UPDATE_CODELOAD"] = f"http://127.0.0.1:{srv.server_port}"
sys.path.insert(0, str(SRC / "usr/lib/madz"))
import updater as up  # noqa: E402


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


class Tests(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(ROOT, ignore_errors=True)
        (ROOT / "etc/madz").mkdir(parents=True)
        (ROOT / "usr/share/madz").mkdir(parents=True)
        (ROOT / "etc/madz-release").write_text('PRETTY_NAME="Madz OS 1.0 (Nova)"\nVERSION_ID="1.0"\n')
        (ROOT / "etc/madz/madz.conf").write_text((SRC / "etc/madz/madz.conf").read_text())
        # what the 1.0 ISO shipped
        shipped = {"usr/local/bin/madz-hello": "echo 1.0\n", "usr/lib/madz/old.py": "x=1\n",
                   "etc/xdg/kwinrc": "[a]\nb=1\n", "etc/madz/madz.conf": (ROOT / "etc/madz/madz.conf").read_text()}
        for rel, data in shipped.items():
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(data)
        (ROOT / "usr/share/madz/build-info.json").write_text(json.dumps(
            {"version": "1.0", "commit": "a" * 40, "files": {k: sha(v) for k, v in shipped.items()}}))
        # user edits kwinrc after install
        (ROOT / "etc/xdg/kwinrc").write_text("[a]\nb=MINE\n")
        GH.trees["v1.1"] = tarball({"usr/local/bin/madz-hello": "echo 1.1\n", "usr/lib/madz/new.py": "y=2\n",
                                    "etc/xdg/kwinrc": "[a]\nb=2\n", "etc/xdg/plasmarc": "[p]\n",
                                    "etc/madz/madz.conf": shipped["etc/madz/madz.conf"]})

    def test_version_compare(self):
        self.assertTrue(up.newer("1.10", "1.9"))
        self.assertFalse(up.newer("1.0", "1.0"))
        self.assertTrue(up.newer("v2.0", "1.9.9"))

    def test_installed_from_build_info(self):
        self.assertEqual(up.installed(), {"version": "1.0", "commit": "a" * 40})

    def test_check_finds_release(self):
        res = up.check()
        self.assertEqual(res["madz"]["version"], "1.1")
        self.assertIn("New", res["madz"]["notes"])

    def test_apply_updates_keeps_user_edits_and_rolls_back(self):
        r = up.apply(log=lambda *_: None)
        self.assertTrue(r["changed"])
        self.assertEqual((ROOT / "usr/local/bin/madz-hello").read_text(), "echo 1.1\n")
        self.assertTrue(os.access(ROOT / "usr/local/bin/madz-hello", os.X_OK))
        self.assertTrue((ROOT / "usr/lib/madz/new.py").exists())
        self.assertFalse((ROOT / "usr/lib/madz/old.py").exists(), "retired file not removed")
        self.assertEqual((ROOT / "etc/xdg/kwinrc").read_text(), "[a]\nb=MINE\n", "user edit clobbered")
        self.assertEqual((ROOT / "etc/xdg/kwinrc.madz-new").read_text(), "[a]\nb=2\n")
        self.assertTrue((ROOT / "etc/xdg/plasmarc").exists())
        self.assertIn('VERSION_ID="1.1"', (ROOT / "etc/madz-release").read_text())
        self.assertEqual(up.installed()["version"], "1.1")
        self.assertIsNone(up.check()["madz"], "should be up to date after apply")
        self.assertFalse(up.apply(log=lambda *_: None)["changed"])

        up.rollback(log=lambda *_: None)
        self.assertEqual((ROOT / "usr/local/bin/madz-hello").read_text(), "echo 1.0\n")
        self.assertTrue((ROOT / "usr/lib/madz/old.py").exists())
        self.assertFalse((ROOT / "usr/lib/madz/new.py").exists())
        self.assertEqual(up.installed()["version"], "1.0")
        self.assertIn('VERSION_ID="1.0"', (ROOT / "etc/madz-release").read_text())

    def test_unsafe_paths_ignored(self):
        GH.trees["v1.1"] = tarball({"etc/shadow": "root::0:", "usr/lib/madz/ok.py": "1\n"})
        up.apply(log=lambda *_: None)
        self.assertFalse((ROOT / "etc/shadow").exists())
        self.assertTrue((ROOT / "usr/lib/madz/ok.py").exists())

    def test_rolling_channel_and_settings(self):
        up.set_setting("channel", "rolling")
        up.set_setting("auto", "no")
        cfg = up.settings()
        self.assertEqual((cfg["channel"], cfg["auto"]), ("rolling", False))
        self.assertIn("chat_model", (ROOT / "etc/madz/madz.conf").read_text(), "other settings lost")
        new = up.check()["madz"]
        self.assertEqual(new["commit"], "b" * 40)
        GH.trees["b" * 40] = GH.trees["v1.1"]
        up.apply(log=lambda *_: None)
        self.assertIsNone(up.check()["madz"])
        with self.assertRaises(ValueError):
            up.set_setting("repo", "evil/repo")

    def test_notification_text(self):
        sys.path.insert(0, str(SRC / "usr/lib/madz"))
        import update_gui
        t, b = update_gui.summary({"madz": {"version": "1.1", "channel": "stable", "title": "Pulse"},
                                   "apt": 3, "flatpak": 1})
        self.assertIn("1.1", t)
        self.assertIn("3 system package updates", b)
        self.assertIn("1 app update", b)


if __name__ == "__main__":
    unittest.main(verbosity=1)
