# Madz OS @VERSION@ "Nova"

AI-native Linux for x86_64 PCs and laptops: Debian 13 (trixie), KDE Plasma 6 on Wayland, Madz Glass look, Jarvis HUD, Madz AI terminal, local AI with Ollama, daily self-updates.

## What is new in v1.1

- **Madz Silk 2.1 UI**: refreshed design system across every Madz app (azure accent, glass panels, new 4K wallpapers, cleaner icons).
- **Two new hero themes**: **Madz Knight** (noir armour look) and **Madz Swing** (crimson + midnight web lines). Switch any time from Control Center or Madz Setup.
- **Madz NEXUS** (`Meta+X`): animated AI control core. Say or type a multi-step task in English or Tanglish, see each step with a risk badge, approve, done. Overdrive and Sentinel moods.
- **Madz Vision** (`Meta+Shift+V`): ask about anything on your screen ("idhu enna error?"). Local vision model + Tamil/English OCR, one-click fix.
- **Live Captions** (`Meta+Alt+C`): offline subtitles for videos and calls, Tamil and English.
- **Spotlight 2.0** (`Meta+Space`): find apps, files, photos and answers, with local AI search over your own files.
- **Phone Link**: notifications, files, clipboard and SMS between your phone and PC (KDE Connect).
- **Face unlock**: log in, unlock and approve `sudo` with your webcam.
- **Desktop widgets + Control Center**: macOS-style widgets and a one-click Control Center for Wi-Fi, sound, themes and more.
- **Gaming Mode** (`Meta+G`): one click for max performance, Steam, Proton and MangoHud.
- **Madz Easy** (`Meta+F1`): help and accessibility in English or Tamil, with "Do it for me" fixes.
- **Low-end PC tuning**: `madz-perf` makes Madz OS smooth on 4 GB RAM machines.
- **8 modern tools**: Madz Recon, Madz Caido, Madz Pentest AI, Madz CTF Lab, AI-terminal blocks, Madz Share, Madz Box and Madz Clipboard (`Meta+V`).
- **Signed auto-updates**: Madz Update only installs updates signed with the Madz key, so installed PCs update safely to v1.1 and later.

Already on v1.0? Open **Madz Update** and click **Update now** (or wait for the daily auto-update). A fresh ISO gives you every new package too.

## Download

The ISO is about @SIZE@, and GitHub allows at most 2 GB per file, so it comes in @PARTS@ parts. Download **every** `.part-*` file plus `SHA256SUMS` and the join script for your system, all into the same folder.

| File | What it is |
|---|---|
| `@ISO@.part-aa`, `.part-ab`, ... | The ISO, split into parts |
| `SHA256SUMS` | Checksums of the full ISO and of each part |
| `join-iso.sh` | Joins the parts on Linux / macOS |
| `join-iso.bat` | Joins the parts on Windows |
| `madz-update.tar.gz` + `.minisig` | Signed update for Madz OS PCs already installed (Madz Update downloads this, you don't need it) |

Full ISO SHA256: `@SHA@`

## Join the parts

**Windows:** double-click `join-iso.bat`. It writes `@ISO@` and prints its SHA256; compare it with the line in `SHA256SUMS`.
Manual way (Command Prompt, in the download folder):
```
copy /b @ISO@.part-aa+@ISO@.part-ab@PLUS_REST@ @ISO@
certutil -hashfile @ISO@ SHA256
```

**Linux / macOS:**
```
sh join-iso.sh
# or by hand:
cat @ISO@.part-* > @ISO@ && sha256sum -c --ignore-missing SHA256SUMS
```

## Make a bootable USB (8 GB or bigger, it will be erased)

- **Windows:** [Rufus](https://rufus.ie): pick the USB, select `@ISO@`, Partition scheme **GPT**, click Start. If Rufus asks, choose **"Write in DD Image mode"**.
- **Any OS:** [balenaEtcher](https://etcher.balena.io): Flash from file, pick the ISO, pick the USB, Flash.
- **Ventoy users:** just copy `@ISO@` onto the Ventoy USB.
- **Linux terminal:** `sudo dd if=@ISO@ of=/dev/sdX bs=4M status=progress oflag=sync` (replace `sdX` with your USB, check with `lsblk`; the wrong disk gets wiped).

## Boot it on a real PC

1. Plug in the USB and restart. Press the boot-menu key while it starts: usually **F12** (Dell, Lenovo), **F9** (HP), **F8** (ASUS), **F11** (MSI), **Esc** or **F2** on others.
2. Pick the USB entry that starts with **UEFI**.
3. If the PC refuses to boot it, open BIOS setup (F2 / Del) and turn **Secure Boot off**, then try again.
4. At the Madz OS menu press Enter. The live desktop starts as user `madz` (no password).
5. Try everything without touching your disk. When happy, click **Install Madz OS** on the desktop (Calamares installer, btrfs with snapshots by default).
6. After install, connect to the internet: on first boot Madz downloads the AI engine and models that fit your RAM (2 to 9 GB).

Tips: NVIDIA GPU drivers are installed automatically by `madz-update`. If the screen stays black, pick **failsafe** in the boot menu.

## What is inside

Madz AI HUD (`Meta+J`), Madz NEXUS (`Meta+X`), Madz AI terminal (`Meta+Enter`, `madz`), plain-English shell, local + NVIDIA NIM cloud AI, Madz Security console and 40+ security tools, daily `madz-update` with btrfs snapshots, macOS + Windows 11 style "Madz Glass" desktop, 40+ everyday apps plus Flathub apps on first boot.

Built from commit @COMMIT@ by GitHub Actions.
