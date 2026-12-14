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
    "nvidia_url": "https://integrate.api.nvidia.com/v1",
    "nvidia_model": "nvidia/llama-3.3-nemotron-super-49b-v1",
    "openai_url": "",
    "openai_model": "",
    "assistant_name": "Madz AI",
    "user_name": "",
    "voice": "off",
    "temperature": "0.4",
    "keep_alive": "30m",   # keep the model resident in RAM -> no reload lag on the next reply
    "num_ctx": "8192",
}


class AIError(RuntimeError):
    pass


def load_config() -> dict:
    cp = configparser.ConfigParser()
    cp.read([SYSTEM_CONF, USER_CONF])
    cfg = dict(DEFAULTS)
    if cp.has_section("ai"):
        cfg.update({k: v for k, v in cp.items("ai")})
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
    return cfg["chat_model"]


def pick_backend(cfg: dict, purpose: str = "chat") -> tuple[str, str]:
    """Return (backend, model) for a purpose: 'chat', 'code' or 'fast'."""
    want = cfg["provider"]
    local_model = _local_model_for(cfg, purpose)
    if want in ("auto", "ollama") and ollama_up(cfg):
        have = ollama_models(cfg)
        if local_model in have or not have:
            return "ollama", local_model
        # fall back to any installed model so the user is never stuck
        return "ollama", have[0]
    if want in ("auto", "nvidia") and _secret("nvidia"):
        return "nvidia", cfg["nvidia_model"]
    if want in ("auto", "openai") and cfg["openai_url"] and cfg["openai_model"]:
        return "openai", cfg["openai_model"]
    raise AIError(
        "No AI engine is ready yet.\n"
        "  - Local: the Ollama engine installs itself on first boot (needs internet). Check: systemctl status ollama\n"
        "  - Cloud: get a free key at https://build.nvidia.com and run: madz key nvidia <KEY>"
    )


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
        payload = {"model": model, "messages": messages, "stream": True, "temperature": temp, "max_tokens": 4096}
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
