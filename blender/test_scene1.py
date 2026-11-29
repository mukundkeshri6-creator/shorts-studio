"""Test render: realistic MPFB human in a stormy field, lightning bolt hitting his head.
Run: blender -b -P blender/test_scene1.py -- --engine EEVEE|CYCLES --out renders
Writes two stills: test_wide.png and test_close.png (1080x1920).
"""
import importlib
import math
import os
import random
import sys
import traceback

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ENGINE = argv[argv.index("--engine") + 1] if "--engine" in argv else "EEVEE"
OUT = os.path.abspath(argv[argv.index("--out") + 1] if "--out" in argv else "renders")
os.makedirs(OUT, exist_ok=True)


def mpfb(path, key):
    for name in list(sys.modules):
        if name.endswith(path):
            return getattr(importlib.import_module(name), key)
    raise ImportError(path)


HumanService = mpfb("mpfb.services.humanservice", "HumanService")
AssetService = mpfb("mpfb.services.assetservice", "AssetService")
Props = mpfb("mpfb.entities.objectproperties", "HumanObjectProperties")
TargetService = mpfb("mpfb.services.targetservice", "TargetService")

# ------------------------------------------------------------------ clean scene
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene


def mat(name, color, rough=0.6, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


# ------------------------------------------------------------------ human
def pick(subdir, keywords, ext="mhclo"):
    AssetService.update_asset_list(asset_subdir=subdir, asset_type=ext)
    items = AssetService.get_asset_list(asset_subdir=subdir, asset_type=ext)
    names = sorted(items.keys())
    print(f"[assets] {subdir}: {len(names)} -> {', '.join(names)[:900]}")
    for kw in keywords:
        for n in names:
            if kw in n.lower():
                return items[n]["full_path"]
    return None


human = HumanService.create_human()
for k, v in {"gender": 1.0, "age": 0.5, "muscle": 0.6, "weight": 0.5, "height": 0.55,
             "african": 0.15, "asian": 0.15, "caucasian": 0.7}.items():
    try:
        Props.set_value(k, v, entity_reference=human)
    except Exception as e:
        print("[warn] prop", k, e)
TargetService.reapply_macro_details(human)
rig = HumanService.add_builtin_rig(human, "default")

skin = pick("skins", ["young_caucasian_male", "caucasian_male", "male", "default"], ext="mhmat")
if skin:
    try:
        HumanService.set_character_skin(skin, human, skin_type="ENHANCED_SSS")
    except Exception:
        traceback.print_exc()

for subdir, kws, atype in [
    ("eyes", ["high-poly", "low-poly"], "Eyes"),
    ("eyebrows", ["eyebrow001", "eyebrow"], "Eyebrows"),
    ("eyelashes", ["eyelashes01", "eyelash"], "Eyelashes"),
    ("teeth", ["teeth"], "Teeth"),
    ("hair", ["short02", "short", "bob"], "Hair"),
]:
    p = pick(subdir, kws)
    if p:
        try:
            HumanService.add_mhclo_asset(p, human, asset_type=atype)
        except Exception:
            traceback.print_exc()

before = set(bpy.data.objects)
for kws in (["hoodie", "sweater", "casualsuit", "shirt", "tshirt"], ["jeans", "pants", "trouser"],
            ["shoe", "sneaker", "boot"]):
    p = pick("clothes", kws)
    if p:
        try:
            HumanService.add_mhclo_asset(p, human, asset_type="Clothes")
        except Exception:
            traceback.print_exc()
# tint the top garment red (first added clothes object)
clothes = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
if clothes:
    red = mat("RedHoodie", (0.55, 0.03, 0.03), rough=0.85)
    clothes[0].data.materials.clear()
    clothes[0].data.materials.append(red)


# arms down from the A-pose: rotate each upper arm toward world -Z
def point_bone_down(pb, outward):
    want = Vector((outward, 0.0, -1.0)).normalized()
    cur = (rig.matrix_world.to_3x3() @ (pb.tail - pb.head)).normalized()
    q = cur.rotation_difference(want)
    pb.rotation_mode = "QUATERNION"
    m = pb.matrix.to_quaternion()
    pb.rotation_quaternion = pb.rotation_quaternion @ (m.inverted() @ q @ m)


if rig:
    print("[rig] bones:", ", ".join(b.name for b in rig.pose.bones)[:1200])
    for side, out in (("L", 0.18), ("R", -0.18)):
        for name in (f"upperarm01.{side}", f"upperarm02.{side}"):
            pb = rig.pose.bones.get(name)
            if pb:
                point_bone_down(pb, out)
                bpy.context.view_layer.update()
                break

bpy.context.view_layer.update()
head_z = max((human.matrix_world @ v.co).z for v in human.data.vertices)
print("[human] top of head z =", round(head_z, 3))

# ------------------------------------------------------------------ world: stormy field
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
ground = bpy.context.object
gm = bpy.data.materials.new("Grass")
gm.use_nodes = True
nt = gm.node_tree
bsdf = nt.nodes["Principled BSDF"]
noise = nt.nodes.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 0.4
ramp = nt.nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.02, 0.05, 0.015, 1)
ramp.color_ramp.elements[1].color = (0.06, 0.12, 0.03, 1)
nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.35  # wet
ground.data.materials.append(gm)

world = bpy.data.worlds.new("Storm")
scene.world = world
world.use_nodes = True
wn = world.node_tree
bg = wn.nodes["Background"]
tc = wn.nodes.new("ShaderNodeTexCoord")
wnoise = wn.nodes.new("ShaderNodeTexNoise")
wnoise.inputs["Scale"].default_value = 2.5
wnoise.inputs["Detail"].default_value = 8
wramp = wn.nodes.new("ShaderNodeValToRGB")
wramp.color_ramp.elements[0].color = (0.010, 0.012, 0.020, 1)
wramp.color_ramp.elements[1].color = (0.09, 0.10, 0.14, 1)
wn.links.new(tc.outputs["Generated"], wnoise.inputs["Vector"])
wn.links.new(wnoise.outputs["Fac"], wramp.inputs["Fac"])
wn.links.new(wramp.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 1.0

# distant tree line silhouettes for depth
random.seed(4)
dark = mat("TreeDark", (0.01, 0.02, 0.01), rough=1)
for i in range(40):
    x = random.uniform(-60, 60)
    y = random.uniform(45, 70)
    h = random.uniform(5, 11)
    bpy.ops.mesh.primitive_cone_add(radius1=h * 0.35, depth=h, location=(x, y, h / 2))
    bpy.context.object.data.materials.append(dark)

# ------------------------------------------------------------------ lightning bolt
top = Vector((1.2, 6.0, 40.0))
hit = Vector((0.0, 0.0, head_z + 0.02))


def bolt_points(a, b, n, jitter, seed):
    rnd = random.Random(seed)
    pts = []
    for i in range(n + 1):
        t = i / n
        p = a.lerp(b, t)
        if 0 < i < n:
            j = jitter * (1 - t * 0.85)
            p += Vector((rnd.uniform(-j, j), rnd.uniform(-j, j), 0))
        pts.append(p)
    return pts


def make_bolt(points, radius, name):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 2
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, pt in zip(sp.points, points):
        p.co = (*pt, 1)
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    return ob


glow = mat("Bolt", (1, 1, 1), emit=(0.75, 0.85, 1.0), strength=60)
main = bolt_points(top, hit, 28, 2.2, 7)
make_bolt(main, 0.035, "Bolt").data.materials.append(glow)
for k, idx in enumerate((6, 11, 17)):
    a = main[idx]
    b = a + Vector((random.uniform(-6, 6), random.uniform(-3, 3), -random.uniform(5, 9)))
    make_bolt(bolt_points(a, b, 10, 1.2, 20 + k), 0.015, f"Branch{k}").data.materials.append(glow)

# ------------------------------------------------------------------ lights
bpy.ops.object.light_add(type="POINT", location=(0.1, -0.3, head_z + 0.4))
flash = bpy.context.object.data
flash.energy = 4000
flash.color = (0.75, 0.85, 1.0)
flash.shadow_soft_size = 0.3
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(60), 0, math.radians(30)))
moon = bpy.context.object.data
moon.energy = 0.6
moon.color = (0.6, 0.7, 1.0)
bpy.ops.object.light_add(type="AREA", location=(-3, -4, 3))
fill = bpy.context.object
fill.data.energy = 150
fill.data.size = 4
fill.data.color = (0.5, 0.6, 1.0)
fill.rotation_euler = (math.radians(60), 0, math.radians(-35))

# ------------------------------------------------------------------ render settings
scene.render.resolution_x, scene.render.resolution_y = 1080, 1920
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
if ENGINE.upper().startswith("CYCLES"):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
else:
    for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = name
            break
        except TypeError:
            continue
    ee = scene.eevee
    for attr, val in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", True)):
        if hasattr(ee, attr):
            setattr(ee, attr, val)
print("[render] engine:", scene.render.engine)

# compositor glare for the bolt glow
scene.use_nodes = True
ct = scene.node_tree
rl = ct.nodes.get("Render Layers") or ct.nodes.new("CompositorNodeRLayers")
comp = ct.nodes.get("Composite") or ct.nodes.new("CompositorNodeComposite")
glare = ct.nodes.new("CompositorNodeGlare")
glare.glare_type = "FOG_GLOW"
try:
    glare.quality = "HIGH"
    glare.threshold = 1.0
    glare.size = 8
except Exception:
    pass
ct.links.new(rl.outputs["Image"], glare.inputs["Image"])
ct.links.new(glare.outputs["Image"], comp.inputs["Image"])

# ------------------------------------------------------------------ cameras
def camera(name, loc, look, lens):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 24
    ob = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(ob)
    ob.location = loc
    d = Vector(look) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob


shots = {
    "test_wide": camera("Wide", (0.6, -6.5, 0.6), (0, 0, 2.4), 22),
    "test_close": camera("Close", (0.25, -1.45, head_z - 0.12), (0, 0, head_z - 0.15), 50),
}
shots["test_close"].data.dof.use_dof = True
shots["test_close"].data.dof.focus_distance = 1.45
shots["test_close"].data.dof.aperture_fstop = 2.0

for name, cam in shots.items():
    scene.camera = cam
    scene.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("[render] wrote", scene.render.filepath)
