#!/bin/sh
# Shrink a big .glb (e.g. a 150 MB image->3D puppy) into a light desktop-pet model.
#   tools/optimize-pet-model.sh input.glb [out.glb] [simplify-ratio]
# Result: meshopt-compressed geometry, WebP textures capped at 1024px, ~50k tris.
set -eu
IN="$1"; OUT="${2:-config/includes.chroot/usr/share/madz/pet/3d/madzu.glb}"; RATIO="${3:-auto}"
GT="npx --yes @gltf-transform/cli@4"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
$GT inspect "$IN" > "$TMP/inspect.txt" 2>&1 || true
if [ "$RATIO" = auto ]; then
  # aim for ~60k triangles
  # sum glPrimitives (triangles) column of the MESHES table
  TRIS=$(sed 's/\x1b\[[0-9;]*m//g' "$TMP/inspect.txt" | awk -F'│' '/TRIANGLES/ {gsub(/[ ,]/,"",$6); t+=$6} END {print t+0}')
  RATIO=$(node -e 'const t=+process.argv[1]; console.log(t>60000?(60000/t).toFixed(4):1)' "$TRIS")
  echo "triangles: $TRIS -> ratio $RATIO"
fi
$GT dedup "$IN" "$TMP/a.glb"
$GT prune "$TMP/a.glb" "$TMP/b.glb"
$GT weld "$TMP/b.glb" "$TMP/c.glb"
if [ "$RATIO" != 1 ]; then $GT simplify "$TMP/c.glb" "$TMP/d.glb" --ratio "$RATIO" --error 0.002; else cp "$TMP/c.glb" "$TMP/d.glb"; fi
$GT resize "$TMP/d.glb" "$TMP/e.glb" --width 1024 --height 1024
$GT webp "$TMP/e.glb" "$TMP/f.glb" --quality 85
$GT meshopt "$TMP/f.glb" "$OUT"
ls -la "$IN" "$OUT"
