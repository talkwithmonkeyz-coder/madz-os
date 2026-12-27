"""Madz system controls: the small, testable layer under Control Center and desktop widgets.

Every function is best-effort: a missing tool or an unsupported device returns
None / False instead of raising, so the UI can show a disabled state.
Parsers are pure functions (unit-tested in tests/test_controls.py).
"""
from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

CACHE = Path.home() / ".cache" / "madz"
MADZ_CONF = Path.home() / ".config" / "madz" / "madz.conf"
SINK = "@DEFAULT_AUDIO_SINK@"


def sh(*cmd: str, timeout: float = 4) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return 127, ""


def spawn(cmd: str) -> None:
    """Start a command detached from the caller (apps, settings, terminals)."""
    try:
        subprocess.Popen(cmd, shell=True, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def have(tool: str) -> bool:
    return shutil.which(tool) is not None


# ---------------------------------------------------------------- parsers (pure)
def parse_wpctl_volume(out: str) -> tuple[int | None, bool]:
    """'Volume: 0.45 [MUTED]' -> (45, True)."""
    m = re.search(r"Volume:\s*([0-9.]+)", out or "")
    if not m:
        return None, False
    return min(150, round(float(m.group(1)) * 100)), "MUTED" in out


def parse_brightnessctl(out: str) -> int | None:
    """brightnessctl -m: 'intel_backlight,backlight,400,40%,1000' -> 40."""
    for line in (out or "").splitlines():
        parts = line.strip().split(",")
        if len(parts) >= 4 and parts[3].endswith("%"):
            try:
                return int(parts[3][:-1])
            except ValueError:
                pass
    return None


def parse_nmcli_devices(out: str) -> dict:
    """nmcli -t -f TYPE,STATE,CONNECTION device -> {'wifi': name|None, 'wired': name|None}."""
    res = {"wifi": None, "wired": None}
    for line in (out or "").splitlines():
        parts = line.replace("\\:", "\x00").split(":")
        if len(parts) < 3:
            continue
        kind, state, conn = (s.replace("\x00", ":") for s in parts[:3])
        if not state.startswith("connected") or not conn:
            continue
        if kind == "wifi" and not res["wifi"]:
            res["wifi"] = conn
        elif kind == "ethernet" and not res["wired"]:
            res["wired"] = conn
    return res


def parse_vpn_active(out: str) -> bool:
    """nmcli -t -f TYPE connection show --active: any vpn/wireguard line."""
    return any(t.strip() in ("vpn", "wireguard") for t in (out or "").splitlines())


def parse_enabled(out: str) -> bool:
    return (out or "").strip().splitlines()[:1] == ["enabled"]


def parse_bt_powered(out: str) -> bool:
    return bool(re.search(r"^\s*Powered:\s*yes", out or "", re.M))


def parse_playerctl(out: str) -> dict | None:
    """'{{status}}\\t{{artist}}\\t{{title}}' -> dict, None when nothing is playing/paused."""
    line = (out or "").strip().splitlines()[:1]
    if not line:
        return None
    parts = (line[0].split("\t") + ["", "", ""])[:3]
    status, artist, title = (p.strip() for p in parts)
    if status not in ("Playing", "Paused") or not title:
        return None
    return {"playing": status == "Playing", "artist": artist, "title": title}


# --------------------------------------------------------------- network / radios
def network() -> dict:
    """{'wifi_on', 'wifi' (ssid), 'wired' (name), 'vpn', 'airplane'}"""
    _, radio = sh("nmcli", "-t", "-f", "WIFI", "radio")
    _, dev = sh("nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device")
    _, act = sh("nmcli", "-t", "-f", "TYPE", "connection", "show", "--active")
    d = parse_nmcli_devices(dev)
    return {"wifi_on": parse_enabled(radio), "wifi": d["wifi"], "wired": d["wired"],
            "vpn": parse_vpn_active(act), "airplane": airplane_on()}


def set_wifi(on: bool) -> None:
    sh("nmcli", "radio", "wifi", "on" if on else "off")


def bluetooth_on() -> bool:
    return parse_bt_powered(sh("bluetoothctl", "show", timeout=3)[1])


def set_bluetooth(on: bool) -> None:
    sh("bluetoothctl", "power", "on" if on else "off", timeout=6)


def _airplane_flag() -> Path:
    return CACHE / "airplane"


def airplane_on() -> bool:
    return _airplane_flag().exists()


def set_airplane(on: bool) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    if on:
        _airplane_flag().write_text(time.strftime("%F %T"))
        sh("nmcli", "radio", "all", "off")
        set_bluetooth(False)
    else:
        _airplane_flag().unlink(missing_ok=True)
        sh("nmcli", "radio", "all", "on")


# ------------------------------------------------------------------ sound/display
def volume() -> tuple[int | None, bool]:
    return parse_wpctl_volume(sh("wpctl", "get-volume", SINK)[1])


def set_volume(pct: int) -> None:
    pct = max(0, min(100, int(pct)))
    sh("wpctl", "set-volume", SINK, f"{pct / 100:.2f}")
    if pct > 0:
        sh("wpctl", "set-mute", SINK, "0")


def toggle_mute() -> None:
    sh("wpctl", "set-mute", SINK, "toggle")


_BC = ("org.kde.Solid.PowerManagement", "/org/kde/Solid/PowerManagement/Actions/BrightnessControl",
       "org.kde.Solid.PowerManagement.Actions.BrightnessControl")


def brightness() -> int | None:
    rc, out = sh("brightnessctl", "-m", "info")
    if rc == 0 and parse_brightnessctl(out) is not None:
        return parse_brightnessctl(out)
    rc1, cur = sh("qdbus6", *_BC[:2], f"{_BC[2]}.brightness")
    rc2, mx = sh("qdbus6", *_BC[:2], f"{_BC[2]}.brightnessMax")
    try:
        if rc1 == 0 and rc2 == 0 and int(mx) > 0:
            return round(100 * int(cur) / int(mx))
    except ValueError:
        pass
    return None


def set_brightness(pct: int) -> None:
    pct = max(1, min(100, int(pct)))
    rc, _ = sh("brightnessctl", "set", f"{pct}%")
    if rc != 0:
        rc2, mx = sh("qdbus6", *_BC[:2], f"{_BC[2]}.brightnessMax")
        if rc2 == 0 and mx.strip().isdigit():
            sh("qdbus6", *_BC[:2], f"{_BC[2]}.setBrightness", str(int(mx) * pct // 100))


# ------------------------------------------------------------------- media
def media() -> dict | None:
    return parse_playerctl(sh("playerctl", "metadata", "--format",
                              "{{status}}\t{{artist}}\t{{title}}", timeout=2)[1])


def media_cmd(action: str) -> None:
    if action in ("play-pause", "next", "previous"):
        sh("playerctl", action, timeout=3)


# ------------------------------------------------- focus, night light, appearance
def _kread(file: str, group: str, key: str) -> str:
    return sh("kreadconfig6", "--file", file, "--group", group, "--key", key)[1].strip()


def focus_on() -> bool:
    """Plasma Do Not Disturb: [DoNotDisturb] Until in plasmanotifyrc (KConfig datetime list)."""
    until = _kread("plasmanotifyrc", "DoNotDisturb", "Until")
    try:
        y, mo, d, h, mi, s = (int(x) for x in until.split(","))
        return time.mktime((y, mo, d, h, mi, s, 0, 0, -1)) > time.time()
    except ValueError:
        return False


def set_focus(on: bool) -> None:
    base = ["kwriteconfig6", "--notify", "--file", "plasmanotifyrc", "--group", "DoNotDisturb", "--key", "Until"]
    if on:
        sh(*base, "2099,12,31,23,59,0")
    else:
        sh(*base, "--delete")


def night_light_on() -> bool:
    return _kread("kwinrc", "NightColor", "Active").lower() == "true"


def set_night_light(on: bool) -> None:
    sh("kwriteconfig6", "--notify", "--file", "kwinrc", "--group", "NightColor", "--key", "Active",
       "true" if on else "false")
    sh("qdbus6", "org.kde.KWin", "/KWin", "reconfigure")


def dark_mode_on() -> bool:
    cp = configparser.ConfigParser()
    cp.read(MADZ_CONF)
    mode = cp.get("desktop", "appearance", fallback="dark")
    if mode == "auto":
        return not 7 <= time.localtime().tm_hour < 19
    return mode != "light"


def set_dark_mode(on: bool) -> None:
    sh("madz-appearance", "dark" if on else "light", timeout=40)


def theme_name() -> str:
    """Active design language: 'silk' (default), 'knight' (Madz Knight) or 'swing' (Madz Swing)."""
    cp = configparser.ConfigParser()
    cp.read(MADZ_CONF)
    t = cp.get("desktop", "theme", fallback="silk").lower()
    return t if t in ("silk", "knight", "swing") else "silk"


def set_theme(name: str) -> None:
    sh("madz-appearance", name if name in ("knight", "swing") else "silk", timeout=60)


# -------------------------------------------------------------- system vitals
_last_cpu: list[int] = []


def cpu_percent() -> int:
    """Non-blocking: compares with the previous call (first call samples 100 ms)."""
    def snap():
        with open("/proc/stat") as f:
            p = [int(x) for x in f.readline().split()[1:]]
        return sum(p), p[3] + p[4]
    global _last_cpu
    if not _last_cpu:
        _last_cpu = list(snap())
        time.sleep(0.1)
    t, i = snap()
    dt, di = t - _last_cpu[0], i - _last_cpu[1]
    _last_cpu = [t, i]
    return 0 if dt <= 0 else max(0, min(100, round(100 * (1 - di / dt))))


def mem_percent() -> tuple[int, float]:
    m = {}
    with open("/proc/meminfo") as f:
        for ln in f:
            k, v = ln.split(":", 1)
            m[k] = int(v.split()[0])
    total = m["MemTotal"]
    avail = m.get("MemAvailable", m["MemFree"])
    return round(100 * (total - avail) / total), total / 1024 / 1024


def disk_percent(path: str = "/") -> tuple[int, float]:
    s = os.statvfs(path)
    total = s.f_blocks * s.f_frsize
    used = (s.f_blocks - s.f_bfree) * s.f_frsize
    return (round(100 * used / total) if total else 0), total / 1024 ** 3


def battery() -> tuple[int, bool] | None:
    for b in sorted(Path("/sys/class/power_supply").glob("BAT*")):
        try:
            cap = int((b / "capacity").read_text().strip())
            charging = (b / "status").read_text().strip() in ("Charging", "Full")
            return cap, charging
        except (OSError, ValueError):
            continue
    return None


def cpu_temp() -> int | None:
    best = None
    for z in Path("/sys/class/thermal").glob("thermal_zone*"):
        try:
            t = int((z / "temp").read_text()) // 1000
            kind = (z / "type").read_text().strip()
        except (OSError, ValueError):
            continue
        if 0 < t < 120 and (best is None or kind.startswith(("x86_pkg", "cpu", "k10temp", "acpitz"))):
            best = t
    return best


_last_net: list[float] = []


def net_down_kb() -> int:
    """Download speed in KB/s since the previous call (0 on the first one)."""
    global _last_net
    total = 0
    try:
        for ln in Path("/proc/net/dev").read_text().splitlines()[2:]:
            name, rest = ln.split(":", 1)
            if name.strip().startswith(("en", "eth", "wl", "ww", "usb")):   # real links, not lo/docker/vpn
                total += int(rest.split()[0])
    except (OSError, ValueError, IndexError):
        return 0
    now, prev = time.monotonic(), _last_net
    _last_net = [now, total]
    if not prev or now <= prev[0] or total < prev[1]:
        return 0
    return round((total - prev[1]) / 1024 / (now - prev[0]))


def uptime_text() -> str:
    try:
        sec = int(float(open("/proc/uptime").read().split()[0]))
    except (OSError, ValueError):
        return ""
    h, m = divmod(sec // 60, 60)
    return f"up {h}h {m:02d}m" if h else f"up {m}m"


# ------------------------------------------------------------------- weather
CLEAR = {113}
PARTLY = {116}
CLOUDY = {119, 122}
FOG = {143, 248, 260}
THUNDER = {200, 386, 389, 392, 395}
SNOW = {179, 182, 185, 227, 230, 317, 320, 323, 326, 329, 332, 335, 338, 350, 362, 365, 368, 371, 374, 377}


def weather_kind(code: int, night: bool = False) -> str:
    if code in CLEAR:
        return "moon" if night else "sun"
    if code in PARTLY:
        return "partly-night" if night else "partly"
    if code in CLOUDY:
        return "cloud"
    if code in FOG:
        return "fog"
    if code in THUNDER:
        return "thunder"
    if code in SNOW:
        return "snow"
    return "rain"


def parse_wttr(j: dict, now_hour: int | None = None) -> dict:
    """wttr.in ?format=j1 JSON -> compact dict the widget draws."""
    now_hour = time.localtime().tm_hour if now_hour is None else now_hour
    cur = j["current_condition"][0]
    day = j["weather"][0]
    area = (j.get("nearest_area") or [{}])[0]
    place = ((area.get("areaName") or [{}])[0].get("value") or "").strip()
    night = not 6 <= now_hour < 19
    hours = []
    for d_i, d in enumerate(j["weather"][:2]):
        for h in d.get("hourly", []):
            hh = int(h["time"]) // 100
            if d_i == 0 and hh <= now_hour:
                continue
            hours.append({"label": f"{hh:02d}:00",
                          "kind": weather_kind(int(h["weatherCode"]), not 6 <= hh < 19),
                          "temp": int(h["tempC"])})
    return {
        "place": place or "Your location",
        "temp": int(cur["temp_C"]),
        "feels": int(cur.get("FeelsLikeC", cur["temp_C"])),
        "desc": (cur.get("weatherDesc") or [{}])[0].get("value", "").strip(),
        "kind": weather_kind(int(cur["weatherCode"]), night),
        "hi": int(day["maxtempC"]),
        "lo": int(day["mintempC"]),
        "hours": hours[:5],
        "updated": time.time(),
    }


def weather_allowed() -> bool:
    cp = configparser.ConfigParser()
    cp.read(MADZ_CONF)
    return cp.get("privacy", "weather", fallback="yes").lower() not in ("no", "off", "false", "0")


def weather(max_age: int = 1800) -> dict | None:
    """Cached for 30 min in ~/.cache/madz/weather.json; stale cache is used when offline."""
    cache = CACHE / "weather.json"
    old = None
    try:
        old = json.loads(cache.read_text())
        if time.time() - old.get("updated", 0) < max_age:
            return old
    except (OSError, ValueError):
        pass
    if not weather_allowed():
        return None
    try:
        req = urllib.request.Request("https://wttr.in/?format=j1", headers={"User-Agent": "curl/8"})
        data = parse_wttr(json.loads(urllib.request.urlopen(req, timeout=8).read().decode()))
        CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(data))
        return data
    except Exception:
        return old
