#!/bin/bash
# Static checks + unit tests that run anywhere (no ISO build needed).
set -euo pipefail
cd "$(dirname "$0")/.."
R=config/includes.chroot
echo "== python syntax"
python3 -m py_compile $R/usr/lib/madz/*.py $R/usr/local/bin/madz $R/usr/local/bin/jarvis $R/usr/local/bin/madz-hackpad $R/usr/local/bin/madz-vpn $R/usr/local/bin/madz-spotlight $R/usr/local/bin/madz-voice $R/usr/local/bin/madz-wake $R/usr/local/bin/madz-theme $R/usr/local/bin/madz-vision $R/usr/local/bin/madz-hub $R/usr/local/bin/madz-update-center $R/usr/local/bin/madz-welcome $R/usr/local/bin/madz-appearance $R/usr/local/bin/madz-game $R/usr/local/bin/madz-index $R/usr/local/bin/madz-captions $R/usr/local/bin/madz-phone $R/usr/local/bin/madz-faceunlock $R/usr/libexec/madz-face-pam $R/usr/libexec/madz-face-admin $R/usr/local/bin/madz-control $R/usr/local/bin/madz-widgets $R/usr/local/bin/madz-easy $R/usr/local/bin/madz-nexus $R/usr/local/bin/madz-pentest $R/usr/local/bin/madz-box $R/usr/local/bin/madz-clip
python3 -m py_compile $R/usr/local/bin/madz-perf $R/usr/local/bin/madz-warm ci/perf/bench.py ci/perf/guest_bench.py ci/perf/compare.py ci/health/guest_health.py ci/health/report.py ci/screens_fit.py $R/usr/local/bin/madz-app $R/usr/lib/madz/scrappy.py
echo "== hack-commands.json valid"
python3 -c "import json; d=json.load(open('$R/usr/share/madz/hack-commands.json')); ids={t['id'] for t in d['tasks']}; bad=[n for t in d['tasks'] for n in t.get('next',[]) if n not in ids]; assert not bad, 'dangling next: '+str(bad); print(len(d['tasks']),'tasks ok')"
echo "== live wallpaper plugin valid"
python3 - "$R" <<'PY'
import json, sys, os
R = sys.argv[1]
wp = R + "/usr/share/plasma/wallpapers/org.madz.livewallpaper"
meta = json.load(open(wp + "/metadata.json"))
assert meta["KPackageStructure"] == "Plasma/Wallpaper", "bad KPackageStructure"
assert meta["KPlugin"]["Id"] == "org.madz.livewallpaper", "bad plugin Id"
qml = open(wp + "/contents/ui/main.qml").read()
assert "WallpaperItem" in qml, "root WallpaperItem missing"
assert "org.kde.plasma.plasmoid" in qml, "plasmoid import missing"
import re as _re
for g in _re.findall(r'"glow-" \+ modelData.img|img: "(\w+)"', qml):
    if g:
        assert os.path.exists(f"{wp}/contents/images/glow-{g}.png"), "missing glow " + g
assert "Canvas {" not in qml, "live wallpaper must not paint on the CPU every frame"
for a, b in (("{", "}"), ("(", ")"), ("[", "]")):
    assert qml.count(a) == qml.count(b), f"unbalanced {a}{b} in main.qml"
print("wallpaper plugin ok")
PY
echo "== madz desktop icons exist + svg valid"
python3 - "$R" <<'PY'
import glob, os, re, sys, xml.dom.minidom as X
R = sys.argv[1]
for svg in glob.glob(f"{R}/usr/share/madz/icons/*.svg"):
    X.parse(svg)  # raises on malformed svg
missing = []
for dsk in glob.glob(f"{R}/usr/share/applications/madz-*.desktop") + glob.glob(f"{R}/etc/xdg/autostart/madz-*.desktop"):
    m = re.search(r"^Icon=(/.*)$", open(dsk).read(), re.M)
    if m and not os.path.exists(R + m.group(1)):
        missing.append(f"{os.path.basename(dsk)} -> {m.group(1)}")
    m = re.search(r"^Icon=(madz-[a-z-]+)$", open(dsk).read(), re.M)   # themed name: hicolor (Silk) fallback must exist
    if m and not os.path.exists(f"{R}/usr/share/icons/hicolor/scalable/apps/{m.group(1)}.svg"):
        missing.append(f"{os.path.basename(dsk)} -> hicolor/{m.group(1)}")
assert not missing, "missing icon files: " + str(missing)
print(len(glob.glob(f"{R}/usr/share/madz/icons/*.svg")), "icons ok")
PY
echo "== macOS (WhiteSur) theme wiring"
for f in $R/etc/gtk-3.0/settings.ini $R/etc/gtk-4.0/settings.ini $R/etc/skel/.config/gtk-3.0/settings.ini $R/etc/skel/.config/gtk-4.0/settings.ini; do
  grep -q '^gtk-theme-name=WhiteSur-Dark$' "$f" || { echo "not WhiteSur: $f"; exit 1; }
done
grep -q "gtk-theme='WhiteSur-Dark'" $R/usr/share/glib-2.0/schemas/90_madz-theme.gschema.override
grep -q '__aurorae__svg__WhiteSur-dark' $R/etc/xdg/kwinrc
grep -q '^widgetStyle=kvantum-dark' $R/etc/xdg/kdeglobals
! grep -rq 'Breeze-Dark\|Papirus-Dark$' $R/etc/gtk-3.0 $R/etc/gtk-4.0 $R/usr/share/plasma/look-and-feel/org.madz.desktop/contents/defaults
echo "theme wiring ok"
echo "== boot splash (plymouth + grub themes) complete"
python3 - "$R" <<'PY'
import glob, os, re, sys
R = sys.argv[1]
ply = R + "/usr/share/plymouth/themes/madz"
script = open(ply + "/madz.script").read()
for img in re.findall(r'Image\("([^"]+)"\)', script):
    assert os.path.exists(f"{ply}/{img}"), "plymouth image missing: " + img
assert script.count("{") == script.count("}"), "unbalanced braces in madz.script"
for d in ("config/includes.binary/boot/grub/madz-theme", R + "/usr/share/grub/themes/madz"):
    theme = open(d + "/theme.txt").read()
    fonts = set()
    for f in glob.glob(d + "/*.pf2"):
        head = open(f, "rb").read(200)
        m = re.search(rb"NAME....([^\x00]+)\x00", head, re.S)
        fonts.add(m.group(1).decode())
    for name in re.findall(r'font\s*[:=]\s*"([^"]+)"', theme):
        assert name in fonts, f"{d}: font {name!r} not among {fonts}"
    for img in re.findall(r'"([^"*]+\.png)"', theme):
        assert os.path.exists(f"{d}/{img}"), f"{d}: missing {img}"
    for part in ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se"):
        assert os.path.exists(f"{d}/select_{part}.png"), f"{d}: missing select_{part}.png"
for line in open("config/includes.binary/boot/grub/madz-theme/load.cfg"):
    m = re.match(r"loadfont /boot/grub/(\S+)", line)
    if m:
        assert os.path.exists("config/includes.binary/boot/grub/" + m.group(1)), line
print("boot splash ok")
PY
echo "== Madz Glass login theme (SDDM) valid"
python3 - "$R" <<'PY'
import configparser, os, sys
R = sys.argv[1]
t = R + "/usr/share/sddm/themes/madz"
m = configparser.ConfigParser(); m.read(t + "/metadata.desktop")
g = m["SddmGreeterTheme"]
assert g["QtVersion"] == "6" and g["Theme-Id"] == "madz", "bad sddm metadata"
for f in (g["MainScript"], "Avatar.qml", "PowerButton.qml", "theme.conf", "background.jpg"):
    assert os.path.exists(f"{t}/{f}"), "missing " + f
for q in ("Main.qml", "Avatar.qml", "PowerButton.qml"):
    src = open(f"{t}/{q}").read()
    for a, b in (("{", "}"), ("(", ")"), ("[", "]")):
        assert src.count(a) == src.count(b), f"unbalanced {a}{b} in {q}"
main = open(t + "/Main.qml").read()
for api in ("sddm.login(", "onLoginFailed", "userModel", "sessionModel"):
    assert api in main, "Main.qml missing " + api
hook = open("config/hooks/live/0100-madz-branding.hook.chroot").read()
assert "Current=madz" in hook, "SDDM not pointed at the madz theme"
assert "CompositorCommand=kwin_wayland" in hook, "Wayland greeter needs a compositor (weston is not installed)"
assert not os.path.exists(R + "/etc/sddm.conf.d/10-madz-theme.conf"), "stale sddm conf would override the theme"
print("sddm theme ok")
PY
echo "== madz setup (welcome) wiring"
python3 - "$R" <<'PY'
import importlib.machinery, importlib.util, datetime, os, re, sys
R = sys.argv[1]
ld = importlib.machinery.SourceFileLoader("ma", R + "/usr/local/bin/madz-appearance")
spec = importlib.util.spec_from_loader("ma", ld); ma = importlib.util.module_from_spec(spec); ld.exec_module(ma)
assert ma.resolve("auto", datetime.datetime(2026, 1, 1, 9)) == "light"
assert ma.resolve("auto", datetime.datetime(2026, 1, 1, 22)) == "dark"
assert ma.resolve("dark") == "dark" and set(ma.LOOKS) == {"light", "dark", "knight", "swing"}
assert ma.resolve("auto", theme="knight") == "knight" and set(ma.THEMES) == {"silk", "knight", "swing"}
src = open(R + "/usr/lib/madz/welcome_gui.py").read()
for page in ("page_hello", "page_profile", "page_look", "page_wallpaper", "page_ai", "page_privacy", "page_done"):
    assert f"def {page}" in src, page
for icon in re.findall(r'\("(madz-[a-z]+)", "', src):
    assert os.path.exists(f"{R}/usr/share/madz/icons/{icon}.svg"), "tour icon missing: " + icon
auto = open(R + "/etc/skel/.config/autostart/madz-welcome.desktop").read()
assert "Exec=/usr/local/bin/madz-welcome" in auto
assert "madz-welcome --force" in open(R + "/usr/share/applications/madz-setup.desktop").read()
print("madz setup ok")
PY
echo "== madz phone link wiring"
grep -q '^kdeconnect$' config/package-lists/madz.list.chroot
grep -q '^qrencode$' config/package-lists/madz.list.chroot
grep -q 'port 1714:1764 proto tcp' config/hooks/live/0200-madz-services.hook.chroot
grep -q 'port 1714:1764 proto udp' config/hooks/live/0200-madz-services.hook.chroot
grep -q 'port 7420 proto tcp' config/hooks/live/0200-madz-services.hook.chroot
grep -q '"applications:madz-phone.desktop"' $R/usr/share/plasma/look-and-feel/org.madz.desktop/contents/layouts/org.kde.plasma.desktop-layout.js
test -x $R/usr/local/bin/madz-phone
echo "phone link ok"
echo "== control center + desktop widgets wiring"
python3 - "$R" <<'PY'
import configparser, os, re, sys
R = sys.argv[1]
for b in ("madz-control", "madz-widgets"):
    assert os.access(f"{R}/usr/local/bin/{b}", os.X_OK), b + " not executable"
for lib in ("control_gui", "widgets_gui", "madz_controls", "madz_ui"):
    assert os.path.exists(f"{R}/usr/lib/madz/{lib}.py"), lib
def entry(path):
    cp = configparser.ConfigParser(interpolation=None); cp.optionxform = str
    cp.read(path); return cp["Desktop Entry"]
assert entry(f"{R}/usr/share/applications/madz-control.desktop")["Exec"] == "/usr/local/bin/madz-control"
assert os.path.exists(f"{R}/usr/share/icons/hicolor/scalable/apps/madz-control-symbolic.svg")
assert "--toggle" in entry(f"{R}/usr/share/applications/madz-widgets.desktop")["Exec"]
assert entry(f"{R}/etc/xdg/autostart/madz-widgets.desktop")["Exec"].endswith("/usr/local/bin/madz-widgets")
assert entry(f"{R}/etc/xdg/autostart/madz-control.desktop")["Exec"].endswith("/usr/local/bin/madz-control --daemon")
js = open(f"{R}/usr/share/plasma/look-and-feel/org.madz.desktop/contents/layouts/org.kde.plasma.desktop-layout.js").read()
tray, icon, clock = (js.index(s) for s in ('"org.kde.plasma.systemtray"', '"org.kde.plasma.icon"', '"org.kde.plasma.digitalclock"'))
assert tray < icon < clock, "Control Center icon must sit between the tray and the clock"
assert "file:///usr/share/applications/madz-control.desktop" in js
assert re.search(r"\[services\]\[madz-control\.desktop\]\n_launch=Meta\+A", open(f"{R}/etc/xdg/kglobalshortcutsrc").read())
rules = configparser.ConfigParser(interpolation=None); rules.read(f"{R}/etc/xdg/kwinrulesrc")
names = rules["General"]["rules"].split(",")
assert int(rules["General"]["count"]) == len(names) and all(n in rules for n in names), "kwinrulesrc General out of sync"
assert rules["madz-widgets"]["skiptaskbar"] == "true" and rules["madz-widgets"]["below"] == "true"
assert 'setWindowTitle(f"Madz Widget - ' in open(f"{R}/usr/lib/madz/widgets_gui.py").read(), "kwin rule title match"
assert 'setWindowTitle("Madz Control Center")' in open(f"{R}/usr/lib/madz/control_gui.py").read(), "kwin rule title match"
pk = open("config/package-lists/madz.list.chroot").read().split()
for pkg in ("playerctl", "x11-utils", "brightnessctl", "wireplumber", "bluez", "python3-pyqt6"):
    assert pkg in pk, "missing package " + pkg
print("control center + widgets ok")
PY
echo "== shellcheck"
shellcheck -S warning auto/* build.sh tests/run.sh cloud/start.sh cloud/deploy.sh config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary \
  ci/make_update_bundle.sh $R/usr/local/bin/madz-update $R/usr/local/bin/madz-firstboot $R/usr/local/bin/madz-lazy $R/usr/local/bin/proxychains4 $R/usr/lib/systemd/system-generators/madz-perf-generator $R/usr/local/bin/madz-persist $R/usr/local/bin/madz-say $R/usr/local/bin/madz-ai-setup $R/usr/local/bin/madz-editor \
  $R/usr/local/bin/madz-timemachine $R/usr/local/bin/madz-android $R/usr/local/bin/madz-mesh $R/usr/local/bin/madz-wallpaper $R/usr/local/bin/madz-read \
  $R/usr/local/bin/madz-recon $R/usr/local/bin/madz-caido $R/usr/local/bin/madz-ctf $R/usr/local/bin/madz-share $R/etc/profile.d/madz.sh \
  $R/usr/local/bin/madz-crypto $R/usr/local/bin/madz-koi $R/usr/local/bin/madz-rekono $R/usr/local/bin/madz-scrappy $R/usr/local/bin/madz-rdp $R/usr/local/bin/madz-photo-info config/hooks/live/0050-madz-kernel.hook.chroot
echo "== unit tests"
python3 tests/test_madz.py
python3 tests/test_updater.py
python3 tests/test_gaming.py
python3 tests/test_index.py
python3 tests/test_captions.py
python3 tests/test_perf.py
echo "== madz captions wiring"
grep -q '^Exec=/usr/local/bin/madz-captions' $R/usr/share/applications/madz-captions.desktop
grep -q 'madz-captions.desktop' $R/etc/xdg/kglobalshortcutsrc
grep -q '^\[captions\]' $R/etc/madz/madz.conf
python3 -c "import xml.dom.minidom as X; X.parse('$R/usr/share/madz/icons/madz-captions.svg')"
echo "captions wiring ok"
python3 tests/test_vision.py
python3 tests/test_face.py
python3 tests/test_controls.py
python3 tests/test_knight.py
python3 tests/test_swing.py
python3 tests/test_easy.py
echo "== Madz Easy wiring"
grep -q '^X-KDE-Shortcuts=Meta+F1$' $R/usr/share/applications/madz-easy.desktop
grep -q '^X-KDE-Shortcuts=Meta+Alt+S$' $R/usr/share/applications/madz-read.desktop
grep -q 'madz-easy.desktop' $R/usr/share/plasma/look-and-feel/org.madz.desktop/contents/layouts/org.kde.plasma.desktop-layout.js
for pkg in orca maliit-keyboard fcitx5 fcitx5-m17n wl-clipboard command-not-found; do
  grep -qx "$pkg" config/package-lists/madz.list.chroot || { echo "missing package $pkg"; exit 1; }
done
test -x $R/usr/local/bin/madz-easy && test -x $R/usr/local/bin/madz-read
echo "madz easy wiring ok"
echo "== Madz Design System 2.0 (Silk) wiring"
python3 - "$R" <<'PY'
import glob, os, re, sys
R = sys.argv[1]
sys.path.insert(0, R + "/usr/lib/madz")
import madz_style as S
for look in ("dark", "light"):
    q = S.qss(look)
    assert q.count("{") == q.count("}"), f"unbalanced braces in {look} qss"
    assert "QPushButton#primary" in q and "#card" in q
for scheme in ("MadzSilkDark", "MadzSilkLight"):
    f = f"{R}/usr/share/color-schemes/{scheme}.colors"
    txt = open(f).read()
    for grp in ("Colors:Window", "Colors:View", "Colors:Button", "Colors:Selection", "Colors:Header"):
        assert f"[{grp}]" in txt, f"{scheme} missing {grp}"
kg = open(f"{R}/etc/xdg/kdeglobals").read()
assert "ColorScheme=MadzSilkDark" in kg and "[Colors:Window]" in kg, "kdeglobals not on Madz Silk"
# every Madz app uses the shared stylesheet
for app in ("hub_gui", "spotlight_gui", "jarvis_gui", "hackpad_gui", "vpn_gui", "update_gui"):
    assert "madz_style" in open(f"{R}/usr/lib/madz/{app}.py").read(), f"{app} not on design system"
# wallpapers referenced anywhere must exist
refs = set()
for f in glob.glob(f"{R}/usr/lib/madz/*.py") + glob.glob(f"{R}/usr/local/bin/*") + glob.glob(f"{R}/usr/share/plasma/**/*.js", recursive=True) + glob.glob(f"{R}/usr/share/plasma/**/*.qml", recursive=True):
    try:
        txt = open(f, errors="ignore").read()
    except IsADirectoryError:
        continue
    refs |= set(re.findall(r"(?:/usr/share/wallpapers/MadzOS/contents/images|\{WALL\}|\$IMG)/(3840x2160[\w-]*\.\w+)", txt))
for r in refs:
    assert os.path.exists(f"{R}/usr/share/wallpapers/MadzOS/contents/images/{r}"), "missing wallpaper " + r
for w in ("MadzOS", "MadzAurora", "MadzEmber", "MadzGraphite"):
    assert glob.glob(f"{R}/usr/share/wallpapers/{w}/contents/images/*.jpg"), w
print("design system ok:", len(refs), "wallpaper refs")
PY
echo "== global shortcuts reach KDE"
# kglobalaccel only binds a launcher key when the .desktop file itself has X-KDE-Shortcuts;
# the /etc/xdg/kglobalshortcutsrc entry alone is ignored on a fresh account.
python3 - "$R" <<'PY'
import re, sys
R = sys.argv[1]
txt = open(f"{R}/etc/xdg/kglobalshortcutsrc").read()
bad = []
for desk, key in re.findall(r"\[services\]\[([\w.-]+\.desktop)\]\n_launch=([^\n]+)", txt):
    try:
        d = open(f"{R}/usr/share/applications/{desk}").read()
    except FileNotFoundError:
        continue  # system app shipped by Debian
    if f"X-KDE-Shortcuts={key}" not in d:
        bad.append(f"{desk} ({key})")
assert not bad, "missing X-KDE-Shortcuts: " + ", ".join(bad)
print("shortcuts ok")
PY
echo "== modern tools (recon, caido, pentest, ctf, share, box, clipboard) wiring"
python3 - "$R" <<'PY'
import configparser, os, re, sys
R = sys.argv[1]
def entry(path):
    cp = configparser.ConfigParser(interpolation=None); cp.optionxform = str
    cp.read(path); return cp["Desktop Entry"]
bins = ["madz-recon", "madz-caido", "madz-pentest", "madz-ctf", "madz-share", "madz-box", "madz-clip"]
for b in bins:
    assert os.access(f"{R}/usr/local/bin/{b}", os.X_OK), b + " not executable"
    d = entry(f"{R}/usr/share/applications/{b}.desktop")
    assert d["Exec"].rstrip("%F ").strip().endswith(b), b + " desktop Exec"
    assert os.path.exists(f"{R}/usr/share/madz/icons/{b}.svg"), b + " icon"
# security tools land in the Madz Security menu
for b in ("madz-recon", "madz-caido", "madz-pentest", "madz-ctf"):
    assert "X-Madz-Security" in entry(f"{R}/usr/share/applications/{b}.desktop")["Categories"], b
# AI clipboard: Meta+V bound the KDE-compliant way + a recorder service
assert entry(f"{R}/usr/share/applications/madz-clip.desktop").get("X-KDE-Shortcuts") == "Meta+V"
assert re.search(r"\[services\]\[madz-clip\.desktop\]\n_launch=Meta\+V",
                 open(f"{R}/etc/xdg/kglobalshortcutsrc").read()), "Meta+V not bound"
assert os.path.exists(f"{R}/etc/skel/.config/systemd/user/default.target.wants/madz-clip.service")
# LocalSend right-click in Dolphin
sm = open(f"{R}/usr/share/kio/servicemenus/madz-share.desktop").read()
assert "madz-share %F" in sm and "Send with Madz Share" in sm
# packages the on-demand installers rely on
pk = open("config/package-lists/madz.list.chroot").read().split()
for pkg in ("distrobox", "podman", "unzip", "wl-clipboard"):
    assert pkg in pk, "missing package " + pkg
print("modern tools wiring ok:", len(bins), "tools")
PY
echo "== Kali 2026.4 parity (5 new tools, Zed, kernel, remote desktop, photo details)"
python3 - "$R" <<'PY'
import configparser, json, os, sys
R = sys.argv[1]
def entry(path):
    cp = configparser.ConfigParser(interpolation=None); cp.optionxform = str
    cp.read(path); return cp["Desktop Entry"]
# The five Kali 2026.4 tools as Madz launchers (cryptolyzer, koi, rekono, scrappy; zed = Flathub app)
sec = ["madz-crypto", "madz-koi", "madz-rekono", "madz-scrappy"]
for b in sec:
    assert os.access(f"{R}/usr/local/bin/{b}", os.X_OK), b + " not executable"
    d = entry(f"{R}/usr/share/applications/{b}.desktop")
    assert d["Exec"].rstrip("%F %U ").strip().endswith(b), b + " desktop Exec"
    assert os.path.exists(f"{R}/usr/share/madz/icons/{b.replace('madz-','madz-')}.svg") or \
           os.path.exists(f"{R}/usr/share/icons/hicolor/scalable/apps/{d['Icon']}.svg"), b + " icon"
    assert "X-Madz-Security" in d["Categories"], b + " not in Security menu"
# scrappy offline engine present and self-contained (no PyPDF2/pandas/scipy hard dep)
sc = open(f"{R}/usr/lib/madz/scrappy.py").read()
assert "pypdf" in sc and "RoseSecurity" in sc, "scrappy engine/attribution"
# Zed editor (zeditor parity) in the on-demand catalogue + flatpak list
apps = json.load(open(f"{R}/usr/share/madz/apps.json"))
assert any(a["id"] == "dev.zed.Zed" for a in apps), "Zed missing from apps.json"
assert "dev.zed.Zed" in open(f"{R}/etc/madz/flatpaks.list").read(), "Zed missing from flatpaks.list"
# Kernel 7.x from backports, shipped alongside 6.12 (NVIDIA fallback), repo kept on installed system
hook = open("config/hooks/live/0050-madz-kernel.hook.chroot").read()
assert "trixie-backports linux-image-amd64 linux-headers-amd64" in hook, "backports kernel not installed"
for a in ("madz-backports.list.chroot", "madz-backports.list.binary"):
    assert "trixie-backports" in open(f"config/archives/{a}").read(), a
# NVIDIA proprietary driver guarded off on 7.x (it cannot build there yet)
upd = open(f"{R}/usr/local/bin/madz-update").read()
assert 'kmaj' in upd and 'nouveau' in upd, "madz-update must skip NVIDIA proprietary on 7.x"
# nouveau shipped so NVIDIA cards light up on 7.x
assert "xserver-xorg-video-nouveau" in open("config/package-lists/madz.list.chroot").read()
# Remote desktop (GNOME 51 parity): krdp/krdc + launcher
for pkg in ("krdp", "krdc", "podman-compose", "python3-pypdf", "pipx"):
    assert pkg in open("config/package-lists/madz.list.chroot").read().split(), "missing package " + pkg
assert os.access(f"{R}/usr/local/bin/madz-rdp", os.X_OK)
assert entry(f"{R}/usr/share/applications/madz-rdp.desktop")["Exec"].endswith("madz-rdp")
# Photo details (GNOME 51 image-metadata parity): Dolphin service menu + exiftool viewer
sm = open(f"{R}/usr/share/kio/servicemenus/madz-photo-info.desktop").read()
assert "Photo details" in sm and "madz-photo-info" in sm
assert os.access(f"{R}/usr/local/bin/madz-photo-info", os.X_OK)
print("kali 2026.4 parity ok:", len(sec) + 1, "tools")
PY
QT_QPA_PLATFORM=offscreen python3 tests/test_nexus.py
echo "== polkit policy valid"
python3 -c "import xml.dom.minidom as X; X.parse('$R/usr/share/polkit-1/actions/org.madz.update.policy'); X.parse('$R/usr/share/polkit-1/actions/org.madz.face.policy')"
echo "== AI engine baked + on-demand apps"
test -x config/hooks/live/0165-madz-ai-engine.hook.chroot
grep -q 'ollama pull "\$BAKED_MODEL"' config/hooks/live/0165-madz-ai-engine.hook.chroot
grep -q 'BAKED_MODEL = "qwen2.5:1.5b"' $R/usr/lib/madz/madz_ai.py
grep -q 'BAKED_MODEL="qwen2.5:1.5b"' config/hooks/live/0165-madz-ai-engine.hook.chroot
python3 - <<'PY'
import json
apps = json.load(open("config/includes.chroot/usr/share/madz/apps.json"))
lst = [l.strip() for l in open("config/includes.chroot/etc/madz/flatpaks.list") if l.strip()]
assert sorted(a["id"] for a in apps) == sorted(lst), "apps.json and flatpaks.list differ"
for a in apps:
    assert a["name"] and a["icon"] and a["categories"].endswith(";"), a
print(len(apps), "on-demand apps ok")
PY
python3 tests/test_ai_offline.py
echo "ALL GOOD"
