# Madzu desktop pet model: Golden Shadow

- `golden_shadow_reference_mascot.glb`: the static source mascot (separately named rigid parts).
- `bake_rig.html`: builds a joint hierarchy (root, pelvis, spine, neck, head, upper_arm/forearm/hand, thigh/shin/foot L+R)
  from the part names, bakes the clips **Idle, Walk, Run, Jump, Sit, Sleep, Wave, Dance, Upgrade** at 30 fps and exports
  `golden_shadow_rigged_animated.glb` with GLTFExporter. Serve a folder holding this page, the source GLB as `mascot.glb`,
  `three.module.min.js`, `GLTFLoader.js`, `GLTFExporter.js` (+ their utils) over http and open it; the GLB is in `window.__out` (base64).
  No Blender needed.
- `golden_shadow_rig_export_blender.py` / `README_blender.txt`: the equivalent Blender route (reference).
- Ship: `tools/optimize-pet-model.sh golden_shadow_rigged_animated.glb` writes the meshopt-compressed
  `config/includes.chroot/usr/share/madz/pet/3d/madzu.glb`. `madzu.json` sets orientation, size and an extra fill light.

The pet maps its states to clips by name: idle, walk, run, jump, sit, sleep, talk to Wave, dance to Dance.
