"""Microplastics in Your Body: 39 shots (one per narration paragraph), 16:9.

blender -b -P blender/shots/microplastics.py -- --shot N --wide [--fast] [--chunk I --chunks K] [--still F]
Shot length: projects/microplastics/build/timing.json (your recorded voice) if present, else words / story wps.
Look of the channel: deep blue studio, real anatomy, and plastic is ALWAYS small glowing cyan specks.
"""
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from common import *  # noqa: E402,F403
from library import acg_material, anatomy, fit_to  # noqa: E402
from mathutils import Matrix  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
PROJECT = os.path.join(ROOT, "projects", "microplastics")
SHOT = int(arg("--shot", 1))
STORY = json.load(open(os.path.join(PROJECT, "story.json"), encoding="utf-8"))
NAME = STORY["scenes"][SHOT - 1]["shot"]
CYAN = (0.25, 0.85, 1.0)


def shot_frames(n):
    tf = os.path.join(PROJECT, "build", "timing.json")
    if os.path.exists(tf):
        sc = json.load(open(tf, encoding="utf-8"))["scenes"][n - 1]
        dur = sc["end"] - sc["start"]
    else:
        dur = len(STORY["scenes"][n - 1]["narration"].split()) / STORY.get("wps", 2.6) + 0.35
    return max(24, round(dur * FPS))


N = shot_frames(SHOT)
F0, F1 = 1, N
print(f"[shot] {SHOT} {NAME}: {N} frames ({N / FPS:.2f}s)")


# ------------------------------------------------------------------ building blocks
def studio(top=(0.02, 0.05, 0.12), bottom=(0.0, 0.005, 0.02), key=300, rim=(0.3, 0.7, 1.0)):
    """Dark blue gradient studio with a soft key light and a cool rim light."""
    clear()
    w = bpy.data.worlds.new("Studio")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*bottom, 1)
    ramp.color_ramp.elements[1].color = (*top, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bpy.ops.object.light_add(type="AREA", location=(2.0, -2.5, 2.5))
    k = bpy.context.object
    k.data.energy, k.data.size = key, 3
    k.rotation_euler = (math.radians(50), 0, math.radians(38))
    bpy.ops.object.light_add(type="AREA", location=(-2.5, 2.0, 1.5))
    r = bpy.context.object
    r.data.energy, r.data.size, r.data.color = key * 0.6, 2, rim
    r.rotation_euler = (math.radians(65), 0, math.radians(-130))
    return w


def specks(center, size, n=400, radius=0.004, seed=1, strength=12, color=CYAN, drift=(0, 0, 0.0),
           spin=0.0, shape="box"):
    """The plastic: n tiny glowing specks spread in a box/ball, drifting over the shot."""
    rnd = random.Random(seed)
    me = bpy.data.meshes.new("SpeckPts")
    pts = []
    sx, sy, sz = size if isinstance(size, (tuple, list)) else (size, size, size)
    while len(pts) < n:
        p = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
        if shape == "ball" and p.length > 1:
            continue
        pts.append((p.x * sx / 2, p.y * sy / 2, p.z * sz / 2))
    me.from_pydata(pts, [], [])
    cloud = bpy.data.objects.new("Specks", me)
    scene.collection.objects.link(cloud)
    cloud.location = center
    bpy.ops.mesh.primitive_ico_sphere_add(radius=radius, subdivisions=1)
    dot = bpy.context.object
    dot.data.materials.append(mat("Plastic", color, emit=color, strength=strength))
    dot.parent = cloud
    dot.location = (0, 0, 0)
    cloud.instance_type = "VERTS"
    cloud.show_instancer_for_render = False
    dot.hide_render = False
    cloud.keyframe_insert("location", frame=F0)
    cloud.keyframe_insert("rotation_euler", frame=F0)
    cloud.location = Vector(center) + Vector(drift)
    cloud.rotation_euler.z = spin
    cloud.keyframe_insert("location", frame=F1)
    cloud.keyframe_insert("rotation_euler", frame=F1)
    linear(cloud)
    return cloud


def linear(ob):
    for fc in _fc(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def _fc(idb):
    from common import _fcurves
    return _fcurves(idb)


def lathe(profile, segs=64, name="Lathe"):
    """Solid of revolution around Z from [(radius, z), ...]."""
    verts, faces = [], []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        for r, z in profile:
            verts.append((r * math.cos(a), r * math.sin(a), z))
    m = len(profile)
    for i in range(segs):
        j = (i + 1) % segs
        for k in range(m - 1):
            faces.append((i * m + k, j * m + k, j * m + k + 1, i * m + k + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def glass(name="Glass", color=(0.85, 0.95, 1.0), rough=0.05, ior=1.45):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = ior
    return m


BOTTLE = [(0.0, 0.0), (0.030, 0.0), (0.034, 0.004), (0.034, 0.03), (0.031, 0.045), (0.034, 0.06), (0.034, 0.15),
          (0.03, 0.18), (0.015, 0.21), (0.0125, 0.225), (0.0125, 0.235)]


def water_bottle(loc=(0, 0, 0), scale=1.0, fill=0.75):
    b = lathe(BOTTLE, name="Bottle")
    b.data.materials.append(glass("BottlePlastic", (0.9, 0.97, 1.0), 0.08, 1.4))
    mod = b.modifiers.new("Solid", "SOLIDIFY")
    mod.thickness = 0.0012
    water = lathe([(0.0, 0.004), (0.0325, 0.004), (0.0325, 0.03), (0.0295, 0.045), (0.0325, 0.06),
                   (0.0325, 0.15 * fill), (0.0, 0.15 * fill)], name="Water")
    water.data.materials.append(glass("Water", (0.8, 0.92, 1.0), 0.0, 1.33))
    water.parent = b
    bpy.ops.mesh.primitive_cylinder_add(radius=0.0135, depth=0.018, location=(0, 0, 0.24))
    cap = bpy.context.object
    cap.data.materials.append(mat("Cap", (0.05, 0.3, 0.9), rough=0.35))
    cap.parent = b
    b.location, b.scale = loc, (scale, scale, scale)
    return b


def table(z=0.0, texture="Wood066", size=3.0):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    t = bpy.context.object
    try:
        t.data.materials.append(acg_material(texture, scale=2.0))
    except Exception:
        t.data.materials.append(mat("Table", (0.35, 0.22, 0.12), rough=0.5))
    return t


def organ_material(color, sss=0.3, rough=0.38):
    m = mat("Organ", color, rough=rough)
    m.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = sss
    return m


def load_organ(system, names, size, center=(0, 0, 0), color=(0.6, 0.1, 0.1), exact=True, skip=()):
    objs = anatomy(system, names, exact=exact)
    objs = [o for o in objs if not any(s in o.name.lower() for s in skip)]
    m = organ_material(color)
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(m)
        for p in o.data.polygons:
            p.use_smooth = True
    root = fit_to(objs, center, size) if objs else None
    return root, objs, m


BRAIN_PARTS = ["gyrus", "lobule", "cuneus", "insula", "pole", "cerebell", "vermis", "pons", "midbrain"]


def brain(size=1.0, center=(0, 0, 0)):
    root, objs, m = load_organ("NervousSystem", BRAIN_PARTS, size, center, (0.85, 0.58, 0.58), exact=False,
                               skip=("tract", "nerve", "nucleus", "fasciculus", "lemniscus", "peduncle"))
    if root:
        root.rotation_euler.z = math.radians(90)  # side view reads as "brain"
    return root, objs, m


def push(cam, a, b, look_a, look_b, lens=40, lens_b=None):
    key_camera(cam, F0, a, look_a, lens=lens)
    key_camera(cam, F1, b, look_b, lens=lens_b or lens)
    smooth_keys(cam)


def num(cam, text, at=0.25, color=(1.0, 0.85, 0.25), height=0.62, size=0.075):
    cam.data.clip_start = 0.005
    return label(cam, text, max(F0 + 1, int(N * at)), dist=0.12, height=height, size=size, color=color)


def dof(cam, dist, fstop=2.8):
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = dist
    cam.data.dof.aperture_fstop = fstop


def tube(points, radius, name, color, emit=None, strength=0.0):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 6
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    ob.data.materials.append(mat(name + "M", color, rough=0.4, emit=emit, strength=strength))
    return ob


def red_cells(center, n=60, spread=(0.6, 0.6, 3.0), seed=3, flow=(0, 0, 0)):
    rnd = random.Random(seed)
    m = organ_material((0.6, 0.02, 0.03), 0.35, 0.3)
    cells = []
    for _ in range(n):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07, segments=24, ring_count=12,
            location=(center[0] + rnd.uniform(-1, 1) * spread[0] / 2, center[1] + rnd.uniform(-1, 1) * spread[1] / 2,
                      center[2] + rnd.uniform(-1, 1) * spread[2] / 2))
        c = bpy.context.object
        c.scale = (1, 1, 0.38)
        c.rotation_euler = (rnd.random() * 3, rnd.random() * 3, 0)
        bpy.ops.object.shade_smooth()
        c.data.materials.append(m)
        c.keyframe_insert("location", frame=F0)
        c.location = Vector(c.location) + Vector(flow)
        c.keyframe_insert("location", frame=F1)
        linear(c)
        cells.append(c)
    return cells


def vessel_tunnel(radius=0.6, length=6.0, color=(0.55, 0.05, 0.07)):
    """Camera-inside-the-blood-vessel set: an open cylinder along Y, seen from inside."""
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=length, vertices=48, end_fill_type="NOTHING",
                                        rotation=(math.radians(90), 0, 0))
    t = bpy.context.object
    bpy.ops.object.shade_smooth()
    m = organ_material(color, 0.4, 0.45)
    nt = m.node_tree
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 6
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.4
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    t.data.materials.append(m)
    bpy.ops.object.light_add(type="POINT", location=(0, -1.0, 0))
    bpy.context.object.data.energy = 30
    bpy.context.object.data.color = (1.0, 0.6, 0.55)
    return t


def person(pose=None):
    human, rig = build_hero()
    if pose:
        key_pose(rig, F0, pose)
    return human, rig


def arms_relaxed(rig):
    for side, o in (("L", 0.12), ("R", -0.12)):
        pb = bone(rig, f"upperarm01.{side}")
        if pb:
            aim_bone(rig, pb, (o, 0.02, -1))


def drink_pose(rig):
    arms_relaxed(rig)
    up = bone(rig, "upperarm01.R")
    lo = bone(rig, "lowerarm01.R")
    if up:
        aim_bone(rig, up, (-0.25, -0.75, -0.2))
    if lo:
        aim_bone(rig, lo, (0.35, -0.2, 0.9))
    pb = bone(rig, "head")
    if pb:
        world_rotate(rig, pb, Quaternion((1, 0, 0), math.radians(18)))


def xray(human, strength=0.6):
    """Turn the person into a see-through blue glass silhouette (for 'inside the body' shots)."""
    root = human.parent or human
    m = bpy.data.materials.new("Xray")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    fres = nt.nodes.new("ShaderNodeLayerWeight")
    fres.inputs["Blend"].default_value = 0.35
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.3, 0.6, 1.0, 1)
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mult = nt.nodes.new("ShaderNodeMath")
    mult.operation = "MULTIPLY"
    mult.inputs[1].default_value = strength
    nt.links.new(fres.outputs["Facing"], mult.inputs[0])
    nt.links.new(mult.outputs[0], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    for o in [root] + list(root.children_recursive):
        if o.type == "MESH":
            if any(k in o.name.lower() for k in ("eye", "brow", "lash", "teeth", "tongue")):
                o.hide_render = True
                continue
            o.data.materials.clear()
            o.data.materials.append(m)
    return m


def earth(radius=1.0, loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, location=loc, segments=96, ring_count=48)
    e = bpy.context.object
    bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new("Earth")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 12
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.52
    ramp.color_ramp.elements[0].color = (0.01, 0.05, 0.2, 1)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.12, 0.3, 0.08, 1)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6
    e.data.materials.append(m)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius * 1.025, location=loc, segments=64, ring_count=32)
    atm = bpy.context.object
    bpy.ops.object.shade_smooth()
    am = bpy.data.materials.new("Atmos")
    am.use_nodes = True
    ant = am.node_tree
    ant.nodes.remove(ant.nodes["Principled BSDF"])
    lw = ant.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.25
    em = ant.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.3, 0.6, 1.0, 1)
    em.inputs["Strength"].default_value = 3.0
    tr = ant.nodes.new("ShaderNodeBsdfTransparent")
    mx = ant.nodes.new("ShaderNodeMixShader")
    ant.links.new(lw.outputs["Facing"], mx.inputs["Fac"])
    ant.links.new(tr.outputs[0], mx.inputs[1])
    ant.links.new(em.outputs[0], mx.inputs[2])
    ant.links.new(mx.outputs[0], ant.nodes["Material Output"].inputs["Surface"])
    atm.data.materials.append(am)
    return e


def credit_card(loc):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    c = bpy.context.object
    c.scale = (0.0856, 0.054, 0.0008)
    bpy.ops.object.transform_apply(scale=True)
    bev = c.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.003, 4
    c.data.materials.append(mat("Card", (0.85, 0.65, 0.15), rough=0.25))
    return c


def plate(loc):
    p = lathe([(0, 0), (0.1, 0), (0.12, 0.012), (0.13, 0.016), (0.128, 0.018), (0.1, 0.006), (0, 0.006)], name="Plate")
    p.data.materials.append(mat("Porcelain", (0.92, 0.92, 0.9), rough=0.15))
    p.location = loc
    return p


def tea_cup(loc=(0, 0, 0)):
    cup = lathe([(0, 0), (0.035, 0), (0.04, 0.005), (0.048, 0.07), (0.05, 0.075), (0.046, 0.075), (0.044, 0.07),
                 (0.036, 0.008), (0, 0.008)], name="Cup")
    cup.data.materials.append(mat("CupM", (0.95, 0.95, 0.93), rough=0.12))
    tea = lathe([(0, 0.008), (0.036, 0.008), (0.0435, 0.06), (0, 0.06)], name="Tea")
    tm = glass("TeaM", (0.55, 0.25, 0.08), 0.02, 1.33)
    tm.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.75
    tea.data.materials.append(tm)
    cup.location = tea.location = loc
    return cup, tea


def tea_bag(loc):
    bpy.ops.mesh.primitive_cone_add(vertices=3, radius1=0.028, depth=0.04, location=loc)
    b = bpy.context.object
    m = bpy.data.materials.new("Mesh")
    m.use_nodes = True
    bs = m.node_tree.nodes["Principled BSDF"]
    bs.inputs["Base Color"].default_value = (0.95, 0.92, 0.85, 1)
    bs.inputs["Roughness"].default_value = 0.3
    bs.inputs["Transmission Weight"].default_value = 0.6
    bs.inputs["Alpha"].default_value = 0.85
    b.data.materials.append(m)
    bev = b.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.004, 3
    return b


def chopping_board(loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    b = bpy.context.object
    b.scale = (0.4, 0.26, 0.015)
    bpy.ops.object.transform_apply(scale=True)
    bev = b.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.006, 3
    m = mat("BoardPlastic", (0.92, 0.93, 0.95), rough=0.45)
    nt = m.node_tree
    nz = nt.nodes.new("ShaderNodeTexWave")
    nz.inputs["Scale"].default_value = 60
    nz.inputs["Distortion"].default_value = 8
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], nt.nodes["Principled BSDF"].inputs["Normal"])
    b.data.materials.append(m)
    return b


def knife(loc, rot_x=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    blade = bpy.context.object
    blade.scale = (0.2, 0.002, 0.04)
    blade.data.materials.append(mat("Steel", (0.8, 0.82, 0.85), rough=0.15))
    blade.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
    bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0] + 0.15, loc[1], loc[2] + 0.005))
    handle = bpy.context.object
    handle.scale = (0.11, 0.012, 0.022)
    handle.data.materials.append(mat("Handle", (0.05, 0.05, 0.05), rough=0.4))
    handle.parent = blade
    handle.matrix_parent_inverse = blade.matrix_world.inverted()
    return blade


def carrot(loc):
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.018, radius2=0.004, depth=0.17, location=loc,
                                    rotation=(0, math.radians(90), 0))
    c = bpy.context.object
    bpy.ops.object.shade_smooth()
    c.data.materials.append(mat("Carrot", (0.9, 0.35, 0.05), rough=0.5))
    return c


def microwave(loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    box = bpy.context.object
    box.scale = (0.5, 0.36, 0.3)
    bpy.ops.object.transform_apply(scale=True)
    box.data.materials.append(mat("MicroBody", (0.15, 0.15, 0.16), rough=0.3))
    bpy.ops.mesh.primitive_plane_add(size=1, location=(loc[0] - 0.05, loc[1] - 0.181, loc[2]),
                                     rotation=(math.radians(90), 0, 0))
    door = bpy.context.object
    door.scale = (0.33, 0.22, 1)
    door.data.materials.append(glass("Door", (0.3, 0.3, 0.3), 0.15))
    bpy.ops.object.light_add(type="POINT", location=(loc[0] - 0.05, loc[1], loc[2] + 0.1))
    bpy.context.object.data.energy, bpy.context.object.data.color = 8, (1.0, 0.8, 0.4)
    return box


def food_box(loc):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    b = bpy.context.object
    b.scale = (0.16, 0.12, 0.06)
    bpy.ops.object.transform_apply(scale=True)
    bev = b.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.012, 4
    m = glass("TubPlastic", (0.95, 0.95, 0.95), 0.3, 1.4)
    m.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.7
    b.data.materials.append(m)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0], loc[1], loc[2] - 0.005))
    f = bpy.context.object
    f.scale = (0.15, 0.11, 0.045)
    f.data.materials.append(mat("Curry", (0.7, 0.3, 0.05), rough=0.6))
    return b


def room(sun=True):
    """Bedroom corner: wooden floor, a wall, a sunbeam with dust."""
    clear()
    w = bpy.data.worlds.new("Room")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.02, 0.02, 0.025, 1)
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    fl = bpy.context.object
    try:
        fl.data.materials.append(acg_material("Wood066", scale=3))
    except Exception:
        fl.data.materials.append(mat("Floor", (0.3, 0.2, 0.12)))
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 2.0, 3), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.object
    wall.data.materials.append(mat("Wall", (0.55, 0.5, 0.45), rough=0.9))
    # carpet + sofa block
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0.6, 1.3, 0.3))
    sofa = bpy.context.object
    sofa.scale = (1.6, 0.7, 0.6)
    sofa.data.materials.append(mat("Sofa", (0.15, 0.25, 0.4), rough=0.95))
    bpy.ops.mesh.primitive_plane_add(size=1.8, location=(0.2, 0.3, 0.005))
    bpy.context.object.data.materials.append(mat("Carpet", (0.45, 0.12, 0.1), rough=1.0))
    if sun:
        bpy.ops.object.light_add(type="SPOT", location=(-2.5, -1.2, 2.6))
        s = bpy.context.object
        s.data.energy, s.data.spot_size, s.data.color = 3000, math.radians(14), (1.0, 0.9, 0.7)
        s.data.shadow_soft_size = 0.05
        d = Vector((0.2, 0.6, 0.4)) - s.location
        s.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        # light shafts: a thin volume box
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.3, 1.3))
        v = bpy.context.object
        v.scale = (4, 3, 2.6)
        vm = bpy.data.materials.new("Haze")
        vm.use_nodes = True
        nt = vm.node_tree
        nt.nodes.remove(nt.nodes["Principled BSDF"])
        sc = nt.nodes.new("ShaderNodeVolumeScatter")
        sc.inputs["Density"].default_value = 0.06
        nt.links.new(sc.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
        v.data.materials.append(vm)
    bpy.ops.object.light_add(type="AREA", location=(1.5, -2.0, 2.0))
    f = bpy.context.object
    f.data.energy, f.data.size = 60, 3
    f.rotation_euler = (math.radians(55), 0, math.radians(35))


# ------------------------------------------------------------------ shots
def brain_hook():
    studio()
    root, objs, m = brain(1.0)
    specks((0, 0, 0), 0.9, n=260, radius=0.006, shape="ball", spin=0.3)
    root.rotation_euler.z = math.radians(60)
    root.keyframe_insert("rotation_euler", frame=F0)
    root.rotation_euler.z = math.radians(100)
    root.keyframe_insert("rotation_euler", frame=F1)
    cam = camera("Cam", lens=40)
    push(cam, (0.3, -3.4, 0.4), (0.15, -2.2, 0.2), (0, 0, 0), (0, 0, 0))
    dof(cam, 2.6, 4)


def questions():
    studio()
    root, objs, m = brain(0.8, (0.6, 0.3, 0.1))
    specks((0.6, 0.3, 0.1), 0.7, n=200, radius=0.005, shape="ball")
    b = water_bottle((-0.7, 0, -0.55), 4.0)
    specks((-0.7, 0, 0.0), (0.22, 0.22, 0.5), n=250, radius=0.004, drift=(0, 0, 0.06))
    cam = camera("Cam", lens=35)
    push(cam, (-0.2, -4.0, 0.3), (0.1, -3.4, 0.2), (-0.1, 0, 0.0), (0.1, 0, 0.0))
    num(cam, "SHOULD YOU WORRY?", 0.55, (1, 1, 1))


def bottle_breaks():
    studio()
    b = water_bottle((0, 0, -0.5), 4.5, fill=0.0)
    # fragments flying out of the bottle as it "breaks down"
    rnd = random.Random(4)
    frag_m = glass("Frag", (0.9, 0.97, 1.0), 0.1, 1.4)
    t_break = int(N * 0.3)
    b.keyframe_insert("scale", frame=t_break)
    s0 = b.scale.x
    b.scale = (0.001, 0.001, 0.001)
    b.keyframe_insert("scale", frame=t_break + 4)
    for k in range(70):
        bpy.ops.mesh.primitive_ico_sphere_add(radius=rnd.uniform(0.01, 0.05), subdivisions=1,
            location=(rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), rnd.uniform(-0.45, 0.5)))
        f = bpy.context.object
        f.data.materials.append(frag_m)
        f.scale = (0.001,) * 3
        f.keyframe_insert("scale", frame=t_break)
        sz = rnd.uniform(0.6, 1.3)
        f.scale = (sz, sz * 0.3, sz)
        f.keyframe_insert("scale", frame=t_break + 3)
        f.keyframe_insert("location", frame=t_break + 3)
        f.location = Vector(f.location) * rnd.uniform(2.5, 5) + Vector((0, 0, rnd.uniform(-0.2, 0.2)))
        f.rotation_euler = (rnd.random() * 6, rnd.random() * 6, 0)
        f.scale = (sz * 0.25, sz * 0.08, sz * 0.25)
        f.keyframe_insert("location", frame=F1)
        f.keyframe_insert("rotation_euler", frame=F1)
        f.keyframe_insert("scale", frame=F1)
    sp = specks((0, 0, 0), 2.6, n=500, radius=0.004)
    sp.scale = (0.001,) * 3
    sp.keyframe_insert("scale", frame=t_break + 6)
    sp.scale = (1, 1, 1)
    sp.keyframe_insert("scale", frame=F1)
    cam = camera("Cam", lens=35)
    push(cam, (0, -3.6, 0.1), (0, -3.0, 0.05), (0, 0, 0), (0, 0, 0))


def sizes():
    studio()
    # a human hair (big brown cylinder) with nanoplastic dots lined up along its width
    bpy.ops.mesh.primitive_cylinder_add(radius=0.35, depth=6, rotation=(0, math.radians(90), 0), vertices=64)
    hair = bpy.context.object
    bpy.ops.object.shade_smooth()
    hm = mat("Hair", (0.12, 0.07, 0.04), rough=0.45)
    hair.data.materials.append(hm)
    hair.location = (0, 0.4, 0)
    sp = specks((0, -0.2, 0), (5.0, 0.05, 0.75), n=900, radius=0.006)
    cam = camera("Cam", lens=50)
    push(cam, (0.0, -3.0, 0.2), (0.0, -1.8, 0.1), (0, 0, 0), (0, 0, 0))
    num(cam, "MICRO < 5 mm", 0.2, (1, 1, 1), 0.7, 0.06)
    num(cam, "NANO < 1 µm", 0.5, CYAN, 0.52, 0.06)


def everywhere():
    studio(top=(0.02, 0.03, 0.08))
    earth(1.0)
    specks((0, 0, 0), 2.3, n=1500, radius=0.006, shape="ball", spin=0.4)
    cam = camera("Cam", lens=35)
    push(cam, (0, -5.5, 1.2), (0, -4.2, 0.6), (0, 0, 0), (0, 0, 0))


def bottle_water():
    studio()
    b = water_bottle((0, 0, -0.55), 5.0)
    specks((0, 0, -0.1), (0.3, 0.3, 0.55), n=1400, radius=0.0025, drift=(0, 0, 0.05), spin=0.6)
    cam = camera("Cam", lens=45)
    push(cam, (0.2, -2.6, 0.1), (0.05, -0.9, 0.0), (0, 0, 0.05), (0, 0, -0.05))
    dof(cam, 1.2, 3.5)
    num(cam, "~240,000 PER LITER", 0.45)


def bottle_source():
    studio()
    b = water_bottle((0, 0, -0.55), 5.0)
    # specks shedding off the bottle wall into the water
    specks((0, 0, -0.1), (0.36, 0.36, 0.6), n=600, radius=0.0025, drift=(0, 0, -0.08))
    cam = camera("Cam", lens=60)
    push(cam, (0.9, -1.2, 0.3), (0.6, -0.8, 0.1), (0, 0, 0), (0, 0, -0.1))
    dof(cam, 1.1, 2.8)
    num(cam, "90% NANOPLASTICS", 0.3, CYAN)


def teabag():
    studio(top=(0.06, 0.04, 0.03), bottom=(0.01, 0.005, 0.0), rim=(1.0, 0.7, 0.4))
    table(-0.002)
    cup, tea = tea_cup((0, 0, 0))
    bag = tea_bag((0, 0, 0.05))
    specks((0, 0, 0.035), (0.08, 0.08, 0.05), n=900, radius=0.0009, drift=(0, 0, -0.002), spin=1.2, strength=15)
    cam = camera("Cam", lens=55)
    push(cam, (0.0, -0.45, 0.32), (0.0, -0.22, 0.17), (0, 0, 0.04), (0, 0, 0.045))
    dof(cam, 0.3, 2.2)
    num(cam, "~11.6 BILLION PER CUP", 0.4)


def teabag_note():
    studio(top=(0.06, 0.04, 0.03), bottom=(0.01, 0.005, 0.0), rim=(1.0, 0.7, 0.4))
    table(-0.002)
    cup, tea = tea_cup((0, 0, 0))
    bag = tea_bag((0, 0, 0.05))
    specks((0, 0, 0.035), (0.08, 0.08, 0.05), n=700, radius=0.0009, spin=0.8, strength=15)
    # steam
    sm = bpy.data.materials.new("Steam")
    sm.use_nodes = True
    nt = sm.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 3.0
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 30
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 4.0
    nt.links.new(nz.outputs["Fac"], mul.inputs[0])
    nt.links.new(mul.outputs[0], vol.inputs["Density"])
    nt.links.new(vol.outputs[0], nt.nodes["Material Output"].inputs["Volume"])
    bpy.ops.mesh.primitive_cylinder_add(radius=0.04, depth=0.12, location=(0, 0, 0.13))
    bpy.context.object.data.materials.append(sm)
    cam = camera("Cam", lens=45)
    push(cam, (0.3, -0.45, 0.25), (0.35, -0.55, 0.3), (0, 0, 0.06), (0, 0, 0.07))
    num(cam, "LAB TEST", 0.25, (1, 1, 1), 0.7, 0.05)


def chopping():
    studio(top=(0.05, 0.05, 0.06), bottom=(0.01, 0.01, 0.015))
    table(-0.008, "Concrete034")
    board = chopping_board((0, 0, 0))
    c = carrot((0.02, 0.0, 0.026))
    k = knife((0.0, -0.01, 0.07))
    for i, f in enumerate(range(F0, F1 + 1, 6)):  # chop, chop, chop
        k.location.z = 0.07 if i % 2 == 0 else 0.03
        k.location.x = -0.06 + 0.012 * (i // 2)
        k.keyframe_insert("location", frame=f)
    sp = specks((0.0, -0.01, 0.012), (0.14, 0.06, 0.015), n=500, radius=0.0012, drift=(0, 0, 0.01), strength=18)
    cam = camera("Cam", lens=50)
    push(cam, (0.25, -0.5, 0.32), (0.12, -0.32, 0.18), (0, 0, 0.02), (0, 0, 0.02))
    dof(cam, 0.4, 2.5)
    num(cam, "TENS OF MILLIONS / YEAR", 0.5)


def microwave_shot():
    studio(top=(0.05, 0.04, 0.03))
    table(-0.15, "Wood066")
    mw = microwave((0, 0, 0.0))
    tub = food_box((-0.05, 0, -0.12))
    tub.rotation_euler.z = 0
    tub.keyframe_insert("rotation_euler", frame=F0)
    tub.rotation_euler.z = math.radians(160)
    tub.keyframe_insert("rotation_euler", frame=F1)
    linear(tub)
    specks((-0.05, 0, -0.05), (0.3, 0.25, 0.15), n=450, radius=0.0018, drift=(0, 0, 0.05), strength=16)
    cam = camera("Cam", lens=40)
    push(cam, (0.1, -1.4, 0.15), (0.05, -0.9, 0.05), (-0.05, 0, -0.05), (-0.05, 0, -0.08))
    num(cam, "HEAT = MORE SHEDDING", 0.35, (1.0, 0.6, 0.3))


def dust_room():
    room()
    specks((-0.2, 0.3, 1.0), (2.5, 1.6, 1.6), n=900, radius=0.004, drift=(0.1, 0, -0.05), strength=6,
           color=(0.6, 0.9, 1.0))
    cam = camera("Cam", lens=30)
    push(cam, (1.8, -2.8, 1.3), (1.4, -2.2, 1.2), (0, 0.6, 0.8), (-0.2, 0.6, 0.9))


def lungs():
    studio()
    root, objs, m = load_organ("VisceralSystem", ["Superior lobe of right lung", "Middle lobe of right lung",
                               "Inferior lobe of right lung", "Superior lobe of left lung", "Inferior lobe of left lung",
                               "Trachea"], 1.4, (0, 0, 0), (0.85, 0.45, 0.48))
    br = 1.0
    if root:
        for f in range(F0, F1 + 1, 12):  # breathing
            br = 1.0 + 0.035 * math.sin(2 * math.pi * f / 72)
            root.scale = (br, br, br)
            root.keyframe_insert("scale", frame=f)
    sp = specks((0, 0, 0.9), (0.08, 0.08, 0.6), n=300, radius=0.006, drift=(0, 0, -0.9))
    sp2 = specks((0, 0, 0.0), 1.1, n=200, radius=0.005, shape="ball")
    cam = camera("Cam", lens=40)
    push(cam, (0.2, -3.8, 0.3), (0.1, -2.6, 0.1), (0, 0, 0.1), (0, 0, 0))


def blood():
    studio(top=(0.15, 0.01, 0.02), bottom=(0.03, 0.0, 0.0))
    vessel_tunnel()
    red_cells((0, 0, 0), n=70, spread=(0.8, 6, 0.8), flow=(0, 2.0, 0))
    specks((0, 0, 0), (0.8, 6, 0.8), n=180, radius=0.01, drift=(0, 2.0, 0), strength=20)
    cam = camera("Cam", lens=28)
    push(cam, (0, -2.6, 0.0), (0, -1.6, 0.0), (0, 2, 0), (0, 3, 0.02))
    cam.data.clip_start = 0.01


def blood_everywhere():
    clear()
    w = bpy.data.worlds.new("Dark")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.0, 0.003, 0.01, 1)
    human, rig = person(arms_relaxed)
    xray(human, 0.5)
    try:
        objs = anatomy("CardioVascular", ["artery", "aorta", "vein", "vena", "heart", "ventricle", "atrium"])
        vm = mat("Vessels", (0.9, 0.1, 0.1), emit=(1.0, 0.15, 0.1), strength=3)
        for o in objs:
            o.data.materials.clear()
            o.data.materials.append(vm)
    except Exception:
        traceback.print_exc()
    specks((0, 0, 1.0), (0.5, 0.3, 1.9), n=700, radius=0.004, strength=20)
    cam = camera("Cam", lens=35)
    push(cam, (0.0, -3.6, 1.0), (0.0, -3.2, 1.05), (0, 0, 0.95), (0, 0, 1.0))


def artery_scene():
    studio(top=(0.12, 0.02, 0.03), bottom=(0.02, 0.0, 0.0), rim=(1.0, 0.5, 0.5))
    # artery cut open lengthwise: a half-pipe with a plaque lump inside
    pts = [(x * 0.5, 0, 0.08 * math.sin(x)) for x in range(-5, 6)]
    art = tube(pts, 0.32, "Artery", (0.6, 0.06, 0.08))
    am = art.data.materials[0]
    b = am.node_tree.nodes["Principled BSDF"]
    b.inputs["Alpha"].default_value = 0.28
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(am, attr, val)
        except Exception:
            pass
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.3, location=(0.1, 0, 0), segments=48, ring_count=24)
    plaque = bpy.context.object
    plaque.scale = (1.8, 1.0, 0.9)
    bpy.ops.object.shade_smooth()
    disp = plaque.modifiers.new("Lumpy", "DISPLACE")
    tx = bpy.data.textures.new("Lump", "CLOUDS")
    tx.noise_scale = 0.25
    disp.texture, disp.strength = tx, 0.08
    plaque.data.materials.append(organ_material((0.85, 0.7, 0.25), 0.4, 0.5))
    return art, plaque


def artery_intro():
    art, plaque = artery_scene()
    cam = camera("Cam", lens=35)
    push(cam, (0.0, -3.4, 0.6), (0.0, -2.0, 0.3), (0, 0, 0), (0.1, 0, 0))


def artery_found():
    art, plaque = artery_scene()
    art.data.bevel_factor_end = 1.0
    specks((0.1, 0, 0), (0.85, 0.5, 0.45), n=260, radius=0.008, shape="ball", strength=22)
    cam = camera("Cam", lens=45)
    push(cam, (0.3, -1.6, 0.6), (0.2, -0.95, 0.35), (0.1, 0, 0), (0.1, 0, 0))
    dof(cam, 1.0, 3)
    num(cam, "POLYETHYLENE", 0.55, CYAN)


def artery_risk():
    art, plaque = artery_scene()
    specks((0.1, 0, 0), (0.85, 0.5, 0.45), n=260, radius=0.008, shape="ball", strength=22)
    cam = camera("Cam", lens=35)
    push(cam, (-0.8, -2.2, 0.5), (-0.4, -2.6, 0.7), (0.1, 0, 0), (0.1, 0, 0))
    num(cam, "~4.5× HIGHER RISK", 0.35, (1.0, 0.35, 0.3))


def artery_caveat():
    art, plaque = artery_scene()
    specks((0.1, 0, 0), (0.85, 0.5, 0.45), n=260, radius=0.008, shape="ball", strength=22)
    cam = camera("Cam", lens=35)
    push(cam, (0.0, -2.6, 0.5), (0.0, -3.4, 0.8), (0.1, 0, 0), (0.1, 0, 0))
    num(cam, "LINKED ≠ PROVEN", 0.35, (1, 1, 1))


def brain_barrier(text="BLOOD-BRAIN BARRIER"):
    studio()
    root, objs, m = brain(1.0)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.72, segments=64, ring_count=32)
    shield = bpy.context.object
    bpy.ops.object.shade_smooth()
    sm = bpy.data.materials.new("Barrier")
    sm.use_nodes = True
    nt = sm.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.15
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.3, 0.75, 1.0, 1)
    em.inputs["Strength"].default_value = 2.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Facing"], mx.inputs["Fac"])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    shield.data.materials.append(sm)
    cam = camera("Cam", lens=40)
    push(cam, (1.2, -2.6, 0.5), (0.6, -2.4, 0.3), (0, 0, 0), (0, 0, 0))
    num(cam, text, 0.4, (0.5, 0.85, 1.0))


def brain_compare():
    studio()
    r1, o1, m1 = brain(0.8, (-0.55, 0, 0))
    r2, o2, m2 = brain(0.8, (0.55, 0, 0))
    specks((-0.55, 0, 0), 0.65, n=120, radius=0.005, shape="ball", seed=2)
    specks((0.55, 0, 0), 0.65, n=180, radius=0.005, shape="ball", seed=5)
    cam = camera("Cam", lens=35)
    push(cam, (0, -3.2, 0.3), (0, -2.8, 0.25), (0, 0, 0), (0, 0, 0))
    label(cam, "2016", 3, height=-0.62, size=0.05, color=(1, 1, 1)).location.x = -0.55
    label(cam, "2024", 3, height=-0.62, size=0.05, color=CYAN).location.x = 0.55
    num(cam, "+50% IN 8 YEARS", 0.5)


def brain_dementia():
    studio(top=(0.03, 0.03, 0.06))
    root, objs, m = brain(1.0)
    specks((0, 0, 0), 0.85, n=650, radius=0.0055, shape="ball", spin=0.2)
    cam = camera("Cam", lens=45)
    push(cam, (-0.4, -2.8, 0.2), (-0.2, -2.0, 0.1), (0, 0, 0), (0, 0, 0))
    dof(cam, 2.2, 3)
    num(cam, "SEVERAL TIMES MORE", 0.4, (1.0, 0.45, 0.4))


def brain_how():
    studio()
    root, objs, m = brain(1.4, (0, 0.3, 0))
    # a capillary wall with gaps; tiny specks slip through
    bpy.ops.mesh.primitive_plane_add(size=1.6, location=(0, -0.5, 0), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.object
    wm = organ_material((0.7, 0.2, 0.25), 0.3, 0.4)
    wall.data.materials.append(wm)
    wall.modifiers.new("Holes", "WIREFRAME").thickness = 0.04
    specks((0, -0.9, 0), (1.2, 0.2, 1.0), n=250, radius=0.006, drift=(0, 0.6, 0), strength=22)
    cam = camera("Cam", lens=35)
    push(cam, (0.5, -2.6, 0.3), (0.2, -1.8, 0.1), (0, -0.4, 0), (0, -0.4, 0))
    num(cam, "? HOW ?", 0.6, (1, 1, 1))


def placenta():
    studio(top=(0.12, 0.04, 0.06), bottom=(0.02, 0.0, 0.01), rim=(1.0, 0.6, 0.6))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.6, segments=64, ring_count=32)
    p = bpy.context.object
    p.scale = (1, 1, 0.25)
    bpy.ops.object.shade_smooth()
    disp = p.modifiers.new("Lobes", "DISPLACE")
    tx = bpy.data.textures.new("Lobes", "VORONOI")
    tx.noise_scale = 0.25
    disp.texture, disp.strength = tx, 0.04
    p.data.materials.append(organ_material((0.55, 0.08, 0.12), 0.45, 0.35))
    rnd = random.Random(9)
    for k in range(14):  # vessels branching from the centre
        a = rnd.uniform(0, 2 * math.pi)
        pts = [(0, 0, 0.16), (0.2 * math.cos(a), 0.2 * math.sin(a), 0.155),
               (0.45 * math.cos(a + 0.3), 0.45 * math.sin(a + 0.3), 0.12)]
        tube(pts, 0.012, f"V{k}", (0.15, 0.1, 0.45) if k % 2 else (0.6, 0.05, 0.08))
    tube([(0, 0, 0.16), (0.05, 0.1, 0.5), (-0.1, 0.25, 0.9)], 0.045, "Cord", (0.85, 0.8, 0.85))
    specks((0, 0, 0.1), (1.0, 1.0, 0.15), n=60, radius=0.009, strength=25, shape="ball")
    cam = camera("Cam", lens=40)
    push(cam, (0.3, -2.4, 1.5), (0.2, -1.8, 1.0), (0, 0, 0.05), (0, 0, 0.05))
    num(cam, "4 OF 6 PLACENTAS", 0.45)


def baby_bottle():
    studio(top=(0.06, 0.05, 0.08))
    bb = lathe([(0, 0), (0.03, 0), (0.033, 0.004), (0.033, 0.12), (0.03, 0.13), (0.032, 0.14), (0.032, 0.15),
                (0.012, 0.16), (0.009, 0.19), (0.004, 0.2), (0, 0.2)], name="BabyBottle")
    bm = glass("PP", (0.95, 0.9, 0.85), 0.2, 1.45)
    bm.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 0.85
    bb.data.materials.append(bm)
    milk = lathe([(0, 0.005), (0.031, 0.005), (0.031, 0.1), (0, 0.1)], name="Milk")
    milk.data.materials.append(mat("Milk", (0.95, 0.93, 0.85), rough=0.3))
    milk.parent = bb
    bb.scale = (5, 5, 5)
    bb.location = (0, 0, -0.5)
    for i, f in enumerate(range(F0, F1 + 1, 5)):  # shaking
        bb.rotation_euler.y = math.radians(8 if i % 2 else -8)
        bb.keyframe_insert("rotation_euler", frame=f)
    specks((0, 0, -0.15), (0.3, 0.3, 0.45), n=900, radius=0.0025, spin=1.5)
    cam = camera("Cam", lens=40)
    push(cam, (0.2, -2.4, 0.1), (0.1, -1.6, 0.0), (0, 0, 0), (0, 0, -0.05))
    num(cam, "MILLIONS PER LITER", 0.4)


def other_side():
    studio(top=(0.03, 0.04, 0.05))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.02, depth=1.0, location=(0, 0, 0.4))
    bpy.context.object.data.materials.append(mat("Gold", (0.9, 0.7, 0.3), rough=0.2))
    beam = bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.9))
    b = bpy.context.object
    b.scale = (1.2, 0.04, 0.03)
    b.data.materials.append(mat("Gold2", (0.9, 0.7, 0.3), rough=0.2))
    for x, txt in ((-0.55, "KNOWN"), (0.55, "UNKNOWN")):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=0.02, location=(x, 0, 0.55))
        bpy.context.object.data.materials.append(mat("Pan", (0.9, 0.7, 0.3), rough=0.2))
    b.rotation_euler.y = math.radians(-8)
    b.keyframe_insert("rotation_euler", frame=F0)
    b.rotation_euler.y = math.radians(6)
    b.keyframe_insert("rotation_euler", frame=F1)
    cam = camera("Cam", lens=40)
    push(cam, (0, -3.0, 0.7), (0, -2.6, 0.65), (0, 0, 0.6), (0, 0, 0.6))
    num(cam, "THE OTHER SIDE", 0.2, (1, 1, 1))


def credit_card_shot():
    studio(top=(0.05, 0.04, 0.04))
    table(-0.002)
    plate((0, 0, 0))
    card = credit_card((0, 0, 0.3))
    card.scale = (1.4, 1.4, 1.4)
    card.keyframe_insert("location", frame=F0)
    card.location = (0, 0, 0.02)
    card.keyframe_insert("location", frame=F0 + 10)
    cam = camera("Cam", lens=45)
    push(cam, (0, -0.55, 0.45), (0, -0.45, 0.35), (0, 0, 0.0), (0, 0, 0.0))
    num(cam, "BIG OVERESTIMATE", 0.5, (1.0, 0.35, 0.3))


def lab_burn():
    studio(top=(0.03, 0.05, 0.06))
    table(-0.2, "Metal064")
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.1, 0.05))
    oven = bpy.context.object
    oven.scale = (0.5, 0.4, 0.5)
    oven.data.materials.append(mat("Machine", (0.75, 0.77, 0.8), rough=0.3))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.04, depth=0.03, location=(-0.4, -0.05, -0.17))
    cup = bpy.context.object
    cup.data.materials.append(mat("Crucible", (0.9, 0.9, 0.88), rough=0.2))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.03, location=(-0.4, -0.05, -0.15))
    sample = bpy.context.object
    sample.scale.z = 0.5
    sm = mat("Sample", (0.85, 0.6, 0.6), emit=(1.0, 0.4, 0.1), strength=0)
    sample.data.materials.append(sm)
    es = sm.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    key_value(es, "default_value", [(F0, 0.0), (int(N * 0.4), 0.0), (int(N * 0.6), 8.0), (F1, 8.0)],
              idblock=sm.node_tree, interp="LINEAR")
    tube([(-0.4, -0.05, -0.1), (-0.35, 0.0, 0.25), (-0.15, 0.05, 0.2)], 0.008, "Pipe", (0.8, 0.8, 0.85))
    cam = camera("Cam", lens=40)
    push(cam, (-0.3, -1.6, 0.25), (-0.35, -1.1, 0.1), (-0.25, 0, -0.05), (-0.3, 0, -0.1))
    num(cam, "FAT ≈ POLYETHYLENE?", 0.55, (1.0, 0.8, 0.3))


def dementia_reverse():
    brain_barrier("WHICH CAME FIRST?")


def know_summary():
    studio()
    root, objs, m = brain(0.8, (0, 0, 0))
    specks((0, 0, 0), 0.7, n=250, radius=0.005, shape="ball")
    cam = camera("Cam", lens=35)
    push(cam, (0, -2.6, 0.2), (0, -3.4, 0.3), (0, 0, 0), (0, 0, 0))
    num(cam, "IN US: YES · HARM: UNKNOWN", 0.4, (1, 1, 1), 0.62, 0.055)


def tips_scene(text, builder):
    studio(top=(0.04, 0.06, 0.08))
    table(-0.002)
    builder()
    cam = camera("Cam", lens=40)
    push(cam, (0.3, -0.9, 0.45), (0.15, -0.7, 0.35), (0, 0, 0.08), (0, 0, 0.08))
    num(cam, text, 0.15, (0.5, 1.0, 0.6), 0.65, 0.06)


def tips_intro():
    studio()
    b = water_bottle((-0.25, 0, -0.3), 2.5)
    cup, tea = tea_cup((0.25, 0, -0.3))
    cup.scale = tea.scale = (3, 3, 3)
    cam = camera("Cam", lens=35)
    push(cam, (0, -2.6, 0.3), (0, -2.2, 0.2), (0, 0, 0), (0, 0, 0))
    num(cam, "5 SIMPLE HABITS", 0.3, (0.5, 1.0, 0.6))


def tip_water():
    def b():
        steel = lathe(BOTTLE, name="Steel")
        sm = mat("SteelM", (0.75, 0.77, 0.8), rough=0.2)
        sm.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 1.0
        steel.data.materials.append(sm)
        steel.scale = (1.3, 1.3, 1.3)
    tips_scene("FILTERED TAP WATER", b)


def tip_microwave():
    def b():
        bowl = lathe([(0, 0), (0.05, 0), (0.08, 0.05), (0.085, 0.055), (0.08, 0.055), (0.045, 0.006), (0, 0.006)],
                     name="Bowl")
        bowl.data.materials.append(glass("BowlGlass", (0.9, 0.95, 1.0), 0.05))
    tips_scene("GLASS, NOT PLASTIC", b)


def tip_tea():
    def b():
        tea_cup((0, 0, 0))
        rnd = random.Random(2)
        for _ in range(40):
            bpy.ops.mesh.primitive_cube_add(size=0.006, location=(rnd.uniform(-0.03, 0.03), rnd.uniform(-0.03, 0.03),
                                                                  0.061))
            bpy.context.object.data.materials.append(mat("Leaf", (0.1, 0.2, 0.05), rough=0.7))
    tips_scene("LOOSE-LEAF TEA", b)


def tip_board():
    def b():
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.0))
        wb = bpy.context.object
        wb.scale = (0.4, 0.26, 0.02)
        try:
            wb.data.materials.append(acg_material("Wood066", scale=1))
        except Exception:
            wb.data.materials.append(mat("Wood", (0.5, 0.3, 0.15)))
        carrot((0.02, 0, 0.03))
    tips_scene("WOODEN BOARD", b)


def tip_dust():
    room()
    cam = camera("Cam", lens=30)
    push(cam, (1.8, -2.8, 1.3), (1.6, -2.4, 1.25), (0, 0.6, 0.8), (-0.1, 0.6, 0.85))
    num(cam, "AIR OUT + VACUUM", 0.15, (0.5, 1.0, 0.6), 0.65, 0.06)


def earth_pullout():
    studio(top=(0.0, 0.0, 0.01), bottom=(0.0, 0.0, 0.0), key=600)
    earth(1.0)
    specks((0, 0, 0), 2.15, n=2500, radius=0.004, shape="ball", spin=0.3)
    cam = camera("Cam", lens=35)
    push(cam, (0, -2.2, 0.3), (0, -6.0, 1.0), (0, 0, 0), (0, 0, 0))


def good_news():
    studio()
    root, objs, m = brain(0.6, (0, 0, 0))
    cam = camera("Cam", lens=35)
    push(cam, (0, -2.4, 0.1), (0, -2.0, 0.1), (0, 0, 0), (0, 0, 0))
    num(cam, "STILL BEING STUDIED", 0.3, (0.5, 1.0, 0.6))


def final_line():
    studio()
    b = water_bottle((0, 0, -0.55), 5.0)
    specks((0, 0, -0.1), (0.3, 0.3, 0.55), n=600, radius=0.0025)
    cam = camera("Cam", lens=45)
    push(cam, (0.0, -1.2, 0.0), (0.0, -3.0, 0.1), (0, 0, 0), (0, 0, 0))


SHOTS = {
    "brain_hook": brain_hook, "questions": questions, "bottle_breaks": bottle_breaks, "sizes": sizes,
    "everywhere": everywhere, "bottle_water": bottle_water, "bottle_source": bottle_source, "teabag": teabag,
    "teabag_note": teabag_note, "chopping": chopping, "microwave": microwave_shot, "dust_room": dust_room,
    "lungs": lungs, "blood": blood, "blood_everywhere": blood_everywhere, "artery_intro": artery_intro,
    "artery_found": artery_found, "artery_risk": artery_risk, "artery_caveat": artery_caveat,
    "brain_barrier": brain_barrier, "brain_compare": brain_compare, "brain_dementia": brain_dementia,
    "brain_how": brain_how, "placenta": placenta, "baby_bottle": baby_bottle, "other_side": other_side,
    "credit_card": credit_card_shot, "lab_burn": lab_burn, "dementia_reverse": dementia_reverse,
    "know_summary": know_summary, "tips_intro": tips_intro, "tip_water": tip_water,
    "tip_microwave": tip_microwave, "tip_tea": tip_tea, "tip_board": tip_board, "tip_dust": tip_dust,
    "earth_pullout": earth_pullout, "good_news": good_news, "final_line": final_line,
}
SHOTS[NAME]()
render_setup(F0, F1)
render_chunk(f"s{SHOT:02d}")
