"""Unit tests for Madz Vision (screen assistant), using a fake Ollama server."""
import base64
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
os.environ["XDG_RUNTIME_DIR"] = tempfile.mkdtemp()
import madz_ai as ai  # noqa: E402
import vision  # noqa: E402
import voice_intents as vi  # noqa: E402

ai.PROGRESS_HOOK = lambda msg, frac=None: None

# 1x1 PNG
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


class FakeOllama(http.server.BaseHTTPRequestHandler):
    models = ["qwen3:4b"]
    pulled: list = []
    last: dict = {}
    reply = "Permission denied: the script is not executable.\n```bash\nchmod +x run.sh\n```"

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
        self.end_headers()
        if self.path == "/api/pull":
            FakeOllama.pulled.append(req["model"])
            FakeOllama.models.append(req["model"])
            self.wfile.write(json.dumps({"status": "success"}).encode() + b"\n")
            return
        FakeOllama.last = req
        for word in self.reply.split(" "):
            self.wfile.write(json.dumps({"message": {"content": word + " "}, "done": False}).encode() + b"\n")
        self.wfile.write(json.dumps({"done": True}).encode() + b"\n")


class VisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}"
        cls.img = Path(tempfile.mkdtemp()) / "shot.png"
        cls.img.write_bytes(PNG)

    def cfg(self, **kw):
        return dict(ai.DEFAULTS, ollama_url=self.url, **kw)

    def setUp(self):
        FakeOllama.models = ["qwen3:4b"]
        FakeOllama.pulled = []

    def test_vision_model_sized_for_ram(self):
        self.assertEqual(ai.vision_model_for(4), "qwen3-vl:2b-instruct")
        self.assertEqual(ai.vision_model_for(8), "qwen3-vl:4b-instruct")
        self.assertEqual(ai.vision_model_for(32), "qwen3-vl:8b-instruct")
        self.assertEqual(ai.recommended_models(16)["vision_model"], "qwen3-vl:8b-instruct")

    def test_never_falls_back_to_text_only_model(self):
        cfg = self.cfg(auto_download="no")
        with self.assertRaises(ai.AIError):
            ai.pick_backend(cfg, "vision")          # only qwen3:4b (text) installed
        FakeOllama.models.append("llava:7b")
        self.assertEqual(ai.pick_backend(cfg, "vision"), ("ollama", "llava:7b"))

    def test_downloads_vision_model_on_first_use(self):
        backend, model = ai.pick_backend(self.cfg(), "vision")
        self.assertEqual((backend, model), ("ollama", "qwen3-vl:4b-instruct"))
        self.assertEqual(FakeOllama.pulled, ["qwen3-vl:4b-instruct"])

    def test_cloud_only_when_allowed(self):
        os.environ["NVIDIA_API_KEY"] = "nvapi-test"
        try:
            cfg = self.cfg(provider="nvidia")
            with self.assertRaises(ai.AIError):
                ai.pick_backend(cfg, "vision")       # screenshots must not leave the PC by default
            cfg["vision_cloud"] = "yes"
            self.assertEqual(ai.pick_backend(cfg, "vision"), ("nvidia", cfg["nvidia_vision_model"]))
        finally:
            del os.environ["NVIDIA_API_KEY"]

    def test_openai_message_format_carries_image(self):
        msgs = vision.build_messages("what is this?", "QUJD", "Error: x")
        out = ai.to_openai_messages(msgs)
        self.assertEqual(out[0], {"role": "system", "content": vision.SYSTEM})
        parts = out[1]["content"]
        self.assertEqual(parts[0]["type"], "text")
        self.assertIn("Error: x", parts[0]["text"])
        self.assertEqual(parts[1]["image_url"]["url"], "data:image/png;base64,QUJD")

    def test_ask_sends_screenshot_to_ollama(self):
        FakeOllama.models.append("qwen3-vl:4b-instruct")
        answer = vision.ask("idhu enna error?", self.img, use_ocr=False, cfg=self.cfg())
        req = FakeOllama.last
        self.assertEqual(req["model"], "qwen3-vl:4b-instruct")
        user = req["messages"][1]
        self.assertEqual(user["images"], [base64.b64encode(PNG).decode()])
        self.assertIn("Tanglish", user["content"])
        self.assertEqual(vision.suggested_command(answer), "chmod +x run.sh")

    def test_follow_up_keeps_screenshot(self):
        msgs = vision.build_messages("q1", "IMG", "", [{"role": "assistant", "content": "a1"},
                                                      {"role": "user", "content": "q2"}])
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "assistant", "user"])
        self.assertEqual(msgs[1]["images"], ["IMG"])
        self.assertNotIn("images", msgs[3])

    def test_error_detection_picks_question(self):
        self.assertEqual(vision.default_question("bash: ./run.sh: Permission denied"), vision.QUICK[0][1])
        self.assertEqual(vision.default_question("Inbox (3)  Compose"), vision.QUICK[1][1])

    def test_screen_questions_are_recognised(self):
        for q in ("what's on my screen", "idhu enna error", "screen la enna irukku", "explain this error",
                  "look at my screen", "what is this popup"):
            self.assertTrue(vision.wants_screen(q), q)
        for q in ("open firefox", "what is the time", "take a screenshot", "write a python script"):
            self.assertFalse(vision.wants_screen(q), q)

    def test_voice_routes_screen_questions(self):
        self.assertEqual(vi.parse("hey madz idhu enna error").kind, "vision")
        self.assertEqual(vi.parse("what's on my screen").kind, "vision")
        self.assertEqual(vi.parse("take a screenshot").kind, "screenshot")
        self.assertEqual(vi.parse("open firefox").kind, "open_app")

    def test_capture_falls_back_and_cleanup(self):
        d = Path(tempfile.mkdtemp())
        fake = d / "grim"
        fake.write_text('#!/bin/sh\nprintf "PNG" > "$1"\n')
        fake.chmod(0o755)
        old = os.environ["PATH"]
        os.environ["PATH"] = f"{d}:/usr/bin:/bin"
        try:
            if any((Path(p) / "spectacle").exists() for p in ("/usr/bin", "/bin")):
                self.skipTest("real spectacle present")
            shot = vision.capture("full")
            self.assertIsNotNone(shot)
            self.assertTrue(str(shot).startswith(os.environ["XDG_RUNTIME_DIR"]))
            vision.cleanup()
            self.assertFalse(shot.exists())
        finally:
            os.environ["PATH"] = old

    def test_cli_file_mode(self):
        FakeOllama.models.append("qwen3-vl:4b-instruct")
        conf = Path(os.environ["HOME"]) / ".config/madz/madz.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(f"[ai]\nollama_url = {self.url}\nvision_ocr = no\n")
        env = dict(os.environ, PYTHONPATH=str(ROOT / "usr/lib/madz"))
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        src = (ROOT / "usr/local/bin/madz-vision").read_text().replace(
            'sys.path.insert(0, "/usr/lib/madz")', f'sys.path.insert(0, {str(ROOT / "usr/lib/madz")!r})')
        script = Path(tempfile.mkdtemp()) / "madz-vision"
        script.write_text(src)
        r = subprocess.run([sys.executable, str(script), "--file", str(self.img), "why", "error?"],
                           capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("chmod +x run.sh", r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
