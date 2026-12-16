#!/bin/bash
# Static checks + unit tests that run anywhere (no ISO build needed).
set -euo pipefail
cd "$(dirname "$0")/.."
R=config/includes.chroot
echo "== python syntax"
python3 -m py_compile $R/usr/lib/madz/*.py $R/usr/local/bin/madz $R/usr/local/bin/jarvis $R/usr/local/bin/madz-hackpad $R/usr/local/bin/madz-vpn $R/usr/local/bin/madz-spotlight $R/usr/local/bin/madz-voice $R/usr/local/bin/madz-theme $R/usr/local/bin/madz-vision $R/usr/local/bin/madz-hub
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
for dsk in glob.glob(f"{R}/usr/share/applications/madz-*.desktop"):
    m = re.search(r"^Icon=(/.*)$", open(dsk).read(), re.M)
    if m and not os.path.exists(R + m.group(1)):
        missing.append(f"{os.path.basename(dsk)} -> {m.group(1)}")
assert not missing, "missing icon files: " + str(missing)
print(len(glob.glob(f"{R}/usr/share/madz/icons/*.svg")), "icons ok")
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
echo "== shellcheck"
shellcheck -S warning auto/* build.sh tests/run.sh cloud/start.sh cloud/deploy.sh config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary \
  $R/usr/local/bin/madz-update $R/usr/local/bin/madz-firstboot $R/usr/local/bin/madz-warm $R/usr/local/bin/madz-persist $R/usr/local/bin/madz-say \
  $R/usr/local/bin/madz-timemachine $R/usr/local/bin/madz-android $R/usr/local/bin/madz-mesh $R/usr/local/bin/madz-faceunlock $R/usr/local/bin/madz-wallpaper $R/etc/profile.d/madz.sh
echo "== unit tests"
python3 tests/test_madz.py
echo "ALL GOOD"
