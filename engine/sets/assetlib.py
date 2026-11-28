"""Studio visual overhaul: reusable placement of licensed 3D assets (Poly Haven CC0 glTF in assets/external/polyhaven).

One import per asset per build, then collection instances (cheap, shared meshes & textures). Works for whole assets
and for named PARTS of variant sheets / modular kits (e.g. the clean vs aged hydrant, or one wall bay of a facade kit).

Conventions (verified on every asset listed in META):
  * Poly Haven models are authored at real-world scale (metres) and face -Y in Blender (glTF +Z forward).
  * place(..., rot=deg) turns the asset's front from -Y; 0 = faces -Y (toward the default camera side of our sets),
    90 = faces +X, -90 = faces -X, 180 = faces +Y.
  * anchor 'bottom' puts the selection's bottom-centre at loc; 'origin' keeps the part's own origin (modular kits).
  * Missing files never crash a build: available() lets a set fall back to its procedural version, and the fallback is
    reported in REPORT (so QC can tell an asset-based shot from a fallback shot).

Semantic metadata (META) gives sets the numbers they need without measuring in Blender: seat height, table-top height,
which parts to use, the footprint for collision/avoid checks."""
from __future__ import annotations

import math
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "assets" / "external" / "polyhaven"

# per-asset semantics. parts: default part names (prefix match) when the file is a variant sheet.
META = {
    "sofa_02": {"seat_z": 0.43, "back": "+y"},
    "modern_arm_chair_01": {"seat_z": 0.45},
    "mid_century_lounge_chair": {"seat_z": 0.42},
    "modern_coffee_table_01": {"top_z": 0.39},
    "side_table_01": {"top_z": 0.55},
    "modern_wooden_cabinet": {"top_z": 0.68},
    "wooden_display_shelves_01": {"front": "+x"},
    "fire_hydrant": {"variants": {"clean": ["fire_hydrant", "fire_hydrant_cap_01", "fire_hydrant_cap_02", "fire_hydrant_cap_03",
                                            "fire_hydrant_chain"],
                                  "aged": ["fire_hydrant_aged", "fire_hydrant_cap_01_aged", "fire_hydrant_cap_02_aged",
                                           "fire_hydrant_cap_03_aged", "fire_hydrant_chain_aged"]}, "default": "clean"},
    "metal_trash_can": {"variants": {"clean": ["metal_trash_can", "metal_trash_can_handle_left", "metal_trash_can_handle_right"],
                                     "rust": ["metal_trash_can_rust", "metal_trash_can_rust_handle_left",
                                              "metal_trash_can_rust_handle_right"],
                                     "lid": ["metal_trash_can_lid"]}, "default": "clean"},
    "rollershutter_door": {"variants": {"plain": ["rollershutter_door"], "graffiti": ["rollershutter_door_graffiti"]},
                           "default": "plain"},
    "exterior_aircon_unit": {"variants": {"clean": ["exterior_aircon_unit"], "rusted": ["exterior_aircon_unit_rusted"]},
                             "default": "clean"},
    "modular_street_seating": {"variants": {"back": ["seat", "seat_back", "legs_single", "back_support_l", "back_support_r",
                                                     "crossbar", "suspended_support_01", "arm_rest_01"],
                                            "bench": ["seat_bench", "legs_double", "suspended_support_02"]},
                               "default": "back", "seat_z": 0.45},
    "street_lamp_01": {"light_z": 3.45, "light_x": 0.0},
    "security_light": {"light_z": -0.3},
}

_LIB = {}          # aid -> {"objs": {name: obj}}
_PARTS = {}        # (aid, parts-key, anchor) -> (collection, lo, hi)
REPORT = {"placed": {}, "fallback": []}


def _gltf(aid):
    d = EXT / aid
    return next(iter(sorted(d.glob("*.gltf"))), None) if d.exists() else None


def available(aid):
    return _gltf(aid) is not None


def fallback(aid, why="missing"):
    REPORT["fallback"].append({"asset": aid, "why": why})


def _lib_collection():
    c = bpy.data.collections.get("_asset_library")
    if c is None:
        c = bpy.data.collections.new("_asset_library")          # NOT linked to the scene: sources never render
    return c


def _load(aid):
    if aid in _LIB:
        return _LIB[aid]
    f = _gltf(aid)
    if f is None:
        raise FileNotFoundError(aid)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(f))
    new = [o for o in bpy.data.objects if o not in before]
    lib = _lib_collection()
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
    bpy.context.view_layer.update()
    for m in {m for o in new if o.type == "MESH" for m in o.data.materials if m}:
        _fix_material(m)
    _LIB[aid] = {"objs": {o.name: o for o in new}, "all": new}
    return _LIB[aid]


def _fix_material(m):
    """glTF materials -> Eevee Next friendly: alpha-clipped foliage dithered (sharp, no sorting), glass blended thin."""
    if not m.use_nodes:
        return
    b = m.node_tree.nodes.get("Principled BSDF")
    if b is None:
        return
    nm = m.name.lower()
    if "glass" in nm:
        m.surface_render_method = "BLENDED" if hasattr(m, "surface_render_method") else None
        try:
            m.use_transparency_overlap = False
        except AttributeError:
            pass
    elif b.inputs["Alpha"].is_linked:
        m.surface_render_method = "DITHERED"


def _select(aid, parts):
    lib = _load(aid)
    meta = META.get(aid, {})
    if parts is None and "variants" in meta:
        parts = meta["variants"][meta["default"]]
    elif isinstance(parts, str) and "variants" in meta and parts in meta["variants"]:
        parts = meta["variants"][parts]
    objs = lib["all"]
    if parts is None:
        return [o for o in objs if o.type == "MESH" or o.children]
    names = [parts] if isinstance(parts, str) else list(parts)
    sel = []
    for o in objs:
        if o.type != "MESH":
            continue
        base = o.name.split(".")[0]
        if any(base == n for n in names):
            sel.append(o)
    if not sel:
        raise KeyError(f"{aid}: no part named {names}")
    return sel


def _bbox(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def tinted(m, rgb, name=None, repaint=False):
    """copy of a material with its base colour multiplied by rgb (keeps the texture detail): re-colour a kit.
    repaint=True: colour = normalised luminance x rgb (an orange brick becomes painted cream/grey/sage brick)."""
    key = name or f"{m.name}_{'paint' if repaint else 'tint'}_{'_'.join(str(round(c, 3)) for c in rgb)}"
    t = bpy.data.materials.get(key)
    if t is not None:
        return t
    t = m.copy()
    t.name = key
    b = t.node_tree.nodes.get("Principled BSDF")
    sock = b.inputs["Base Color"]
    mix = t.node_tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[7].default_value = (*rgb, 1.0)
    if sock.is_linked and repaint:
        src = sock.links[0].from_socket
        img = getattr(src.node, "image", None)
        mean = 0.2
        if img is not None:
            import pbr
            mean = pbr._mean_lum(img)
        bw = t.node_tree.nodes.new("ShaderNodeRGBToBW")
        t.node_tree.links.new(src, bw.inputs[0])
        k = t.node_tree.nodes.new("ShaderNodeMath")
        k.operation = "MULTIPLY"
        k.inputs[1].default_value = 1.0 / max(0.02, mean)
        t.node_tree.links.new(bw.outputs[0], k.inputs[0])
        t.node_tree.links.new(k.outputs[0], mix.inputs[6])
    elif sock.is_linked:
        t.node_tree.links.new(sock.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = sock.default_value
    t.node_tree.links.new(mix.outputs[2], sock)
    return t


def part_collection(aid, parts=None, anchor="bottom", skin=None):
    """-> (collection, lo, hi) for the selected parts; instance_offset = bottom-centre (anchor 'bottom') or the
    first part's own origin (anchor 'origin', modular kits whose pieces are designed to snap at their origins).
    skin = {material-name-substring: material}: re-skinned copies (e.g. brick instead of plaster) share nothing with
    the default look; one copy per (asset, parts, skin)."""
    key = (aid, repr(parts), anchor, tuple(sorted((k, v.name) for k, v in skin.items())) if skin else None)
    if key in _PARTS:
        return _PARTS[key]
    objs = _select(aid, parts)
    lo, hi = _bbox(objs)
    coll = bpy.data.collections.new(f"asset_{aid}_{len(_PARTS)}")
    if skin:
        src = objs
        objs = []
        for o in src:
            c = o.copy()
            c.data = o.data.copy()
            for i, ms in enumerate(c.data.materials):
                for sub, rep in skin.items():
                    if ms is not None and sub in ms.name:
                        c.data.materials[i] = rep
            objs.append(c)
    for o in objs:
        coll.objects.link(o)
        for ch in o.children_recursive:
            if ch.name not in coll.objects:
                coll.objects.link(ch)
    if anchor == "origin":
        coll.instance_offset = objs[0].matrix_world.translation.copy()
    else:
        coll.instance_offset = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)
    _PARTS[key] = (coll, lo, hi)
    return _PARTS[key]


def dims(aid, parts=None):
    _, lo, hi = part_collection(aid, parts)
    return hi - lo


def place(aid, loc, rot=0.0, parts=None, fit=None, scale=None, name=None, anchor="bottom", parent=None, tilt=None,
          skin=None):
    """instance an asset (or some of its parts). fit = {'width'|'depth'|'height': metres} uniform scale to a target size.
    -> the instance object (an Empty), or None when the asset is not downloaded (fallback recorded)."""
    if not available(aid):
        fallback(aid)
        return None
    coll, lo, hi = part_collection(aid, parts, anchor, skin)
    s = 1.0
    if scale is not None:
        s = float(scale)
    elif fit:
        k, v = next(iter(fit.items()))
        size = {"width": hi.x - lo.x, "depth": hi.y - lo.y, "height": hi.z - lo.z}[k]
        s = float(v) / max(1e-6, size)
    o = bpy.data.objects.new(name or aid, None)
    o.instance_type = "COLLECTION"
    o.instance_collection = coll
    o.location = loc
    o.rotation_euler = (math.radians(tilt[0]) if tilt else 0.0, math.radians(tilt[1]) if tilt else 0.0, math.radians(rot))
    o.scale = (s, s, s)
    o["asset"] = aid
    bpy.context.scene.collection.objects.link(o)
    if parent is not None:
        o.parent = parent
    REPORT["placed"][aid] = REPORT["placed"].get(aid, 0) + 1
    return o


def footprint(aid, rot=0.0, parts=None, scale=1.0):
    """(half-width x, half-depth y) of the rotated asset footprint in world axes (for avoid/collision checks)."""
    d = dims(aid, parts) * scale
    a = math.radians(rot)
    hx = abs(d.x * math.cos(a)) / 2 + abs(d.y * math.sin(a)) / 2
    hy = abs(d.x * math.sin(a)) / 2 + abs(d.y * math.cos(a)) / 2
    return hx, hy


def local_to_world(loc, rot, v):
    """asset-local offset (x right, y back, z up; front = -Y) -> world point"""
    a = math.radians(rot)
    return (loc[0] + v[0] * math.cos(a) - v[1] * math.sin(a), loc[1] + v[0] * math.sin(a) + v[1] * math.cos(a),
            loc[2] + v[2])
