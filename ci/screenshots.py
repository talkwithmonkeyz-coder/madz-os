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


NAMES = {" ": "spc", "-": "minus", ".": "dot", "/": "slash", "*": "shift-8", "!": "shift-1", "=": "equal"}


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
    key("meta_l-l", 8)              # Lock screen (Madz Glass / Breeze greeter)
    shot("21-lock-screen")
    type_text("live")               # live user's password -> UI wakes, wallpaper blurs
    time.sleep(2)
    shot("22-lock-password")
    key("ret", 8)                   # unlock must work
    shot("23-unlocked")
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
    run_app("Discover", "10-app-store", 20)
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
    # Madz Setup (first-login assistant; the live session offers it from Start)
    key("alt-spc", 3)
    type_text("Madz Setup")
    time.sleep(3)
    key("ret", 14)
    for n, page in enumerate(("hello", "profile", "appearance", "wallpaper", "madz-ai", "privacy", "all-set")):
        shot(f"{14 + n}-setup-{page}")
        key("ret", 3)            # Return = Continue
    key("esc", 3)
    # Log out -> SDDM "Madz Glass" login screen, then log back in (keep this last)
    key("alt-spc", 3)
    # Clean Plasma logout (terminate-user kills the session, and SDDM then never brings the greeter back)
    type_text("dbus-send --session --type=method_call --dest=org.kde.Shutdown /Shutdown org.kde.Shutdown.logout")
    time.sleep(3)
    key("ret", 40)
    shot("24-login-screen")
    type_text("live")
    time.sleep(1)
    shot("25-login-password")
    key("ret", 60)                  # logging back in must work
    shot("26-logged-in")
    # Debug aid: SDDM's own log from a text console (tty3 autologins into zsh)
    key("ctrl-alt-f3", 6)
    type_text("clear")
    key("ret", 2)
    type_text("sudo journalctl -b -u sddm -n 45 --no-pager -o cat")
    key("ret", 6)
    shot("27-sddm-log")
    type_text("clear")
    key("ret", 2)
    type_text("sudo tail -n 45 /var/log/sddm.log")
    key("ret", 4)
    shot("28-sddm-log-file")
    type_text("clear")
    key("ret", 2)
    type_text("loginctl list-sessions --no-pager")
    key("ret", 3)
    type_text("sudo cat /etc/sddm.conf /etc/sddm.conf.d/10-madz.conf")
    key("ret", 3)
    shot("29-sddm-conf")
finally:
    vm.terminate()
