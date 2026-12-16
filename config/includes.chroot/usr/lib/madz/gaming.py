"""Madz Gaming Mode - one click to turn the desktop into a game machine.

`madz-game on` starts a small "hold" process that, for as long as it lives:
  * holds Feral GameMode (performance CPU governor, renice, I/O priority,
    screensaver inhibit) via `gamemoded -r`
  * switches power-profiles-daemon to "performance"
  * turns on Do Not Disturb (Plasma notifications; auto-expires after 12 h
    so a crash can never leave notifications muted forever)
  * enables the MangoHud FPS overlay for Steam (flatpak) and `madz-game run`
  * unloads Ollama models so the GPU/RAM go to the game
`madz-game off` (or killing the hold process) restores everything.

Everything is best effort: a missing tool is skipped, never fatal.
"""
from __future__ import annotations

import configparser
import datetime as _dt
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

STEAM = "com.valvesoftware.Steam"
MANGO_LAYER = "org.freedesktop.Platform.VulkanLayer.MangoHud"
DND_HOURS = 12

LAUNCHERS = [  # (label, flatpak id / binary, icon)
    ("Steam", STEAM, "steam"),
    ("Heroic", "com.heroicgameslauncher.hgl", "com.heroicgameslauncher.hgl"),
    ("Lutris", "net.lutris.Lutris", "net.lutris.Lutris"),
    ("Bottles", "com.usebottles.bottles", "com.usebottles.bottles"),
    ("ProtonUp-Qt", "net.davidotek.pupgui2", "net.davidotek.pupgui2"),
]


# --------------------------------------------------------------------------- paths / config
def state_dir() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/madz-{os.getuid()}"
    d = Path(base) / "madz-game"
    d.mkdir(parents=True, exist_ok=True)
    return d


def conf_path() -> Path:
    return Path(os.path.expanduser("~/.config/madz/gaming.conf"))


def load_conf() -> dict:
    cp = configparser.ConfigParser()
    cp.read(conf_path())
    g = cp["gaming"] if cp.has_section("gaming") else {}

    def flag(key: str, default: bool = True) -> bool:
        v = str(g.get(key, "yes" if default else "no")).lower()
        return v not in ("no", "off", "false", "0")
    return {"overlay": flag("overlay"), "dnd": flag("dnd"),
            "unload_ai": flag("unload_ai"), "performance": flag("performance")}


def save_conf(conf: dict) -> None:
    cp = configparser.ConfigParser()
    cp["gaming"] = {k: "yes" if v else "no" for k, v in conf.items()}
    p = conf_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w") as f:
        cp.write(f)


# --------------------------------------------------------------------------- small helpers
def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def sh(*cmd: str, timeout: float = 15) -> str:
    """Run a command; return stdout ('' on any failure)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def notify(title: str, body: str = "") -> None:
    if have("notify-send"):
        subprocess.run(["notify-send", "-a", "Madz Gaming", "-i", "/usr/share/madz/icons/madz-gaming.svg",
                        "-h", "string:x-kde-urgency:low", title, body], check=False)


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


def hold_pid() -> int:
    try:
        pid = int((state_dir() / "hold.pid").read_text().strip())
    except (OSError, ValueError):
        return 0
    return pid if pid_alive(pid) else 0


def is_active() -> bool:
    return hold_pid() > 0


# --------------------------------------------------------------------------- pure helpers (unit tested)
def kconfig_datetime(t: _dt.datetime) -> str:
    """KConfig stores QDateTime as 'y,M,d,h,m,s'."""
    return f"{t.year},{t.month},{t.day},{t.hour},{t.minute},{t.second}"


def runtime_branch(show_runtime: str) -> str:
    """'org.freedesktop.Platform/x86_64/24.08' -> '24.08'."""
    parts = show_runtime.strip().split("/")
    return parts[2] if len(parts) >= 3 and parts[2] else ""


def run_env(base: dict, overlay: bool) -> dict:
    env = dict(base)
    if overlay:
        env["MANGOHUD"] = "1"
        env.setdefault("MANGOHUD_CONFIGFILE", os.path.expanduser("~/.config/MangoHud/MangoHud.conf"))
    env.setdefault("PROTON_ENABLE_NVAPI", "1")       # DLSS on NVIDIA via Proton
    env.setdefault("__GL_SHADER_DISK_CACHE_SKIP_CLEANUP", "1")
    return env


def run_cmd(argv: list[str], use_gamemode: bool, use_mangohud: bool = False) -> list[str]:
    """gamemoderun -> mangohud (wrapper covers OpenGL + Vulkan) -> game."""
    return (["gamemoderun"] if use_gamemode else []) + (["mangohud"] if use_mangohud else []) + argv


def cpu_governor() -> str:
    try:
        return Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor").read_text().strip()
    except OSError:
        return "n/a"


def power_profile() -> str:
    return sh("powerprofilesctl", "get") if have("powerprofilesctl") else "n/a"


def installed_launchers() -> list[tuple[str, str, str]]:
    apps = set(sh("flatpak", "list", "--app", "--columns=application").split()) if have("flatpak") else set()
    return [lnch for lnch in LAUNCHERS if lnch[1] in apps or have(lnch[1])]


def status() -> dict:
    conf = load_conf()
    st = {}
    try:
        st = json.loads((state_dir() / "state.json").read_text())
    except (OSError, ValueError):
        pass
    active = is_active()
    gm = sh("gamemoded", "-s", timeout=3) if have("gamemoded") else ""
    return {
        "active": active,
        "since": st.get("since", 0) if active else 0,
        "gamemode": "active" if "is active" in gm else ("inactive" if gm else "not installed"),
        "governor": cpu_governor(),
        "power": power_profile(),
        "dnd": active and conf["dnd"],
        "overlay": conf["overlay"],
        "mangohud": have("mangohud"),
        "gamescope": have("gamescope"),
    }


# --------------------------------------------------------------------------- tweaks
def _kwrite(file: str, group: str, key: str, value: str | None) -> None:
    tool = "kwriteconfig6" if have("kwriteconfig6") else "kwriteconfig5"
    if not have(tool):
        return
    args = [tool, "--file", file, "--group", group, "--key", key]
    subprocess.run(args + (["--delete"] if value is None else [value]), check=False)


def dnd(on: bool) -> None:
    until = _dt.datetime.now() + _dt.timedelta(hours=DND_HOURS)
    _kwrite("plasmanotifyrc", "DoNotDisturb", "Until", kconfig_datetime(until) if on else None)


def steam_overlay(on: bool) -> None:
    if not have("flatpak") or STEAM not in sh("flatpak", "list", "--app", "--columns=application"):
        return
    if on:
        subprocess.run(["flatpak", "override", "--user", "--env=MANGOHUD=1",
                        "--filesystem=xdg-config/MangoHud:ro", STEAM], check=False)
    else:
        subprocess.run(["flatpak", "override", "--user", "--unset-env=MANGOHUD", STEAM], check=False)


def ensure_steam_mangohud() -> None:
    """Steam flatpak needs the MangoHud Vulkan layer that matches its runtime branch."""
    if not have("flatpak"):
        return
    branch = runtime_branch(sh("flatpak", "info", "--show-runtime", STEAM))
    if not branch or f"{MANGO_LAYER}" in sh("flatpak", "list", "--runtime", "--columns=application,branch"):
        return
    subprocess.run(["flatpak", "install", "--user", "-y", "--noninteractive", "flathub",
                    f"runtime/{MANGO_LAYER}/x86_64/{branch}"], check=False, timeout=600)


def unload_ai() -> None:
    if not have("ollama"):
        return
    for line in sh("ollama", "ps", timeout=5).splitlines()[1:]:
        if line.split():
            subprocess.run(["ollama", "stop", line.split()[0]], check=False, timeout=15)


def _pdeathsig() -> None:
    """Child dies with the hold process, so GameMode can never get stuck on."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except Exception:
        pass


def hold() -> int:
    """The long-lived process behind Gaming Mode. Restores everything on exit."""
    conf = load_conf()
    sd = state_dir()
    (sd / "hold.pid").write_text(str(os.getpid()))
    prev_power = power_profile()
    (sd / "state.json").write_text(json.dumps({"since": time.time(), "prev_power": prev_power, "conf": conf}))
    children: list[subprocess.Popen] = []

    if conf["performance"] and have("gamemoded"):
        children.append(subprocess.Popen(["gamemoded", "-r"], preexec_fn=_pdeathsig,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    if conf["performance"] and have("powerprofilesctl"):
        subprocess.run(["powerprofilesctl", "set", "performance"], check=False)
    if conf["dnd"]:
        dnd(True)
    if conf["overlay"]:
        steam_overlay(True)
    if conf["unload_ai"]:
        unload_ai()
    notify("Gaming Mode ON", "Performance CPU, notifications muted"
           + (", FPS overlay on" if conf["overlay"] else "") + ". GG!")

    stop = {"now": False}

    def _bye(*_):
        stop["now"] = True
    signal.signal(signal.SIGTERM, _bye)
    signal.signal(signal.SIGINT, _bye)
    signal.signal(signal.SIGHUP, _bye)

    if conf["overlay"]:
        try:
            ensure_steam_mangohud()
        except Exception:
            pass
    while not stop["now"]:
        time.sleep(1)

    for c in children:
        c.terminate()
    if conf["performance"] and have("powerprofilesctl") and prev_power and prev_power != "n/a":
        subprocess.run(["powerprofilesctl", "set", prev_power], check=False)
    if conf["dnd"]:
        dnd(False)
    if conf["overlay"]:
        steam_overlay(False)
    for f in ("hold.pid", "state.json"):
        (sd / f).unlink(missing_ok=True)
    notify("Gaming Mode OFF", "Back to normal. Notifications are on again.")
    return 0


# --------------------------------------------------------------------------- public actions
def turn_on() -> bool:
    if is_active():
        return True
    exe = shutil.which("madz-game") or "/usr/local/bin/madz-game"
    subprocess.Popen([sys.executable, exe, "--hold"], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    for _ in range(30):
        if is_active():
            return True
        time.sleep(0.1)
    return is_active()


def turn_off() -> bool:
    pid = hold_pid()
    if not pid:
        return True
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        if not pid_alive(pid):
            return True
        time.sleep(0.1)
    return not pid_alive(pid)


def toggle() -> bool:
    """Returns the new state (True = on)."""
    if is_active():
        turn_off()
        return False
    return turn_on()


def run_game(argv: list[str]) -> int:
    overlay = load_conf()["overlay"] and have("mangohud")
    cmd = run_cmd(argv, have("gamemoderun"), overlay)
    os.execvpe(cmd[0], cmd, run_env(os.environ, overlay))
    return 1  # not reached
