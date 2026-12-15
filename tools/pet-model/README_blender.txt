GOLDEN SHADOW - RIG + ANIMATION EXPORT

Files:
- golden_shadow_reference_mascot.glb : input static mascot
- golden_shadow_rig_export.py : Blender automation script

How to generate the animated GLB:
1. Put both files in the same folder.
2. Install Blender 4.x.
3. Open Blender > Scripting, load golden_shadow_rig_export.py and Run Script.
   OR run:
   blender --background --python golden_shadow_rig_export.py
4. Output: golden_shadow_rigged_animated.glb

Animation clips created:
Idle, Wave, Walk, Run, Jump, Dance, Upgrade.

Important technical note:
The supplied mascot is built from separate rigid mesh pieces. This script attaches those
pieces to a humanoid-style armature as rigid bone-parented parts, suitable for a segmented
robot mascot. It does not create smooth skin-weight deformation or custom facial morph targets.
For production-grade flexible deformation, refine joint geometry/weights in Blender and
validate all exported clips in a glTF viewer.
