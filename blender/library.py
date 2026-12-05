"""More free asset libraries (downloaded on demand, cached in $PH_CACHE like Poly Haven):

  ambientCG   (ambientcg.com, CC0 - no credit needed)       acg_material("Lava004")
  Z-Anatomy   (z-anatomy.com, CC BY-SA 4.0 - CREDIT NEEDED)  anatomy("VisceralSystem", ["Stomach"])
              put in the video description:  "3D anatomy models: Z-Anatomy (CC BY-SA 4.0)"
  Mixamo      (mixamo.com, free with an Adobe account; files are NOT allowed in a public repo,
               so they live in assets/mixamo/ locally or in the private assets repo)
                                                             mixamo_drive(rig, "Falling Back Death")

Prefetch:  python3 blender/library.py prefetch
Catalog:   blender -b -P blender/library.py -- catalog OUT.txt   (lists every anatomy object name)
"""
import io
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from polyhaven import CACHE, _get  # noqa: E402

ACG_STARTER = ["Lava004", "Ice003", "Snow014", "Metal064", "Leather008", "Ground083", "Concrete034",
               "Asphalt026A", "Wood066", "Rock030", "Fabric030", "Plastic010"]
ANATOMY_URL = "https://raw.githubusercontent.com/LluisV/Z-Anatomy/PC-Version/Resources/Models/FBX/{}.fbx"
ANATOMY_SYSTEMS = ["VisceralSystem100", "CardioVascular41", "SkeletalSystem100", "MuscularSystem100",
                   "NervousSystem100", "Joints100"]


# ------------------------------------------------------------------ ambientCG
def acg_download(asset_id, res="1K-JPG"):
    folder = os.path.join(CACHE, "acg", asset_id, res)
    if not (os.path.isdir(folder) and os.listdir(folder)):
        data = _get(f"https://ambientcg.com/get?file={asset_id}_{res}.zip")
        os.makedirs(folder, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(data)).extractall(folder)
    maps = {}
    for f in os.listdir(folder):
        low = f.lower()
        for key, tag in (("diff", "_color."), ("rough", "_roughness."), ("nor", "_normalgl."),
                         ("disp", "_displacement."), ("emit", "_emission."), ("metal", "_metalness."),
                         ("alpha", "_opacity.")):
            if tag in low and low.endswith((".jpg", ".png")):
                maps[key] = os.path.join(folder, f)
    return maps


def acg_material(asset_id, res="1K-JPG", scale=1.0, name=None, emission_strength=0.0):
    import bpy
    maps = acg_download(asset_id, res)
    m = bpy.data.materials.new(name or asset_id)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(coord.outputs["UV"], mapping.inputs["Vector"])

    def tex(key, color=True):
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(maps[key], check_existing=True)
        if not color:
            t.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mapping.outputs["Vector"], t.inputs["Vector"])
        return t
    if "diff" in maps:
        nt.links.new(tex("diff").outputs["Color"], b.inputs["Base Color"])
    if "rough" in maps:
        nt.links.new(tex("rough", False).outputs["Color"], b.inputs["Roughness"])
    if "metal" in maps:
        nt.links.new(tex("metal", False).outputs["Color"], b.inputs["Metallic"])
    if "nor" in maps:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tex("nor", False).outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    if "emit" in maps and emission_strength:
        nt.links.new(tex("emit").outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emission_strength
    return m


# ------------------------------------------------------------------ Z-Anatomy
def anatomy_download(system):
    if not system.endswith(("100", "41")):
        system = next(s for s in ANATOMY_SYSTEMS if s.startswith(system))
    path = os.path.join(CACHE, "zanatomy", system + ".fbx")
    if not os.path.exists(path):
        _get(ANATOMY_URL.format(system), path)
    return path


def anatomy(system, names=None, exact=False):
    """Imports one Z-Anatomy system and returns the mesh objects whose names contain any of `names`
    (case-insensitive); everything else from that system is deleted. names=None keeps all."""
    import bpy
    path = anatomy_download(system)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    if names is None:
        return [o for o in new if o.type == "MESH"]
    want = [n.lower() for n in names]
    keep = []
    for o in new:
        n = o.name.lower()
        hit = (n in want or n.rsplit(".", 1)[0] in want) if exact else any(w in n for w in want)
        if o.type == "MESH" and hit and len(o.data.vertices) >= 12 and "sulcus" not in n and "fissure" not in n:  # skip 2-vertex label lines
            keep.append(o)
    for o in new:
        if o not in keep:
            for k in keep:
                if k.parent == o:
                    mw = k.matrix_world.copy()
                    k.parent = None
                    k.matrix_world = mw
    for o in new:
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    print(f"[anatomy] {system}: kept {[o.name for o in keep][:12]}{'...' if len(keep) > 12 else ''}")
    return keep


def fit_to(objs, center=(0, 0, 0), size=1.0):
    """Moves/scales a group of objects so its bounding box is centred at `center` with largest side `size`."""
    import bpy
    from mathutils import Vector
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    s = size / max(hi - lo)
    mid = (lo + hi) / 2
    from mathutils import Matrix
    M = Matrix.Translation(Vector(center)) @ Matrix.Scale(s, 4) @ Matrix.Translation(-mid)
    for o in objs:  # bake the move into each object, then hang them all on one empty to animate as a group
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = M @ mw
    root = bpy.data.objects.new("AnatomyRoot", None)
    bpy.context.scene.collection.objects.link(root)
    root.location = center
    bpy.context.view_layer.update()
    for o in objs:
        o.parent = root
        o.matrix_parent_inverse = root.matrix_world.inverted()
    print(f"[fit] bounds {tuple(round(v, 3) for v in lo)} .. {tuple(round(v, 3) for v in hi)} scale {s:.4f}")
    bpy.context.view_layer.update()
    return root


# ------------------------------------------------------------------ Earth (NASA Blue Marble, public domain)
EARTH_URL = "https://upload.wikimedia.org/wikipedia/commons/c/cd/Land_ocean_ice_2048.jpg"


def earth_map():
    path = os.path.join(CACHE, "earth", "land_ocean_ice_2048.jpg")
    if not os.path.exists(path):
        _get(EARTH_URL, path)
    return path


# ------------------------------------------------------------------ Mixamo
MIXAMO_DIRS = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "mixamo"),
               os.path.expanduser("~/mixamo")]


def mixamo_file(name):
    """Finds a clip by name, case-insensitive; also matches Mixamo's own file names ("Falling Back Death (1).fbx")."""
    want = name.lower().replace("_", " ")
    best = None
    for d in MIXAMO_DIRS:
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(f)
            if ext.lower() != ".fbx":
                continue
            s = stem.lower().replace("_", " ")
            if s == want:
                return os.path.join(d, f)
            if best is None and want in s:
                best = os.path.join(d, f)
    return best


def mixamo_drive(rig, name, start=1, speed=1.0, in_place=False, until=None):
    """Plays a Mixamo animation (FBX, 'Without Skin') on an MPFB human built with the 'mixamo' rig.
    The clip's own armature is hidden and the hero's bones copy it. Returns (source_rig, last_frame) or None."""
    import bpy
    path = mixamo_file(name)
    if not path:
        print(f"[mixamo] '{name}' not found in {MIXAMO_DIRS}")
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False, ignore_leaf_bones=True)
    new = [o for o in bpy.data.objects if o not in before]
    src = next((o for o in new if o.type == "ARMATURE"), None)
    for o in new:
        if o is not src:
            bpy.data.objects.remove(o, do_unlink=True)
    if not src:
        return None
    src.hide_render = True
    src.hide_viewport = True
    src.location = rig.location.copy()  # keep the FBX import's own scale (Mixamo files are in cm)
    src.rotation_euler.z += rig.rotation_euler.z
    src.scale = [a * b for a, b in zip(src.scale, rig.scale)]
    act = src.animation_data.action if src.animation_data else None
    f0, f1 = (int(act.frame_range[0]), int(act.frame_range[1])) if act else (1, 1)
    if act:  # retime: clip frame f0 -> scene frame `start`
        strip_track = src.animation_data.nla_tracks.new()
        strip = strip_track.strips.new(name, start, act)
        strip.scale = 1.0 / speed
        if until:  # loop the clip until this scene frame
            strip.repeat = max(1.0, (until - start) / max(1.0, (f1 - f0) / speed))
        src.animation_data.action = None
    prefix = lambda n: n.split(":")[-1]  # noqa: E731
    src_bones = {prefix(b.name): b.name for b in src.pose.bones}
    for pb in rig.pose.bones:
        sb = src_bones.get(prefix(pb.name))
        if not sb:
            continue
        c = pb.constraints.new("COPY_ROTATION")
        c.target, c.subtarget = src, sb
        if prefix(pb.name) == "Hips" and not in_place:
            c2 = pb.constraints.new("COPY_LOCATION")
            c2.target, c2.subtarget = src, sb
    last = start + int((f1 - f0) / speed)
    print(f"[mixamo] {name}: frames {f0}-{f1} -> scene {start}-{last}")
    return src, last


# ------------------------------------------------------------------ CLI
if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if argv and argv[0] == "prefetch":
        for a in ACG_STARTER:
            print("[ambientcg]", a, sorted(acg_download(a)))
        for s in ANATOMY_SYSTEMS:
            print("[anatomy]", s, anatomy_download(s))
        print("[earth]", earth_map())
    elif argv and argv[0] == "catalog":
        import bpy
        out = open(argv[1] if len(argv) > 1 else "catalog.txt", "w", encoding="utf-8")
        for s in ANATOMY_SYSTEMS:
            for o in list(bpy.data.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.ops.import_scene.fbx(filepath=anatomy_download(s))
            names = sorted(o.name for o in bpy.data.objects if o.type == "MESH")
            out.write(f"## {s} ({len(names)} meshes)\n" + "\n".join(names) + "\n\n")
            print(f"[catalog] {s}: {len(names)} meshes")
        out.close()
