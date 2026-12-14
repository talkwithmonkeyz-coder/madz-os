#!/bin/bash
# Boot Madz OS in QEMU and stream it to the browser through noVNC.
set -euo pipefail

DATA=/data
ISO="${MADZ_ISO:-$DATA/madz-os.iso}"
DISK="$DATA/madz-os-disk.qcow2"
RAM_MB="${MADZ_RAM_MB:-4096}"
CPUS="${MADZ_CPUS:-2}"
DISK_GB="${MADZ_DISK_GB:-20}"
WEB_PORT="${MADZ_WEB_PORT:-8080}"
VNC_PASSWORD="${MADZ_PASSWORD:-}"

[ -f "$ISO" ] || { echo "ISO not found at $ISO. Put madz-os.iso in the /data volume or set MADZ_ISO."; exit 1; }

# Persistent disk: first run boots the ISO; install Madz OS onto this disk once and
# every later run boots your real, saved system (apps, files, settings all persist).
[ -f "$DISK" ] || qemu-img create -f qcow2 "$DISK" "${DISK_GB}G"

# Use hardware acceleration when the host exposes /dev/kvm (fast); otherwise emulate (slow).
ACCEL=(-accel tcg)
if [ -e /dev/kvm ] && [ -r /dev/kvm ] && [ -w /dev/kvm ]; then
  ACCEL=(-enable-kvm -cpu host)
  echo "KVM: on (full speed)"
else
  echo "KVM: OFF - emulation is slow. Run on a host that exposes /dev/kvm for real performance."
fi

# VNC on localhost; noVNC/websockify bridges it to the web port.
VNC_ARGS="127.0.0.1:0"
PW_OBJ=()
if [ -n "$VNC_PASSWORD" ]; then
  PW_OBJ=(-object "secret,id=vncpw,data=${VNC_PASSWORD}")
  VNC_ARGS="127.0.0.1:0,password-secret=vncpw"
else
  echo "WARNING: MADZ_PASSWORD is empty - the screen is open to anyone who reaches the port."
fi

echo "Starting Madz OS... open http://<server>:${WEB_PORT}/vnc.html"
qemu-system-x86_64 \
  "${ACCEL[@]}" \
  -m "$RAM_MB" -smp "$CPUS" \
  -drive file="$DISK",if=virtio,format=qcow2 \
  -cdrom "$ISO" \
  -boot order=cd,menu=on \
  -device virtio-net,netdev=n0 -netdev user,id=n0 \
  -device virtio-vga -display none \
  "${PW_OBJ[@]}" -vnc "$VNC_ARGS" \
  -usbdevice tablet \
  -daemonize

exec websockify --web /usr/share/novnc "0.0.0.0:${WEB_PORT}" 127.0.0.1:5900
