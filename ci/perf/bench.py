#!/usr/bin/env python3
"""Boot a Madz OS ISO in a LOW-END VM and benchmark it.

usage: bench.py ISO OUTDIR [--mem 4096] [--cpus 2]

The VM gets 4 GB RAM, 2 CPUs and a plain virtio GPU with NO 3D acceleration
(the desktop renders in software, like an old/weak graphics card). After the
live session logs in, KRunner runs ci/perf/guest_bench.py inside the VM; it
posts its numbers back to the small HTTP server here (QEMU user networking
reaches the host as 10.0.2.2). Writes OUTDIR/result.json + screenshots.
"""
import argparse
import http.server
import os
import shutil
import socket
import subprocess
import sys
import threading
import time

from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("iso")
ap.add_argument("out")
ap.add_argument("--mem", default="4096")
ap.add_argument("--cpus", default="2")
ap.add_argument("--sweep", default="")
ap.add_argument("--guest", default="", help="guest script to serve (default: guest_bench.py next to this file)")
ap.add_argument("--minutes", type=int, default=0, help="how long to wait for the guest result")
ap.add_argument("--boot-entry", type=int, default=0, help="down-presses at the boot menu before Enter (0 = default/newest kernel)")
ap.add_argument("--guest-env", default="", help="prepended to the guest command, e.g. MADZ_HEALTH_QUICK=1")
ap.add_argument("--uefi", action="store_true", help="boot via OVMF/UEFI so the GRUB menu (with per-kernel entries) is used")
args = ap.parse_args()
OUT = args.out
os.makedirs(OUT, exist_ok=True)
MON = "/tmp/bench-mon.sock"
GUEST = open(args.guest or os.path.join(os.path.dirname(os.path.abspath(__file__)), "guest_bench.py"), "rb").read()
SWEEP = open(args.sweep, "rb").read() if args.sweep else b"[]"
state = {"hello": False, "result": None, "marks": []}


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/g"):
            state["hello"] = True
            self.send_response(200)
            self.end_headers()
            self.wfile.write(GUEST)
        elif self.path.startswith("/sweep"):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(SWEEP)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/result":
            state["result"] = body
        elif self.path == "/partial":
            open(os.path.join(OUT, "partial.json"), "wb").write(body)
        elif self.path.startswith("/mark"):
            state["marks"].append(self.path.split("=", 1)[-1])
        elif self.path == "/log":
            print("guest:", body.decode(errors="replace"), flush=True)
        self.send_response(200)
        self.end_headers()


srv = http.server.ThreadingHTTPServer(("0.0.0.0", 8080), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

kvm = os.access("/dev/kvm", os.W_OK)
cmd = ["qemu-system-x86_64", "-m", args.mem, "-smp", args.cpus, "-cdrom", args.iso, "-boot", "d",
       "-vga", "virtio", "-display", "none", "-nic", "user,model=virtio-net-pci",
       "-monitor", f"unix:{MON},server,nowait"]
if args.uefi:
    # Boot through OVMF so GRUB (which has per-kernel entries) runs instead of isolinux.
    code = next((p for p in ["/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_CODE.fd",
                             "/usr/share/ovmf/OVMF.fd"] if os.path.exists(p)), None)
    varsrc = next((p for p in ["/usr/share/OVMF/OVMF_VARS_4M.fd", "/usr/share/OVMF/OVMF_VARS.fd"]
                   if os.path.exists(p)), None)
    if not code:
        sys.exit("OVMF firmware not found; install the ovmf package")
    if varsrc:
        vfd = "/tmp/ovmf_vars.fd"
        shutil.copy(varsrc, vfd)
        cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                "-drive", f"if=pflash,format=raw,file={vfd}"]
    else:
        cmd += ["-bios", code]
if kvm:
    cmd += ["-enable-kvm", "-cpu", "host"]
print("KVM:", kvm, " ".join(cmd), flush=True)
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
    time.sleep(0.4)
    s.close()


def shot(name: str) -> None:
    ppm = f"/tmp/{name}.ppm"
    mon(f"screendump {ppm}")
    time.sleep(2)
    try:
        Image.open(ppm).save(os.path.join(OUT, f"{name}.png"))
        print("captured", name, flush=True)
    except OSError as e:
        print("screendump failed", name, e, flush=True)


def key(k: str, wait: float = 1) -> None:
    mon(f"sendkey {k}")
    time.sleep(wait)


NAMES = {" ": "spc", "-": "minus", ".": "dot", "/": "slash", ":": "shift-semicolon", "|": "shift-backslash",
         ">": "shift-dot", "&": "shift-7", '"': "shift-apostrophe", "=": "equal", "_": "shift-minus"}


def type_text(text: str) -> None:
    for ch in text:
        k = NAMES.get(ch)
        if k is None:
            k = f"shift-{ch.lower()}" if ch.isupper() else ch
        key(k, 0.12)


def start_guest() -> None:
    key("alt-spc", 3)
    env = (args.guest_env + " ") if args.guest_env else ""
    type_text(env + 'sh -c "curl -s 10.0.2.2:8080/g | python3 - >/tmp/madz-bench.log 2>&1"')
    time.sleep(3)
    key("ret", 2)


t_boot = time.monotonic()
try:
    if args.uefi:
        # OVMF POSTs, then GRUB shows a short-timeout menu. Tap "up" a few times
        # (stays on entry 0, no wrap) to catch and cancel the countdown, then navigate.
        for _ in range(6):
            key("up", 2)
        for _ in range(args.boot_entry):
            key("down", 1)
        key("ret")
    else:
        time.sleep(12 * SLOW)
        for _ in range(args.boot_entry):  # pick a non-default boot entry (e.g. the 6.12 fallback kernel)
            key("down", 1)
        key("ret")                   # boot menu -> live
    time.sleep(150 * SLOW)           # kernel -> SDDM autologin -> Plasma settles
    key("esc", 2)                    # close a first-login popup if any
    shot("01-desktop")
    for attempt in range(3):
        start_guest()
        for _ in range(40):
            if state["hello"]:
                break
            time.sleep(1)
        if state["hello"]:
            break
        print("guest did not fetch the bench, retrying", flush=True)
        key("esc", 2)
    if not state["hello"]:
        shot("99-no-start")
        sys.exit("bench never started in the guest")
    seen = set()
    minutes = args.minutes or (60 if args.sweep else 15)
    deadline = time.monotonic() + minutes * 60
    while state["result"] is None and time.monotonic() < deadline:
        for m in state["marks"]:
            if m not in seen:
                seen.add(m)
                shot(f"02-{m}")
        time.sleep(2)
    shot("03-end")
    if state["result"] is None:
        sys.exit(f"no result from guest within {minutes} min")
    open(os.path.join(OUT, "result.json"), "wb").write(state["result"])
    print("result saved", flush=True)
finally:
    vm.terminate()
    srv.shutdown()
