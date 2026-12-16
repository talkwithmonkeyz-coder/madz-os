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


NAMES = {" ": "spc", "-": "minus", ".": "dot", "/": "slash"}


def type_text(text: str) -> None:
    for ch in text:
        k = NAMES.get(ch, ch.lower())
        key(f"shift-{k}" if ch.isupper() else k, 0.15)


def run_app(query: str, name: str, wait: float = 15) -> None:
    """Open KRunner (Alt+Space), launch an app by name, screenshot it, close it."""
    key("alt-spc", 3)
    type_text(query)
    time.sleep(3)
    key("ret", wait)
    shot(name)
    key("ctrl-q", 3)


try:
    time.sleep(12 * SLOW)
    shot("01-boot-menu")
    key("ret")
    time.sleep(18 * SLOW)           # kernel + initramfs up -> Plymouth boot splash
    shot("01b-boot-splash")
    time.sleep(14 * SLOW)
    shot("01c-boot-splash")
    time.sleep(118 * SLOW)          # live boot -> SDDM autologin -> Plasma
    shot("02-desktop")
    key("esc", 2)                   # close the first-login welcome tour so windows are visible
    shot("20-desktop-widgets")      # macOS-style desktop widgets (autostart)
    key("meta_l-a", 5)              # Control Center via its shortcut (Meta+A)
    shot("21-control-center")
    key("esc", 2)
    key("alt-spc", 3)               # ...and via the command the top-bar icon runs
    type_text("madz-control")
    time.sleep(3)
    key("ret", 6)
    shot("22-control-center-krunner")
    key("esc", 2)
    key("meta_l-l", 8)              # Lock screen (Madz Glass / Breeze greeter)
    shot("14-lock-screen")
    type_text("live")               # live user's password -> UI wakes, wallpaper blurs
    time.sleep(2)
    shot("15-lock-password")
    key("ret", 8)                   # unlock must work
    shot("16-unlocked")
    key("meta_l", 4)                # Start menu
    shot("03-start-menu")
    key("esc", 2)
    key("meta_l-e", 8)              # File Explorer (Dolphin)
    shot("06-file-manager")
    key("ctrl-q", 3)
    key("ctrl-shift-esc", 25)       # Task Manager (System Monitor)
    shot("07-task-manager")
    key("ctrl-q", 3)
    run_app("LibreOffice Writer", "08-office", 25)
    run_app("KCalc", "09-calculator", 8)
    run_app("Madz Store", "10-app-store", 20)   # Discover is rebranded; "Discover" also matches netdiscover
    key("meta_l", 4)                # Start menu search for the security toolkit
    type_text("security")
    time.sleep(3)
    shot("11-security-tools")
    key("esc", 2)
    run_app("Madz Security Console", "12-security-console", 16)
    run_app("Wireshark", "13-wireshark", 20)
    run_app("Madz Browser", "14-browser-gtk", 25)   # GTK app: WhiteSur-Dark GTK theme
    run_app("Disks", "15-disks-gtk", 12)
    key("alt-spc", 3)               # "Hey Madz, open downloads folder" (simulated voice turn)
    type_text("madz-wake --simulate open downloads folder")
    key("ret", 10)
    shot("14-hey-madz-voice")
    key("ctrl-q", 3)
    key("meta_l-j", 15)             # Jarvis HUD
    shot("04-jarvis-hud")
    key("esc", 3)
    key("meta_l-ret", 12)           # madz AI terminal
    shot("05-madz-ai-terminal")
    key("ctrl-q", 3)
    # ---- feature tour (every Madz app from the open PRs) ----
    def cmd(command: str, name: str, wait: float = 12, close: str = "esc") -> None:
        """Run a command through KRunner, screenshot, then close the window."""
        key("alt-spc", 3)
        type_text(command)
        time.sleep(3)
        key("ret", wait)
        shot(name)
        if close:
            key(close, 3)

    key("meta_l-spc", 5)            # Spotlight 2.0
    type_text("12*7")
    time.sleep(3)
    shot("30-spotlight-math")
    key("ctrl-a", 1)
    type_text("downloads")
    time.sleep(4)
    shot("31-spotlight-files")
    key("esc", 2)
    cmd("madz-hub", "32-hub", 12)
    cmd("madz-update-center", "33-madz-update", 15)
    cmd("madz-captions toggle", "34-live-captions", 15, close="")
    cmd("madz-captions toggle", "34b-captions-off", 5, close="")
    cmd("madz-vision", "35-madz-vision", 15)
    cmd("madz-phone", "36-phone-link", 15)
    cmd("madz-game on", "37-gaming-on", 10, close="")
    cmd("madz-game off", "37b-gaming-off", 8, close="")
    cmd("madz-faceunlock", "38-face-unlock", 15)
    cmd("madz-widgets --toggle", "39-widgets-toggle", 6, close="")
    cmd("madz-widgets --toggle", "39b-widgets-back", 6, close="")
    key("alt-spc", 3)               # log out -> SDDM "Madz Glass" login screen
    type_text("loginctl terminate-user madz")
    time.sleep(3)
    key("ret", 30)
    shot("17-login-screen")
    type_text("live")
    time.sleep(1)
    shot("18-login-password")
    key("ret", 60)                  # logging back in must work
    shot("19-logged-in")
    # Madz Setup (first-login assistant; the live session offers it from Start)
    key("alt-spc", 3)
    type_text("Madz Setup")
    time.sleep(3)
    key("ret", 14)
    for n, page in enumerate(("hello", "profile", "appearance", "wallpaper", "madz-ai", "privacy", "all-set")):
        shot(f"{14 + n}-setup-{page}")
        key("ret", 3)            # Return = Continue
finally:
    vm.terminate()
