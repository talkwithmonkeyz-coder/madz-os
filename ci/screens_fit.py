#!/usr/bin/env python3
"""Boot the Madz OS ISO on one screen size and capture the desktop, widgets, Control Center and apps.

usage: screens_fit.py ISO OUTDIR WIDTHxHEIGHT [WIDTHxHEIGHT-to-switch-to]
The optional second size is switched to while the desktop runs (like plugging in a monitor):
widgets and dock must follow by themselves.
"""
import os
import socket
import subprocess
import sys
import time

from PIL import Image

ISO, OUT, SIZE = sys.argv[1:4]
SWITCH = sys.argv[4] if len(sys.argv) > 4 else ""
W, H = SIZE.split("x")
MON = f"/tmp/qemu-{SIZE}.sock"
os.makedirs(OUT, exist_ok=True)
vm = subprocess.Popen(["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-m", "4096", "-smp", "2",
                       "-cdrom", ISO, "-boot", "d", "-vga", "none",
                       "-device", f"virtio-vga,edid=on,xres={W},yres={H}", "-display", "none",
                       "-nic", "user,model=virtio-net-pci", "-monitor", f"unix:{MON},server,nowait"])
KEYS = {" ": "spc", "-": "minus", ".": "dot", "/": "slash", "@": "shift-2", "=": "equal"}


def mon(command: str) -> None:
    for _ in range(30):
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(MON)
            break
        except OSError:
            time.sleep(1)
    s.recv(4096)
    s.sendall((command + "\n").encode())
    time.sleep(0.5)
    s.close()


def key(k: str, wait: float = 1) -> None:
    mon(f"sendkey {k}")
    time.sleep(wait)


def shot(name: str) -> None:
    ppm = f"/tmp/{SIZE}-{name}.ppm"
    mon(f"screendump {ppm}")
    time.sleep(2)
    im = Image.open(ppm)
    im.save(os.path.join(OUT, f"{SIZE}-{name}.png"))
    print("captured", name, im.size, flush=True)


def run(command: str, wait: float) -> None:
    key("alt-spc", 3)
    for ch in command:
        key(KEYS.get(ch, ch), 0.15)
    time.sleep(3)
    key("ret", wait)


try:
    time.sleep(12)
    key("ret")
    time.sleep(170)
    key("esc", 3)
    shot("1-desktop")
    run("madz-control", 6)
    shot("2-control-center")
    key("esc", 2)
    run("madz-hub", 8)
    shot("3-hub")
    key("esc", 3)
    run("madz-easy", 9)
    shot("4-easy")
    key("ctrl-q", 2)
    key("alt-f4", 3)
    run("madz-widgets --reload", 6)
    shot("5-widgets-reloaded")
    if SWITCH:
        run(f"kscreen-doctor output.1.mode.{SWITCH}@60", 12)
        shot(f"6-switched-to-{SWITCH}")
finally:
    vm.kill()
