#!/bin/bash
# Static checks + unit tests that run anywhere (no ISO build needed).
set -euo pipefail
cd "$(dirname "$0")/.."
R=config/includes.chroot
echo "== python syntax"
python3 -m py_compile $R/usr/lib/madz/*.py $R/usr/local/bin/madz $R/usr/local/bin/jarvis $R/usr/local/bin/madz-hackpad $R/usr/local/bin/madz-vpn $R/usr/local/bin/madz-spotlight $R/usr/local/bin/madz-voice $R/usr/local/bin/madz-theme $R/usr/local/bin/madz-vision $R/usr/local/bin/madz-hub $R/usr/local/bin/madz-pet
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
echo "== madzu 3D pet scene present"
python3 - "$R" <<'PY'
import os, sys
R = sys.argv[1]
d = R + "/usr/share/madz/pet/3d"
html = d + "/pet3d.html"
three = d + "/three.module.min.js"
assert os.path.exists(html), "pet3d.html missing"
assert os.path.getsize(three) > 100000, "three.module.min.js missing/too small"
s = open(html).read()
assert "importmap" in s and "./three.module.min.js" in s, "three not bundled locally"
for tok in ("window.madzu", "setState", "speak", "__madzuReady"):
    assert tok in s, "scene api missing: " + tok
assert os.path.exists(R + "/usr/share/madz/pet/madzu.png"), "sprite fallback png missing"
# real-model loader (madzu.glb is optional; procedural puppy is the fallback)
for f in ("madzu_glb.js", "GLTFLoader.js", "BufferGeometryUtils.js", "meshopt_decoder.module.js"):
    assert os.path.exists(d + "/" + f), f + " missing"
assert "./madzu_glb.js" in s and "./madzu.glb" in s, "pet3d.html does not load madzu.glb"
g = d + "/madzu.glb"
if os.path.exists(g):
    assert open(g, "rb").read(4) == b"glTF", "madzu.glb is not a binary glTF"
    assert os.path.getsize(g) < 25 * 1024 * 1024, "madzu.glb too big for a desktop pet (run tools/optimize-pet-model.sh)"
# 2D "3D toy" puppy scene the desktop pet loads
sv = R + "/usr/share/madz/pet/svg/madzu.html"
assert os.path.exists(sv), "svg puppy scene missing"
t = open(sv).read()
for tok in ("window.madzu", "setState", "speak", "look(", "__madzuReady", "poseSit", "poseWalk", "poseSleep"):
    assert tok in t, "svg puppy api missing: " + tok
assert t.count("{") == t.count("}"), "svg puppy: unbalanced braces"
# cute smooth 3D puppy (signed-distance shader) = the default desktop pet
cu = R + "/usr/share/madz/pet/sdf/madzu.html"
assert os.path.exists(cu), "cute 3D puppy scene missing"
c = open(cu).read()
for tok in ("window.madzu", "setState", "speak", "look(", "__madzuReady", "sit:", "stand:", "lie:", "gl_FragColor"):
    assert tok in c, "cute puppy api missing: " + tok
assert c.count("{") == c.count("}"), "cute puppy: unbalanced braces"
pg = open(R + "/usr/lib/madz/pet_gui.py").read()
assert "/usr/share/madz/pet/3d/pet3d.html" in pg, "pet_gui does not load the 3D pet scene"
import json
assert json.load(open(d + "/madzu.json")).get("rig") in ("biped", None), "madzu.json rig must be biped or unset"
assert os.path.exists(d + "/madzu.glb") and os.path.exists(d + "/MODEL-CREDITS.txt"), "pet model or its credits file missing"
print("pet scenes ok")
PY
echo "== shellcheck"
shellcheck -S warning auto/* build.sh tests/run.sh cloud/start.sh cloud/deploy.sh config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary \
  $R/usr/local/bin/madz-update $R/usr/local/bin/madz-firstboot $R/usr/local/bin/madz-warm $R/usr/local/bin/madz-persist $R/usr/local/bin/madz-say \
  $R/usr/local/bin/madz-timemachine $R/usr/local/bin/madz-android $R/usr/local/bin/madz-mesh $R/usr/local/bin/madz-faceunlock $R/usr/local/bin/madz-wallpaper $R/etc/profile.d/madz.sh
echo "== unit tests"
python3 tests/test_madz.py
echo "ALL GOOD"
