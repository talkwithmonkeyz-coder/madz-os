<p align="center"><img src="config/includes.chroot/usr/share/madz/madz-logo.png" width="120"></p>

# Madz OS 1.0 "Nova"

A futuristic, AI-native Linux distro for x86_64 PCs and laptops.
Debian 13 (trixie) base · KDE Plasma 6 on Wayland · local AI built in.

## What you get

| Feature | What it does |
|---|---|
| **Jarvis** (`Meta+J`) | Floating neon HUD assistant. Knows your live system state (CPU, RAM, disk, battery, GPU, updates), answers anything, and proposes commands you run with one click. Optional voice replies (`voice = on`). Text mode: `jarvis "question"`. |
| **Madz NEXUS** (`Meta+X`) | Animated AI control core. Say or type what you want in English or Tanglish ("firefox open pannu, apram volume 40 and set a 5 minute timer") and NEXUS plans it, shows every step with a risk badge, and carries it out. Instant offline rules for everyday actions, local AI agent loop for anything else. Changes to the system wait for your AUTHORIZE; destructive commands are always blocked. Two moods: crimson *Overdrive* and azure *Sentinel*. "Hey Madz" multi-step commands go here too. CLI: `madz-nexus --cli "..."`. |
| **Madz AI Terminal** (`Meta+Enter`) | Code by chatting, Claude-Code style. Type `madz` in any folder: describe what you want, the AI writes files (you see a diff first) and runs commands (you approve each one), reads the output and keeps going until the job is done. `/auto` lets safe commands run without asking. **Warp-style command blocks**: every command and its output is a numbered block — `/blocks` lists them, `/block N` reopens one, `/rerun N` runs it again, `/copy N` copies it, and `/ask N` asks Madz AI about that block (it sees the command + output). |
| **Madz Vision** (`Meta+Shift+V`) | Copilot-Vision-style screen assistant. Press the hotkey (region: `Meta+Alt+V`, window: `Meta+Alt+Shift+V`) and ask about anything on screen: "idhu enna error?", "how do I fix this?", "read this text". A local vision model (Qwen3-VL, sized for your RAM, downloaded on first use) plus OCR (Tesseract, English + Tamil) reads error dialogs, terminals and pages exactly, answers in your language and offers a one-click **Run** for the fix. Follow-ups keep the same screenshot. Also: Jarvis 👁 button, `madz see "question"` in the terminal, and "Hey Madz, screen la enna?". Screenshots stay in RAM and never leave the PC unless you set `vision_cloud = yes`. |
| **Plain-English shell** | Type a sentence at the prompt (`find all pdf files bigger than 10mb`) and Madz answers instead of "command not found". `Ctrl+Space` turns the words on your prompt into a real command. `cmd 2>&1 \| madz explain` explains any error. |
| **Local + cloud AI** | Default engine is [Ollama](https://ollama.com) with free open models (Qwen3, Qwen2.5-Coder; any Ollama model works). Models are picked for your RAM at first boot. Optional NVIDIA NIM cloud models (Nemotron, Llama, DeepSeek, Kimi...) with a free key from [build.nvidia.com](https://build.nvidia.com): `madz key nvidia nvapi-...`. Any OpenAI-compatible endpoint works too. |
| **Self-updating** | `madz-update` runs daily: btrfs snapshot first (rollback-safe), then **Madz OS itself** (Madz apps, themes and configs straight from this repo's GitHub releases, or `main` on the rolling channel), Debian packages, Flatpaks, firmware, the Ollama engine, and every AI model. If an NVIDIA GPU is found, it installs the driver so AI runs on the GPU. Security patches also install on their own. |
| **Madz Update** | Start menu app: what's new (release notes), one-click **Update now** with live progress, **Undo last Madz update**, auto-update on/off, Stable/Rolling channel. Desktop notifications when a new Madz OS release lands or an update finished (with "Restart now" when a kernel/driver needs it). Your edited `/etc` files are never overwritten; the new version is saved as `*.madz-new`. |
| **Model channel** | Publish `models.json` in this repo and set `channel_url` in `/etc/madz/madz.conf`; every Madz OS machine adopts new recommended models on its next update, only if they fit its RAM. This is how the OS "upgrades itself before you ask". |
| **"Hey Madz"** | Offline wake word (Vosk, baked into the ISO, no audio leaves the PC). Say "Hey Madz", hear the chime, then: "open firefox", "open downloads", "find file resume", "open file budget.xlsx", "create folder college", "delete file old notes" (asks first, goes to Trash), "volume up", "mute", "brightness down", "lock screen", "take a screenshot", "wifi off", or any question. Tanglish works too ("firefox open pannu", "spotify moodu"). Toggle: `madz-wake on/off`. Push-to-talk: `Meta+Shift+Space`. |
| **Live Captions** (`Meta+Alt+C`) | Offline subtitles for anything you hear: YouTube, movies, Meet/Zoom/WhatsApp calls. Floating glass caption bar, Tamil, English and ~100 languages (faster-whisper, model sized to your RAM; nothing leaves the PC). Live translation under each line: Tamil → English, English → Tamil or any language. Caption system audio, your mic, or the whole call. Every session saved as `.txt` + `.srt` in `~/Documents/Madz Captions`. Right-click any video in Dolphin → *Madz Captions → Make subtitles*, or `madz-captions --file movie.mp4 --to ta`. |
| **Zero-setup AI** | First time you use Madz AI, it installs the local engine if needed and downloads a free model sized to your RAM (with progress), then keeps it updated. Turn off with `auto_download = no`. |
| **Proactive Jarvis** | At login Jarvis gives a short briefing and warns before problems: disk almost full, memory pressure, reboot needed, failed update, new models added. |
| **2040 look** | Madz Neon colour scheme (cyan/magenta on deep space), Madz Horizon 4K wallpaper, floating dock + top bar, blur, wobbly windows, translucent Konsole with JetBrains Mono, neon zsh prompt, pulsing boot splash, branded login and installer. |
| **Face unlock** | Start menu > Madz Face Unlock: look at the webcam for a few seconds to enroll, then log in, unlock the lock screen and approve `sudo` with a glance (press Enter with an empty password). Fully offline (OpenCV YuNet + SFace, ~39 MB). Off until you enroll, each of login / lock / sudo can be switched off, never used over SSH, and your password always still works. CLI: `madz-faceunlock status|enroll|test|remove`. Fingerprint readers work too (`madz-faceunlock finger`). |
| **Madz Easy** (`Meta+F1`) | Help and comfort for everyone, in **English or Tamil** at one tap. *Help me*: type what you want in your own words ("connect wifi", "net varala", "printer", "தமிழ் type") and get 2-4 plain steps plus a big **Do it for me** button (37 everyday tasks, incl. one-click fixers for no sound, no internet, Bluetooth, slow PC, stuck desktop, full disk). Steps can be read aloud; anything else goes to Madz AI. *Comfort*: big on/off switches that apply instantly: bigger/biggest text (KDE, GTK and every Madz app), bigger pointer, magnifier, high contrast, invert, colour-blind filters, night light, screen reader (Orca), read selected text aloud (`Meta+Alt+S`, Tamil too), flash-for-alerts, live captions, sticky/slow/bounce keys, on-screen keyboard, Tamil phonetic typing (`vanakkam` → வணக்கம், `Ctrl+Space`), single-click open, reduce motion. One-tap setups: *Make everything easy*, *low vision*, *hearing*, *keyboard/mouse*, *back to normal*. Also in Madz Setup, Control Center, the Dock, voice ("Hey Madz, text periya pannu") and the CLI (`madz-easy set big_text on`, `madz-easy preset easy`). Mistyped commands now tell you which package has them. |
| **Madz Clipboard** (`Meta+V`) | Clipboard history that remembers what you copy, with local-AI actions on any past clip: **Summarise**, **Translate** (Tamil ↔ English), **Explain**, **Fix grammar**. Pick an old copy to paste it again. A tiny background recorder keeps the history; nothing leaves the PC. |
| **Madz Share** | Send files phone ↔ PC over your own network, AirDrop-style, no account or cloud (LocalSend). Right-click files in Dolphin → *Send with Madz Share*, or open it from the menu. |
| **Madz Box** | Run any distro's apps on Madz in one click — Ubuntu, Arch, Fedora, Debian, Kali, openSUSE — in isolated containers (Distrobox + Podman). Create a box, open a shell, install apps and export them into the Madz menu, from a clean Silk window. |
| **Madz Recon** | ProjectDiscovery's fast modern recon — `subfinder` → `httpx` → `nuclei` (plus `katana`, `naabu`) — in one click. Installs the suite on first use, then runs the pipeline on a target you own and saves results under `~/madz-sec/recon/`. *Authorised testing only.* |
| **Madz Caido** | A modern, lightweight web security proxy (a fresh take on Burp): intercept and test web apps you own. Installs on first use and opens its web UI on localhost. |
| **Madz Pentest AI** | Pipe any security-tool output in (`nmap -sV host \| madz-pentest`), point it at a results file, or just copy results — the local Madz AI explains the findings in your language and gives the exact next commands to run. Fully offline. |
| **Madz CTF Lab** | One-click vulnerable practice targets in containers to learn on — DVWA, OWASP Juice Shop, WebGoat — started and opened for you, isolated on localhost. `madz-ctf start\|stop\|status`. |
| **Installer** | Calamares graphical installer, btrfs by default (enables snapshots). |

## Get the ISO

**Easiest: GitHub Actions builds it for you.**
1. Push this folder to a GitHub repo.
2. Open the **Actions** tab → *Build Madz OS ISO* → wait ~40 min.
3. Download `madz-os-iso` from the run's artifacts. Push a tag like `v1.0` to publish it as a Release: the ISO is split into <2 GB parts with `SHA256SUMS`, `join-iso.sh` / `join-iso.bat`, and USB boot steps in the release notes (`release/NOTES.md`).

**On your own Debian/Ubuntu machine:** `sudo ./build.sh` (needs ~20 GB free).

**Try it:** write the ISO to a USB with [Ventoy](https://ventoy.net), Balena Etcher or `dd`, boot it (live user `madz`), then click **Install Madz OS**. The AI engine and models download on the first boot after install (needs internet; 2–9 GB depending on RAM).

## Using AI

```bash
madz                         # AI coding session in the current folder
madz "make a todo app with flask and run it"
madz status                  # which engine and models are active
madz model qwen2.5-coder:14b # switch local coding model (downloads if needed)
madz key nvidia nvapi-XXXX   # enable NVIDIA cloud models
jarvis                       # open the HUD
jarvis brief                 # system briefing
madz see "idhu enna error?"  # ask about your screen (Meta+Shift+V opens the panel)
madz-nexus "dark mode podu and play music"   # NEXUS: plan + do it
madz-nexus --plan "install vlc"               # show the plan only
sudo madz-update             # update everything now
madz-update --check          # what's waiting (no root)
sudo madz-update --rollback  # undo the last Madz OS update
sudo madz-update --set channel=rolling   # or auto=no, notify=no
```

Settings: `/etc/madz/madz.conf` (system) and `~/.config/madz/madz.conf` (yours).

## Hardware guide

| RAM | Local models picked | Feel |
|---|---|---|
| 4–6 GB | qwen3:1.7b, qwen2.5-coder:1.5b | basic; use NVIDIA cloud for heavy work |
| 8 GB | qwen3:4b, qwen2.5-coder:3b | good |
| 16 GB | qwen3:8b, qwen2.5-coder:7b | great |
| 32 GB+ | qwen3:14b, qwen2.5-coder:14b | excellent (best with an NVIDIA GPU) |

## Layout

```
auto/config                         live-build settings (Debian trixie, amd64, non-free firmware)
config/package-lists/               everything installed in the ISO
config/hooks/live/                  branding, services, installer setup (run inside the image)
config/includes.chroot/             files copied into the OS
  usr/lib/madz/madz_ai.py           AI core: Ollama / NVIDIA NIM / OpenAI-compatible, system awareness
  usr/lib/madz/jarvis_gui.py        Jarvis HUD (PyQt6)
  usr/lib/madz/nexus_core.py        NEXUS agent: planner, risk gate, executor
  usr/lib/madz/nexus_gui.py         NEXUS animated HUD (PyQt6)
  usr/local/bin/madz                AI terminal
  usr/local/bin/jarvis              assistant CLI + launcher
  usr/local/bin/madz-update         self-update engine (+ systemd timer)
  usr/lib/madz/updater.py           Madz OS self-update from GitHub releases (+ rollback)
  usr/local/bin/madz-update-center  Madz Update app + update notifications
  usr/local/bin/madz-firstboot      picks models for your hardware, first update
  usr/share/...                     theme: colours, Konsole, wallpaper, plasma layout, boot splash
models.json                         model channel
tests/                              lint + unit tests (run: ./tests/run.sh)
.github/workflows/build-iso.yml     CI: test, build ISO, publish release
```

## Design system: Madz Silk (2.0)

One look everywhere. `usr/lib/madz/madz_style.py` holds the tokens (colours,
type scale, radii, spacing) and the shared Qt stylesheet; every Madz app builds
on it, so a new accent (`madz-theme blue`) or Light/Dark (`madz-appearance`)
restyles all of them together.

- Accent: Madz azure `#3D9BFF`, with violet `#8B5CF6` and orchid `#D946EF` for the brand gradient.
- Type: Inter (UI) and JetBrains Mono (code). Radii 10 / 14 / 20 / 28 px.
- KDE colours: `MadzSilkDark` / `MadzSilkLight` (generated by `tools/branding/make_colorschemes.py`).
- Wallpapers: Silk Night (default), Silk Day, Aurora, Ember, Graphite, all 4K and
  procedural (`tools/branding/make_wallpapers.py OUT 3840 2160`), plus "Madz Live",
  slow light gliding over the silk.
- New Madz apps: `import madz_style as S`, then `CSS = S.qss() + "..."`, `S.polish(app)`,
  `S.shadow(card)`. Use object names `#card`, `#tile`, `#title`, `#h`, `QPushButton#primary`.

## Honest limits

- The AI is as smart as the model running it. Small local models are fast and private but weaker than big cloud models; add an NVIDIA key for heavier tasks.
- "Upgrades before you ask" means daily automatic updates of the system, apps and AI models, plus the model channel and proactive warnings. It cannot predict the future.
- Face unlock uses a normal 2D webcam, so a good photo of you could fool it. It's convenience, not bank-vault security: keep it off for sudo if that matters to you. After a face login KWallet asks for your password once.
- Nothing runs on your system without your OK, except safe commands in `/auto` mode and the scheduled updates.

## Roadmap

Jarvis tools for settings/apps/files · Android companion (Termux) · remote desktop for phones · custom Plasma widgets.

## Shipping a Madz OS update

Installed machines on the **stable** channel update to the newest GitHub release:

1. Merge changes to `main`, bump `VERSION_ID` in `config/hooks/live/0100-madz-branding.hook.chroot`.
2. Tag and push `v1.1` (or run *Build Madz OS ISO* from the Actions tab with `release_tag` = `v1.1`). The workflow builds the ISO and publishes the release with notes (the notes show up in Madz Update).
3. Every Madz OS PC picks it up within a day (or at once via Madz Update). Machines on **rolling** get every `main` commit.

Only files under `config/includes.chroot/` are updated in place, plus any packages newly added to `config/package-lists/`. Changes made in build hooks need a fresh ISO.

### Signed updates

Installed PCs only accept updates signed with the Madz OS release key. The workflow builds `madz-update.tar.gz` (the `config/includes.chroot` + `config/package-lists` of that commit), signs it with [minisign](https://jedisct1.github.io/minisign/) and attaches both files to the release (rolling: to the `rolling` pre-release on every `main` push). `updater.py` checks the signature against `/usr/share/madz/keys/*.pub` before touching the disk; the signed trusted comment pins repo, channel, tag and commit, so tampered, unsigned, replayed or other-channel bundles are refused.

- One-time setup: the secret key goes in the repo secret `MADZ_UPDATE_SIGNING_KEY` (Settings → Secrets and variables → Actions). Without it, release builds fail on purpose and rolling bundles are skipped.
- Rotating the key: add the new `.pub` next to the old one in `usr/share/madz/keys/`, ship one release signed with the old key, then switch the secret and drop the old `.pub`.
- Signing locally: `ci/make_update_bundle.sh stable v1.1 ~/madz-update.key dist`.
