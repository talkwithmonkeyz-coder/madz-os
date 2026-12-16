"""Madz Live Captions engine: offline speech-to-text for any sound on the PC.

Pipeline
  audio source  ->  LiveCaptioner (rolling window + silence detection)
                ->  Transcriber (faster-whisper, offline; Vosk English fallback)
                ->  Translator (whisper "translate" to English, or the local
                    Madz AI model for Tamil / any other language)
                ->  callbacks: partial text, final line (+ translation)

Audio is 16 kHz mono signed 16-bit PCM everywhere. Nothing leaves the PC
unless the user pointed Madz AI at a cloud model for translation.
"""
from __future__ import annotations

import configparser
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator

import sys

PYLIB = "/usr/local/lib/madz/pylib"   # faster-whisper + deps, installed apart from Debian's Python
if os.path.isdir(PYLIB) and PYLIB not in sys.path:
    sys.path.insert(0, PYLIB)

RATE = 16000
BYTES_PER_SEC = RATE * 2
MODEL_DIR = Path(os.environ.get("MADZ_WHISPER_DIR", "/usr/local/lib/madz/whisper"))
USER_MODEL_DIR = Path.home() / ".local" / "share" / "madz" / "whisper"
VOSK_MODEL = os.environ.get("MADZ_VOSK_MODEL", "/usr/local/lib/madz/vosk-model")
TRANSCRIPTS = Path.home() / "Documents" / "Madz Captions"

LANGS = {  # shown in the overlay menu; whisper understands ~100 more
    "auto": "Auto detect", "ta": "Tamil", "en": "English", "hi": "Hindi",
    "te": "Telugu", "ml": "Malayalam", "kn": "Kannada", "ja": "Japanese",
    "ko": "Korean", "zh": "Chinese", "es": "Spanish", "fr": "French",
    "de": "German", "ar": "Arabic",
}
TARGETS = {"off": "No translation", "en": "English", "ta": "Tamil", "hi": "Hindi",
           "te": "Telugu", "ml": "Malayalam", "ja": "Japanese", "es": "Spanish", "fr": "French"}

DEFAULTS = {
    "captions_model": "auto",       # auto = pick by RAM: tiny/base/small/medium
    "captions_language": "auto",    # spoken language (auto, ta, en, ...)
    "captions_translate": "off",    # off, en, ta, hi ...
    "captions_source": "system",    # system (what you hear), mic, both
    "captions_save": "yes",         # keep a transcript + .srt in ~/Documents/Madz Captions
    "captions_font": "26",
}


def load_settings() -> dict:
    cp = configparser.ConfigParser()
    cp.read(["/etc/madz/madz.conf", str(Path.home() / ".config/madz/madz.conf")])
    s = dict(DEFAULTS)
    if cp.has_section("captions"):
        for k, v in cp.items("captions"):
            s[k if k.startswith("captions_") else "captions_" + k] = v
    return s


def save_setting(key: str, value: str) -> None:
    path = Path.home() / ".config/madz/madz.conf"
    cp = configparser.ConfigParser()
    cp.read(path)
    if not cp.has_section("captions"):
        cp.add_section("captions")
    cp.set("captions", key.replace("captions_", ""), value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        cp.write(fh)


# ---------------------------------------------------------------- helpers

def rms(pcm: bytes) -> float:
    """Root-mean-square loudness of s16le audio, 0..32768."""
    import numpy as np
    if len(pcm) < 2:
        return 0.0
    a = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(a * a))) if a.size else 0.0


def to_float(pcm: bytes):
    import numpy as np
    return np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype=np.int16).astype(np.float32) / 32768.0


def ram_gb() -> int:
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal"):
                return round(int(line.split()[1]) / 1048576)
    except OSError:
        pass
    return 8


def pick_model(name: str = "auto", ram: int | None = None) -> str:
    """auto: tiny <4 GB, base 4-7 GB, small 8-15 GB, medium 16 GB+ (Tamil needs >= small to shine)."""
    if name and name != "auto":
        return name
    ram = ram_gb() if ram is None else ram
    if ram < 4:
        return "tiny"
    if ram < 8:
        return "base"
    if ram < 16:
        return "small"
    return "medium"


def model_path(name: str) -> str | None:
    for d in (MODEL_DIR / name, USER_MODEL_DIR / name):
        if (d / "model.bin").exists():
            return str(d)
    return None


def ensure_model(name: str, progress: Callable[[str], None] | None = None) -> str:
    """Local path of a whisper model; downloads it once (first use) if missing.
    Falls back to the model baked into the ISO when there is no internet."""
    have = model_path(name)
    if have:
        return have
    if progress:
        progress(f"Downloading speech model '{name}' (one time)...")
    try:
        from faster_whisper import download_model
        out = USER_MODEL_DIR / name
        out.mkdir(parents=True, exist_ok=True)
        return download_model(name, output_dir=str(out))
    except Exception as exc:
        for fallback in ("base", "tiny", "small"):
            p = model_path(fallback)
            if p:
                if progress:
                    progress(f"Offline: using built-in '{fallback}' model ({exc.__class__.__name__})")
                return p
        raise RuntimeError(f"speech model '{name}' not available: {exc}") from exc


def looks_hallucinated(text: str) -> bool:
    """Whisper's classic failure on hard audio: the same short phrase on repeat."""
    words = [w.strip(".,!?").lower() for w in text.split() if w.strip(".,!?")]
    if not words:
        return True
    return len(words) >= 4 and len(set(words)) / len(words) < 0.5


def srt_time(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


@dataclass
class Line:
    start: float
    end: float
    text: str
    lang: str = ""
    translation: str = ""


def to_srt(lines: list[Line], bilingual: bool = True) -> str:
    out = []
    n = 0
    for ln in lines:
        if not ln.text.strip():
            continue
        n += 1
        body = ln.text.strip()
        if ln.translation and bilingual:
            body += "\n" + ln.translation.strip()
        elif ln.translation:
            body = ln.translation.strip()
        out.append(f"{n}\n{srt_time(ln.start)} --> {srt_time(max(ln.end, ln.start + 0.5))}\n{body}\n")
    return "\n".join(out)


def wrap_caption(text: str, width: int = 64, max_lines: int = 2) -> str:
    """Keep the newest words on screen, like TV captions."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines[-max_lines:])


# ---------------------------------------------------------------- engines

class Transcriber:
    """Offline speech recognition. faster-whisper (Tamil + 99 languages, can
    translate to English itself); falls back to Vosk English if whisper is missing."""

    def __init__(self, model: str = "auto", language: str = "auto",
                 progress: Callable[[str], None] | None = None):
        self.language = None if language in ("", "auto") else language
        self.detected = self.language or ""
        self.backend = ""
        self.name = pick_model(model)
        self._lock = threading.Lock()
        try:
            from faster_whisper import WhisperModel
            path = ensure_model(self.name, progress)
            threads = max(2, (os.cpu_count() or 4) - 1)
            self.model = WhisperModel(path, device=_device(), compute_type="int8" if _device() == "cpu" else "float16",
                                      cpu_threads=threads)
            self.backend = "whisper"
        except Exception as exc:
            self.model = None
            if os.path.isdir(VOSK_MODEL):
                from vosk import Model, SetLogLevel  # type: ignore
                SetLogLevel(-1)
                self.vosk = Model(VOSK_MODEL)
                self.backend = "vosk"
                self.detected = "en"
                if progress:
                    progress(f"Whisper unavailable ({exc}); English-only captions via Vosk")
            else:
                raise

    def transcribe(self, pcm: bytes, task: str = "transcribe", fast: bool = False) -> tuple[list[tuple[float, float, str]], str]:
        """Return ([(start, end, text)], language)."""
        if self.backend == "vosk":
            return self._vosk(pcm), "en"
        lang = self.language or (self.detected or None)
        with self._lock:
            segs, info = self.model.transcribe(
                to_float(pcm), language=lang, task=task,
                beam_size=1 if fast else 5, best_of=1 if fast else 5,
                vad_filter=not fast, condition_on_previous_text=False,
                without_timestamps=False, temperature=0.0)
            out = [(s.start, s.end, s.text.strip()) for s in segs
                   if s.text.strip() and getattr(s, "no_speech_prob", 0) < 0.8]
        detected = self.language or getattr(info, "language", "") or ""
        if not self.language and detected and getattr(info, "language_probability", 0) >= 0.6:
            self.detected = detected
        return out, detected

    def _vosk(self, pcm: bytes) -> list[tuple[float, float, str]]:
        import json
        from vosk import KaldiRecognizer  # type: ignore
        rec = KaldiRecognizer(self.vosk, RATE)
        rec.AcceptWaveform(pcm)
        text = json.loads(rec.FinalResult()).get("text", "")
        return [(0.0, len(pcm) / BYTES_PER_SEC, text)] if text else []


def _device() -> str:
    if os.environ.get("MADZ_CAPTIONS_DEVICE"):
        return os.environ["MADZ_CAPTIONS_DEVICE"]
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda"
    except Exception:
        pass
    return "cpu"


class Translator:
    """Translate finished caption lines.
    * target en + whisper: whisper's own translate task on the same audio (offline, fast)
    * anything else: the local Madz AI model (Ollama) - same engine Jarvis uses."""

    def __init__(self, target: str = "off"):
        self.target = target
        self.cache: dict[tuple[str, str], str] = {}

    def needed(self, lang: str) -> bool:
        return self.target not in ("", "off") and lang != self.target

    def translate(self, text: str, lang: str, pcm: bytes | None = None,
                  transcriber: Transcriber | None = None) -> str:
        if not self.needed(lang) or not text.strip():
            return ""
        key = (text, self.target)
        if key in self.cache:
            return self.cache[key]
        out = ""
        if self.target == "en" and pcm is not None and transcriber and transcriber.backend == "whisper":
            try:
                segs, _ = transcriber.transcribe(pcm, task="translate")
                out = " ".join(s[2] for s in segs)
            except Exception:
                out = ""
            if looks_hallucinated(out):   # tiny/base models loop ("Thank you. Thank you.")
                out = ""
        if not out:
            out = self._llm(text, lang)
        self.cache[key] = out
        return out

    def _llm(self, text: str, lang: str) -> str:
        try:
            sys.path.insert(0, "/usr/lib/madz")
            import madz_ai as ai
            target = TARGETS.get(self.target, self.target)
            src = LANGS.get(lang, lang or "the source language")
            msgs = [
                {"role": "system", "content":
                    f"You translate live subtitles from {src} to {target}. Reply with ONLY the "
                    f"{target} translation, natural and short, in {target} script. No notes, no quotes."},
                {"role": "user", "content": text},
            ]
            return ai.strip_thinking(ai.chat(msgs, purpose="fast")).strip().strip('"')
        except Exception:
            return ""


# ---------------------------------------------------------------- live stream

@dataclass
class LiveCaptioner:
    """Turns a continuous audio stream into live partial captions + final lines.

    Every `step` seconds of new audio the current window is re-transcribed
    (fast, greedy) and shown as a partial caption. A line is finalised when the
    speaker pauses (`silence` seconds under the noise floor) or the window
    reaches `max_window` seconds; then it is transcribed once more with full
    quality and translated in the background.
    """
    transcriber: Transcriber
    on_partial: Callable[[str], None]
    on_final: Callable[[Line], None]
    translator: Translator | None = None
    on_translation: Callable[[Line], None] | None = None
    step: float = 0.8
    max_window: float = 9.0
    silence: float = 0.7
    threshold: float = 0.0          # 0 = adaptive noise floor
    buf: bytearray = field(default_factory=bytearray)
    t0: float = 0.0                 # stream time of buf[0]
    _since: int = 0
    _floor: float = 300.0
    _speech: bool = False
    _pre: bytearray = field(default_factory=bytearray)
    paused: bool = False

    def _thresh(self) -> float:
        return self.threshold or max(250.0, self._floor * 2.5)

    def feed(self, pcm: bytes) -> None:
        if self.paused:
            return
        level = rms(pcm)
        if level < self._floor * 1.5:          # slowly track background noise
            self._floor = 0.95 * self._floor + 0.05 * max(level, 50.0)
        if level >= self._thresh() and not self._speech:
            self._speech = True
            self.buf = bytearray(self._pre)     # 0.3 s pre-roll so first syllables aren't cut
            self.t0 -= len(self._pre) / BYTES_PER_SEC
            self._pre = bytearray()
        if not self._speech:                    # skip silence, keep the clock running
            self.t0 += len(pcm) / BYTES_PER_SEC
            self._pre = (self._pre + pcm)[-int(0.3 * BYTES_PER_SEC) // 2 * 2:]
            return
        self.buf += pcm
        self._since += len(pcm)
        dur = len(self.buf) / BYTES_PER_SEC
        tail = bytes(self.buf[-int(self.silence * BYTES_PER_SEC) // 2 * 2:])
        paused = dur > self.silence + 0.3 and rms(tail) < self._thresh()
        if paused or dur >= self.max_window:
            self.finalize(cut_tail=not paused and dur >= self.max_window)
        elif self._since >= self.step * BYTES_PER_SEC:
            self._since = 0
            started = time.monotonic()
            segs, _ = self.transcriber.transcribe(bytes(self.buf), fast=True)
            # slow PC: refresh partials less often so captions never fall behind
            self.step = min(3.0, max(self.step, (time.monotonic() - started) * 1.3))
            text = " ".join(s[2] for s in segs)
            if text:
                self.on_partial(text)

    def finalize(self, cut_tail: bool = False) -> None:
        if not self.buf:
            return
        pcm = bytes(self.buf)
        segs, lang = self.transcriber.transcribe(pcm)
        keep_from = len(pcm)
        if cut_tail and len(segs) > 1:
            # a sentence is still running: commit the finished ones, keep the rest
            last_start = segs[-1][0]
            segs = segs[:-1]
            keep_from = int(last_start * BYTES_PER_SEC) // 2 * 2
        text = " ".join(s[2] for s in segs).strip()
        end = keep_from / BYTES_PER_SEC
        spoken = (segs[0][0], min(segs[-1][1], end)) if segs else (0.0, end)
        line = Line(self.t0 + spoken[0], self.t0 + spoken[1], text, lang)
        self.t0 += end
        self.buf = bytearray(pcm[keep_from:])
        self._since = 0
        self._speech = bool(self.buf)
        if text:
            self.on_final(line)
            if self.translator and self.translator.needed(lang):
                chunk = pcm[:keep_from]
                def work():
                    line.translation = self.translator.translate(text, lang, chunk, self.transcriber)
                    if line.translation and self.on_translation:
                        self.on_translation(line)
                threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- audio sources

def default_monitor() -> str:
    """PulseAudio/PipeWire name of 'what you hear' (the default sink's monitor)."""
    try:
        sink = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=3).stdout.strip()
        if sink:
            return sink + ".monitor"
    except Exception:
        pass
    return "@DEFAULT_MONITOR@"


def source_cmd(source: str) -> list[list[str]]:
    rec = ["parec", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=100"]
    if not shutil.which("parec") and shutil.which("pw-record"):
        rec = ["pw-record", "--format", "s16", "--rate", str(RATE), "--channels", "1"]
        mon = ["--target", default_monitor().removesuffix(".monitor"), "-P", "{ stream.capture.sink=true }"]
        return {"mic": [rec + ["-"]], "both": [rec + mon + ["-"], rec + ["-"]]}.get(source, [rec + mon + ["-"]])
    mon = rec + ["-d", default_monitor()]
    mic = rec + ["-d", "@DEFAULT_SOURCE@"]
    return {"mic": [mic], "both": [mon, mic]}.get(source, [mon])


def capture(source: str = "system", chunk: float = 0.1, stop: threading.Event | None = None) -> Iterator[bytes]:
    """Yield 100 ms PCM chunks from system audio, the mic, or both mixed."""
    import numpy as np
    n = int(chunk * BYTES_PER_SEC) // 2 * 2
    procs = [subprocess.Popen(c, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) for c in source_cmd(source)]
    try:
        while not (stop and stop.is_set()):
            parts = [p.stdout.read(n) for p in procs]
            if any(not x for x in parts):
                break
            if len(parts) == 1:
                yield parts[0]
            else:
                m = min(len(x) for x in parts)
                mix = sum(np.frombuffer(x[:m], dtype=np.int16).astype(np.int32) for x in parts)
                yield np.clip(mix, -32768, 32767).astype(np.int16).tobytes()
    finally:
        for p in procs:
            p.terminate()


def decode_file(path: str) -> bytes:
    """Any audio/video file -> 16 kHz mono PCM (ffmpeg)."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-vn",
                        "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True, check=True)
    return r.stdout


class TranscriptWriter:
    """~/Documents/Madz Captions/<date time>.txt and .srt, written as lines arrive."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.lines: list[Line] = []
        stamp = time.strftime("%Y-%m-%d %H-%M")
        self.base = TRANSCRIPTS / f"Captions {stamp}"

    def add(self, line: Line) -> None:
        self.lines.append(line)
        self.flush()

    def flush(self) -> None:
        if not self.enabled or not self.lines:
            return
        TRANSCRIPTS.mkdir(parents=True, exist_ok=True)
        with open(self.base.with_suffix(".txt"), "w") as fh:
            for ln in self.lines:
                fh.write(f"[{srt_time(ln.start)[:8]}] {ln.text}\n")
                if ln.translation:
                    fh.write(f"           -> {ln.translation}\n")
        self.base.with_suffix(".srt").write_text(to_srt(self.lines))
