"""Madz Phone Link backend: a thin, Qt-free wrapper around KDE Connect.

KDE Connect (the `kdeconnect` package, daemon `kdeconnectd`) does the real work:
encrypted LAN discovery and pairing, notifications mirroring, SMS, file sharing,
clipboard sync, find-my-phone. This module talks to it through `kdeconnect-cli`
and the session D-Bus (busctl), so both the GUI (phone_gui.py) and the
`madz-phone` CLI / Madz AI can drive it.
"""
from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass

SERVICE = "org.kde.kdeconnect"
DEV_IFACE = "org.kde.kdeconnect.device"
APP_URL = "https://kdeconnect.kde.org/download.html"   # Play Store, F-Droid and App Store links
PORTS = "1714-1764"                                   # KDE Connect's TCP+UDP range (firewall opened by hook 0200)

_LINE = re.compile(r"^- (?P<name>.*): (?P<id>[A-Za-z0-9_{}-]+)(?: \((?P<status>[^)]*)\))?\s*$")


@dataclass
class Device:
    id: str
    name: str
    paired: bool
    reachable: bool

    @property
    def status(self) -> str:
        if self.paired and self.reachable:
            return "Connected"
        if self.paired:
            return "Paired · offline"
        return "Ready to pair" if self.reachable else "Not reachable"


def available() -> bool:
    return shutil.which("kdeconnect-cli") is not None


def _run(cmd: list[str], timeout: int = 15) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except FileNotFoundError:
        return 127, f"{cmd[0]} not installed"
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def kdc(*args: str, timeout: int = 15) -> tuple[int, str]:
    return _run(["kdeconnect-cli", *args], timeout)


def parse_devices(text: str) -> list[Device]:
    """Parse `kdeconnect-cli -l` output: "- Pixel 8: 0a1b2c (paired and reachable)"."""
    devs = []
    for line in text.splitlines():
        m = _LINE.match(line.strip())
        if not m:
            continue
        st = (m.group("status") or "").lower()
        devs.append(Device(m.group("id"), m.group("name"), "paired" in st, "reachable" in st))
    # paired+reachable first, then paired, then new phones
    devs.sort(key=lambda d: (not (d.paired and d.reachable), not d.paired, d.name.lower()))
    return devs


def devices(refresh: bool = False) -> list[Device]:
    if refresh:
        kdc("--refresh", timeout=8)
    _, out = kdc("-l", timeout=12)
    return parse_devices(out)


def default_device() -> Device | None:
    for d in devices():
        if d.paired:
            return d
    return None


# ---- D-Bus helpers (busctl ships with systemd, so it is always there) ----
def _busctl(*args: str) -> tuple[int, str]:
    return _run(["busctl", "--user", *args], timeout=8)


def _dev_path(dev: str, plugin: str = "") -> str:
    return f"/modules/kdeconnect/devices/{dev}" + (f"/{plugin}" if plugin else "")


def _value(out: str) -> str:
    """busctl prints `i 87`, `b true` or `s "text"` -> 87 / true / text."""
    parts = out.split(" ", 1)
    return parts[1].strip().strip('"') if len(parts) == 2 else ""


def battery(dev: str) -> tuple[int | None, bool]:
    rc, out = _busctl("get-property", SERVICE, _dev_path(dev, "battery"), f"{DEV_IFACE}.battery", "charge")
    if rc != 0:
        return None, False
    try:
        charge = int(_value(out))
    except ValueError:
        return None, False
    rc, out = _busctl("get-property", SERVICE, _dev_path(dev, "battery"), f"{DEV_IFACE}.battery", "isCharging")
    return (charge if charge >= 0 else None), (rc == 0 and _value(out) == "true")


def verification_key(dev: str) -> str:
    rc, out = _busctl("call", SERVICE, _dev_path(dev), DEV_IFACE, "verificationKey")
    return _value(out) if rc == 0 else ""


def pair_requested_by_phone(dev: str) -> bool:
    rc, out = _busctl("get-property", SERVICE, _dev_path(dev), DEV_IFACE, "isPairRequestedByPeer")
    return rc == 0 and _value(out) == "true"


def accept_pairing(dev: str) -> str:
    rc, out = _busctl("call", SERVICE, _dev_path(dev), DEV_IFACE, "acceptPairing")
    return "Paired" if rc == 0 else out


# ---- actions ----
def pair(dev: str) -> str:
    if pair_requested_by_phone(dev):
        return accept_pairing(dev)
    rc, out = kdc("-d", dev, "--pair")
    return "Pair request sent. Tap Accept on your phone." if rc == 0 else out


def unpair(dev: str) -> str:
    return kdc("-d", dev, "--unpair")[1] or "Unpaired"


def ring(dev: str) -> str:
    rc, out = kdc("-d", dev, "--ring")
    return "Ringing your phone…" if rc == 0 else out


def ping(dev: str, msg: str = "Hello from Madz OS 👋") -> str:
    rc, out = kdc("-d", dev, "--ping-msg", msg)
    return "Ping sent" if rc == 0 else out


def send_files(dev: str, paths: list[str]) -> str:
    paths = [os.path.abspath(p) for p in paths if p]
    if not paths:
        return "No files"
    rc, out = kdc("-d", dev, "--share", *paths, timeout=30)
    n = len(paths)
    return f"Sending {n} file{'s' if n > 1 else ''} to your phone…" if rc == 0 else out


def send_text(dev: str, text: str) -> str:
    rc, out = kdc("-d", dev, "--share-text", text)
    return "Text sent to your phone" if rc == 0 else out


def send_clipboard(dev: str) -> str:
    rc, out = kdc("-d", dev, "--send-clipboard")
    return "Clipboard sent to your phone" if rc == 0 else out


def send_sms(dev: str, number: str, text: str) -> str:
    number = re.sub(r"[^\d+]", "", number)
    if not number or not text.strip():
        return "Need a phone number and a message"
    rc, out = kdc("-d", dev, "--send-sms", text, "--destination", number)
    return f"SMS sent to {number}" if rc == 0 else out


def notifications(dev: str) -> list[str]:
    rc, out = kdc("-d", dev, "--list-notifications")
    if rc != 0:
        return []
    return [line[2:] for line in out.splitlines() if line.startswith("- ")]


def browse_url(dev: str) -> str:
    return f"kdeconnect://{dev}/"


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def qr_png(text: str, size: int = 8) -> bytes:
    """QR code as PNG bytes via qrencode (in the ISO). Empty when unavailable."""
    try:
        return subprocess.run(["qrencode", "-t", "PNG", "-s", str(size), "-m", "2", "-o", "-", text],
                              capture_output=True, timeout=10).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return b""
