"""Shot 1 - hook: "This is what happens if you get struck by lightning."
3.5 s @ 24 fps. He stands in the storm looking up; sheet lightning flickers; at frame 14 the bolt
hits his head - flash, he jolts with arms flung out, camera kicks; then a slow push-in on the frozen jolt.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import *  # noqa: E402,F403
from common import _fcurves  # noqa: E402

F0, F1, STRIKE = 1, 84, 14

clear()
human, rig = build_hero()
hz = head_top(human)
storm_field()
r = rain()
animate_rain(r, F0, F1)
bolt, glow = lightning((1.2, 6.0, 40.0), (0.0, 0.0, hz + 0.02))
flash, moon = lights(hz)
cam = camera("Cam")

# ---- poses
X = Vector((1, 0, 0))


def tilt(rig, names, deg, axis=X):
    pb = bone(rig, *names)
    if pb:
        world_rotate(rig, pb, Quaternion(axis, math.radians(deg)))


def idle(rig):
    for side, out in (("L", 0.12), ("R", -0.12)):
        pb = bone(rig, f"upperarm01.{side}")
        if pb:
            aim_bone(rig, pb, (out, 0.02, -1))
    tilt(rig, ["neck01"], -10)
    tilt(rig, ["head"], -18)  # looking up at the sky


def jolt(seed):
    rnd = random.Random(seed)

    def pose(rig):
        tilt(rig, ["spine03", "spine02"], -6 + rnd.uniform(-2, 2))
        for side, out in (("L", 1.0), ("R", -1.0)):
            pb = bone(rig, f"upperarm01.{side}")
            if pb:
                aim_bone(rig, pb, (out, -0.15 + rnd.uniform(-0.1, 0.1), -0.25 + rnd.uniform(-0.12, 0.12)))
            lo = bone(rig, f"lowerarm01.{side}")
            if lo:
                aim_bone(rig, lo, (out, -0.1, 0.05 + rnd.uniform(-0.1, 0.15)))
        tilt(rig, ["neck01"], -14)
        tilt(rig, ["head"], -24 + rnd.uniform(-4, 4))
    return pose


if rig:
    key_pose(rig, F0, idle)
    key_pose(rig, STRIKE - 1, idle)
    for k, f in enumerate(range(STRIKE, STRIKE + 12, 2)):  # electric shaking
        key_pose(rig, f, jolt(k))
    key_pose(rig, F1, jolt(99))
    for fc in _fcurves(rig):
        for kp in fc.keyframe_points:
            if STRIKE - 1 <= kp.co.x < STRIKE + 12:
                kp.interpolation = "CONSTANT"

# ---- bolt: flickers on 3 times, then gone
key_visible(bolt, [(STRIKE, STRIKE + 3), (STRIKE + 5, STRIKE + 8), (STRIKE + 10, STRIKE + 11)])
es = glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
key_value(es, "default_value", [(STRIKE, 30), (STRIKE + 1, 12), (STRIKE + 2, 30), (STRIKE + 5, 22),
                                (STRIKE + 6, 9), (STRIKE + 7, 25), (STRIKE + 10, 14)], idblock=glow.node_tree)

# ---- flash on the body, decaying after
key_value(flash, "energy", [(F0, 0), (STRIKE - 1, 0), (STRIKE, 900), (STRIKE + 1, 250), (STRIKE + 2, 800),
                            (STRIKE + 4, 300), (STRIKE + 5, 700), (STRIKE + 7, 200), (STRIKE + 10, 500),
                            (STRIKE + 12, 90), (STRIKE + 16, 40), (STRIKE + 30, 15), (F1, 6)], idblock=flash)

# ---- sheet lightning in the clouds before the strike
bg = scene.world.node_tree.nodes["Background"].inputs["Strength"]
key_value(bg, "default_value", [(F0, 1.0), (4, 3.2), (5, 1.0), (7, 2.4), (8, 1.0), (STRIKE, 2.6),
                                (STRIKE + 12, 1.0)], idblock=scene.world.node_tree)

# ---- camera: low, slow push; kick on impact; keeps creeping in
key_camera(cam, F0, (0.75, -6.6, 0.7), (0, 0, 2.3), lens=24)
key_camera(cam, STRIKE - 1, (0.72, -6.3, 0.72), (0, 0, 2.25), lens=24)
rk = random.Random(5)
for i, f in enumerate(range(STRIKE, STRIKE + 8)):
    a = 0.06 * (0.7 ** i) * (1 if i % 2 == 0 else -1)
    key_camera(cam, f, (0.7 + a, -6.2, 0.74 + a * 0.6), (0, 0, 2.2), lens=24, roll=a * 8)
key_camera(cam, F1, (0.45, -4.3, 1.05), (0, 0, 1.75), lens=26)
smooth_keys(cam, cam.data)

render_setup(F0, F1)
render_chunk("s01")
