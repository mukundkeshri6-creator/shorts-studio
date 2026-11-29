"""All 18 shots of "What Happens If You Get Struck By Lightning?" - one shot per script sentence.

blender -b -P blender/shots/lightning.py -- --shot N [--engine CYCLES] [--fast] [--chunk I --chunks K] [--still F]
Shot length comes from projects/lightning-3d/build/timing.json (the real voice) when it exists,
else from a 3.9 words/s estimate. Frames are written as sNN_####.png.
"""
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from common import *  # noqa: E402,F403
from common import _fcurves  # noqa: E402
from mathutils import Matrix  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
PROJECT = os.path.join(ROOT, "projects", "lightning-3d")
SHOT = int(arg("--shot", 1))
X = Vector((1, 0, 0))


def shot_frames(n):
    story = json.load(open(os.path.join(PROJECT, "story.json"), encoding="utf-8"))
    tf = os.path.join(PROJECT, "build", "timing.json")
    if os.path.exists(tf):
        sc = json.load(open(tf, encoding="utf-8"))["scenes"][n - 1]
        dur = sc["end"] - sc["start"]
    else:
        dur = len(story["scenes"][n - 1]["narration"].split()) / 3.9 + 0.35
    return max(24, round(dur * FPS))


N = shot_frames(SHOT)
F0, F1 = 1, N
print(f"[shot] {SHOT}: {N} frames ({N / FPS:.2f}s)")


# ------------------------------------------------------------------ shared pieces
def tilt(rig, names, deg, axis=X):
    pb = bone(rig, *names)
    if pb:
        world_rotate(rig, pb, Quaternion(axis, math.radians(deg)))


def arms_down(rig, out=0.12):
    for side, o in (("L", out), ("R", -out)):
        pb = bone(rig, f"upperarm01.{side}")
        if pb:
            aim_bone(rig, pb, (o, 0.02, -1))


def idle(rig):
    arms_down(rig)
    tilt(rig, ["neck01"], -8)
    tilt(rig, ["head"], -14)


def jolt(seed, amount=1.0):
    rnd = random.Random(seed)

    def pose(rig):
        tilt(rig, ["spine03", "spine02"], (-7 + rnd.uniform(-3, 3)) * amount)
        for side, o in (("L", 1.0), ("R", -1.0)):
            up = bone(rig, f"upperarm01.{side}")
            if up:  # elbows out and down, tensed
                aim_bone(rig, up, (o * 0.75, -0.25 + rnd.uniform(-0.08, 0.08), -0.55 + rnd.uniform(-0.1, 0.1)))
            lo = bone(rig, f"lowerarm01.{side}")
            if lo:  # forearms bent up toward the chest
                aim_bone(rig, lo, (o * 0.25, -0.55, 0.45 + rnd.uniform(-0.15, 0.15)))
        tilt(rig, ["neck01"], -10 * amount)
        tilt(rig, ["head"], (-20 + rnd.uniform(-5, 5)) * amount)
    return pose


def shake_pose(rig, f0, f1, step=2, amount=1.0):
    for k, f in enumerate(range(f0, f1, step)):
        key_pose(rig, f, jolt(k, amount))
    for fc in _fcurves(rig):
        for kp in fc.keyframe_points:
            if f0 <= kp.co.x < f1:
                kp.interpolation = "CONSTANT"


def hero_scene(rain_area=(-6, 6, -3, 6), trees=True):
    clear()
    global FACE
    human, rig = build_hero()
    FACE = Face(human)
    hz = head_top(human)
    storm_field() if trees else None
    r = rain(area=rain_area)
    animate_rain(r, F0, F1)
    flash, moon = lights(hz)
    cam = camera("Cam")
    return human, rig, hz, flash, cam


def body_points(human, n=4000, seed=1, offset=0.015):
    """Surface points (world) over the body and clothes, pushed out along the normals."""
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    root = human.parent or human  # clothes and hair hang off the rig, not the body
    objs = [c for c in [root] + list(root.children_recursive) if c.type == "MESH"]
    for o in objs:
        name = o.name.lower()
        if any(k in name for k in ("eye", "teeth", "tongue", "lash", "brow")):
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = o.matrix_world
        for v in me.vertices:
            pts.append((mw @ (v.co + v.normal * offset)))
        ev.to_mesh_clear()
    rnd = random.Random(seed)
    rnd.shuffle(pts)
    return pts[:n]


def surface_arcs(human, count=70, seed=3, head_z=1.7):
    """Jagged glowing arcs crawling over the body; returns [(curve, top_z)]."""
    from mathutils import kdtree
    pts = body_points(human)
    kd = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    glowm = mat("Arc", (1, 1, 1), emit=(0.55, 0.75, 1.0), strength=14)
    rnd = random.Random(seed)
    arcs = []
    for a in range(count):
        p = pts[rnd.randrange(len(pts))]
        chain = [p]
        for _ in range(rnd.randint(6, 14)):
            near = [q for q, _, _ in kd.find_range(chain[-1], 0.12) if q.z < chain[-1].z - 0.02]
            if not near:
                break
            nxt = near[rnd.randrange(len(near))].copy()
            nxt += Vector((rnd.uniform(-0.01, 0.01), rnd.uniform(-0.01, 0.01), 0))
            chain.append(nxt)
        if len(chain) < 3:
            continue
        ob = _curve_pts(chain, 0.0035, f"Arc{a}")
        ob.data.materials.append(glowm)
        arcs.append((ob, chain[0].z))
    return arcs, glowm


def _curve_pts(points, radius, name):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for p, pt in zip(sp.points, points):
        p.co = (*pt, 1)
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    return ob


def flicker_arcs(arcs, head_z, f0, f1, sweep=(0, 0), seed=9):
    """Each arc flickers on/off; with sweep=(fa, fb) arcs appear from the head down between fa and fb."""
    rnd = random.Random(seed)
    for ob, z in arcs:
        frames = []
        appear = f0
        if sweep[1] > sweep[0]:
            appear = int(sweep[0] + (sweep[1] - sweep[0]) * max(0.0, min(1.0, (head_z - z) / head_z)))
        f = appear
        while f <= f1:
            on = rnd.randint(1, 3)
            frames.append((f, min(f1, f + on - 1)))
            f += on + rnd.randint(1, 4)
        key_visible([ob], frames or [(f1 + 5, f1 + 5)])
        if appear > f0:
            ob.hide_render = True
            ob.keyframe_insert("hide_render", frame=f0)


def hero_obj(human, *keys):
    root = human.parent or human
    for c in [root] + list(root.children_recursive):
        if c.type == "MESH" and any(k in c.name.lower() for k in keys):
            print(f"[hero] {keys} -> {c.name}")
            return c
    print(f"[hero] {keys} not found among", [c.name for c in root.children_recursive])
    return None


def bake_copy(o):
    """A static copy of an armature-deformed mesh in its current pose (to animate it freely)."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    cp = bpy.data.objects.new(o.name + "_free", me)
    scene.collection.objects.link(cp)
    cp.matrix_world = o.matrix_world.copy()
    return cp


def ease(t):
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ shots
def s01():  # This is what happens if you get struck by lightning.
    human, rig, hz, flash, cam = hero_scene()
    strike = 12
    bolt, glow = lightning((1.0, 6.0, 40.0), (0.0, 0.0, hz + 0.02))
    key_pose(rig, F0, idle)
    key_pose(rig, strike - 1, idle)
    shake_pose(rig, strike, strike + 14)
    key_pose(rig, F1, jolt(99))
    FACE.key(F0, "calm")
    FACE.blink(6)
    FACE.key(strike - 1, "calm")
    FACE.key(strike + 1, "pain")
    FACE.key(strike + 8, "scream")
    FACE.key(F1, "pain")
    key_visible(bolt, [(strike, strike + 3), (strike + 5, strike + 8), (strike + 10, strike + 11)])
    key_value(flash, "energy", [(F0, 0), (strike - 1, 0), (strike, 900), (strike + 1, 250), (strike + 2, 800),
                                (strike + 5, 700), (strike + 7, 200), (strike + 10, 500), (strike + 13, 80),
                                (F1, 10)], idblock=flash)
    bg = scene.world.node_tree.nodes["Background"].inputs["Strength"]
    key_value(bg, "default_value", [(F0, 1.0), (4, 3.0), (5, 1.0), (7, 2.2), (8, 1.0), (strike, 2.6),
                                    (strike + 12, 1.0)], idblock=scene.world.node_tree)
    key_camera(cam, F0, (0.55, -4.3, 0.85), (0, 0, 1.75), lens=26)
    key_camera(cam, strike - 1, (0.53, -4.1, 0.88), (0, 0, 1.74), lens=26)
    for i, f in enumerate(range(strike, strike + 8)):
        a = 0.05 * (0.7 ** i) * (1 if i % 2 == 0 else -1)
        key_camera(cam, f, (0.5 + a, -4.0, 0.9 + a * 0.6), (0, 0, 1.72), lens=26, roll=a * 8)
    key_camera(cam, F1, (0.35, -3.0, 1.15), (0, 0, 1.6), lens=28)
    smooth_keys(cam, cam.data)


def s02():  # You're crossing an open field when a storm rolls in.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-10, 14, -2, 6))
    rig.rotation_euler.z = math.radians(90)  # faces +X
    speed, cycle = 1.25, 1.05
    for f in range(F0, F1 + 1, 2):
        t = f / FPS
        ph = 2 * math.pi * t / cycle

        def walk(rig, ph=ph):
            fw = Vector((1, 0, 0))
            for side, off in (("L", 0.0), ("R", math.pi)):
                a = math.radians(24) * math.sin(ph + off)
                bend = math.radians(45) * max(0.0, math.sin(ph + off + 1.2))
                th = bone(rig, f"upperleg01.{side}")
                sh = bone(rig, f"lowerleg01.{side}")
                if th:
                    aim_bone(rig, th, Vector((0, 0, -1)) * math.cos(a) + fw * math.sin(a))
                if sh:
                    b = a - bend
                    aim_bone(rig, sh, Vector((0, 0, -1)) * math.cos(b) + fw * math.sin(b))
                up = bone(rig, f"upperarm01.{side}")
                if up:
                    s = -math.radians(18) * math.sin(ph + off)
                    lat = 0.12 if side == "L" else -0.12
                    aim_bone(rig, up, Vector((0, lat, -1)).normalized() * math.cos(s) + fw * math.sin(s))
            tilt(rig, ["head"], -6)
        key_pose(rig, f, walk)
        rig.location = (speed * t - 1.5, 0, 0.02 * abs(math.sin(ph)))
        rig.keyframe_insert("location", frame=f)
    bg = scene.world.node_tree.nodes["Background"].inputs["Strength"]
    key_value(bg, "default_value", [(F0, 1.7), (F1, 0.9)], idblock=scene.world.node_tree, interp="LINEAR")
    key_value(bg, "default_value", [(int(N * 0.6), 2.8), (int(N * 0.6) + 1, 1.1)], idblock=scene.world.node_tree)
    FACE.key(F0, "worried", 0.6)
    for b in range(F0 + 10, F1 - 4, 38):
        FACE.blink(b)
    FACE.key(F1, "worried")
    x0, x1 = speed * F0 / FPS - 1.5, speed * F1 / FPS - 1.5
    key_camera(cam, F0, (x0 + 0.4, -4.2, 1.15), (x0 + 0.3, 0, 1.15), lens=28)
    key_camera(cam, F1, (x1 + 0.2, -3.8, 1.2), (x1 + 0.15, 0, 1.2), lens=28)
    smooth_keys(cam)


def s03():  # The hair on your head starts to stand up.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-2, 2, -0.3, 2))
    key_pose(rig, F0, idle)
    key_pose(rig, F1, idle)
    hair = hero_obj(human, "short", "hair")
    if hair:
        hc = bake_copy(hair)
        hair.hide_render = True
        bpy.context.view_layer.update()
        piv = Vector((0, 0, hz - 0.12))  # scale the hair up from the crown
        hc.data.transform(hc.matrix_world)
        hc.data.transform(Matrix.Translation(-piv))
        hc.matrix_world = Matrix.Translation(piv)
        hc.scale = (1, 1, 1)
        hc.keyframe_insert("scale", frame=F0 + 6)
        hc.scale = (1.06, 1.06, 1.42)
        hc.keyframe_insert("scale", frame=F1 - 4)
    FACE.key(F0, "calm")
    FACE.blink(F0 + 5)
    FACE.key(int(N * 0.35), "calm")
    FACE.key(int(N * 0.55), "surprise")
    FACE.key(F1, "surprise")
    sparks = []
    rnd = random.Random(2)
    for k in range(10):
        c = Vector((rnd.uniform(-0.05, 0.05), rnd.uniform(-0.04, 0.05), hz + rnd.uniform(0.02, 0.07)))
        pts, cur = [c], c.copy()
        for _ in range(3):
            cur = cur + Vector((rnd.uniform(-0.012, 0.012), rnd.uniform(-0.012, 0.012), rnd.uniform(0.004, 0.015)))
            pts.append(cur.copy())
        s = _curve_pts(pts, 0.0007, f"Spark{k}")
        s.data.materials.append(mat("Spark", (1, 1, 1), emit=(0.6, 0.8, 1.0), strength=20))
        sparks.append((s, hz))
    flicker_arcs(sparks, hz, int(N * 0.45), F1, seed=4)
    key_value(flash, "energy", [(F0, 0), (F1, 0)], idblock=flash)
    key_camera(cam, F0, (0.18, -0.95, hz - 0.05), (0, 0, hz - 0.1), lens=50)
    key_camera(cam, F1, (0.12, -0.72, hz - 0.03), (0, 0, hz - 0.06), lens=50)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 0.8
    cam.data.dof.aperture_fstop = 2.2
    smooth_keys(cam)


def s04():  # ... a bolt carrying around thirty thousand amps hits the top of your head.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-4, 4, -1, 6))
    hit = int(N * 0.55)
    bolt, glow = lightning((-2.0, 4.0, 30.0), (0.0, 0.0, hz + 0.02), seed=13)
    key_grow(bolt, hit - 12, hit)
    key_visible(bolt, [(hit - 12, F1)])
    key_pose(rig, F0, idle)
    key_pose(rig, hit - 1, idle)
    shake_pose(rig, hit, F1 + 1)
    FACE.key(F0, "worried")
    FACE.key(hit - 1, "surprise", 0.7)
    FACE.key(hit + 1, "pain")
    FACE.key(F1, "scream")
    key_value(flash, "energy", [(F0, 0), (hit - 1, 0), (hit, 1000), (hit + 2, 350), (hit + 3, 800), (F1, 300)],
              idblock=flash)
    key_camera(cam, F0, (1.6, -2.2, 0.35), (0, 0, 2.6), lens=22)
    key_camera(cam, F1, (1.3, -1.9, 0.45), (0, 0, 2.3), lens=22)
    smooth_keys(cam)
    label(cam, "30,000 AMPS", hit)


def s05():  # The air around it instantly heats to fifty thousand degrees Fahrenheit.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-2, 2, 0.5, 4))
    bolt, glow = lightning((0.4, 2.0, 30.0), (0.0, 0.0, hz + 0.02), seed=21)
    key_pose(rig, F0, jolt(1))
    shake_pose(rig, F0, F1 + 1, step=3, amount=0.6)
    FACE.key(F0, "scream")
    em = glow.node_tree.nodes["Principled BSDF"].inputs["Emission Color"]
    key_value(em, "default_value", [(F0, (0.75, 0.85, 1.0, 1)), (F1, (1.0, 0.62, 0.3, 1))],
              idblock=glow.node_tree, interp="LINEAR")
    es = glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    key_value(es, "default_value", [(F0, 25), (F1, 60)], idblock=glow.node_tree, interp="LINEAR")
    # heat glow halo around the channel
    halo = mat("Halo", (1, 0.6, 0.3), emit=(1.0, 0.55, 0.25), strength=0.0, alpha=0.25)
    hs = halo.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    key_value(hs, "default_value", [(F0, 0.0), (F1, 3.0)], idblock=halo.node_tree, interp="LINEAR")
    for o in bolt[:1]:
        h = bpy.data.objects.new("Halo", o.data.copy())
        h.data.bevel_depth = 0.05
        h.data.materials.clear()
        h.data.materials.append(halo)
        scene.collection.objects.link(h)
    key_value(flash, "energy", [(F0, 600), (F1, 600)], idblock=flash)
    p = Vector((0.0, 0.0, hz + 1.4))
    key_camera(cam, F0, (p.x + 2.0, -2.6, p.z - 0.6), (p.x, 0, p.z), lens=35)
    key_camera(cam, F1, (p.x + 1.5, -2.0, p.z - 0.4), (p.x, 0, p.z), lens=35)
    smooth_keys(cam)
    label(cam, "50,000°F", int(N * 0.55), dist=1.0, color=(1.0, 0.55, 0.2))


def s06():  # That's around five times hotter than the surface of the sun.
    clear()
    world = bpy.data.worlds.new("Space")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.004, 0.004, 0.01, 1)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, location=(-0.9, 0, 0.3), segments=64, ring_count=32)
    sun = bpy.context.object
    bpy.ops.object.shade_smooth()
    sm = bpy.data.materials.new("Sun")
    sm.use_nodes = True
    nt = sm.node_tree
    b = nt.nodes["Principled BSDF"]
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 6
    nz.inputs["Detail"].default_value = 10
    rp = nt.nodes.new("ShaderNodeValToRGB")
    rp.color_ramp.elements[0].color = (1.0, 0.25, 0.02, 1)
    rp.color_ramp.elements[1].color = (1.0, 0.75, 0.2, 1)
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
    nt.links.new(rp.outputs["Color"], b.inputs["Emission Color"])
    nt.links.new(rp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Emission Strength"].default_value = 3.0
    sun.data.materials.append(sm)
    sun.rotation_euler.z = 0
    sun.keyframe_insert("rotation_euler", index=2, frame=F0)
    sun.rotation_euler.z = math.radians(25)
    sun.keyframe_insert("rotation_euler", index=2, frame=F1)
    bolt, glow = lightning((0.95, 0.3, 2.3), (1.05, 0.0, -1.6), seed=31)
    for o in bolt:
        o.data.bevel_depth *= 2.5
    es = glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    key_value(es, "default_value", [(F0, 25), (int(N * 0.4), 25), (int(N * 0.4) + 6, 120)],
              idblock=glow.node_tree, interp="LINEAR")
    cam = camera("Cam", lens=30)
    key_camera(cam, F0, (0.1, -5.2, 0.35), (0.05, 0, 0.3), lens=30)
    key_camera(cam, F1, (0.1, -4.6, 0.35), (0.05, 0, 0.3), lens=30)
    smooth_keys(cam)
    label(cam, "SUN", 4, dist=2.0, height=-0.62, size=0.035, color=(1, 0.6, 0.2)).location.x = -0.24
    label(cam, "BOLT", 4, dist=2.0, height=-0.62, size=0.035, color=(0.7, 0.85, 1)).location.x = 0.27
    label(cam, "5× HOTTER", int(N * 0.4) + 4)


def flashover_scene(sweep):
    human, rig, hz, flash, cam = hero_scene(rain_area=(-3, 3, -1, 4))
    reset_pose(rig)
    jolt(5, 0.8)(rig)
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=F0)
    bpy.context.view_layer.update()
    FACE.key(F0, "pain")
    FACE.key(int(N * 0.5), "scream")
    FACE.key(F1, "pain")
    arcs, glowm = surface_arcs(human, count=90, head_z=hz)
    flicker_arcs(arcs, hz, F0, F1, sweep=sweep)
    key_value(flash, "energy", [(F0, 220), (F1, 220)], idblock=flash)
    return human, rig, hz, cam


def s07():  # But most of the current doesn't go through you.
    human, rig, hz, cam = flashover_scene((F0, int(N * 0.8)))
    key_camera(cam, F0, (1.1, -2.4, 1.3), (0, 0, 1.15), lens=30)
    key_camera(cam, F1, (0.6, -2.6, 1.3), (0, 0, 1.15), lens=30)
    smooth_keys(cam)


def s08():  # It races across the outside of your wet skin.
    human, rig, hz, cam = flashover_scene((F0, F0))
    key_camera(cam, F0, (-0.6, -1.5, 1.45), (0, 0, 1.35), lens=35)
    key_camera(cam, F1, (-1.2, -1.0, 1.35), (0, 0, 1.3), lens=35)
    smooth_keys(cam)


def s09():  # This is called flashover.
    human, rig, hz, cam = flashover_scene((F0, F0))
    key_camera(cam, F0, (0.0, -3.4, 1.0), (0, 0, 1.0), lens=28)
    key_camera(cam, F1, (0.0, -3.0, 1.05), (0, 0, 1.02), lens=28)
    smooth_keys(cam)
    label(cam, "FLASHOVER", 6, color=(0.6, 0.8, 1.0))


def s10():  # Your sweat and the rain turn into steam so fast, they can blast your shoes right off your feet.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-2, 2, -0.5, 3))
    reset_pose(rig)
    jolt(3, 0.7)(rig)
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=F0)
    bpy.context.view_layer.update()
    blast = int(N * 0.5)
    FACE.key(F0, "pain")
    FACE.key(blast + 1, "scream")
    FACE.key(F1, "scream")
    shoes = hero_obj(human, "shoe")
    if shoes:
        free = bake_copy(shoes)
        shoes.hide_render = True
        bpy.context.view_layer.update()
        # split into left and right shoe by x
        import bmesh
        for side, sgn in (("R", -1), ("L", 1)):
            o = free.copy()
            o.data = free.data.copy()
            o.data.transform(free.matrix_world)
            o.matrix_world = Matrix.Identity(4)
            scene.collection.objects.link(o)
            bm = bmesh.new()
            bm.from_mesh(o.data)
            kill = [v for v in bm.verts if (v.co.x * sgn) < 0]
            bmesh.ops.delete(bm, geom=kill, context="VERTS")
            bm.to_mesh(o.data)
            bm.free()
            c = sum((v.co for v in o.data.vertices), Vector()) / max(1, len(o.data.vertices))
            o.data.transform(Matrix.Translation(-c))
            o.location = c
            o.keyframe_insert("location", frame=blast)
            o.keyframe_insert("rotation_euler", frame=blast)
            o.location = c + Vector((sgn * 0.9, -0.6, 0.9))
            o.rotation_euler = (math.radians(200 * sgn), math.radians(120), math.radians(90 * sgn))
            o.keyframe_insert("location", frame=min(F1, blast + 14))
            o.keyframe_insert("rotation_euler", frame=min(F1, blast + 14))
        free.hide_render = True
    # steam: soft volumetric puffs (noise-shaped density) that billow out at the blast
    steam = bpy.data.materials.new("Steam")
    steam.use_nodes = True
    nt = steam.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.92, 0.94, 0.97, 1)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 4.0
    nz.inputs["Detail"].default_value = 4.0
    dens = nt.nodes.new("ShaderNodeMath")
    dens.operation = "MULTIPLY"
    nt.links.new(nz.outputs["Fac"], dens.inputs[0])
    nt.links.new(dens.outputs["Value"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], nt.nodes["Material Output"].inputs["Volume"])
    key_value(dens.inputs[1], "default_value", [(F0, 0.0), (blast - 6, 3.0), (blast + 2, 9.0), (F1, 4.0)],
              idblock=nt, interp="LINEAR")
    rnd = random.Random(8)
    for k in range(14):
        bpy.ops.mesh.primitive_ico_sphere_add(radius=0.07, subdivisions=2,
            location=(rnd.choice((-0.11, 0.11)) + rnd.uniform(-0.06, 0.06), rnd.uniform(-0.1, 0.1),
                      rnd.uniform(0.03, 0.25)))
        p = bpy.context.object
        p.data.materials.append(steam)
        p.scale = (0.3, 0.3, 0.3)
        p.keyframe_insert("scale", frame=blast - 8)
        s = rnd.uniform(1.6, 3.2)
        p.scale = (s, s, s)
        p.location.z += rnd.uniform(0.2, 0.6)
        p.keyframe_insert("scale", frame=F1)
        p.keyframe_insert("location", frame=F1)
    arcs, _ = surface_arcs(human, count=40, head_z=hz)
    flicker_arcs(arcs, hz, F0, blast + 6)
    key_value(flash, "energy", [(F0, 150), (blast, 600), (blast + 3, 200), (F1, 120)], idblock=flash)
    key_camera(cam, F0, (0.6, -1.3, 0.25), (0, 0, 0.2), lens=30)
    key_camera(cam, F1, (0.45, -1.6, 0.4), (0, 0, 0.35), lens=30)
    smooth_keys(cam)


def s11():  # But here's the problem.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-2, 2, -0.2, 3))
    reset_pose(rig)
    jolt(2, 0.7)(rig)
    for pb in rig.pose.bones:
        pb.keyframe_insert("rotation_quaternion", frame=F0)
    FACE.key(F0, "pain")
    FACE.key(F1, "pain", 0.6)
    key_value(flash, "energy", [(F0, 200), (F1, 0)], idblock=flash, interp="LINEAR")
    bg = scene.world.node_tree.nodes["Background"].inputs["Strength"]
    key_value(bg, "default_value", [(F0, 1.0), (F1, 0.15)], idblock=scene.world.node_tree, interp="LINEAR")
    chest = Vector((0.04, -0.12, hz - 0.42))
    key_camera(cam, F0, (0.3, -2.0, hz - 0.3), chest, lens=32)
    key_camera(cam, F1, (0.06, -0.32, hz - 0.42), chest, lens=32)
    cam.data.clip_start = 0.02
    smooth_keys(cam)


def inside_world(color=(0.08, 0.005, 0.01)):
    clear()
    world = bpy.data.worlds.new("Inside")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (*color, 1)
    rnd = random.Random(6)
    cell = mat("Cells", (0.5, 0.04, 0.05), rough=0.35)
    for _ in range(30):  # blurred blood cells / tissue in the background
        bpy.ops.mesh.primitive_uv_sphere_add(radius=rnd.uniform(0.05, 0.14),
            location=(rnd.uniform(-1.2, 1.2), rnd.uniform(0.8, 2.5), rnd.uniform(-1.2, 1.4)))
        o = bpy.context.object
        o.scale.z = 0.45
        o.rotation_euler = (rnd.random() * 3, rnd.random() * 3, 0)
        o.data.materials.append(cell)
    bpy.ops.object.light_add(type="AREA", location=(1.0, -1.5, 1.5))
    key = bpy.context.object
    key.data.energy, key.data.size, key.data.color = 120, 2, (1.0, 0.8, 0.75)
    key.rotation_euler = (math.radians(50), 0, math.radians(35))
    bpy.ops.object.light_add(type="POINT", location=(-1.2, 0.8, 0.4))
    rim = bpy.context.object.data
    rim.energy, rim.color = 60, (1.0, 0.25, 0.3)
    return key


def s12():  # The part that does get inside hits your heart, and it can stop beating.
    inside_world()
    mb = bpy.data.metaballs.new("Heart")
    mb.resolution = 0.03
    mb.render_resolution = 0.02
    for co, r, sc in (((-0.12, 0, 0.13), 0.21, None), ((0.12, 0, 0.13), 0.21, None),
                      ((0, 0, -0.02), 0.2, (1.25, 0.9, 1.0)), ((0, 0, -0.22), 0.13, (0.75, 0.7, 1.3))):
        e = mb.elements.new()
        e.co, e.radius = co, r
        if sc:
            e.type = "ELLIPSOID"
            e.size_x, e.size_y, e.size_z = sc
    heart = bpy.data.objects.new("Heart", mb)
    scene.collection.objects.link(heart)
    heart.rotation_euler = (0, math.radians(-12), 0)
    hm = mat("HeartMat", (0.45, 0.03, 0.04), rough=0.28)
    hm.node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.3
    heart.data.materials.append(hm)
    vm = mat("Vessel", (0.5, 0.05, 0.06), rough=0.35)
    vb = mat("VesselBlue", (0.1, 0.12, 0.45), rough=0.35)
    for x, m, tilt_y, r_ in ((-0.03, vm, -8, 0.05), (0.09, vb, 18, 0.04), (-0.12, vb, -30, 0.035)):
        bpy.ops.mesh.primitive_cylinder_add(radius=r_, depth=0.3, location=(x, 0.02, 0.36),
                                            rotation=(0, math.radians(tilt_y), 0))
        bpy.context.object.data.materials.append(m)
        bpy.context.object.parent = heart
    zap = int(N * 0.5)
    for f in range(F0, F1 + 1, 2):  # lub-dub until the zap, then a twitch, then still
        t = (f - F0) / FPS
        if f < zap:
            ph = (t * 1.25) % 1.0
            s = 1.0 + 0.07 * math.exp(-((ph - 0.08) / 0.05) ** 2) + 0.045 * math.exp(-((ph - 0.3) / 0.05) ** 2)
        elif f < zap + 8:
            s = 1.0 + (0.05 if (f // 2) % 2 else -0.03)
        else:
            s = 0.97
        heart.scale = (s, s, s)
        heart.keyframe_insert("scale", frame=f)
    bsdf = hm.node_tree.nodes["Principled BSDF"]
    key_value(bsdf.inputs["Base Color"], "default_value",
              [(zap + 6, (0.45, 0.03, 0.04, 1)), (F1, (0.22, 0.02, 0.04, 1))], idblock=hm.node_tree, interp="LINEAR")
    bolt, glow = lightning((0.9, -0.2, 1.6), (0.12, -0.15, 0.15), seed=41)
    for o in bolt:
        o.data.bevel_depth *= 1.2
    key_visible(bolt, [(zap, zap + 2), (zap + 4, zap + 6)])
    # ECG line: beats, then flat
    pts = []
    for i in range(161):
        x = -0.9 + 1.8 * i / 160
        beat = (i % 40)
        y = 0.0
        if i < 100:
            y = {18: 0.05, 19: -0.04, 20: 0.28, 21: -0.12, 22: 0.0, 28: 0.04}.get(beat, 0.0)
        pts.append(Vector((x, -0.55, -0.62 + y)))
    ecg = _curve_pts(pts, 0.006, "ECG")
    ecg.data.materials.append(mat("ECGm", (0.3, 1, 0.4), emit=(0.3, 1.0, 0.4), strength=8))
    key_grow([ecg], F0, F1)
    cam = camera("Cam", lens=35)
    key_camera(cam, F0, (0.35, -1.9, 0.05), (0, 0, -0.05), lens=35)
    key_camera(cam, F1, (0.2, -1.6, 0.0), (0, 0, -0.08), lens=35)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 1.6
    cam.data.dof.aperture_fstop = 2.8
    smooth_keys(cam)
    label(cam, "HEART STOPS", zap + 6, dist=1.0, color=(1.0, 0.35, 0.35))


def s13():  # At the same moment, the thunder can burst your eardrums.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-2, 3, -1, 3))
    key_pose(rig, F0, jolt(4, 0.5))
    FACE.key(F0, "pain", 0.6)
    FACE.key(int(N * 0.5), "pain", 0.6)
    FACE.key(int(N * 0.5) + 2, "scream")
    FACE.key(F1, "pain")
    ear = Vector((0.075, 0.0, hz - 0.13))
    ring_m = mat("Ring", (1, 1, 1), emit=(0.85, 0.9, 1.0), strength=6, alpha=0.6)
    rnd = random.Random(3)
    for k in range(5):
        start = F0 + k * max(2, N // 8)
        bpy.ops.mesh.primitive_torus_add(major_radius=0.25, minor_radius=0.006, location=ear + Vector((1.2, -0.3, 0.3)))
        r = bpy.context.object
        r.data.materials.append(ring_m)
        r.rotation_euler = (0, math.radians(90), math.radians(-15))
        r.scale = (2.5, 2.5, 2.5)
        r.keyframe_insert("location", frame=start)
        r.keyframe_insert("scale", frame=start)
        r.location = ear + Vector((0.02, 0, 0))
        r.scale = (0.08, 0.08, 0.08)
        r.keyframe_insert("location", frame=start + 10)
        r.keyframe_insert("scale", frame=start + 10)
        key_visible([r], [(start, start + 10)])
    bpy.ops.object.light_add(type="POINT", location=ear + Vector((0.03, 0, 0)))
    burst = bpy.context.object.data
    burst.color = (1.0, 0.15, 0.1)
    burst.shadow_soft_size = 0.01
    key_value(burst, "energy", [(F0, 0), (int(N * 0.55), 0), (int(N * 0.55) + 1, 1.5), (F1, 0.6)], idblock=burst)
    key_value(flash, "energy", [(F0, 150), (F1, 150)], idblock=flash)
    for i, f in enumerate(range(F0, F1 + 1, 3)):
        a = 0.006 * (1 if i % 2 else -1)
        key_camera(cam, f, (0.75 + a, -0.6, hz - 0.05 + a), ear, lens=40, roll=a * 60)
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 0.95
    cam.data.dof.aperture_fstop = 6.0
    label(cam, "BOOM", int(N * 0.5), dist=0.5, color=(1, 1, 1))


def fall_keys(rig, f0, f1, back=True):
    for f in range(f0, f1 + 1):
        t = ease(min(1.0, (f - f0) / max(1, f1 - f0))) ** 1.6
        rig.rotation_euler.x = math.radians(-86 * t)
        rig.location.z = 0.12 * t
        rig.keyframe_insert("rotation_euler", index=0, frame=f)
        rig.keyframe_insert("location", index=2, frame=f)


def lying_pose(rig):
    arms_down(rig, out=0.5)
    tilt(rig, ["head"], 10, axis=Vector((0, 1, 0)))


def s14():  # You collapse.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-4, 4, -2, 5))
    start = 4
    key_pose(rig, F0, jolt(7, 0.6))
    key_pose(rig, F0 + start, jolt(7, 0.6))
    key_pose(rig, F1, lying_pose)
    fall_keys(rig, F0 + start, min(F1, F0 + start + 14))
    FACE.key(F0, "pain")
    FACE.key(F0 + start + 4, "pain")
    FACE.key(F0 + start + 12, "out")
    FACE.key(F1, "out")
    key_value(flash, "energy", [(F0, 80), (F1, 0)], idblock=flash, interp="LINEAR")
    key_camera(cam, F0, (1.8, -2.6, 0.9), (0, 0.6, 0.6), lens=26)
    key_camera(cam, F1, (1.6, -2.2, 0.7), (0, 0.8, 0.25), lens=26)
    smooth_keys(cam)


def skin_set():
    clear()
    world = bpy.data.worlds.new("Soft")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.05, 0.04, 0.04, 1)
    bpy.ops.mesh.primitive_plane_add(size=3, location=(0, 0, 0))
    skin = bpy.context.object
    sm = bpy.data.materials.new("Skin")
    sm.use_nodes = True
    nt = sm.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.78, 0.55, 0.45, 1)
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Subsurface Weight"].default_value = 0.4
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 180
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    skin.data.materials.append(sm)
    bpy.ops.object.light_add(type="AREA", location=(0.6, -0.8, 1.6))
    k = bpy.context.object
    k.data.energy, k.data.size = 140, 1.5
    k.rotation_euler = (math.radians(30), 0, math.radians(20))
    # Lichtenberg figure: recursive fern branches lying on the skin, growing by depth
    fern = mat("Fern", (0.55, 0.04, 0.05), rough=0.5, alpha=1.0)
    rnd = random.Random(17)
    branches = []

    def grow(p, ang, length, depth, t0):
        if depth > 6 or length < 0.02:
            return
        pts, cur = [p], p.copy()
        segs = 6
        for i in range(segs):
            ang += rnd.uniform(-0.35, 0.35)
            cur = cur + Vector((math.cos(ang), math.sin(ang), 0)) * (length / segs)
            pts.append(cur.copy())
        branches.append((pts, 0.006 * (0.72 ** depth) + 0.0012, t0, depth))
        for j in range(1, segs):
            if rnd.random() < 0.55:
                side = rnd.choice((-1, 1))
                grow(pts[j], ang + side * rnd.uniform(0.5, 1.1), length * rnd.uniform(0.45, 0.65), depth + 1,
                     t0 + 0.12 + 0.05 * j)

    grow(Vector((-0.2, -0.42, 0.002)), math.radians(75), 0.5, 0, 0.0)
    grow(Vector((-0.05, -0.45, 0.002)), math.radians(100), 0.38, 1, 0.1)
    obs = []
    for i, (pts, r, t0, d) in enumerate(branches):
        o = _curve_pts(pts, r, f"Fern{i}")
        o.data.materials.append(fern)
        obs.append((o, t0))
    return obs, fern


def s15():  # Within an hour, red, fern-shaped patterns spread across your skin...
    obs, fern = skin_set()
    span = max(t for _, t in obs) or 1
    for o, t0 in obs:
        f0 = F0 + int((t0 / span) * N * 0.75)
        key_grow([o], f0, min(F1, f0 + 8))
    cam = camera("Cam", lens=40)
    key_camera(cam, F0, (0.0, -0.35, 0.95), (-0.1, -0.1, 0), lens=35)
    key_camera(cam, F1, (0.0, -0.3, 0.8), (-0.1, -0.1, 0), lens=35)
    smooth_keys(cam)
    label(cam, "WITHIN 1 HOUR", 4, dist=0.4, color=(0.08, 0.05, 0.06))


def s16():  # They fade in a day or two.
    obs, fern = skin_set()
    a = fern.node_tree.nodes["Principled BSDF"].inputs["Alpha"]
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try:
            setattr(fern, attr, val)
        except Exception:
            pass
    key_value(a, "default_value", [(F0, 1.0), (int(N * 0.25), 1.0), (F1, 0.05)], idblock=fern.node_tree,
              interp="LINEAR")
    cam = camera("Cam", lens=40)
    key_camera(cam, F0, (0.0, -0.3, 0.8), (-0.1, -0.1, 0), lens=35)
    key_camera(cam, F1, (0.0, -0.32, 0.88), (-0.1, -0.1, 0), lens=35)
    smooth_keys(cam)
    label(cam, "1–2 DAYS", 4, dist=0.4, color=(0.08, 0.05, 0.06))


def s17():  # And the strangest part?
    human, rig, hz, flash, cam = hero_scene(rain_area=(-3, 3, -2, 3))
    key_pose(rig, F0, lying_pose)
    fall_keys(rig, F0 - 30, F0 - 1)
    FACE.key(F0, "out")
    FACE.key(max(F0 + 1, F1 - 9), "out")
    FACE.key(F1 - 4, "surprise")
    FACE.key(F1, "surprise")
    key_value(flash, "energy", [(F0, 0), (F1, 0)], idblock=flash)
    face = Vector((0, 1.62, 0.2))
    key_camera(cam, F0, (0.5, 0.6, 1.5), face, lens=30)
    key_camera(cam, F1, (0.3, 1.05, 0.95), face, lens=32)
    smooth_keys(cam)


def s18():  # About nine out of ten people struck by lightning survive.
    human, rig, hz, flash, cam = hero_scene(rain_area=(-3, 3, -2, 4))
    up0, up1 = F0 + 3, min(F1, F0 + 3 + int(N * 0.45))
    for f in range(F0, F1 + 1):
        t = 0.0 if f < up0 else ease(min(1.0, (f - up0) / max(1, up1 - up0)))
        rig.rotation_euler.x = math.radians(-86 * (1 - t))
        rig.location.z = 0.12 * (1 - t)
        rig.keyframe_insert("rotation_euler", index=0, frame=f)
        rig.keyframe_insert("location", index=2, frame=f)
    key_pose(rig, F0, lying_pose)
    key_pose(rig, up1, idle)
    key_pose(rig, F1, idle)
    FACE.key(F0, "surprise", 0.6)
    FACE.key(up1, "worried", 0.4)
    FACE.blink(up1 + 4)
    FACE.key(min(F1, up1 + 12), "relief")
    FACE.key(F1, "relief")
    key_value(flash, "energy", [(F0, 0), (F1, 0)], idblock=flash)
    bg = scene.world.node_tree.nodes["Background"].inputs["Strength"]
    key_value(bg, "default_value", [(F0, 1.0), (F1, 1.8)], idblock=scene.world.node_tree, interp="LINEAR")
    key_camera(cam, F0, (1.4, -1.8, 0.6), (0, 0.4, 0.5), lens=28)
    key_camera(cam, F1, (0.6, -3.2, 1.1), (0, 0, 1.1), lens=28)
    smooth_keys(cam)
    label(cam, "9 OUT OF 10 SURVIVE", up1, color=(0.5, 1.0, 0.55))


SHOTS = {i: globals()[f"s{i:02d}"] for i in range(1, 19)}
SHOTS[SHOT]()
render_setup(F0, F1)
render_chunk(f"s{SHOT:02d}")
