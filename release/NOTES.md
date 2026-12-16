# Madz OS @VERSION@ "Nova"

AI-native Linux for x86_64 PCs and laptops: Debian 13 (trixie), KDE Plasma 6 on Wayland, Madz Glass look, Jarvis HUD, Madz AI terminal, local AI with Ollama, daily self-updates.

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

Jarvis HUD (`Meta+J`), Madz AI terminal (`Meta+Enter`, `madz`), plain-English shell, local + NVIDIA NIM cloud AI, Madz Security console and 40+ security tools, daily `madz-update` with btrfs snapshots, macOS + Windows 11 style "Madz Glass" desktop, 40+ everyday apps plus Flathub apps on first boot.

Built from commit @COMMIT@ by GitHub Actions.
