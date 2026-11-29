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


def organ(system, names, size=1.0):
    studio()
    objs = anatomy(system, names)
    if objs:
        fit_to(objs, (0, 0, 0), size)


if TEST == 1:
    organ("CardioVascular", ["heart"])
elif TEST == 2:
    organ("VisceralSystem", ["stomach", "intestin", "colon", "duoden", "jejun", "ileum", "cecum", "rectum"], 1.2)
elif TEST == 3:
    organ("NervousSystem", ["brain", "cerebr", "cerebell", "pons", "medulla"])
elif TEST == 4:
    studio((0.2, 0.2, 0.22))
    for i, (m, x) in enumerate((("Lava004", -0.75), ("Ice003", -0.25), ("Metal064", 0.25), ("Rock030", 0.75))):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(x, 0, 0), segments=64, ring_count=32)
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
    STILL = (1 + res[1]) // 2 if res else 1

render_setup(1, 1)
scene.frame_set(STILL if TEST == 5 else 1)
scene.render.filepath = os.path.join(OUT, f"test{TEST}.png")
bpy.ops.render.render(write_still=True)
print("[test] wrote", scene.render.filepath)
