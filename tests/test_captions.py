"""Unit tests for Madz Live Captions (no speech model needed: fake transcriber)."""
import math
import os
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(ROOT / "usr/lib/madz"))
os.environ["HOME"] = tempfile.mkdtemp()
import captions_engine as ce  # noqa: E402


def tone(sec: float, amp: int = 8000) -> bytes:
    n = int(sec * ce.RATE)
    return b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * 220 * i / ce.RATE))) for i in range(n))


def silence(sec: float) -> bytes:
    return b"\0\0" * int(sec * ce.RATE)


class FakeTranscriber:
    """'Hears' one word per 0.5 s of loud audio."""
    backend = "fake"
    name = "fake"

    def __init__(self):
        self.calls = []

    def transcribe(self, pcm, task="transcribe", fast=False):
        self.calls.append((len(pcm), task, fast))
        loud, words, t = 0, [], 0.0
        step = ce.BYTES_PER_SEC // 2
        for i in range(0, len(pcm) - step + 1, step):
            if ce.rms(pcm[i:i + step]) > 1000:
                loud += 1
                words.append((i / ce.BYTES_PER_SEC, (i + step) / ce.BYTES_PER_SEC, f"w{loud}"))
        prefix = "TR " if task == "translate" else ""
        return [(a, b, prefix + w) for a, b, w in words], "ta"


def feed(cap, pcm):
    n = int(0.1 * ce.BYTES_PER_SEC)
    for i in range(0, len(pcm), n):
        cap.feed(pcm[i:i + n])


class CaptionTests(unittest.TestCase):
    def test_srt_time_and_file(self):
        self.assertEqual(ce.srt_time(3723.456), "01:02:03,456")
        srt = ce.to_srt([ce.Line(0, 1.2, "vanakkam", "ta", "hello"), ce.Line(2, 2.1, "  ")])
        self.assertIn("1\n00:00:00,000 --> 00:00:01,200\nvanakkam\nhello", srt)
        self.assertNotIn("2\n", srt)  # empty lines skipped
        self.assertIn("00:00:00,000 --> 00:00:01,200\nhello", ce.to_srt([ce.Line(0, 1.2, "x", "ta", "hello")], bilingual=False))

    def test_wrap_keeps_newest_words(self):
        out = ce.wrap_caption(" ".join(f"word{i}" for i in range(40)), width=30, max_lines=2)
        self.assertEqual(len(out.split("\n")), 2)
        self.assertTrue(out.endswith("word39"))

    def test_pick_model_by_ram(self):
        self.assertEqual(ce.pick_model("auto", 2), "tiny")
        self.assertEqual(ce.pick_model("auto", 6), "base")
        self.assertEqual(ce.pick_model("auto", 8), "small")
        self.assertEqual(ce.pick_model("auto", 32), "medium")
        self.assertEqual(ce.pick_model("large-v3", 2), "large-v3")

    def test_live_pause_finalizes_line_and_translates(self):
        t = FakeTranscriber()
        partials, finals, translated = [], [], []
        tr = ce.Translator("en")
        tr._llm = lambda text, lang: ""   # no AI engine in tests
        cap = ce.LiveCaptioner(t, partials.append, finals.append, translator=tr,
                               on_translation=translated.append, step=0.5)
        feed(cap, silence(1.0) + tone(2.0) + silence(1.0) + tone(1.0) + silence(1.0))
        cap.finalize()
        for _ in range(50):
            if len(translated) >= 2:
                break
            time.sleep(0.05)
        self.assertEqual(len(finals), 2, finals)
        self.assertIn(len(finals[0].text.split()), (4, 5))   # 2 s of speech (+0.3 s pre-roll)
        self.assertAlmostEqual(finals[0].start, 0.7, delta=0.25)    # clock skips silence correctly (+pre-roll)
        self.assertGreater(finals[1].start, finals[0].end)
        self.assertTrue(partials, "no live partial captions")
        self.assertTrue(any(c[2] for c in t.calls), "partials should use the fast path")
        # whisper-style translate path is only for whisper; fake backend -> LLM path (stubbed)
        self.assertEqual(len(translated), 0)

    def test_long_speech_is_cut_at_max_window(self):
        t = FakeTranscriber()
        finals = []
        cap = ce.LiveCaptioner(t, lambda s: None, finals.append, max_window=4.0)
        feed(cap, tone(10.0))
        cap.finalize()
        self.assertGreaterEqual(len(finals), 3)
        words = " ".join(f.text for f in finals).split()
        self.assertGreaterEqual(len(words), 18)  # nothing lost across cuts

    def test_translator(self):
        tr = ce.Translator("ta")
        tr._llm = lambda text, lang: "வணக்கம்" if text == "hello" else ""
        self.assertTrue(tr.needed("en"))
        self.assertFalse(tr.needed("ta"))
        self.assertEqual(tr.translate("hello", "en"), "வணக்கம்")
        self.assertEqual(tr.translate("hello", "ta"), "")       # same language: nothing to do
        self.assertFalse(ce.Translator("off").needed("en"))
        en = ce.Translator("en")
        en.transcriber_used = None

        class W(FakeTranscriber):
            backend = "whisper"
        self.assertEqual(en.translate("w1", "ta", tone(0.5), W()), "TR w1")  # whisper translate task

    def test_hallucination_guard(self):
        self.assertTrue(ce.looks_hallucinated("Thank you. Thank you. Thank you. Thank you."))
        self.assertTrue(ce.looks_hallucinated(""))
        self.assertFalse(ce.looks_hallucinated("Hello, the weather is nice today."))

        class W(FakeTranscriber):
            backend = "whisper"

            def transcribe(self, pcm, task="transcribe", fast=False):
                return [(0, 1, "Thank you. Thank you. Thank you. Thank you.")], "ta"
        en = ce.Translator("en")
        en._llm = lambda text, lang: "Hello, the weather is nice."
        self.assertEqual(en.translate("vanakkam", "ta", tone(0.5), W()), "Hello, the weather is nice.")

    def test_settings_roundtrip_and_transcript(self):
        ce.save_setting("captions_translate", "ta")
        self.assertEqual(ce.load_settings()["captions_translate"], "ta")
        w = ce.TranscriptWriter()
        w.add(ce.Line(0, 1, "vanakkam", "ta", "hello"))
        self.assertIn("-> hello", w.base.with_suffix(".txt").read_text())
        self.assertIn("vanakkam\nhello", w.base.with_suffix(".srt").read_text())

    def test_audio_source_commands(self):
        self.assertEqual(len(ce.source_cmd("both")), 2)
        self.assertEqual(len(ce.source_cmd("system")), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
