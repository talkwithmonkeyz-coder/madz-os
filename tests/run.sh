#!/bin/bash
# Static checks + unit tests that run anywhere (no ISO build needed).
set -euo pipefail
cd "$(dirname "$0")/.."
R=config/includes.chroot
echo "== python syntax"
python3 -m py_compile $R/usr/lib/madz/*.py $R/usr/local/bin/madz $R/usr/local/bin/jarvis $R/usr/local/bin/madz-hackpad $R/usr/local/bin/madz-vpn $R/usr/local/bin/madz-spotlight $R/usr/local/bin/madz-voice $R/usr/local/bin/madz-theme $R/usr/local/bin/madz-vision $R/usr/local/bin/madz-hub $R/usr/local/bin/madz-welcome $R/usr/local/bin/madz-appearance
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
echo "== madz setup (welcome) wiring"
python3 - "$R" <<'PY'
import importlib.machinery, importlib.util, datetime, os, re, sys
R = sys.argv[1]
ld = importlib.machinery.SourceFileLoader("ma", R + "/usr/local/bin/madz-appearance")
spec = importlib.util.spec_from_loader("ma", ld); ma = importlib.util.module_from_spec(spec); ld.exec_module(ma)
assert ma.resolve("auto", datetime.datetime(2026, 1, 1, 9)) == "light"
assert ma.resolve("auto", datetime.datetime(2026, 1, 1, 22)) == "dark"
assert ma.resolve("dark") == "dark" and set(ma.LOOKS) == {"light", "dark"}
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
echo "== shellcheck"
shellcheck -S warning auto/* build.sh tests/run.sh cloud/start.sh cloud/deploy.sh config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary \
  $R/usr/local/bin/madz-update $R/usr/local/bin/madz-firstboot $R/usr/local/bin/madz-warm $R/usr/local/bin/madz-persist $R/usr/local/bin/madz-say \
  $R/usr/local/bin/madz-timemachine $R/usr/local/bin/madz-android $R/usr/local/bin/madz-mesh $R/usr/local/bin/madz-faceunlock $R/usr/local/bin/madz-wallpaper $R/etc/profile.d/madz.sh
echo "== unit tests"
python3 tests/test_madz.py
echo "ALL GOOD"
