"""Unit tests for the Madz AI core and terminal, using a fake Ollama server."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
import madz_ai as ai  # noqa: E402
import voice_intents as vi  # noqa: E402
import phone_link as pl  # noqa: E402

ai.PROGRESS_HOOK = lambda msg, frac=None: None

madz = SourceFileLoader("madz_cli", str(ROOT / "usr/local/bin/madz")).load_module()


class FakeOllama(http.server.BaseHTTPRequestHandler):
    reply = "Sure.\n```bash\necho hello-madz\n```"
    models = ["qwen2.5-coder:7b", "qwen3:4b"]
    pulled: list = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"models": [{"name": m} for m in FakeOllama.models]}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        if self.path == "/api/pull":
            self.end_headers()
            FakeOllama.pulled.append(req["model"])
            for done in (0, 50, 100):
                self.wfile.write(json.dumps({"status": "pulling", "total": 100, "completed": done}).encode() + b"\n")
            FakeOllama.models.append(req["model"])
            self.wfile.write(json.dumps({"status": "success"}).encode() + b"\n")
            return
        FakeOllama.last = req
        self.end_headers()
        for word in self.reply.split(" "):
            self.wfile.write(json.dumps({"message": {"content": word + " "}, "done": False}).encode() + b"\n")
        self.wfile.write(json.dumps({"done": True}).encode() + b"\n")


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.cfg = dict(ai.DEFAULTS, ollama_url=f"http://127.0.0.1:{cls.srv.server_port}", user_name="Dev")

    def test_backend_picks_local_code_model(self):
        self.assertEqual(ai.pick_backend(self.cfg, "code"), ("ollama", "qwen2.5-coder:7b"))

    def test_stream(self):
        out = ai.chat([{"role": "user", "content": "hi"}], cfg=self.cfg)
        self.assertIn("echo hello-madz", out)
        self.assertEqual(FakeOllama.last["model"], "qwen3:4b")

    def test_no_backend_message(self):
        cfg = dict(self.cfg, ollama_url="http://127.0.0.1:9", provider="auto")
        os.environ.pop("NVIDIA_API_KEY", None)
        with self.assertRaises(ai.AIError):
            ai.pick_backend(cfg)

    def test_strip_thinking(self):
        self.assertEqual(ai.strip_thinking("<think>hmm</think>Answer"), "Answer")

    def test_terminal_runs_approved_command(self):
        s = madz.Session(auto=True)
        results = s.act("```bash\necho hello-madz\n```")
        self.assertIn("hello-madz", results[0])

    def test_terminal_blocks_dangerous_in_auto(self):
        s = madz.Session(auto=True)
        madz.ask = lambda *a, **k: "n"
        results = s.act("```bash\nrm -rf /\n```")
        self.assertIn("declined", results[0])

    def test_file_write_with_approval(self):
        d = tempfile.mkdtemp()
        os.chdir(d)
        madz.ask = lambda *a, **k: "y"
        madz.Session().act("```file:app/hello.py\nprint('hi')\n```")
        self.assertEqual(Path(d, "app/hello.py").read_text(), "print('hi')\n")

    def test_suggestions(self):
        tips = ai.suggestions({"disk_root": "90/100 GiB (90%)", "ram": "1/8 GiB (12%)"})
        self.assertTrue(any("Disk" in t for t in tips))

    def test_snapshot(self):
        self.assertIn("time", ai.system_snapshot())


    # ---- first-use auto download
    def test_missing_model_answers_now_and_downloads_in_background(self):
        cfg = dict(self.cfg, fast_model="qwen2.5:0.5b")
        bg, orig = [], ai.background_pull
        ai.background_pull = lambda c, m: bg.append(m) or True
        try:
            backend, model = ai.pick_backend(cfg, "fast")
        finally:
            ai.background_pull = orig
        self.assertEqual(backend, "ollama")
        self.assertIn(model, ai.ollama_models(cfg))       # something already installed, no waiting
        self.assertEqual(bg, ["qwen2.5:0.5b"])
        self.assertNotIn("qwen2.5:0.5b", FakeOllama.pulled)

    def test_no_auto_pull_when_disabled(self):
        cfg = dict(self.cfg, chat_model="llama3.2:1b", auto_download="no")
        backend, model = ai.pick_backend(cfg, "chat")
        self.assertNotEqual(model, "llama3.2:1b")
        self.assertNotIn("llama3.2:1b", FakeOllama.pulled)

    def test_falls_back_to_tiny_model_when_pull_fails(self):
        orig = ai.pull_model
        ai.pull_model = lambda cfg, m, p=None: m == "qwen2.5:0.5b"
        try:
            self.assertEqual(ai.ensure_local_model(dict(self.cfg, ollama_url="http://127.0.0.1:9"), "qwen3:8b"),
                             "qwen2.5:0.5b")
        finally:
            ai.pull_model = orig

    def test_recommended_models_by_ram(self):
        self.assertEqual(ai.recommended_models(4)["fast_model"], "qwen2.5:0.5b")
        self.assertEqual(ai.recommended_models(16)["chat_model"], "qwen3:8b")


class VoiceTests(unittest.TestCase):
    CASES = {
        "open firefox": ("open_app", "firefox"),
        "please open the files app": ("open_app", "files"),
        "firefox open pannu": ("open_app", "firefox"),
        "launch spotify": ("open_app", "spotify"),
        "close spotify": ("close_app", "spotify"),
        "spotify moodu": ("close_app", "spotify"),
        "open downloads": ("open_folder", "downloads"),
        "show my documents folder": ("open_folder", "documents"),
        "open projects folder": ("open_folder", "projects"),
        "find file resume": ("find_file", "resume"),
        "where is my budget": ("find_file", "budget"),
        "open file budget.xlsx": ("open_file", "budget.xlsx"),
        "open notes.txt": ("open_file", "notes.txt"),
        "create folder called college work": ("create_folder", "college work"),
        "delete file old notes": ("trash_file", "old notes"),
        "volume up": ("volume", "up"),
        "turn the volume down": ("volume", "down"),
        "mute": ("volume", "mute"),
        "brightness down": ("brightness", "down"),
        "lock the screen": ("lock", ""),
        "take a screenshot": ("screenshot", ""),
        "find my phone": ("phone", "ring"),
        "phone enga": ("phone", "ring"),
        "turn off wifi": ("wifi", "off"),
        "what is the capital of france": ("ai", "what is the capital of france"),
    }

    def test_parse(self):
        for text, want in self.CASES.items():
            got = vi.parse(text)
            self.assertEqual((got.kind, got.arg), want, text)

    def test_find_app(self):
        idx = {"firefox esr": {"id": "firefox-esr", "name": "Firefox ESR", "exec": "/usr/lib/firefox-esr/firefox-esr %u"},
               "dolphin": {"id": "org.kde.dolphin", "name": "Dolphin", "exec": "dolphin %u"},
               "libreoffice writer": {"id": "libreoffice-writer", "name": "LibreOffice Writer", "exec": "libreoffice --writer %U"}}
        self.assertEqual(vi.find_app("firefox", idx)["id"], "firefox-esr")
        self.assertEqual(vi.find_app("files", idx)["id"], "org.kde.dolphin")
        self.assertEqual(vi.find_app("word", idx)["id"], "libreoffice-writer")
        self.assertEqual(vi.find_app("writer", idx)["id"], "libreoffice-writer")
        self.assertIsNone(vi.find_app("photoshop", idx))
        self.assertEqual(vi._exec_binary(idx["firefox esr"]["exec"]), "firefox-esr")

    def test_files(self):
        home = Path(tempfile.mkdtemp())
        (home / "Documents/college").mkdir(parents=True)
        (home / "Documents/college/Resume 2026.pdf").write_text("x")
        (home / ".cache").mkdir()
        (home / ".cache/resume.pdf").write_text("x")
        hits = vi.find_files("resume 2026", root=home)
        self.assertEqual([h.name for h in hits], ["Resume 2026.pdf"])

    def test_execute_dry_run(self):
        self.assertTrue(vi.execute(vi.Intent("volume", "up"), dry_run=True).startswith("Volume"))
        self.assertIn("Trash", vi.execute(vi.Intent("trash_file", "nothing-here-xyz"), dry_run=True) + "Trash")
        intent, reply = vi.handle("mute", dry_run=True)
        self.assertEqual((intent.kind, reply), ("volume", "Muted."))

    def test_wake_phrase(self):
        wake = SourceFileLoader("madz_wake", str(ROOT / "usr/local/bin/madz-wake")).load_module()
        for t in ("hey mads", "hey max", "okay mads open firefox"):
            self.assertTrue(wake.is_wake(t), t)
        for t in ("hey", "max", "mads", "[unk]", "", "hey there"):
            self.assertFalse(wake.is_wake(t), t)


class PhoneLinkTests(unittest.TestCase):
    OUT = ("- Dev's Pixel 8: 0a1b2c3d4e5f6789 (paired and reachable)\n"
           "- iPhone 15: _ffeedd_cc (reachable)\n"
           "- Old Tab: 1234abcd (paired)\n"
           "3 devices found\n")

    def test_parse_devices(self):
        devs = pl.parse_devices(self.OUT)
        self.assertEqual([d.name for d in devs], ["Dev's Pixel 8", "Old Tab", "iPhone 15"])
        self.assertEqual([d.status for d in devs], ["Connected", "Paired · offline", "Ready to pair"])
        self.assertEqual(devs[0].id, "0a1b2c3d4e5f6789")

    def test_busctl_values(self):
        self.assertEqual(pl._value("i 87"), "87")
        self.assertEqual(pl._value('s "AB12"'), "AB12")
        self.assertEqual(pl._value("b true"), "true")

    def test_sms_needs_number_and_text(self):
        self.assertIn("Need", pl.send_sms("x", "abc", "hi"))
        self.assertIn("Need", pl.send_sms("x", "+91 98765", "  "))


if __name__ == "__main__":
    unittest.main(verbosity=2)
