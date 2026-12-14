# Madz OS in the browser (cloud stream)

Run the **complete** Madz OS on a server and use it from any browser via a URL —
no USB, no install on your own device. The OS runs in QEMU/KVM on the server and
its screen is streamed to the browser with noVNC. The local AI, security tools and
every app work, at real speed (on a KVM host).

```
browser  ──►  http://server:8080/vnc.html  ──►  noVNC/websockify  ──►  QEMU (Madz OS)
```

## What you need
- A Linux server (VPS or bare metal) with **nested virtualization / `/dev/kvm`** for
  full speed. Without KVM it still runs, but emulated and slow (demo only).
  - Good value: any provider that offers "nested virtualization" or bare metal
    (e.g. Hetzner, OVH, Contabo, a GCP nested-virt VM, AWS `*.metal`).
  - Suggested size: 4+ vCPU, 8+ GB RAM. AI models want more RAM.
- The Madz OS ISO (see below).

## Get the ISO
- From CI: open the latest green **Build Madz OS ISO** run on GitHub → Artifacts →
  `madz-os-iso` (needs GitHub login).
- Public link: push a version tag (e.g. `git tag v1.0 && git push --tags`). CI then
  publishes a GitHub **Release** with the ISO attached — use that asset URL directly.

## Deploy (one command)
On the server:
```bash
git clone https://github.com/talkwithmonkeyz-coder/madz-os
cd madz-os/cloud
# option A: you copied the ISO to cloud/data/madz-os.iso
sudo ./deploy.sh
# option B: download from a release/URL
sudo MADZ_ISO=https://github.com/.../madz-os.iso ./deploy.sh
```
It installs Docker, builds the image, starts the VM and prints your **URL** and a
random **password**. Open `http://<server-ip>:8080/vnc.html`.

## Make it permanent (persistent cloud OS)
First launch boots the live ISO. Open **Install Madz OS** and install onto the
server's virtual disk (`/data/madz-os-disk.qcow2`, 20 GB by default). After that,
every reboot loads your real installed system — apps, files and settings persist.

## Settings (cloud/.env)
`MADZ_PASSWORD` (screen login), `MADZ_WEB_PORT` (default 8080), `MADZ_RAM_MB`,
`MADZ_CPUS`, `MADZ_DISK_GB`. Edit `.env`, then `docker compose up -d`.

## Clean HTTPS URL (recommended)
Put it behind a reverse proxy with a domain + free TLS so you get `https://os.yourdomain`:
```
# Caddy example
os.yourdomain.com {
    reverse_proxy 127.0.0.1:8080
}
```

## Security
- The screen is protected by `MADZ_PASSWORD`. Keep the port firewalled to yourself
  or behind the proxy; anyone with the URL + password gets a full desktop.
- Each browser session shares the same VM (it is one running computer, not one per visitor).
