"""Shared building blocks for the lightning short (Blender 4.5 + MPFB2).

Scene scripts do:  sys.path.insert(0, dirname(__file__)); from common import *
Command line (after --):  --engine CYCLES|EEVEE  --out DIR  --chunk I --chunks N  [--fast] [--still FRAME]
"""
import importlib
import math
import os
import random
import sys
import time
import traceback

import bpy
from mathutils import Quaternion, Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return ARGV[ARGV.index(name) + 1] if name in ARGV else default


ENGINE = arg("--engine", "CYCLES").upper()
OUT = os.path.abspath(arg("--out", "renders"))
FAST = "--fast" in ARGV
WIDE = "--wide" in ARGV  # 16:9 long videos
FPS = 24
os.makedirs(OUT, exist_ok=True)
scene = bpy.context.scene


def mpfb(path, key):
    for name in list(sys.modules):
        if name.endswith(path):
            return getattr(importlib.import_module(name), key)
    raise ImportError(path)


HumanService = mpfb("mpfb.services.humanservice", "HumanService")
AssetService = mpfb("mpfb.services.assetservice", "AssetService")
Props = mpfb("mpfb.entities.objectproperties", "HumanObjectProperties")
TargetService = mpfb("mpfb.services.targetservice", "TargetService")


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def mat(name, color, rough=0.6, emit=None, strength=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try:
                setattr(m, attr, val)
            except Exception:
                pass
    return m


# ------------------------------------------------------------------ human
def pick(subdir, keywords, ext="mhclo"):
    AssetService.update_asset_list(asset_subdir=subdir, asset_type=ext)
    items = AssetService.get_asset_list(asset_subdir=subdir, asset_type=ext)
    names = sorted(items.keys())
    for kw in keywords:  # exact label first, then prefix ("male" must not match "female")
        for test in (lambda n: n.lower() == kw, lambda n: n.lower().startswith(kw)):
            for n in names:
                if test(n):
                    print(f"[assets] {subdir}: using {n}")
                    return items[n]["full_path"]
    print(f"[assets] {subdir}: none of {keywords} in {names}")
    return None


def build_hero(outfit="male casualsuit02", rig_type="default", macros=None):
    """rig_type="mixamo" gives Mixamo bone names, so library.mixamo_drive() can play mocap clips on him."""
    """The hero: young man, short hair, casual clothes. Returns (basemesh, rig)."""
    human = HumanService.create_human()
    mac = {"gender": 1.0, "age": 0.5, "muscle": 0.6, "weight": 0.5, "height": 0.55,
           "african": 0.15, "asian": 0.15, "caucasian": 0.7}
    mac.update(macros or {})
    for k, v in mac.items():
        try:
            Props.set_value(k, v, entity_reference=human)
        except Exception as e:
            print("[warn] prop", k, e)
    TargetService.reapply_macro_details(human)
    rig = HumanService.add_builtin_rig(human, rig_type)
    skin = pick("skins", ["young caucasian male", "middleage caucasian male"], ext="mhmat")
    if skin:
        try:
            HumanService.set_character_skin(skin, human, skin_type="ENHANCED_SSS")
        except Exception:
            traceback.print_exc()
    for subdir, kws, atype in [
        ("eyes", ["high-poly", "low-poly"], "Eyes"),
        ("eyebrows", ["eyebrow001"], "Eyebrows"),
        ("eyelashes", ["eyelashes01"], "Eyelashes"),
        ("teeth", ["teeth base"], "Teeth"),
        ("hair", ["short02", "short"], "Hair"),
        ("clothes", [outfit, "male casualsuit01"], "Clothes"),
        ("clothes", ["shoes01", "shoes"], "Clothes"),
    ]:
        p = pick(subdir, kws)
        if p:
            try:
                HumanService.add_mhclo_asset(p, human, asset_type=atype)
            except Exception:
                traceback.print_exc()
    bpy.context.view_layer.update()
    return human, rig


def head_top(human):
    return max((human.matrix_world @ v.co).z for v in human.data.vertices)


# ------------------------------------------------------------------ face expressions
# MakeHuman's expression unit targets (shipped inside MPFB) loaded as shape keys. Each gets an
# ARKit face-unit name, only so MPFB's FaceService copies it onto eyelashes, eyebrows and teeth.
FACE_UNITS = {
    "blink_l": ("eye-left-closure", "eyeBlinkLeft"), "blink_r": ("eye-right-closure", "eyeBlinkRight"),
    "wide_l": ("eye-left-opened-up", "eyeWideLeft"), "wide_r": ("eye-right-opened-up", "eyeWideRight"),
    "squint_l": ("eye-left-slit", "eyeSquintLeft"), "squint_r": ("eye-right-slit", "eyeSquintRight"),
    "brow_down_l": ("eyebrows-left-down", "browDownLeft"), "brow_down_r": ("eyebrows-right-down", "browDownRight"),
    "brow_in_l": ("eyebrows-left-inner-up", "browInnerUp"), "brow_in_r": ("eyebrows-right-inner-up", "cheekPuff"),
    "brow_up_l": ("eyebrows-left-up", "browOuterUpLeft"), "brow_up_r": ("eyebrows-right-up", "browOuterUpRight"),
    "jaw": ("mouth-open", "jawOpen"),
    "grimace": ("mouth-retraction", "mouthStretchLeft"),
    "smile": ("mouth-corner-puller", "mouthSmileLeft"),
    "frown": ("mouth-depression", "mouthFrownLeft"),
    "press": ("mouth-compression", "mouthPressLeft"),
    "sneer_l": ("nose-left-elevation", "noseSneerLeft"), "sneer_r": ("nose-right-elevation", "noseSneerRight"),
    "neck": ("neck-platysma", "mouthShrugLower"),
}


def _both(name, v):
    return {f"{name}_l": v, f"{name}_r": v}


EXPRESSIONS = {
    "calm": {},
    "worried": {**_both("brow_in", 0.9), **_both("wide", 0.25), "frown": 0.35, "press": 0.3},
    "surprise": {**_both("wide", 1.0), **_both("brow_up", 1.0), **_both("brow_in", 0.4), "jaw": 0.45},
    "pain": {**_both("blink", 0.85), **_both("brow_down", 0.9), **_both("sneer", 0.7), "grimace": 1.0,
             "jaw": 0.25, "neck": 0.8},
    "scream": {**_both("squint", 0.7), **_both("brow_in", 0.9), **_both("brow_down", 0.4), "jaw": 1.0,
               "grimace": 0.6, "neck": 1.0},
    "out": {**_both("blink", 1.0), "jaw": 0.18},
    "relief": {"smile": 0.9, **_both("squint", 0.3), **_both("brow_up", 0.35), "jaw": 0.1},
}


class Face:
    """face = Face(human); face.key(frame, "pain"); face.blink(frame). Silently does nothing if targets are missing."""

    def __init__(self, human):
        self.human, self.keys, self.cur = human, {}, {}
        ts_mod = next(m for n, m in sys.modules.items() if n.endswith("mpfb.services.targetservice"))
        base = os.path.join(os.path.dirname(os.path.dirname(ts_mod.__file__)), "data", "targets", "expression", "units")
        folder = os.path.join(base, "caucasian")
        if not os.path.isdir(folder):
            print("[face] no expression targets at", folder)
            return
        if not human.data.shape_keys:
            human.shape_key_add(name="Basis", from_mix=False)
        for unit, (fname, key) in FACE_UNITS.items():
            p = os.path.join(folder, fname + ".target.gz")
            if os.path.exists(p):
                try:
                    TargetService.load_target(human, p, weight=0.0, name=key)
                    self.keys[unit] = key
                except Exception:
                    traceback.print_exc()
        try:  # copy the shapes onto lashes / brows / teeth so they move with the face
            mpfb("mpfb.services.faceservice", "FaceService").interpolate_targets(human)
        except Exception:
            traceback.print_exc()
        root = human.parent or human
        self.meshes = [o for o in [human] + list(root.children_recursive)
                       if o.type == "MESH" and o.data.shape_keys]
        print(f"[face] {len(self.keys)} units on {[o.name for o in self.meshes]}")

    def _set(self, frame, values):
        for unit, key in self.keys.items():
            v = values.get(unit, 0.0)
            for o in self.meshes:
                kb = o.data.shape_keys.key_blocks.get(key)
                if kb:
                    kb.value = v
                    kb.keyframe_insert("value", frame=frame)

    def key(self, frame, expr, amount=1.0, mix=None):
        vals = {u: v * amount for u, v in EXPRESSIONS[expr].items()}
        for u, v in (mix or {}).items():
            vals[u] = v
        self.cur = vals
        self._set(frame, vals)

    def blink(self, frame):
        base = dict(self.cur)
        shut = dict(base, blink_l=1.0, blink_r=1.0)
        self._set(frame - 2, base)
        self._set(frame, shut)
        self._set(frame + 3, base)


# ------------------------------------------------------------------ posing (world-space, keyframeable)
def bone(rig, *names):
    for n in names:
        pb = rig.pose.bones.get(n)
        if pb:
            pb.rotation_mode = "QUATERNION"
            return pb
    return None


def world_rotate(rig, pb, q):
    """Rotate a pose bone by world-space quaternion q (on top of its current pose)."""
    m = (rig.matrix_world.to_quaternion() @ pb.matrix.to_quaternion())
    pb.rotation_quaternion = pb.rotation_quaternion @ (m.inverted() @ q @ m)
    bpy.context.view_layer.update()


def aim_bone(rig, pb, direction, iters=3):
    """Point a bone (head->tail) along a world direction."""
    want = Vector(direction).normalized()
    for _ in range(iters):
        cur = (rig.matrix_world.to_3x3() @ (pb.tail - pb.head)).normalized()
        world_rotate(rig, pb, cur.rotation_difference(want))


def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.context.view_layer.update()


def key_pose(rig, frame, pose_fn):
    """Build a pose from rest with pose_fn(rig) and keyframe every bone's rotation at frame."""
    reset_pose(rig)
    pose_fn(rig)
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=frame)


# ------------------------------------------------------------------ environment
def storm_field(seed=4):
    """Night storm field: Poly Haven grass ground, sky and pine trees; falls back to the procedural set."""
    try:
        return storm_field_ph(seed)
    except Exception:
        traceback.print_exc()
        print("[polyhaven] failed, using procedural field")
        return storm_field_procedural(seed)


def storm_field_ph(seed=4):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from polyhaven import ph_hdri, ph_material, ph_model, ph_place
    world = ph_hdri("kloofendal_overcast_puresky", "2k", strength=1.0, tint=(0.62, 0.64, 0.7))
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
    ground = bpy.context.object
    gm = ph_material("sparse_grass", "1k", scale=400 / 2.5, name="Grass")
    b = gm.node_tree.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.7  # wet
    ground.data.materials.append(gm)
    rnd = random.Random(seed)
    pine = ph_model("pine_tree_01", "1k")
    for _ in range(45):
        ph_place(pine, (rnd.uniform(-60, 60), rnd.uniform(22, 70), 0), rnd.uniform(0, 6.28), rnd.uniform(0.8, 1.4))
    grass = ph_model("grass_medium_01", "1k")
    for _ in range(260):  # clumps around the hero, none right on his feet
        x, y = rnd.uniform(-9, 9), rnd.uniform(-6, 9)
        if abs(x) < 0.7 and -0.6 < y < 2.2:  # where he stands and lies
            continue
        ph_place(grass, (x, y, 0), rnd.uniform(0, 6.28), rnd.uniform(0.7, 1.3))
    print("[polyhaven] storm field ready")
    return world


def storm_field_procedural(seed=4):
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
    bsdf.inputs["Roughness"].default_value = 0.45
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

    rnd = random.Random(seed)
    leaf = mat("Leaves", (0.015, 0.035, 0.015), rough=0.9)
    bark = mat("Bark", (0.03, 0.02, 0.015), rough=1)
    for _ in range(55):
        x, y, h = rnd.uniform(-70, 70), rnd.uniform(40, 80), rnd.uniform(6, 13)
        bpy.ops.mesh.primitive_cylinder_add(radius=h * 0.025, depth=h * 0.35, location=(x, y, h * 0.17), vertices=8)
        bpy.context.object.data.materials.append(bark)
        if rnd.random() < 0.5:
            for k in range(3):
                bpy.ops.mesh.primitive_cone_add(radius1=h * (0.32 - k * 0.08), depth=h * 0.45, vertices=10,
                                                location=(x, y, h * (0.35 + k * 0.2)))
                bpy.context.object.data.materials.append(leaf)
        else:
            for _ in range(4):
                bpy.ops.mesh.primitive_ico_sphere_add(radius=h * rnd.uniform(0.18, 0.26), subdivisions=2,
                    location=(x + rnd.uniform(-1, 1) * h * 0.15, y + rnd.uniform(-1, 1) * h * 0.1,
                              h * rnd.uniform(0.55, 0.8)))
                bpy.context.object.data.materials.append(leaf)
    return world


def rain(area=(-6, 6, -9, 6), height=14, n=3000, seed=11):
    """Rain streak mesh covering z 0..height; animate_rain() slides it down and wraps."""
    m = mat("Rain", (0.7, 0.75, 0.85), rough=0.1, emit=(0.6, 0.7, 0.9), strength=0.6, alpha=0.35)
    verts, faces = [], []
    rr = random.Random(seed)
    for _ in range(n):
        x, y, z = rr.uniform(area[0], area[1]), rr.uniform(area[2], area[3]), rr.uniform(0, height)
        L, w = rr.uniform(0.25, 0.5), 0.004
        b = len(verts)
        verts += [(x - w, y, z), (x + w, y, z), (x + w + 0.03, y, z + L), (x - w + 0.03, y, z + L)]
        faces.append((b, b + 1, b + 2, b + 3))
    me = bpy.data.meshes.new("Rain")
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new("Rain", me)
    ob.data.materials.append(m)
    scene.collection.objects.link(ob)
    return ob


def animate_rain(ob, f0, f1, speed=9.0, wrap=7.0):
    for f in range(f0, f1 + 1):
        ob.location.z = -(((f / FPS) * speed) % wrap)
        ob.keyframe_insert("location", index=2, frame=f)
    for fc in _fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves") and len(act.fcurves):
        return list(act.fcurves)
    out = []  # Blender 4.4+ layered actions
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                out += list(bag.fcurves)
    return out


# ------------------------------------------------------------------ lightning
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


def _curve(points, radius, name):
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


def lightning(top, hit, seed=7):
    """Returns (objects, material). Animate visibility with key_visible and brightness via the material."""
    glow = mat("Bolt", (1, 1, 1), emit=(0.8, 0.88, 1.0), strength=25)
    rnd = random.Random(seed)
    k_ = min(1.0, (Vector(top) - Vector(hit)).length / 40.0)  # short bolts get smaller zig-zags
    main = bolt_points(Vector(top), Vector(hit), 70, 1.6 * k_, seed)
    obs = [_curve(main, 0.012, "Bolt")]
    for k, idx in enumerate((10, 18, 27, 38, 47)):
        a = main[idx]
        b = a + Vector((rnd.uniform(-5, 5), rnd.uniform(-2, 2), -rnd.uniform(3, 7))) * k_
        obs.append(_curve(bolt_points(a, b, 22, 0.7 * k_, seed + 20 + k), 0.005, f"Branch{k}"))
    for o in obs:
        o.data.materials.append(glow)
    return obs, glow


def key_grow(obs, f0, f1):
    """Bolt leader descending: each curve draws from its start to its end between f0 and f1."""
    for o in obs:
        o.data.bevel_factor_mapping_end = "SPLINE"
        o.data.bevel_factor_end = 0.0
        o.data.keyframe_insert("bevel_factor_end", frame=f0)
        o.data.bevel_factor_end = 1.0
        o.data.keyframe_insert("bevel_factor_end", frame=f1)


def label(cam, text, frame_in, dist=2.0, height=0.62, size=0.085, color=(1.0, 0.85, 0.25), frame_out=None):
    """Big glowing on-screen text parented to the camera (upper third), pops in at frame_in."""
    cu = bpy.data.curves.new("Label", "FONT")
    cu.body = text
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    half_h = dist * 12.0 / cam.data.lens
    frame_w = 2 * half_h * (16 / 9 if WIDE else 9 / 16)
    cu.size = size * 0.9 * 2 * half_h  # letter height as a share of the frame height
    cu.extrude = 0.02 * cu.size
    ob = bpy.data.objects.new("Label", cu)
    scene.collection.objects.link(ob)
    ob.parent = cam
    ob.location = (0, height * half_h, -dist)
    m = mat("LabelMat", color, rough=0.4, emit=color, strength=4.0)
    ob.data.materials.append(m)
    bpy.context.view_layer.update()
    fit = min(1.0, 0.86 * frame_w / max(1e-6, ob.dimensions.x))  # never wider than 86% of the frame
    ob.scale = (0, 0, 0)
    ob.keyframe_insert("scale", frame=frame_in - 1)
    for df, s in ((2, 1.12 * fit), (5, fit)):
        ob.scale = (s, s, s)
        ob.keyframe_insert("scale", frame=frame_in + df)
    if frame_out:
        ob.keyframe_insert("scale", frame=frame_out - 3)
        ob.scale = (0, 0, 0)
        ob.keyframe_insert("scale", frame=frame_out)
    return ob


def key_visible(obs, frames_on):
    """frames_on: list of (start, end) ranges where the objects render."""
    allf = sorted({f for a, b in frames_on for f in (a - 1, a, b, b + 1)})
    for o in obs:
        for f in allf:
            on = any(a <= f <= b for a, b in frames_on)
            o.hide_render = not on
            o.hide_viewport = not on
            o.keyframe_insert("hide_render", frame=f)
            o.keyframe_insert("hide_viewport", frame=f)


def key_value(owner, path, keys, idblock=None, interp="CONSTANT"):
    """Keyframe owner.<path> at [(frame, value)]. idblock = the ID holding the animation
    (the material/world for node sockets, the light data for lights), used to set interpolation."""
    for f, v in keys:
        setattr(owner, path, v)
        owner.keyframe_insert(path, frame=f)
    for fc in _fcurves(idblock or owner):
        if path in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = interp


def lights(head_z):
    bpy.ops.object.light_add(type="POINT", location=(0.1, -0.3, head_z + 0.4))
    flash = bpy.context.object.data
    flash.energy = 0
    flash.color = (0.75, 0.85, 1.0)
    flash.shadow_soft_size = 0.3
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(60), 0, math.radians(30)))
    moon = bpy.context.object.data
    moon.energy = 1.6  # soft daylight through storm clouds
    moon.color = (0.95, 0.96, 1.0)
    bpy.ops.object.light_add(type="AREA", location=(-3, -4, 3))
    fill = bpy.context.object
    fill.data.energy = 120
    fill.data.size = 4
    fill.data.color = (0.85, 0.9, 1.0)
    fill.rotation_euler = (math.radians(60), 0, math.radians(-35))
    return flash, moon


# ------------------------------------------------------------------ camera
def camera(name, lens=35):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 24
    ob = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(ob)
    scene.camera = ob
    return ob


def key_camera(cam, frame, loc, look, lens=None, roll=0.0):
    cam.location = loc
    d = Vector(look) - Vector(loc)
    cam.rotation_mode = "XYZ"
    e = d.to_track_quat("-Z", "Y").to_euler()
    e.rotate_axis("Z", math.radians(roll))
    cam.rotation_euler = e
    cam.keyframe_insert("location", frame=frame)
    cam.keyframe_insert("rotation_euler", frame=frame)
    if lens:
        cam.data.lens = lens
        cam.data.keyframe_insert("lens", frame=frame)


def smooth_keys(*idblocks):
    for idb in idblocks:
        for fc in _fcurves(idb):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.easing = "AUTO"


# ------------------------------------------------------------------ render
def render_setup(f0, f1):
    scene.render.fps = FPS
    scene.frame_start, scene.frame_end = f0, f1
    w, h = (540, 960) if FAST else (1080, 1920)
    scene.render.resolution_x, scene.render.resolution_y = (h, w) if WIDE else (w, h)
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.4
    if ENGINE.startswith("CYCLES"):
        scene.render.engine = "CYCLES"
        c = scene.cycles
        c.device = "CPU"
        c.samples = 16 if FAST else 64
        c.adaptive_threshold = 0.05
        c.use_denoising = True
        c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 4, 2, 2
        c.transparent_max_bounces = 6
        c.transmission_bounces = 2
    else:
        for name in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                scene.render.engine = name
                break
            except TypeError:
                continue
        ee = scene.eevee
        for attr, val in (("taa_render_samples", 12 if FAST else 64), ("use_raytracing", not FAST)):
            if hasattr(ee, attr):
                setattr(ee, attr, val)
    # glow on the bolt
    scene.use_nodes = True
    ct = scene.node_tree
    rl = ct.nodes.get("Render Layers") or ct.nodes.new("CompositorNodeRLayers")
    comp = ct.nodes.get("Composite") or ct.nodes.new("CompositorNodeComposite")
    glare = ct.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    for attr, val in (("quality", "HIGH"), ("threshold", 3.0), ("size", 7)):
        try:
            setattr(glare, attr, val)
        except Exception:
            pass
    ct.links.new(rl.outputs["Image"], glare.inputs["Image"])
    ct.links.new(glare.outputs["Image"], comp.inputs["Image"])


def render_chunk(prefix):
    """Render this job's share of frames (--chunk I of --chunks N) to OUT/prefix_####.png."""
    still = arg("--still")
    if still:
        frames = [int(x) for x in still.split(",")]
    else:
        n, i = int(arg("--chunks", 1)), int(arg("--chunk", 0))
        allf = list(range(scene.frame_start, scene.frame_end + 1))
        size = math.ceil(len(allf) / n)
        frames = allf[i * size:(i + 1) * size]
    print(f"[render] {ENGINE} fast={FAST} frames {frames[0]}..{frames[-1]} ({len(frames)})")
    for f in frames:
        t0 = time.time()
        scene.frame_set(f)
        scene.render.filepath = os.path.join(OUT, f"{prefix}_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        print(f"[timing] frame {f}: {time.time() - t0:.1f}s", flush=True)
