"""Test stills for the new libraries:  blender -b -P blender/test_assets.py -- --out DIR --fast --test N
1 heart (Z-Anatomy)  2 stomach + intestines  3 brain  4 ambientCG materials  5 Mixamo clip on the hero
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *  # noqa: E402,F403
from library import acg_material, anatomy, fit_to, mixamo_drive, mixamo_file  # noqa: E402

TEST = int(arg("--test", 1))


def studio(color=(0.06, 0.01, 0.015)):
    clear()
    w = bpy.data.worlds.new("Studio")
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = (*color, 1)
    bpy.ops.object.light_add(type="AREA", location=(1.2, -1.6, 1.6))
    k = bpy.context.object
    k.data.energy, k.data.size = 250, 2
    k.rotation_euler = (math.radians(50), 0, math.radians(35))
    bpy.ops.object.light_add(type="AREA", location=(-1.5, 1.0, 0.6))
    r = bpy.context.object
    r.data.energy, r.data.color = 120, (1.0, 0.5, 0.5)
    r.rotation_euler = (math.radians(70), 0, math.radians(-130))
    cam = camera("Cam", lens=50)
    key_camera(cam, 1, (0.0, -2.6, 0.15), (0, 0, 0), lens=50)
    return cam


def organ(system, names, size=1.0, color=(0.55, 0.08, 0.08)):
    studio()
    objs = anatomy(system, names, exact=True)
    from mathutils import Vector
    for o in objs:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        dims = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        print(f"[debug] {o.name}: verts={len(o.data.vertices)} dims={[round(d, 3) for d in dims]} "
              f"hide_render={o.hide_render} mats={[m.name for m in o.data.materials if m]}")
    m = mat("Organ", color, rough=0.35)
    m.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.25
    for o in objs:
        o.hide_render = False
        o.data.materials.clear()
        o.data.materials.append(m)
    if objs:
        fit_to(objs, (0, 0, 0), size)


def organ_sub(system, subs, size, color):
    studio()
    objs = anatomy(system, subs)
    m = mat("Organ", color, rough=0.4)
    m.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.25
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(m)
    if objs:
        fit_to(objs, (0, 0, 0), size)


if TEST == 1:
    organ("CardioVascular", ["Left ventricle", "Right ventricle", "Left atrium", "Right atrium", "Ascending aorta", "Aortic arch", "Pulmonary trunk", "Superior vena cava"], 0.62)
elif TEST == 2:
    organ("VisceralSystem", ["Stomach", "Duodenum", "Jejunum", "Ileum", "Ascending colon", "Transverse colon", "Descending colon", "Sigmoid colon", "Caecum", "Cecum", "Rectum"], 1.2, (0.75, 0.35, 0.33))
elif TEST == 3:
    brain = ["gyrus", "lobule", "cuneus", "insula", "pole", "cerebell", "vermis", "pons", "midbrain", "medulla oblongata", "flocculus", "tonsil"]
    organ_sub("NervousSystem", brain, 0.7, (0.85, 0.6, 0.6))
elif TEST == 4:
    studio((0.2, 0.2, 0.22))
    for i, (m, x, z) in enumerate((("Lava004", -0.22, 0.25), ("Ice003", 0.22, 0.25), ("Metal064", -0.22, -0.25), ("Rock030", 0.22, -0.25))):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.19, location=(x, 0, z), segments=64, ring_count=32)
        bpy.ops.object.shade_smooth()
        bpy.context.object.data.materials.append(acg_material(m, emission_strength=4.0 if "Lava" in m else 0))
elif TEST == 5:
    clear()
    human, rig = build_hero(rig_type="mixamo")
    storm_field()
    lights(head_top(human))
    cam = camera("Cam", lens=30)
    key_camera(cam, 1, (1.5, -3.6, 1.1), (0, 0, 0.9), lens=30)
    name = next((n for n in ("Falling Back Death", "Walking", "Standing Up") if mixamo_file(n)), None)
    res = mixamo_drive(rig, name, start=1) if name else None

render_setup(1, 1)
frames = [1]
if TEST == 5 and res:
    frames = [max(1, int(res[1] * k)) for k in (0.15, 0.45, 0.75, 1.0)]
for i, f in enumerate(frames):
    scene.frame_set(f)
    if TEST == 5:
        print(f"[mixamo] frame {f}: hips at", tuple(round(v, 2) for v in (rig.matrix_world @ rig.pose.bones[0].head)))
    scene.render.filepath = os.path.join(OUT, f"test{TEST}{'abcd'[i] if len(frames) > 1 else ''}.png")
    bpy.ops.render.render(write_still=True)
    print("[test] wrote", scene.render.filepath)
