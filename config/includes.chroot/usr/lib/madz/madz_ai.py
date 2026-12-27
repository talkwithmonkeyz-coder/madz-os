"""Madz AI core: one small, dependency-free client for every AI backend Madz OS uses.

Backends (tried in order of `provider = auto`):
  * ollama  - local, private, free. Runs open models (Qwen, Llama, Gemma, Mistral...).
  * nvidia  - NVIDIA NIM cloud API (build.nvidia.com), OpenAI-compatible. Needs a free API key.
  * openai  - any other OpenAI-compatible endpoint (OpenRouter, Groq, LM Studio, vLLM...).

Only the Python standard library is used so this works on a fresh install.
"""
from __future__ import annotations

import configparser
import json
import os
import platform
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterator

SYSTEM_CONF = Path("/etc/madz/madz.conf")
USER_CONF = Path.home() / ".config" / "madz" / "madz.conf"
STATE_DIR = Path("/var/lib/madz")
USER_DATA = Path.home() / ".local" / "share" / "madz"

DEFAULTS = {
    "provider": "auto",
    "ollama_url": "http://127.0.0.1:11434",
    "chat_model": "qwen3:4b",
    "code_model": "qwen2.5-coder:7b",
    "fast_model": "qwen2.5:1.5b",   # tiny, instant: intent + quick answers
    "vision_model": "qwen3-vl:4b-instruct",   # sees the screen (Madz Vision)
    "nvidia_url": "https://integrate.api.nvidia.com/v1",
    "nvidia_model": "nvidia/llama-3.3-nemotron-super-49b-v1",
    "nvidia_vision_model": "meta/llama-3.2-90b-vision-instruct",
    "vision_cloud": "no",     # screenshots stay on this PC unless you say yes
    "openai_url": "",
    "openai_model": "",
    "assistant_name": "Madz AI",
    "user_name": "",
    "voice": "off",
    "temperature": "0.4",
    "keep_alive": "30m",   # keep the model resident in RAM -> no reload lag on the next reply
    "num_ctx": "8192",
    "auto_download": "yes",   # first use: install the engine + pull a free model that fits this PC
    "wake_word": "on",        # offline "Hey Madz" listener (madz-wake)
}


class AIError(RuntimeError):
    pass


PERF_JSON = Path("/run/madz/perf.json")   # written at boot by madz-perf (Madz Smart Performance)


def _perf_ai() -> dict:
    """AI memory limits for this PC (e.g. a 4 GB laptop unloads models sooner)."""
    try:
        ai_limits = json.loads(PERF_JSON.read_text()).get("ai", {})
        return {"keep_alive": str(ai_limits["keep_alive"])} if ai_limits.get("keep_alive") else {}
    except (OSError, ValueError, AttributeError):
        return {}


def load_config() -> dict:
    """defaults < /etc/madz/madz.conf < this PC's performance profile < ~/.config/madz/madz.conf"""
    cfg = dict(DEFAULTS)
    for i, path in enumerate((SYSTEM_CONF, USER_CONF)):
        cp = configparser.ConfigParser()
        cp.read(path)
        if cp.has_section("ai"):
            cfg.update({k: v for k, v in cp.items("ai")})
        if i == 0:
            cfg.update(_perf_ai())
    if not cfg["user_name"]:
        cfg["user_name"] = os.environ.get("USER", "boss").capitalize()
    return cfg


def save_user_setting(key: str, value: str) -> None:
    cp = configparser.ConfigParser()
    cp.read(USER_CONF)
    if not cp.has_section("ai"):
        cp.add_section("ai")
    cp.set("ai", key, value)
    USER_CONF.parent.mkdir(parents=True, exist_ok=True)
    with open(USER_CONF, "w") as fh:
        cp.write(fh)


def _secret(name: str) -> str:
    """API keys come from env vars or ~/.config/madz/<name>.key (chmod 600)."""
    env = os.environ.get(f"{name.upper()}_API_KEY", "")
    if env:
        return env.strip()
    f = USER_CONF.parent / f"{name}.key"
    return f.read_text().strip() if f.exists() else ""


# --------------------------------------------------------------------------- backends

def ollama_up(cfg: dict) -> bool:
    try:
        with urllib.request.urlopen(cfg["ollama_url"] + "/api/tags", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def ollama_models(cfg: dict) -> list[str]:
    try:
        with urllib.request.urlopen(cfg["ollama_url"] + "/api/tags", timeout=3) as r:
            return [m["name"] for m in json.load(r).get("models", [])]
    except Exception:
        return []


def _local_model_for(cfg: dict, purpose: str) -> str:
    if purpose == "code":
        return cfg["code_model"]
    if purpose == "fast":
        return cfg["fast_model"]
    if purpose == "vision":
        return cfg["vision_model"]
    return cfg["chat_model"]


# --------------------------------------------------------------------------- first-use auto download

def _progress_default(msg: str, frac: float | None = None) -> None:
    """Default progress reporter: stderr + an occasional desktop notification."""
    import sys
    pct = f" {frac * 100:.0f}%" if frac is not None else ""
    sys.stderr.write(f"\r\033[38;5;51m⇣ {msg}{pct}\033[0m\033[K")
    sys.stderr.flush()
    step = int((frac or 0) * 4)  # notify at start, 25/50/75%, done
    if (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and shutil.which("notify-send") \
            and getattr(_progress_default, "_last", (None, -1)) != (msg.split()[0], step):
        _progress_default._last = (msg.split()[0], step)  # type: ignore[attr-defined]
        subprocess.Popen(["notify-send", "-a", "Madz AI", "-i", "/usr/share/madz/madz-logo.svg",
                          "-h", "string:x-canonical-private-synchronous:madz-dl", "Madz AI", msg + pct],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# GUIs (Jarvis HUD, Spotlight) can replace this to show progress in their own window.
PROGRESS_HOOK = _progress_default


def ram_gb() -> int:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                return int(line.split()[1]) // 1024 // 1024
    except OSError:
        pass
    return 8


def recommended_models(ram: int | None = None) -> dict:
    """Free local models that fit this much RAM (same table as madz-firstboot)."""
    ram = ram_gb() if ram is None else ram
    if ram >= 30:
        m = {"chat_model": "qwen3:14b", "code_model": "qwen2.5-coder:14b", "fast_model": "qwen2.5:3b"}
    elif ram >= 14:
        m = {"chat_model": "qwen3:8b", "code_model": "qwen2.5-coder:7b", "fast_model": "qwen2.5:3b"}
    elif ram >= 7:
        m = {"chat_model": "qwen3:4b", "code_model": "qwen2.5-coder:3b", "fast_model": "qwen2.5:1.5b"}
    else:
        m = {"chat_model": "qwen3:1.7b", "code_model": "qwen2.5-coder:1.5b", "fast_model": "qwen2.5:0.5b"}
    m["vision_model"] = vision_model_for(ram)
    return m


# Local vision models (read text, UI and error dialogs on screen), smallest first.
VISION_MODELS = ("qwen3-vl:2b-instruct", "qwen3-vl:4b-instruct", "qwen3-vl:8b-instruct")
VISION_HINTS = ("-vl", "vl:", "vision", "llava", "moondream", "gemma3", "minicpm-v", "granite3.2-vision", "molmo")


def vision_model_for(ram: int) -> str:
    return VISION_MODELS[2] if ram >= 14 else VISION_MODELS[1] if ram >= 7 else VISION_MODELS[0]


def is_vision_model(name: str) -> bool:
    n = name.lower()
    return any(h in n for h in VISION_HINTS) and not n.startswith("gemma3:1b")


def pull_model(cfg: dict, model: str, progress=None) -> bool:
    """Download a model through the local engine's API, reporting progress."""
    progress = progress or PROGRESS_HOOK
    req = urllib.request.Request(cfg["ollama_url"] + "/api/pull",
                                 data=json.dumps({"model": model, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=3600) as resp:
            for line in resp:
                if not line.strip():
                    continue
                d = json.loads(line)
                if "error" in d:
                    progress(f"Download of {model} failed: {d['error'][:160]}\n", None)
                    return False
                total, done = d.get("total") or 0, d.get("completed") or 0
                progress(f"Downloading free AI model {model} (first use)", done / total if total else None)
                if d.get("status") == "success":
                    progress(f"{model} ready", 1.0)
                    return True
    except (urllib.error.URLError, OSError, ValueError) as e:
        progress(f"Download of {model} failed: {e}\n", None)
        return False
    return model in ollama_models(cfg)


def start_engine(cfg: dict, progress=None) -> bool:
    """Install (if missing) and start the local engine. Needs root once: uses
    sudo -n in the live session, otherwise a polkit password prompt."""
    progress = progress or PROGRESS_HOOK
    # The engine ships in Madz OS and starts at boot: if it is just still starting, wait for it
    # instead of asking for a password.
    if shutil.which("ollama") and subprocess.run(["systemctl", "is-enabled", "--quiet", "ollama"]).returncode == 0:
        subprocess.run(["systemctl", "start", "--no-block", "ollama"], capture_output=True)
        for _ in range(40):
            if ollama_up(cfg):
                return True
            time.sleep(0.5)
    setup = "/usr/local/bin/madz-ai-setup"
    if not os.path.exists(setup):
        return False
    progress("Setting up the local AI engine (first use)", None)
    for runner in (["sudo", "-n"], ["pkexec"]):
        if not shutil.which(runner[0]):
            continue
        try:
            if subprocess.run(runner + [setup], timeout=900).returncode == 0:
                break
        except (OSError, subprocess.TimeoutExpired):
            continue
    for _ in range(30):
        if ollama_up(cfg):
            return True
        time.sleep(1)
    return False


BAKED_MODEL = "qwen2.5:1.5b"   # ships inside the ISO: Madz AI answers on the very first boot, offline


def is_live_session() -> bool:
    try:
        return os.path.exists("/run/live/medium") or "boot=live" in Path("/proc/cmdline").read_text()
    except OSError:
        return False


def _free_gb(path: str = "/usr/share/ollama") -> float:
    try:
        st = os.statvfs(path if os.path.exists(path) else "/")
        return st.f_bavail * st.f_frsize / 1e9
    except OSError:
        return 0.0


def background_pull(cfg: dict, model: str) -> bool:
    """Download a better model WITHOUT making anyone wait: low priority, one at a
    time, never in the live session (RAM disk) and only with room on disk."""
    if cfg.get("auto_download", "yes").lower() not in ("yes", "on", "true", "1"):
        return False
    if is_live_session() or _free_gb() < 12 or not shutil.which("ollama"):
        return False
    if subprocess.run(["pgrep", "-f", "ollama pull"], capture_output=True).returncode == 0:
        return False   # one download at a time
    try:
        subprocess.Popen(["nice", "-n", "15", "ionice", "-c3", "ollama", "pull", model],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return True
    except OSError:
        return False


def best_installed(have: list[str], purpose: str) -> str | None:
    """Pick the most suitable model that is ALREADY on this PC (never a vision-only one for text)."""
    text = [m for m in have if not is_vision_model(m) and "embed" not in m]
    if not text:
        return None
    pref = {"code": ("coder", "qwen3", "qwen2.5"), "fast": ("qwen2.5:1.5b", "qwen2.5:0.5b", "qwen2.5:3b", "qwen2.5"),
            "chat": ("qwen3", "qwen2.5:3b", "qwen2.5", "llama", "gemma")}.get(purpose, ("qwen3", "qwen2.5"))
    for p in pref:
        for m in text:
            if p in m:
                return m
    return text[0]


def ensure_local_model(cfg: dict, model: str, progress=None) -> str | None:
    """Make sure there is a model to answer with RIGHT NOW. If `model` is missing
    but another one is installed (the ISO ships one), answer with that and fetch
    the better one quietly in the background. Only blocks on a download when the
    PC has no model at all."""
    have = ollama_models(cfg)
    if model in have or f"{model}:latest" in have:
        return model
    purpose = "code" if "coder" in model else "fast" if model == cfg.get("fast_model") else "chat"
    now = best_installed(have, purpose)
    if now:
        background_pull(cfg, model)
        return now
    if cfg.get("auto_download", "yes").lower() not in ("yes", "on", "true", "1"):
        return None
    # nothing installed at all: the smallest good model first, so the user is not kept waiting long
    first = BAKED_MODEL if is_live_session() or _free_gb() < 12 else model
    if pull_model(cfg, first, progress):
        if first != model:
            background_pull(cfg, model)
        return first
    tiny = "qwen2.5:0.5b"
    if first != tiny and pull_model(cfg, tiny, progress):
        return tiny
    return None


def pick_backend(cfg: dict, purpose: str = "chat") -> tuple[str, str]:
    """Return (backend, model) for a purpose: 'chat', 'code' or 'fast'."""
    want = cfg["provider"]
    if purpose == "vision":
        return _pick_vision_backend(cfg)
    local_model = _local_model_for(cfg, purpose)
    auto_dl = cfg.get("auto_download", "yes").lower() in ("yes", "on", "true", "1")
    if want in ("auto", "ollama") and not ollama_up(cfg) and auto_dl and not _secret("nvidia") \
            and not (want == "auto" and cfg["openai_url"]):
        start_engine(cfg)
    if want in ("auto", "ollama") and ollama_up(cfg):
        have = ollama_models(cfg)
        if local_model in have:
            return "ollama", local_model
        if not have and not Path("/var/lib/madz/firstboot-done").exists():
            # live session / fresh PC: pick the size that fits this RAM, not the defaults
            local_model = recommended_models()[f"{purpose if purpose in ('code', 'fast') else 'chat'}_model"]
        got = ensure_local_model(cfg, local_model)
        if got:
            return "ollama", got
    if want in ("auto", "nvidia") and _secret("nvidia"):
        return "nvidia", cfg["nvidia_model"]
    if want in ("auto", "openai") and cfg["openai_url"] and cfg["openai_model"]:
        return "openai", cfg["openai_model"]
    raise AIError(
        "No AI engine is ready yet.\n"
        "  - Local: the Ollama engine installs itself on first boot (needs internet). Check: systemctl status ollama\n"
        "  - Cloud: get a free key at https://build.nvidia.com and run: madz key nvidia <KEY>"
    )


def _pick_vision_backend(cfg: dict) -> tuple[str, str]:
    """Vision needs a multimodal model; never fall back to a text-only one.
    Screenshots only leave the PC when vision_cloud = yes."""
    want = cfg["provider"]
    cloud_ok = cfg.get("vision_cloud", "no").lower() in ("yes", "on", "true", "1")
    auto_dl = cfg.get("auto_download", "yes").lower() in ("yes", "on", "true", "1")
    if want in ("auto", "ollama") and not ollama_up(cfg) and auto_dl and not (cloud_ok and _secret("nvidia")):
        start_engine(cfg)
    if want in ("auto", "ollama") and ollama_up(cfg):
        have = ollama_models(cfg)
        model = cfg["vision_model"]
        if model in have:
            return "ollama", model
        seeing = [m for m in have if is_vision_model(m)]
        if auto_dl:
            if model not in VISION_MODELS:
                model = vision_model_for(ram_gb())
            if pull_model(cfg, model):
                return "ollama", model
            if model != VISION_MODELS[0] and VISION_MODELS[0] not in seeing and pull_model(cfg, VISION_MODELS[0]):
                return "ollama", VISION_MODELS[0]
        if seeing:
            return "ollama", seeing[0]
    if cloud_ok and want in ("auto", "nvidia") and _secret("nvidia"):
        return "nvidia", cfg["nvidia_vision_model"]
    if cloud_ok and want in ("auto", "openai") and cfg["openai_url"] and cfg.get("openai_vision_model"):
        return "openai", cfg["openai_vision_model"]
    raise AIError(
        "No vision model is ready yet.\n"
        f"  - Local (private): ollama pull {vision_model_for(ram_gb())}\n"
        "  - Cloud: madz key nvidia <KEY> and set vision_cloud = yes in ~/.config/madz/madz.conf"
    )


def to_openai_messages(messages: list[dict]) -> list[dict]:
    """Ollama keeps images in a message's "images" list (base64). OpenAI-style
    APIs (NVIDIA NIM, OpenRouter...) want a content array with data URLs."""
    out = []
    for m in messages:
        imgs = m.get("images")
        if not imgs:
            out.append({"role": m["role"], "content": m["content"]})
            continue
        parts: list[dict] = [{"type": "text", "text": m["content"]}]
        parts += [{"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b}"}} for b in imgs]
        out.append({"role": m["role"], "content": parts})
    return out


def _post_stream(url: str, payload: dict, headers: dict) -> Iterator[bytes]:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=300)
    except urllib.error.HTTPError as e:
        raise AIError(f"{url} -> HTTP {e.code}: {e.read()[:300].decode(errors='replace')}") from e
    except urllib.error.URLError as e:
        raise AIError(f"Cannot reach {url}: {e.reason}") from e
    with resp:
        for line in resp:
            line = line.strip()
            if line:
                yield line


def chat_stream(messages: list[dict], purpose: str = "chat", cfg: dict | None = None) -> Iterator[str]:
    """Yield text chunks of the assistant reply."""
    cfg = cfg or load_config()
    backend, model = pick_backend(cfg, purpose)
    temp = float(cfg["temperature"])
    if backend == "ollama":
        payload = {"model": model, "messages": messages, "stream": True,
                   "keep_alive": cfg.get("keep_alive", "30m"),
                   "options": {"temperature": temp, "num_ctx": int(cfg.get("num_ctx", 8192))}}
        if model.startswith(("qwen3", "deepseek-r1")) and not model.startswith("qwen3-vl") \
                and cfg.get("think", "off").lower() not in ("on", "yes", "true", "1"):
            payload["think"] = False   # long hidden reasoning makes CPU replies feel stuck; answer directly
        for line in _post_stream(cfg["ollama_url"] + "/api/chat", payload, {"Content-Type": "application/json"}):
            data = json.loads(line)
            if "error" in data:
                raise AIError(data["error"])
            chunk = data.get("message", {}).get("content", "")
            if chunk:
                yield chunk
            if data.get("done"):
                return
    else:
        base = cfg["nvidia_url"] if backend == "nvidia" else cfg["openai_url"]
        key = _secret(backend)
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        payload = {"model": model, "messages": to_openai_messages(messages), "stream": True,
                   "temperature": temp, "max_tokens": 4096}
        for line in _post_stream(base.rstrip("/") + "/chat/completions", payload, headers):
            if not line.startswith(b"data:"):
                continue
            body = line[5:].strip()
            if body == b"[DONE]":
                return
            try:
                delta = json.loads(body)["choices"][0].get("delta", {})
            except (ValueError, KeyError, IndexError):
                continue
            if delta.get("content"):
                yield delta["content"]


def chat(messages: list[dict], purpose: str = "chat", cfg: dict | None = None) -> str:
    return "".join(chat_stream(messages, purpose, cfg))


def strip_thinking(text: str) -> str:
    """Hide <think>...</think> reasoning that some models (Qwen3, DeepSeek-R1) emit."""
    while "<think>" in text and "</think>" in text:
        a = text.index("<think>")
        b = text.index("</think>") + len("</think>")
        text = text[:a] + text[b:]
    return text.strip()


# --------------------------------------------------------------------------- what the AI can drive

# Tools Madz AI knows how to drive the whole machine with. Grouped so the model
# picks the right one. Anything newly installed is picked up automatically by
# tool_catalog() scanning $PATH, so future tools come under Madz control for free.
_CONTROL_HINTS = {
    "apps": ["gtk-launch", "kstart", "xdg-open", "gio", "kioclient", "flatpak"],
    "desktop (KDE/Wayland)": ["qdbus", "kquitapp6", "kscreen-doctor", "kwriteconfig6",
                              "plasma-apply-colorscheme", "plasma-apply-wallpaperimage",
                              "kdotool", "ydotool", "wtype", "wl-copy", "wl-paste"],
    "audio/brightness": ["wpctl", "pactl", "pamixer", "brightnessctl"],
    "network": ["nmcli", "bluetoothctl", "rfkill", "ip"],
    "services/system": ["systemctl", "journalctl", "loginctl", "hostnamectl", "timedatectl"],
    "packages": ["apt-get", "apt", "flatpak", "snap", "pip3"],
    "power": ["systemctl poweroff/reboot/suspend", "loginctl lock-session"],
    "files/disk": ["ls", "find", "fd", "rg", "df", "du", "lsblk", "rsync", "trash"],
}


def tool_catalog(max_each: int = 60) -> dict:
    """Discover what is actually installed right now: desktop apps + CLI tools on
    $PATH. Cached for a short while so new installs appear on the next session."""
    cache = USER_DATA / "tools.json"
    try:
        if cache.exists() and time.time() - cache.stat().st_mtime < 1800:
            return json.loads(cache.read_text())
    except (OSError, ValueError):
        pass
    cat: dict = {"control": {}, "apps": [], "cli": []}
    # control tools that are present
    for group, names in _CONTROL_HINTS.items():
        have = [n for n in names if shutil.which(n.split()[0])]
        if have:
            cat["control"][group] = have
    # installed desktop apps (names only)
    apps: set[str] = set()
    for d in ("/usr/share/applications", "/var/lib/flatpak/exports/share/applications",
              str(Path.home() / ".local/share/applications")):
        try:
            for f in Path(d).glob("*.desktop"):
                name = ""
                for line in f.read_text(errors="ignore").splitlines():
                    if line.startswith("Name=") and not name:
                        name = line.split("=", 1)[1].strip()
                        break
                if name and not name.lower().startswith("madz"):
                    apps.add(name)
        except OSError:
            continue
    cat["apps"] = sorted(apps)[:max_each]
    # notable CLI tools on PATH (so the model knows the box's real toolbox)
    seen: set[str] = set()
    for d in os.environ.get("PATH", "/usr/bin:/bin").split(":"):
        try:
            for p in Path(d).iterdir():
                if p.is_file() and os.access(p, os.X_OK):
                    seen.add(p.name)
        except OSError:
            continue
    cat["cli_count"] = len(seen)
    try:
        USER_DATA.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(cat, ensure_ascii=False))
    except OSError:
        pass
    return cat


def control_brief() -> str:
    """One compact block the system prompt can drop in so the AI knows it can
    drive the whole OS and which real tools are on this machine."""
    cat = tool_catalog()
    lines = []
    for group, tools in cat.get("control", {}).items():
        lines.append(f"- {group}: {', '.join(tools)}")
    apps = cat.get("apps", [])
    if apps:
        lines.append(f"- installed apps ({len(apps)} shown): {', '.join(apps[:40])}")
    lines.append(f"- {cat.get('cli_count', 0)} command-line tools are on PATH; run `compgen -c` or "
                 "`which <name>` to confirm any one, and `apt-get install -y <pkg>` to add a missing tool.")
    return "\n".join(lines)


# --------------------------------------------------------------------------- system awareness

def _read(path: str) -> str:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def system_snapshot() -> dict:
    """Facts about this machine that the assistant can reason over."""
    snap: dict = {"time": time.strftime("%A %d %B %Y, %H:%M"), "host": platform.node(),
                  "kernel": platform.release()}
    os_rel = _read("/etc/os-release")
    for line in os_rel.splitlines():
        if line.startswith("PRETTY_NAME="):
            snap["os"] = line.split("=", 1)[1].strip('"')
    try:
        import psutil  # type: ignore

        snap["cpu_percent"] = psutil.cpu_percent(interval=0.3)
        vm = psutil.virtual_memory()
        snap["ram"] = f"{vm.used / 2**30:.1f}/{vm.total / 2**30:.1f} GiB ({vm.percent}%)"
        du = psutil.disk_usage("/")
        snap["disk_root"] = f"{du.used / 2**30:.0f}/{du.total / 2**30:.0f} GiB ({du.percent}%)"
        bat = psutil.sensors_battery()
        if bat:
            snap["battery"] = f"{bat.percent:.0f}% {'charging' if bat.power_plugged else 'on battery'}"
        snap["uptime_h"] = round((time.time() - psutil.boot_time()) / 3600, 1)
        top = sorted(psutil.process_iter(["name", "memory_percent"]),
                     key=lambda p: p.info.get("memory_percent") or 0, reverse=True)[:3]
        snap["top_memory_apps"] = [p.info["name"] for p in top]
    except Exception:
        pass
    last = STATE_DIR / "last-update.json"
    if last.exists():
        try:
            snap["last_system_update"] = json.loads(last.read_text())
        except ValueError:
            pass
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total",
                                  "--format=csv,noheader"], capture_output=True, text=True, timeout=3)
            snap["gpu"] = out.stdout.strip()
        except Exception:
            pass
    return snap


def suggestions(snap: dict | None = None) -> list[str]:
    """Proactive, rule-based hints. Cheap enough to run at every login."""
    snap = snap or system_snapshot()
    tips = []
    try:
        if float(snap.get("disk_root", "0 (0%)").split("(")[1].rstrip("%)")) > 85:
            tips.append("Disk is over 85% full. Say 'clean up my disk' and I will find what to remove.")
        if float(snap.get("ram", "0 (0%)").split("(")[1].rstrip("%)")) > 85:
            tips.append(f"Memory is tight. Heaviest apps: {', '.join(snap.get('top_memory_apps', []))}.")
    except (IndexError, ValueError):
        pass
    if snap.get("uptime_h", 0) > 24 * 7:
        tips.append("Running for over a week. A reboot will apply kernel updates.")
    if Path("/var/run/reboot-required").exists():
        tips.append("Updates were installed that need a reboot.")
    lu = snap.get("last_system_update") or {}
    if lu.get("status") == "failed":
        tips.append("The last automatic update failed. Run 'sudo madz-update' to see why.")
    if lu.get("new_models"):
        tips.append(f"New AI models were added for you: {', '.join(lu['new_models'])}.")
    if Path("/var/lib/madz/nvidia-reboot").exists():
        tips.append("NVIDIA driver installed. Reboot to unlock GPU-accelerated AI.")
    return tips


def history_path(name: str) -> Path:
    USER_DATA.mkdir(parents=True, exist_ok=True)
    return USER_DATA / f"{name}.json"


def load_history(name: str, limit: int = 30) -> list[dict]:
    p = history_path(name)
    try:
        return json.loads(p.read_text())[-limit:]
    except (OSError, ValueError):
        return []


def save_history(name: str, messages: list[dict]) -> None:
    history_path(name).write_text(json.dumps(messages[-60:], ensure_ascii=False, indent=1))
