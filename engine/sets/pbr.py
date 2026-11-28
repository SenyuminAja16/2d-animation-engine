"""Studio visual overhaul: PBR material library built from licensed texture sets (Poly Haven CC0, 1k-2k).

For procedural architecture (walls, floors, counters, kerbs): bl_utils gives every procedural mesh metric UVs
(1 UV unit = 1 m, per-face dominant-axis projection), so `tile` means "one texture repeat = tile metres" on every object
and normal maps have a valid tangent space.

Anti-repetition (the 'obvious tiling' of the old procedural floors):
  * a second lookup of the same texture, rotated and offset, blended by a low-frequency noise mask
  * macro variation: large soft noise that modulates value and roughness (no two planks/tiles share exactly one tone)
Tint keeps the texture's detail (grain, plaster relief, grout) but recolours it (luminance x tint), so one plaster
set serves every wall colour an art director asks for.

material(name, tex_id, ...) returns None when the texture set is not downloaded; callers then fall back."""
from __future__ import annotations

from pathlib import Path

import bpy

EXT = Path(__file__).resolve().parents[2] / "assets" / "external" / "polyhaven"
_IMG = {}
_MAT = {}


def _img(tex_id, mp, color):
    key = (tex_id, mp)
    if key not in _IMG:
        d = EXT / tex_id
        f = next(iter(sorted(d.glob(mp + ".*"))), None) if d.exists() else None
        img = None
        if f is not None:
            img = bpy.data.images.load(str(f), check_existing=True)
            img.colorspace_settings.name = "sRGB" if color else "Non-Color"
        _IMG[key] = img
    return _IMG[key]


def available(tex_id):
    return _img(tex_id, "diff", True) is not None


_SIZE = None


def real_size(tex_id, default=1.0):
    """physical width (m) of one texture repeat, from the license record (assets/external/aset.json 'dimensi_mm')"""
    global _SIZE
    if _SIZE is None:
        import json
        f = EXT.parent / "aset.json"
        _SIZE = {r["id"]: (r.get("dimensi_mm") or [None])[0] for r in (json.loads(f.read_text()) if f.exists() else [])}
    v = _SIZE.get(tex_id)
    return float(v) / 1000.0 if v else default


def _mean_lum(img):
    import numpy as np
    px = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(-1, 4)[::53, :3]
    return float((px @ np.array([0.2126, 0.7152, 0.0722])).mean()) or 0.5


def material(name, tex_id, tile=None, tint=None, tint_mix=1.0, rough=None, rough_mul=1.0, normal=1.0, antitile=0.6,
             macro=0.12, ao=0.5, bright=1.0, sat=1.0, rotate=0.0, coords="uv", metal=0.0, coat=0.0, detail=1.0):
    """-> bpy material or None.
    tile      metres per texture repeat            tint      (r,g,b) linear recolour (keeps luminance detail; detail 0..1 scales how much of it survives)
    rough     override base roughness (map still modulates)   rough_mul  scale the map
    antitile  0..1 strength of the rotated second lookup      macro      0..1 large-scale tone variation
    coords    'uv' (metric UVs from bl_utils; default) | 'world' (top-down world XY, continuous across objects;
              colour/roughness only -- the normal map still uses the UV tangent)"""
    key = (name,)
    if key in _MAT:
        return _MAT[key]
    if tile is None:
        tile = real_size(tex_id)
    elif isinstance(tile, str) and tile.startswith("x"):          # 'x0.5' = half the texture's real size
        tile = real_size(tex_id) * float(tile[1:])
    diff = _img(tex_id, "diff", True)
    if diff is None:
        _MAT[key] = None
        return None
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord")
    if coords == "world":
        geo = N.new("ShaderNodeNewGeometry")
        vec_src = geo.outputs["Position"]
    elif coords == "wall":                                     # vertical surfaces without usable UVs: (x + y, z)
        geo = N.new("ShaderNodeNewGeometry")
        sp = N.new("ShaderNodeSeparateXYZ")
        L.new(geo.outputs["Position"], sp.inputs[0])
        ad = N.new("ShaderNodeMath")
        ad.operation = "ADD"
        L.new(sp.outputs["X"], ad.inputs[0])
        L.new(sp.outputs["Y"], ad.inputs[1])
        cb = N.new("ShaderNodeCombineXYZ")
        L.new(ad.outputs[0], cb.inputs["X"])
        L.new(sp.outputs["Z"], cb.inputs["Y"])
        vec_src = cb.outputs[0]
    else:
        vec_src = tc.outputs["UV"]

    def mapping(scale, rot_deg=0.0, off=(0.0, 0.0, 0.0)):
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1.0 / tile * scale,) * 3
        mp.inputs["Rotation"].default_value = (0.0, 0.0, __import__("math").radians(rotate + rot_deg))
        mp.inputs["Location"].default_value = off
        L.new(vec_src, mp.inputs["Vector"])
        return mp.outputs["Vector"]

    def tex(img, vec):
        t = N.new("ShaderNodeTexImage")
        t.image = img
        t.interpolation = "Linear"
        L.new(vec, t.inputs["Vector"])
        return t

    v1 = mapping(1.0)
    v2 = mapping(1.0, 37.0, (0.37, 0.61, 0.0)) if antitile > 0 else None
    # blend mask: low-frequency noise (about 3 tiles per blob) through a contrasty ramp
    mask = None
    if v2 is not None:
        nz = N.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 0.35 / tile
        nz.inputs["Detail"].default_value = 2.0
        L.new(vec_src, nz.inputs["Vector"])
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value = 0.5 - 0.08
        mr.inputs["From Max"].default_value = 0.5 + 0.08
        mr.inputs["To Max"].default_value = antitile
        L.new(nz.outputs["Fac"], mr.inputs["Value"])
        mask = mr.outputs["Result"]

    def lookup(img, single=False):
        a = tex(img, v1)
        if v2 is None or single:
            return a.outputs["Color"]
        bb = tex(img, v2)
        mx = N.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        L.new(mask, mx.inputs["Factor"])
        L.new(a.outputs["Color"], mx.inputs[6])
        L.new(bb.outputs["Color"], mx.inputs[7])
        return mx.outputs[2]

    col = lookup(diff)
    if tint is not None:
        lum = N.new("ShaderNodeRGBToBW")
        L.new(col, lum.inputs[0])
        k = N.new("ShaderNodeMath")
        k.operation = "MULTIPLY"
        k.inputs[1].default_value = 1.0 / _mean_lum(diff)
        L.new(lum.outputs[0], k.inputs[0])
        if detail != 1.0:                                       # 1 + (k - 1) * detail: calmer surfaces (painted walls)
            kd = N.new("ShaderNodeMath")
            kd.operation = "MULTIPLY_ADD"
            kd.inputs[1].default_value = detail
            kd.inputs[2].default_value = 1.0 - detail
            L.new(k.outputs[0], kd.inputs[0])
            k = kd
        tinted = N.new("ShaderNodeMix")
        tinted.data_type = "RGBA"
        tinted.blend_type = "MULTIPLY"
        tinted.inputs["Factor"].default_value = 1.0
        tinted.inputs[6].default_value = (*tint, 1.0)
        L.new(k.outputs[0], tinted.inputs[7])
        mt = N.new("ShaderNodeMix")
        mt.data_type = "RGBA"
        mt.inputs["Factor"].default_value = tint_mix
        L.new(col, mt.inputs[6])
        L.new(tinted.outputs[2], mt.inputs[7])
        col = mt.outputs[2]
    if macro > 0:
        mn = N.new("ShaderNodeTexNoise")
        mn.inputs["Scale"].default_value = 0.18
        mn.inputs["Detail"].default_value = 3.0
        L.new(vec_src, mn.inputs["Vector"])
        mr = N.new("ShaderNodeMapRange")
        mr.inputs["To Min"].default_value = 1.0 - macro
        mr.inputs["To Max"].default_value = 1.0 + macro
        L.new(mn.outputs["Fac"], mr.inputs["Value"])
        mm = N.new("ShaderNodeMix")
        mm.data_type = "RGBA"
        mm.blend_type = "MULTIPLY"
        mm.inputs["Factor"].default_value = 1.0
        L.new(col, mm.inputs[6])
        cmb = N.new("ShaderNodeCombineColor")
        for i in range(3):
            L.new(mr.outputs["Result"], cmb.inputs[i])
        L.new(cmb.outputs[0], mm.inputs[7])
        col = mm.outputs[2]
    armi = _img(tex_id, "arm", False)
    if armi is not None and ao > 0:
        sep = N.new("ShaderNodeSeparateColor")
        L.new(lookup(armi), sep.inputs[0])
        aom = N.new("ShaderNodeMix")
        aom.data_type = "RGBA"
        aom.blend_type = "MULTIPLY"
        aom.inputs["Factor"].default_value = ao
        L.new(col, aom.inputs[6])
        L.new(sep.outputs[0], aom.inputs[7])
        col = aom.outputs[2]
    if bright != 1.0 or sat != 1.0:
        hsv = N.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = sat
        hsv.inputs["Value"].default_value = bright
        L.new(col, hsv.inputs["Color"])
        col = hsv.outputs["Color"]
    L.new(col, b.inputs["Base Color"])
    ri = _img(tex_id, "rough", False)
    if ri is not None:
        rmr = N.new("ShaderNodeMapRange")
        rmr.clamp = True
        lo, hi = (0.0, 1.0)
        if rough is not None:
            lo, hi = max(0.0, rough - 0.25 * rough_mul), min(1.0, rough + 0.25 * rough_mul)
        else:
            hi = min(1.0, rough_mul)
        rmr.inputs["To Min"].default_value = lo
        rmr.inputs["To Max"].default_value = hi
        L.new(lookup(ri), rmr.inputs["Value"])
        L.new(rmr.outputs["Result"], b.inputs["Roughness"])
    elif rough is not None:
        b.inputs["Roughness"].default_value = rough
    ni = _img(tex_id, "nor", False)
    if coords == "wall" and normal > 0:                         # no tangent frame: bump from the AO/colour relief
        bump = N.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = min(1.0, 0.35 * normal)
        bump.inputs["Distance"].default_value = 0.02
        relief = N.new("ShaderNodeRGBToBW")
        L.new(lookup(armi) if armi is not None else col, relief.inputs[0])
        L.new(relief.outputs[0], bump.inputs["Height"])
        L.new(bump.outputs["Normal"], b.inputs["Normal"])
    elif ni is not None and normal > 0:
        nm = N.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal
        L.new(lookup(ni, single=True), nm.inputs["Color"])      # rotated lookups would break the tangent frame
        L.new(nm.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.08
    _MAT[key] = m
    return m
