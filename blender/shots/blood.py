"""How Long Are Your Blood Vessels? - 9 shots, every visual event fires on the word that names it.

blender -b -P blender/shots/blood.py -- --shot N [--fast] [--chunk I --chunks K] [--still F]
Word times come from projects/blood-vessels/build/timing.json (the voice), so wf("pulled") is the frame
(inside this shot) where the narrator starts saying "pulled".
"""
import json
import math
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from common import *  # noqa: E402,F403
from common import _fcurves  # noqa: E402
from library import anatomy, earth_map, fit_to  # noqa: E402
from mathutils import Matrix  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
PROJECT = os.path.join(ROOT, "projects", "blood-vessels")
SHOT = int(arg("--shot", 1))
STORY = json.load(open(os.path.join(PROJECT, "story.json"), encoding="utf-8"))
TIMING = json.load(open(os.path.join(PROJECT, "build", "timing.json"), encoding="utf-8"))
SC = TIMING["scenes"][SHOT - 1]
T0, T1 = SC["start"], SC["end"]
N = max(24, round((T1 - T0) * FPS))
F0, F1 = 1, N
RED = (1.0, 0.08, 0.06)
print(f"[shot] {SHOT}: {N} frames ({N / FPS:.2f}s)")


def wf(word, nth=0, end=False):
    """Frame (in this shot) where `word` is spoken; nth = which occurrence inside the shot."""
    key = re.sub(r"[^a-z0-9]", "", word.lower())
    hits = [w for w in TIMING["words"] if T0 - 0.05 <= w["start"] < T1
            and key in re.sub(r"[^a-z0-9]", "", w["word"].lower())]
    if not hits:
        print(f"[word] '{word}' not in shot {SHOT}")
        return F0
    w = hits[min(nth, len(hits) - 1)]
    return max(F0, min(F1, 1 + round(((w["end"] if end else w["start"]) - T0) * FPS)))


def linear(ob):
    for fc in _fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


# ------------------------------------------------------------------ sets
def blue_studio():
    clear()
    w = bpy.data.worlds.new("Studio")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    tc, sep, ramp = (nt.nodes.new(t) for t in ("ShaderNodeTexCoord", "ShaderNodeSeparateXYZ", "ShaderNodeValToRGB"))
    ramp.color_ramp.elements[0].color = (0.02, 0.12, 0.42, 1)
    ramp.color_ramp.elements[1].color = (0.12, 0.42, 0.95, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], nt.nodes["Background"].inputs["Color"])
    for loc, e, col in (((2.0, -3.0, 3.0), 400, (1, 1, 1)), ((-2.5, 2.0, 2.0), 250, (0.6, 0.85, 1.0))):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.object
        l.data.energy, l.data.size, l.data.color = e, 3, col
        l.rotation_euler = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def space():
    clear()
    w = bpy.data.worlds.new("Space")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.0, 0.002, 0.008, 1)
    rnd = random.Random(1)
    me = bpy.data.meshes.new("StarPts")
    pts = []
    for _ in range(1500):
        v = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * 40
        pts.append(v)
    me.from_pydata(pts, [], [])
    stars = bpy.data.objects.new("Stars", me)
    scene.collection.objects.link(stars)
    bpy.ops.mesh.primitive_ico_sphere_add(radius=0.04, subdivisions=1)
    dot = bpy.context.object
    dot.data.materials.append(mat("Star", (1, 1, 1), emit=(1, 1, 1), strength=6))
    dot.parent = stars
    stars.instance_type = "VERTS"
    stars.show_instancer_for_render = False
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(-40)))
    bpy.context.object.data.energy = 4.0


def earth(radius=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=128, ring_count=64)
    e = bpy.context.object
    bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new("Earth")
    m.use_nodes = True
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage")
    try:
        tex.image = bpy.data.images.load(earth_map(), check_existing=True)
        nt.links.new(tex.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    except Exception:
        traceback.print_exc()
    nt.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
    e.data.materials.append(m)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radius * 1.03, segments=64, ring_count=32)
    atm = bpy.context.object
    bpy.ops.object.shade_smooth()
    am = bpy.data.materials.new("Atmos")
    am.use_nodes = True
    ant = am.node_tree
    ant.nodes.remove(ant.nodes["Principled BSDF"])
    lw, em, tr, mx = (ant.nodes.new(t) for t in ("ShaderNodeLayerWeight", "ShaderNodeEmission",
                                                  "ShaderNodeBsdfTransparent", "ShaderNodeMixShader"))
    lw.inputs["Blend"].default_value = 0.2
    em.inputs["Color"].default_value = (0.3, 0.6, 1.0, 1)
    em.inputs["Strength"].default_value = 2.5
    ant.links.new(lw.outputs["Facing"], mx.inputs["Fac"])
    ant.links.new(tr.outputs[0], mx.inputs[1])
    ant.links.new(em.outputs[0], mx.inputs[2])
    ant.links.new(mx.outputs[0], ant.nodes["Material Output"].inputs["Surface"])
    atm.data.materials.append(am)
    atm.parent = e
    return e


def latlon(earth_ob, lat, lon, lift=1.0):
    """Point on the textured sphere at (lat, lon) - found through the mesh's own UVs, so it matches the map."""
    me = earth_ob.data
    uvl = me.uv_layers.active.data
    u, v = (lon + 180.0) / 360.0, (lat + 90.0) / 180.0
    best, bd = None, 9.0
    for li, loop in enumerate(me.loops):
        uu, vv = uvl[li].uv
        d = (uu - u) ** 2 + (vv - v) ** 2
        if d < bd:
            best, bd = loop.vertex_index, d
    return me.vertices[best].co.normalized() * lift


def tube(points, radius, name, color=RED, strength=6.0, res=6):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = res
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, pt in zip(sp.points, points):
        p.co = (*pt, 1)
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    ob.data.materials.append(mat(name + "M", color, emit=color, strength=strength))
    return ob


def helix(turns, radius=1.12, tilt=23.0, height=1.3, n=None):
    n = n or int(240 * max(turns, 0.3))
    pts = []
    for i in range(n + 1):
        t = i / n
        a = 2 * math.pi * turns * t
        z = (t - 0.5) * height * min(1.0, turns / 2.5)
        r = math.sqrt(max(0.05, radius ** 2 - z ** 2))
        pts.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    rot = Matrix.Rotation(math.radians(tilt), 3, "X")
    return [rot @ p for p in pts]


def grow(ob, f0, f1, a=0.0, b=1.0):
    ob.data.bevel_factor_end = a
    ob.data.keyframe_insert("bevel_factor_end", frame=f0)
    ob.data.bevel_factor_end = b
    ob.data.keyframe_insert("bevel_factor_end", frame=max(f0 + 1, f1))


def hero_xray(strength=0.6, macros=None):
    human, rig = build_hero(macros=macros)
    root = human.parent or human
    m = bpy.data.materials.new("Xray")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    lw, em, tr, mx, mul = (nt.nodes.new(t) for t in ("ShaderNodeLayerWeight", "ShaderNodeEmission",
                                                       "ShaderNodeBsdfTransparent", "ShaderNodeMixShader",
                                                       "ShaderNodeMath"))
    lw.inputs["Blend"].default_value = 0.35
    em.inputs["Color"].default_value = (0.55, 0.8, 1.0, 1)
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = strength
    nt.links.new(lw.outputs["Facing"], mul.inputs[0])
    nt.links.new(mul.outputs[0], mx.inputs["Fac"])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    for o in [root] + list(root.children_recursive):
        if o.type == "MESH":
            if any(k in o.name.lower() for k in ("eye", "brow", "lash", "teeth", "tongue")):
                o.hide_render = True
                continue
            o.data.materials.clear()
            o.data.materials.append(m)
    arms_relaxed(rig)
    return human, rig


def arms_relaxed(rig):
    reset_pose(rig)
    for side, o in (("L", 0.15), ("R", -0.15)):
        pb = bone(rig, f"upperarm01.{side}")
        if pb:
            aim_bone(rig, pb, (o, 0.02, -1))


def vessels(glow=4.0, names=None):
    """The real circulatory system (Z-Anatomy), glowing red, at body scale/position."""
    objs = anatomy("CardioVascular", names) if names else anatomy("CardioVascular")
    objs = [o for o in objs if len(o.data.vertices) >= 12]
    m = mat("Vessels", (0.8, 0.05, 0.04), rough=0.35, emit=RED, strength=glow)
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(m)
    root = bpy.data.objects.new("VesselRoot", None)
    scene.collection.objects.link(root)
    bpy.context.view_layer.update()
    for o in objs:
        mw = o.matrix_world.copy()
        o.parent = root
        o.matrix_world = mw
    return root, objs, m


def pulse(material, frames, low, high, socket="Emission Strength"):
    s = material.node_tree.nodes["Principled BSDF"].inputs[socket]
    keys = []
    for f in frames:
        keys += [(f, high), (f + 5, low)]
    key_value(s, "default_value", [(F0, low)] + keys, idblock=material.node_tree, interp="LINEAR")


def cam_keys(cam, keys):
    for f, loc, look, lens in keys:
        key_camera(cam, f, loc, look, lens=lens)
    smooth_keys(cam)


# ------------------------------------------------------------------ shots
def s01():  # If you pulled every blood vessel out of your body and laid them end to end,
    blue_studio()
    human, rig = hero_xray(0.7)
    root, objs, m = vessels(3.0)
    fp, fl = wf("pulled"), wf("laid")
    root.keyframe_insert("location", frame=fp)
    root.location = (0.9, -0.2, 0.15)  # the whole network slides out of the body
    root.keyframe_insert("location", frame=fl - 2)
    key_value(m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"], "default_value",
              [(F0, 1.5), (fp, 1.5), (fp + 4, 8.0), (fl, 4.0)], idblock=m.node_tree, interp="LINEAR")
    line = tube([Vector((0.9, -0.2, 1.1)) + Vector((x * 0.25, 0, 0)) for x in range(80)], 0.012, "Line")
    grow(line, fl, wf("end", 1, end=True))
    cam = camera("Cam", lens=30)
    cam_keys(cam, [(F0, (0.3, -4.4, 1.0), (0.2, 0, 0.95), 30),
                   (fl, (0.9, -4.6, 1.05), (0.6, 0, 1.0), 30),
                   (F1, (2.0, -5.2, 1.1), (1.8, 0, 1.05), 30)])


def earth_scene(turns_grow=None, cam_dist=4.2):
    space()
    e = earth(1.0)
    e.rotation_euler.z = math.radians(-60)
    e.keyframe_insert("rotation_euler", index=2, frame=F0)
    e.rotation_euler.z = math.radians(-60 + 12 * N / FPS)
    e.keyframe_insert("rotation_euler", index=2, frame=F1)
    linear(e)
    cam = camera("Cam", lens=35)
    cam_keys(cam, [(F0, (0, -cam_dist, 0.4), (0, 0, 0), 35), (F1, (0.3, -cam_dist + 0.4, 0.35), (0, 0, 0), 35)])
    return e, cam


def s02():  # you've probably heard they'd wrap around the Earth two and a half times.
    e, cam = earth_scene()
    h = tube(helix(2.5), 0.018, "Wrap")
    grow(h, wf("wrap"), wf("times", end=True))


def s03():  # But that number is a mistake from nineteen twenty-nine.
    e, cam = earth_scene()
    h = tube(helix(2.5), 0.018, "Wrap")
    fm = wf("mistake")
    h.data.bevel_factor_end = 1.0
    h.data.keyframe_insert("bevel_factor_end", frame=fm)
    h.data.bevel_factor_end = 0.0
    h.data.keyframe_insert("bevel_factor_end", frame=min(F1, fm + 8))  # snaps back
    m = h.data.materials[0]
    key_value(m.node_tree.nodes["Principled BSDF"].inputs["Emission Color"], "default_value",
              [(F0, (*RED, 1)), (fm - 1, (*RED, 1)), (fm, (1, 1, 1, 1)), (fm + 3, (*RED, 1))],
              idblock=m.node_tree)


def s04():  # A scientist estimated it using a body with fifty kilos of pure muscle, packed with far more capillaries...
    blue_studio()
    normal, nrig = build_hero()
    nroot = normal.parent or normal
    nroot.location.x = -0.55
    arms_relaxed(nrig)
    big, brig = build_hero(macros={"muscle": 1.0, "weight": 1.0, "height": 0.8})
    broot = big.parent or big
    broot.location.x = 0.6
    arms_relaxed(brig)
    fb = wf("body")
    broot.scale = (0.001, 0.001, 0.001)
    broot.keyframe_insert("scale", frame=fb - 1)
    for df, s in ((3, 1.32), (6, 1.22)):
        broot.scale = (s, s, s)
        broot.keyframe_insert("scale", frame=fb + df)
    # capillary web over the big body, appearing on "capillaries"
    fc = wf("capillaries")
    rnd = random.Random(4)
    m = mat("Cap", RED, emit=RED, strength=0.0)
    for k in range(70):
        x, z = 0.6 + rnd.uniform(-0.35, 0.35), rnd.uniform(0.3, 2.0)
        pts, cur = [], Vector((x, -0.25, z))
        for _ in range(6):
            cur = cur + Vector((rnd.uniform(-0.06, 0.06), 0, rnd.uniform(-0.06, 0.06)))
            pts.append(cur.copy())
        cu = bpy.data.curves.new(f"C{k}", "CURVE")
        cu.dimensions, cu.bevel_depth = "3D", 0.004
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, pt in zip(sp.points, pts):
            p.co = (*pt, 1)
        ob = bpy.data.objects.new(f"C{k}", cu)
        scene.collection.objects.link(ob)
        ob.data.materials.append(m)
    key_value(m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"], "default_value",
              [(F0, 0.0), (fc - 1, 0.0), (fc + 4, 6.0)], idblock=m.node_tree, interp="LINEAR")
    fr = wf("real")
    cam = camera("Cam", lens=30)
    cam_keys(cam, [(F0, (0.0, -4.8, 1.1), (0.0, 0, 1.0), 30),
                   (fc, (0.6, -3.6, 1.15), (0.6, 0, 1.05), 30),
                   (fr, (0.0, -4.6, 1.1), (0.0, 0, 1.0), 30),
                   (F1, (-0.4, -4.0, 1.1), (-0.5, 0, 1.0), 30)])


def s05():  # Newer estimates say the real number is closer to nine to nineteen thousand kilometers.
    e, cam = earth_scene()
    h = tube(helix(0.38, height=0.2), 0.02, "Wrap")
    grow(h, wf("nine"), wf("kilometers", end=True))


def s06():  # That's still enough to stretch from New York to Sydney.
    space()
    e = earth(1.0)
    ny, syd = latlon(e, 40.7, -74.0), latlon(e, -33.9, 151.2)
    pts = []
    for i in range(121):
        t = i / 120
        p = ny.slerp(syd, t) if hasattr(ny, "slerp") else (ny.lerp(syd, t)).normalized()
        p = p.normalized() * (1.0 + 0.25 * math.sin(math.pi * t))
        pts.append(p)
    arc = tube(pts, 0.012, "Arc")
    arc.parent = e
    grow(arc, wf("New"), wf("Sydney", end=True))
    m = mat("Pin", (1, 1, 1), emit=(1, 0.9, 0.3), strength=12)
    for p, w in ((ny, "New"), (syd, "Sydney")):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.03, location=p * 1.005)
        pin = bpy.context.object
        pin.data.materials.append(m)
        pin.parent = e
        key_visible([pin], [(wf(w), F1 + 1)])
    # spin the globe from facing New York to facing Sydney while the arc draws
    face_ny = math.atan2(ny.y, ny.x)
    face_syd = math.atan2(syd.y, syd.x)
    def face(a):  # rotate so longitude direction a points at the camera (-Y)
        return -math.pi / 2 - a
    e.rotation_euler.z = face(face_ny)
    e.keyframe_insert("rotation_euler", index=2, frame=F0)
    e.keyframe_insert("rotation_euler", index=2, frame=wf("New"))
    target = face(face_syd)
    while target > e.rotation_euler.z:
        target -= 2 * math.pi
    e.rotation_euler.z = target
    e.keyframe_insert("rotation_euler", index=2, frame=wf("Sydney", end=True))
    cam = camera("Cam", lens=35)
    cam_keys(cam, [(F0, (0, -3.6, 0.2), (0, 0, 0), 35), (F1, (0, -4.6, 0.0), (0, 0, -0.1), 35)])


def s07():  # And almost all of it is capillaries, tubes so thin your blood cells have to squeeze through in single file.
    clear()
    w = bpy.data.worlds.new("Inside")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.12, 0.01, 0.02, 1)
    fcap, fthin, fsq = wf("capillaries"), wf("thin"), wf("squeeze")
    # branching vessel tree (wide) that the camera dives into, then a narrow capillary tube
    rnd = random.Random(5)
    vm = mat("Wall", (0.75, 0.15, 0.17), rough=0.45)
    vm.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.4
    for alpha_attr in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(vm, *alpha_attr)
        except Exception:
            pass
    vm.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.45
    for k in range(9):
        a = math.radians(rnd.uniform(-40, 40))
        pts = [Vector((0, 0, 0)), Vector((math.sin(a) * 1.5, 1.5, rnd.uniform(-0.4, 0.4))),
               Vector((math.sin(a) * 3.0 + rnd.uniform(-0.5, 0.5), 3.0, rnd.uniform(-0.8, 0.8)))]
        t = tube(pts, 0.12 - 0.009 * k, f"Br{k}", (0.75, 0.15, 0.17), strength=0.0)
        t.data.materials[0] = vm
    cap = tube([Vector((0, 0.1 * i - 2.0, 0)) for i in range(61)], 0.05, "Capillary", (0.8, 0.2, 0.2), 0.0)
    cap.data.materials[0] = vm
    cap.location = (0, -0.2, 0)
    # red cells in single file, squeezing (flattening) as they pass the narrow point
    cm = mat("RBC", (0.75, 0.03, 0.04), rough=0.3)
    cm.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.3
    for k in range(14):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.04, segments=32, ring_count=16)
        c = bpy.context.object
        bpy.ops.object.shade_smooth()
        c.data.materials.append(cm)
        c.scale = (1, 0.4, 1)
        y0 = -2.2 + k * 0.13
        c.location = (0, y0, 0)
        c.keyframe_insert("location", frame=F0)
        c.location = (0, y0 + 1.2, 0)
        c.keyframe_insert("location", frame=F1)
        c.keyframe_insert("scale", frame=fsq)
        c.scale = (0.75, 0.55, 0.75)  # squeezed
        c.keyframe_insert("scale", frame=min(F1, fsq + 8))
        linear(c)
    bpy.ops.object.light_add(type="POINT", location=(0.3, -1.0, 0.4))
    bpy.context.object.data.energy = 25
    bpy.ops.object.light_add(type="POINT", location=(-0.4, 1.0, 0.6))
    bpy.context.object.data.energy, bpy.context.object.data.color = 40, (1.0, 0.5, 0.5)
    cam = camera("Cam", lens=30)
    cam.data.clip_start = 0.005
    cam_keys(cam, [(F0, (0.6, -1.0, 1.6), (0, 1.2, 0), 30),
                   (fcap, (0.3, -1.6, 0.6), (0, -0.5, 0), 30),
                   (fthin, (0.12, -1.3, 0.12), (0, -0.4, 0), 35),
                   (F1, (0.09, -0.9, 0.06), (0, -0.3, 0), 40)])


def s08():  # Your heart pushes blood through this entire network about once a minute while you rest.
    blue_studio()
    root, objs, m = vessels(2.0)
    heart = anatomy("CardioVascular", ["Left ventricle", "Right ventricle", "Left atrium", "Right atrium"], exact=True)
    hm = mat("HeartM", (0.7, 0.06, 0.06), rough=0.35)
    hm.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.3
    for o in heart:
        o.data.materials.clear()
        o.data.materials.append(hm)
    hroot = fit_to(heart, (0, 0, 0), 0.16) if heart else None
    if hroot:  # put the heart back where it lives in the chest
        hroot.location = (0.02, -0.02, 1.32)
    beats = list(range(wf("pushes"), F1, 18))
    if hroot:
        for f in beats:
            for df, s in ((0, 1.0), (3, 1.12), (6, 0.97), (10, 1.0)):
                hroot.scale = (s, s, s)
                hroot.keyframe_insert("scale", frame=f + df)
    pulse(m, beats, 1.5, 9.0)
    cam = camera("Cam", lens=30)
    cam_keys(cam, [(F0, (0.15, -0.9, 1.35), (0, 0, 1.32), 35),
                   (wf("entire"), (0.3, -3.6, 1.1), (0, 0, 1.0), 30),
                   (F1, (0.4, -4.2, 1.05), (0, 0, 1.0), 30)])


def s09():  # And it never stops. Not once. For your entire life.
    blue_studio()
    human, rig = hero_xray(0.55)
    root, objs, m = vessels(2.0)
    beats = list(range(F0 + 4, F1, 19))
    pulse(m, beats, 1.2, 7.0)
    cam = camera("Cam", lens=30)
    cam_keys(cam, [(F0, (0.2, -3.0, 1.2), (0, 0, 1.15), 30), (F1, (0.0, -5.2, 1.0), (0, 0, 0.95), 30)])


SHOTS = {i: globals()[f"s{i:02d}"] for i in range(1, 10)}
SHOTS[SHOT]()
render_setup(F0, F1)
render_chunk(f"s{SHOT:02d}")
