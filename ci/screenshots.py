#!/usr/bin/env python3
"""Boot the Madz OS ISO in QEMU and capture screenshots of the main screens.

usage: screenshots.py ISO OUTDIR
Drives the VM through the QEMU monitor (sendkey / screendump); writes PNGs to OUTDIR.
"""
import os
import socket
import subprocess
import sys
import time

from PIL import Image

ISO, OUT = sys.argv[1], sys.argv[2]
MON = "/tmp/qemu-mon.sock"
os.makedirs(OUT, exist_ok=True)

kvm = os.access("/dev/kvm", os.W_OK)
cmd = ["qemu-system-x86_64", "-m", "6144", "-smp", "4", "-cdrom", ISO, "-boot", "d",
       "-vga", "virtio", "-display", "none", "-nic", "user,model=virtio-net-pci",
       "-monitor", f"unix:{MON},server,nowait"]
if kvm:
    cmd += ["-enable-kvm", "-cpu", "host"]
print("KVM:", kvm, flush=True)
vm = subprocess.Popen(cmd)
SLOW = 1 if kvm else 4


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


def shot(name: str) -> None:
    ppm = f"/tmp/{name}.ppm"
    mon(f"screendump {ppm}")
    time.sleep(2)
    Image.open(ppm).save(os.path.join(OUT, f"{name}.png"))
    print("captured", name, flush=True)


def key(k: str, wait: float = 1) -> None:
    mon(f"sendkey {k}")
    time.sleep(wait)


try:
    time.sleep(12 * SLOW)
    shot("01-boot-menu")
    key("ret")
    time.sleep(150 * SLOW)          # live boot -> SDDM autologin -> Plasma
    shot("02-desktop")
    key("meta_l", 4)                # app launcher
    shot("03-app-launcher")
    key("esc", 2)
    key("meta_l-j", 15)             # Jarvis HUD
    shot("04-jarvis-hud")
    key("esc", 3)
    key("meta_l-ret", 12)           # madz AI terminal
    shot("05-madz-ai-terminal")
finally:
    vm.terminate()
