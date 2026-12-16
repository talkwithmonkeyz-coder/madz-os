"""Madz Vision core: capture the screen, read it, and ask a local vision model about it.

Used by the Madz Vision panel (vision_gui.py), the `madz-vision` / `madz see`
commands, Jarvis (the eye button) and "Hey Madz, idhu enna error?".

Privacy: screenshots live in $XDG_RUNTIME_DIR (RAM, per user) and are deleted
when the panel closes. They go to the local Ollama engine only; a cloud model
is used only when you set `vision_cloud = yes`.
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Iterator

import madz_ai as ai

MAX_SIDE = 1600   # downscale big (4K) screenshots: faster, and plenty to read text

ERROR_RE = re.compile(
    r"\b(error|errors|failed|failure|fatal|exception|traceback|denied|not found|cannot|can't|couldn't|unable|"
    r"segmentation fault|panic|refused|timed out|timeout|invalid|missing|unmet|E:|warning)\b", re.I)

TANGLISH_RE = re.compile(
    r"\b(enna|yenna|idhu|ithu|edhu|enga|epdi|eppadi|panna|pannu|pannanum|sollu|solu|theriyala|vela|"
    r"aagala|aaguthu|irukku|iruku|illa|venum|da|machi|bro|ah|na|nu|ku|la)\b", re.I)

# Quick actions shown as chips in the panel: (label, question sent to the model)
QUICK = [
    ("Idhu enna error?", "What is the error on this screen? Explain the cause simply and give the exact fix steps."),
    ("Explain screen", "Explain what is on this screen and what I can do here."),
    ("Fix pannu", "Give me the shortest fix for the problem on this screen as one safe bash command."),
    ("Read text", "Read all the text on this screen exactly, keeping the layout as lines."),
    ("Summarise", "Summarise what is on this screen in 3 short bullet points."),
    ("Tamil la sollu", "Explain what is on this screen in Tamil (Tanglish: Tamil written in English letters)."),
]

SYSTEM = (
    "You are Madz Vision, the screen assistant built into Madz OS (Debian 13, KDE Plasma 6, Wayland). "
    "The user pressed a hotkey and shared a screenshot of their screen with you. Look at it carefully: "
    "read error dialogs, terminal output, code, settings pages and web pages exactly. "
    "If an OCR transcript is given, use it to read small text precisely, but trust the image for layout.\n"
    "Rules:\n"
    "- Answer what they asked about THIS screen. Be short and concrete; no filler.\n"
    "- For an error: say in one line what went wrong, then the likely cause, then numbered fix steps.\n"
    "- When a terminal command would fix or check it, give exactly one command in a ```bash block; "
    "the user presses Run. Prefer safe, read-only checks first. Never invent output you cannot see.\n"
    "- For things you cannot see clearly, say so and ask them to zoom or capture a region.\n"
    "- The user may write in English, Tamil, or Tanglish (Tamil in English letters). Reply in the same "
    "language and style they used; keep commands, file names and error text in English."
)


# --------------------------------------------------------------------------- capture

def runtime_dir() -> Path:
    d = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()) / "madz-vision"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _capture_cmds(mode: str, out: str) -> list[list[str]]:
    spectacle = {"full": "-f", "region": "-r", "window": "-a", "screen": "-m"}[mode]
    cmds = [["spectacle", "-b", "-n", spectacle, "-o", out]]
    if mode == "region" and shutil.which("slurp"):
        cmds.append(["sh", "-c", 'grim -g "$(slurp)" "$1"', "sh", out])
    elif mode != "region":
        cmds.append(["grim", out])
    cmds.append(["import", "-window", "root", out] if mode != "region" else ["import", out])
    return cmds


def capture(mode: str = "full") -> Path | None:
    """Take a screenshot. mode: full | region | window | screen (the monitor under the mouse)."""
    out = runtime_dir() / f"shot-{int(time.time() * 1000)}.png"
    for cmd in _capture_cmds(mode, str(out)):
        if not shutil.which(cmd[0]):
            continue
        try:
            subprocess.run(cmd, timeout=120 if mode == "region" else 20,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if out.exists() and out.stat().st_size > 0:
            return out
    return None


def cleanup(older_than: float = 0) -> None:
    now = time.time()
    for f in runtime_dir().glob("shot-*.png"):
        try:
            if now - f.stat().st_mtime >= older_than:
                f.unlink()
        except OSError:
            pass


def prepare(path: Path) -> str:
    """Base64 PNG for the model, downscaled so the long side is <= MAX_SIDE."""
    try:
        from PIL import Image  # python3-pil

        with Image.open(path) as im:
            if max(im.size) > MAX_SIDE:
                im = im.convert("RGB")
                im.thumbnail((MAX_SIDE, MAX_SIDE))
                small = path.with_name(path.stem + "-small.png")
                im.save(small, "PNG", optimize=True)
                path = small
    except Exception:  # noqa: BLE001 - no PIL or odd image: send it as is
        pass
    return base64.b64encode(path.read_bytes()).decode()


def ocr(path: Path, timeout: int = 25) -> str:
    """Exact on-screen text via Tesseract (English + Tamil when installed). Empty if unavailable."""
    if not shutil.which("tesseract"):
        return ""
    langs = "eng"
    try:
        have = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=5).stdout
        if re.search(r"^tam$", have, re.M):
            langs = "eng+tam"
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        r = subprocess.run(["tesseract", str(path), "-", "-l", langs, "--psm", "3"],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    lines = [ln.rstrip() for ln in r.stdout.splitlines()]
    text = "\n".join(ln for ln in lines if ln.strip())
    return text[:6000]


# --------------------------------------------------------------------------- understanding

def looks_like_error(text: str) -> bool:
    return bool(ERROR_RE.search(text or ""))


def is_tanglish(text: str) -> bool:
    return len(TANGLISH_RE.findall(text or "")) >= 1 and not re.search(r"[஀-௿]", text or "")


SCREEN_ASK_RE = re.compile(
    r"\b(on|in|at) (my|the|this) (screen|display|monitor)\b|\bwhat('?s| is) (on )?(my |the |this )?screen\b|"
    r"\b(look|see|check|read) (at )?(my |the |this )?(screen|window|display)\b|\bscreen ?(la|le|il|ah|a)\b|"
    r"\b(idhu|ithu|edhu|ethu|indha|intha) (enna|yenna) (error|problem|issue|prachanai)\b|"
    r"\b(explain|fix|solve) (this|the|that) (error|screen|popup|dialog|message|window)\b|"
    r"\bwhat('?s| is) (this|that) (error|popup|dialog|message|window)\b|\bscreen paaru\b|\bpaaru\b.*\bscreen\b",
    re.I)


def wants_screen(text: str) -> bool:
    """Is the user asking about what is on their screen? (Jarvis + voice route these to Madz Vision.)"""
    return bool(SCREEN_ASK_RE.search(text or ""))


def default_question(ocr_text: str) -> str:
    """No question typed: explain the error if one is on screen, else describe the screen."""
    return QUICK[0][1] if looks_like_error(ocr_text) else QUICK[1][1]


def first_turn(question: str, image_b64: str, ocr_text: str = "") -> dict:
    text = question.strip()
    if ocr_text:
        text += "\n\n[OCR transcript of the screenshot, may contain mistakes]\n" + ocr_text
    if is_tanglish(question):
        text += "\n\n(Reply in Tanglish, like the user.)"
    return {"role": "user", "content": text, "images": [image_b64]}


def build_messages(question: str, image_b64: str, ocr_text: str = "",
                   history: list[dict] | None = None) -> list[dict]:
    """System prompt + the screenshot turn + any follow-ups already asked."""
    return [{"role": "system", "content": SYSTEM}, first_turn(question, image_b64, ocr_text)] + list(history or [])


def ask_stream(messages: list[dict], cfg: dict | None = None) -> Iterator[str]:
    return ai.chat_stream(messages, purpose="vision", cfg=cfg)


def ask(question: str, path: Path, use_ocr: bool = True, cfg: dict | None = None) -> str:
    """One-shot: question about a screenshot file -> answer text."""
    text = ocr(path) if use_ocr else ""
    q = question.strip() or default_question(text)
    msgs = build_messages(q, prepare(path), text)
    return ai.strip_thinking("".join(ask_stream(msgs, cfg)))


CMD_RE = re.compile(r"```(?:bash|sh|shell)\n(.*?)```", re.S)


def suggested_command(answer: str) -> str | None:
    m = CMD_RE.search(answer or "")
    return m.group(1).strip() if m else None
