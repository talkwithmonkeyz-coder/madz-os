# Golden Shadow - Blender rig + animation + GLB export
# Run in Blender 4.x: blender --background --python golden_shadow_rig_export.py
# Input GLB must be in the same folder as this script.

import bpy
import math
from mathutils import Vector

BASE = bpy.path.abspath("//")
INPUT_GLB = BASE + "golden_shadow_reference_mascot.glb"
OUTPUT_GLB = BASE + "golden_shadow_rigged_animated.glb"

# Reset scene
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

# Import the existing character
bpy.ops.import_scene.gltf(filepath=INPUT_GLB)
mesh_objects = [o for o in bpy.context.scene.objects if o.type == "MESH"]

# Build a compact robot-style segmented humanoid rig.
arm_data = bpy.data.armatures.new("GoldenShadow_Rig")
arm = bpy.data.objects.new("GoldenShadow_Rig", arm_data)
bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")

bones = {}
def add_bone(name, head, tail, parent=None):
    b = arm_data.edit_bones.new(name)
    b.head = Vector(head)
    b.tail = Vector(tail)
    if parent:
        b.parent = bones[parent]
        b.use_connect = False
    bones[name] = b

add_bone("root", (0, 0, 0), (0, 0.25, 0))
add_bone("pelvis", (0, 0.45, 0), (0, 0.78, 0), "root")
add_bone("spine", (0, 0.78, 0), (0, 1.48, 0), "pelvis")
add_bone("neck", (0, 1.48, 0), (0, 1.85, 0), "spine")
add_bone("head", (0, 1.85, 0), (0, 2.85, 0), "neck")

for side, sign in [("L", -1), ("R", 1)]:
    add_bone(f"upper_arm.{side}", (sign*0.68, 1.48, 0), (sign*1.02, 1.08, 0.05), "spine")
    add_bone(f"forearm.{side}", (sign*1.02, 1.08, 0.05), (sign*1.18, 0.72, 0.12), f"upper_arm.{side}")
    add_bone(f"hand.{side}", (sign*1.18, 0.72, 0.12), (sign*1.28, 0.48, 0.22), f"forearm.{side}")
    add_bone(f"thigh.{side}", (sign*0.34, 0.45, 0), (sign*0.36, 0.02, 0), "pelvis")
    add_bone(f"shin.{side}", (sign*0.36, 0.02, 0), (sign*0.37, -0.34, 0.02), f"thigh.{side}")
    add_bone(f"foot.{side}", (sign*0.37, -0.34, 0.02), (sign*0.37, -0.52, 0.35), f"shin.{side}")

bpy.ops.object.mode_set(mode="OBJECT")

# Attach separate robot shell parts rigidly to the closest matching bones.
# This is suitable for a segmented robot mascot; it is not soft-skin deformation.
def bone_for_object(name):
    n = name.lower()
    if any(k in n for k in ["head", "face", "visor", "helmet", "crown", "eye", "smile", "headphone"]):
        return "head"
    if any(k in n for k in ["neck"]):
        return "neck"
    if any(k in n for k in ["upper torso", "chest", "emblem", "chest side", "waist", "belt"]):
        return "spine" if not any(k in n for k in ["waist", "belt"]) else "pelvis"
    if "shoulder" in n:
        return "upper_arm.L" if n.startswith("l ") else "upper_arm.R"
    if "upper arm" in n or "elbow" in n:
        return "upper_arm.L" if n.startswith("l ") else "upper_arm.R"
    if "forearm" in n or "wrist" in n:
        return "forearm.L" if n.startswith("l ") else "forearm.R"
    if any(k in n for k in ["palm", "finger", "thumb", "fingertip"]):
        return "hand.L" if n.startswith("l ") else "hand.R"
    if any(k in n for k in ["hip", "thigh"]):
        return "thigh.L" if n.startswith("l ") else "thigh.R"
    if "knee" in n or "shin" in n:
        return "shin.L" if n.startswith("l ") else "shin.R"
    if "sneaker" in n:
        return "foot.L" if n.startswith("l ") else "foot.R"
    return "spine"

for obj in mesh_objects:
    target = bone_for_object(obj.name)
    world = obj.matrix_world.copy()
    obj.parent = arm
    obj.parent_type = "BONE"
    obj.parent_bone = target
    obj.matrix_world = world

# Helpers for keyframed pose actions.
def clear_animation():
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.location = (0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.scale = (1, 1, 1)

def key_all(frame):
    for pb in arm.pose.bones:
        pb.keyframe_insert(data_path="location", frame=frame, group=pb.name)
        pb.keyframe_insert(data_path="rotation_euler", frame=frame, group=pb.name)
        pb.keyframe_insert(data_path="scale", frame=frame, group=pb.name)

def make_action(name, frames, pose_fn):
    clear_animation()
    action = bpy.data.actions.new(name)
    arm.animation_data_create()
    arm.animation_data.action = action
    for frame in frames:
        bpy.context.scene.frame_set(frame)
        clear_animation()
        pose_fn(frame)
        key_all(frame)
    # Push action to NLA so multiple named clips export in one GLB.
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, action.frame_range[0], action)
    strip.blend_type = "REPLACE"
    strip.extrapolation = "NOTHING"
    arm.animation_data.action = None

def rot(bone, xyz):
    arm.pose.bones[bone].rotation_euler = xyz

def idle(f):
    t = (f - 1) / 24.0
    arm.pose.bones["spine"].location.y = 0.025 * math.sin(t * math.tau)
    rot("head", (0, 0, math.radians(2) * math.sin(t * math.tau)))

def wave(f):
    phase = (f - 1) / 20.0
    rot("upper_arm.R", (math.radians(-25), 0, math.radians(-65)))
    rot("forearm.R", (0, math.radians(15), math.radians(-25 + 35*math.sin(phase*math.tau*2))))
    rot("hand.R", (0, 0, math.radians(10*math.sin(phase*math.tau*2))))

def walk(f):
    phase = (f - 1) / 24.0 * math.tau
    for s, sign in [("L", 1), ("R", -1)]:
        rot(f"thigh.{s}", (math.radians(25*sign*math.sin(phase)), 0, 0))
        rot(f"shin.{s}", (math.radians(max(0, 22*math.sin(phase + (0 if s=="L" else math.pi)))), 0, 0))
        rot(f"upper_arm.{s}", (math.radians(-18*sign*math.sin(phase)), 0, 0))

def run(f):
    phase = (f - 1) / 18.0 * math.tau
    for s, sign in [("L", 1), ("R", -1)]:
        rot(f"thigh.{s}", (math.radians(38*sign*math.sin(phase)), 0, 0))
        rot(f"shin.{s}", (math.radians(32*max(0, math.sin(phase + (0 if s=="L" else math.pi)))), 0, 0))
        rot(f"upper_arm.{s}", (math.radians(-30*sign*math.sin(phase)), 0, 0))
    arm.pose.bones["root"].location.y = 0.05 * abs(math.sin(phase*2))

def jump(f):
    t = (f - 1) / 24.0
    arm.pose.bones["root"].location.y = 0.65 * math.sin(math.pi*t)
    for s in ["L", "R"]:
        rot(f"thigh.{s}", (math.radians(-22), 0, 0))
        rot(f"shin.{s}", (math.radians(35), 0, 0))
    rot("upper_arm.L", (0, 0, math.radians(55)))
    rot("upper_arm.R", (0, 0, math.radians(-55)))

def dance(f):
    t = (f - 1) / 32.0 * math.tau
    arm.pose.bones["spine"].rotation_euler.z = math.radians(12*math.sin(t))
    for s, sign in [("L", 1), ("R", -1)]:
        rot(f"upper_arm.{s}", (0, 0, math.radians(55*sign*math.sin(t))))
        rot(f"thigh.{s}", (math.radians(18*sign*math.sin(t)), 0, 0))
    arm.pose.bones["root"].location.y = 0.10 * abs(math.sin(t*2))

def upgrade(f):
    t = (f - 1) / 36.0
    arm.pose.bones["root"].scale = (1 + 0.16*math.sin(math.pi*t),)*3
    rot("head", (0, 0, math.radians(8*math.sin(math.pi*t))))
    rot("upper_arm.L", (0, 0, math.radians(30*math.sin(math.pi*t))))
    rot("upper_arm.R", (0, 0, math.radians(-30*math.sin(math.pi*t))))
    arm.pose.bones["spine"].location.y = 0.12*math.sin(math.pi*t)

make_action("Idle", [1, 13, 25], idle)
make_action("Wave", [1, 6, 11, 16, 21], wave)
make_action("Walk", [1, 7, 13, 19, 25], walk)
make_action("Run", [1, 5, 10, 14, 19], run)
make_action("Jump", [1, 7, 13, 19, 25], jump)
make_action("Dance", [1, 9, 17, 25, 33], dance)
make_action("Upgrade", [1, 10, 19, 28, 37], upgrade)

# Export rig and all NLA animation strips as a single GLB.
bpy.ops.object.select_all(action="DESELECT")
arm.select_set(True)
for obj in mesh_objects:
    obj.select_set(True)
bpy.context.view_layer.objects.active = arm

bpy.ops.export_scene.gltf(
    filepath=OUTPUT_GLB,
    export_format="GLB",
    use_selection=True,
    export_animations=True,
    export_nla_strips=True,
    export_anim_single_armature=True,
    export_force_sampling=True,
    export_apply=False
)
print("Exported:", OUTPUT_GLB)
