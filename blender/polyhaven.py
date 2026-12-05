"""Poly Haven (polyhaven.com, all CC0 - free for monetized videos, no credit needed) asset loader.

In Blender:   from polyhaven import ph_hdri, ph_material, ph_model
Prefetch:     python3 blender/polyhaven.py prefetch      (downloads everything in ASSETS into the cache)

Files are cached in $PH_CACHE (default ~/phcache) so each asset downloads once.
"""
import json
import os
import sys
import time
import urllib.request

CACHE = os.path.expanduser(os.environ.get("PH_CACHE", "~/phcache"))
API = "https://api.polyhaven.com"
UA = {"User-Agent": "shorts-studio-renderer/1.0 (educational video project)"}

# everything the shot scripts use: (kind, id, resolution). Add new ones here so CI prefetches them once.
ASSETS = [
    ("hdri", "kloppenheim_07_puresky", "2k"),
    ("hdri", "kloofendal_overcast_puresky", "2k"),
    ("texture", "sparse_grass", "1k"),
    ("model", "pine_tree_01", "1k"),
    ("model", "grass_medium_01", "1k"),
]


def _get(url, dest=None, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = r.read()
            if dest:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest + ".part", "wb") as f:
                    f.write(data)
                os.replace(dest + ".part", dest)
            return data
        except Exception as e:
            print(f"[polyhaven] retry {k + 1} {url}: {e}")
            time.sleep(2 + 3 * k)
    raise IOError(url)


def _files(asset_id):
    p = os.path.join(CACHE, asset_id, "files.json")
    if not os.path.exists(p):
        _get(f"{API}/files/{asset_id}", p)
    return json.load(open(p, encoding="utf-8"))


def _fetch(entry, folder):
    """entry = {"url", "include"?}; returns local path of the main file."""
    main = os.path.join(folder, os.path.basename(entry["url"]))
    if not os.path.exists(main):
        _get(entry["url"], main)
    for rel, sub in entry.get("include", {}).items():
        dest = os.path.join(folder, rel)
        if not os.path.exists(dest):
            _get(sub["url"], dest)
    return main


def download(kind, asset_id, res="1k"):
    """Returns a local path (hdri: .hdr file, model: .gltf file, texture: dict of map -> jpg)."""
    fs = _files(asset_id)
    folder = os.path.join(CACHE, asset_id, res)
    if kind == "hdri":
        return _fetch(fs["hdri"][res]["hdr"], folder)
    if kind == "model":
        return _fetch(fs["gltf"][res]["gltf"], folder)
    if kind == "texture":
        maps = {}
        for name, key in (("diff", "Diffuse"), ("rough", "Rough"), ("nor", "nor_gl"), ("disp", "Displacement")):
            if key in fs and res in fs[key]:
                maps[name] = _fetch(fs[key][res]["jpg"], folder)
        return maps
    raise ValueError(kind)


# ------------------------------------------------------------------ Blender side
def ph_hdri(asset_id, res="2k", strength=1.0, rotation=0.0, tint=(1, 1, 1)):
    """World lit by a Poly Haven HDRI. Keeps the node called "Background" so shots can key its Strength."""
    import bpy
    path = download("hdri", asset_id, res)
    world = bpy.data.worlds.new(asset_id)
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes["Background"]
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(path, check_existing=True)
    mapping = nt.nodes.new("ShaderNodeMapping")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping.inputs["Rotation"].default_value[2] = rotation
    nt.links.new(coord.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[7].default_value = (*tint, 1)
    nt.links.new(env.outputs["Color"], mix.inputs[6])
    nt.links.new(mix.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    return world


def ph_material(asset_id, res="1k", scale=1.0, name=None):
    """Principled material from a Poly Haven texture set (colour, roughness, normal), tiled by `scale`."""
    import bpy
    maps = download("texture", asset_id, res)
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
    if "nor" in maps:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tex("nor", False).outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


def ph_model(asset_id, res="1k"):
    """Imports a Poly Haven model once and returns a hidden collection to instance with ph_place()."""
    import bpy
    coll = bpy.data.collections.get("PH_" + asset_id)
    if coll:
        return coll
    path = download("model", asset_id, res)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    coll = bpy.data.collections.new("PH_" + asset_id)
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    return coll  # not linked to the scene: only its instances render


def ph_place(coll, location, rot_z=0.0, scale=1.0):
    import bpy
    inst = bpy.data.objects.new(coll.name + "_inst", None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = coll
    inst.location, inst.rotation_euler.z, inst.scale = location, rot_z, (scale, scale, scale)
    bpy.context.scene.collection.objects.link(inst)
    return inst


if __name__ == "__main__" and "prefetch" in sys.argv:
    for kind, aid, res in ASSETS:
        print("[polyhaven]", kind, aid, res, download(kind, aid, res))
