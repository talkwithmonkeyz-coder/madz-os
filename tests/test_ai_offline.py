"""Madz AI must answer at once with a model that is already on the PC (the ISO bakes
qwen2.5:1.5b) and fetch the bigger one in the background, never block on a download."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
import madz_ai as ai  # noqa: E402

ai.PROGRESS_HOOK = lambda msg, frac=None: None


class Offline(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(ai.DEFAULTS)
        self.pulls, self.bg = [], []
        self._orig = (ai.ollama_models, ai.pull_model, ai.background_pull, ai.is_live_session, ai._free_gb)
        ai.pull_model = lambda cfg, m, progress=None: self.pulls.append(m) or True
        ai.background_pull = lambda cfg, m: self.bg.append(m) or True
        ai.is_live_session = lambda: False
        ai._free_gb = lambda path="/": 100.0

    def tearDown(self):
        ai.ollama_models, ai.pull_model, ai.background_pull, ai.is_live_session, ai._free_gb = self._orig

    def test_uses_baked_model_now_and_pulls_big_one_in_background(self):
        ai.ollama_models = lambda cfg: ["qwen2.5:1.5b"]
        self.assertEqual(ai.ensure_local_model(self.cfg, "qwen3:8b"), "qwen2.5:1.5b")
        self.assertEqual(self.pulls, [])
        self.assertEqual(self.bg, ["qwen3:8b"])

    def test_wanted_model_present(self):
        ai.ollama_models = lambda cfg: ["qwen2.5:1.5b", "qwen3:8b"]
        self.assertEqual(ai.ensure_local_model(self.cfg, "qwen3:8b"), "qwen3:8b")
        self.assertEqual(self.bg, [])

    def test_never_answers_text_with_vision_model(self):
        self.assertIsNone(ai.best_installed(["qwen3-vl:4b-instruct"], "chat"))
        self.assertEqual(ai.best_installed(["qwen3-vl:4b-instruct", "qwen2.5:1.5b"], "chat"), "qwen2.5:1.5b")
        self.assertEqual(ai.best_installed(["qwen2.5:1.5b", "qwen2.5-coder:7b"], "code"), "qwen2.5-coder:7b")

    def test_nothing_installed_live_pulls_small_first(self):
        ai.ollama_models = lambda cfg: []
        ai.is_live_session = lambda: True
        self.assertEqual(ai.ensure_local_model(self.cfg, "qwen3:8b"), ai.BAKED_MODEL)
        self.assertEqual(self.pulls, [ai.BAKED_MODEL])

    def test_qwen3_answers_without_hidden_thinking(self):
        sent = {}

        def fake_post(url, payload, headers):
            sent.update(payload)
            yield b'{"message":{"content":"hi"},"done":true}'
        orig = (ai._post_stream, ai.pick_backend)
        ai._post_stream = fake_post
        ai.pick_backend = lambda cfg, purpose="chat": ("ollama", "qwen3:4b")
        try:
            self.assertEqual(ai.chat([{"role": "user", "content": "x"}], cfg=self.cfg), "hi")
        finally:
            ai._post_stream, ai.pick_backend = orig
        self.assertIs(sent.get("think"), False)


if __name__ == "__main__":
    unittest.main()
