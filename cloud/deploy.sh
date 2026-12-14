#!/bin/bash
# One command to run Madz OS in the browser on a fresh Debian/Ubuntu server.
#
#   sudo ./deploy.sh                      # uses ./data/madz-os.iso (put it there), or set MADZ_ISO
#   sudo MADZ_ISO=https://.../madz-os.iso ./deploy.sh   # download the ISO from a URL
#
# After it finishes, open:  http://<this-server-ip>:8080/vnc.html
set -euo pipefail
cd "$(dirname "$0")"

[ "$(id -u)" = "0" ] || { echo "Run with sudo."; exit 1; }

# 1) Docker
if ! command -v docker >/dev/null; then
  echo "== Installing Docker"
  curl -fsSL https://get.docker.com | sh
fi

mkdir -p data

# 2) ISO
ISO_SRC="${MADZ_ISO:-}"
if [ -n "$ISO_SRC" ] && [ ! -f "data/madz-os.iso" ]; then
  case "$ISO_SRC" in
    http*://*) echo "== Downloading ISO"; curl -fL "$ISO_SRC" -o data/madz-os.iso ;;
    *) cp "$ISO_SRC" data/madz-os.iso ;;
  esac
fi
[ -f "data/madz-os.iso" ] || { echo "Put the ISO at cloud/data/madz-os.iso (or set MADZ_ISO=<url|path>) and re-run."; exit 1; }

# 3) Password (once, saved to .env)
if [ ! -f .env ]; then
  pw="$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 16)"
  { echo "MADZ_PASSWORD=$pw"; echo "MADZ_WEB_PORT=8080"; echo "MADZ_RAM_MB=4096"; echo "MADZ_CPUS=2"; echo "MADZ_DISK_GB=20"; } > .env
  echo "== Generated screen password (saved in cloud/.env): $pw"
fi

# 4) KVM acceleration if available
COMPOSE=(docker compose -f docker-compose.yml)
if [ -e /dev/kvm ]; then echo "== KVM detected: full speed"; COMPOSE+=(-f docker-compose.kvm.yml)
else echo "== No /dev/kvm: will run emulated (SLOW). Use a server with nested virtualization for real speed."; fi

# 5) Build + run
"${COMPOSE[@]}" up -d --build

ip=$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}')
pw=$(grep '^MADZ_PASSWORD=' .env | cut -d= -f2)
echo
echo "================  Madz OS is live  ================"
echo "  URL:      http://${ip}:8080/vnc.html"
echo "  Password: ${pw}"
echo "  First run: boots the live ISO. Open 'Install Madz OS' to install onto the"
echo "  server's virtual disk - then every reboot keeps your apps, files & settings."
echo "  Tip: put it behind a domain + HTTPS (Caddy/nginx) for a clean https:// link."
echo "=================================================="
