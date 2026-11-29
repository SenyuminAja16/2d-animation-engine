"""Helper Blender (dipakai di dalam Blender saja): material, bentuk dasar, lampu, animasi noise, billboard."""
import math
import random

import bmesh
import bpy


def scene():
    return bpy.context.scene


# ------------------------------------------------------------------ animasi
def fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "layers") and act.layers:           # Blender 4.4+ (layered action)
        return [f for layer in act.layers for strip in layer.strips for cb in strip.channelbags for f in cb.fcurves]
    return list(act.fcurves)


def fc(idblock, path, index=0):
    for f in fcurves(idblock):
        if f.data_path == path and f.array_index == index:
            return f


def noise(idblock, path, index, strength, scale, start=None, end=None):
    """Getaran acak (F-curve noise modifier) pada satu properti."""
    if fc(idblock, path, index) is None:
        try:
            idblock.keyframe_insert(path, index=index, frame=1)
        except TypeError:
            idblock.keyframe_insert(path, frame=1)
    m = fc(idblock, path, index).modifiers.new("NOISE")
    m.strength, m.scale, m.phase = strength, scale, random.uniform(0, 500)
    if start is not None:
        m.use_restricted_range = True
        m.frame_start, m.frame_end = start, end
        m.blend_in = m.blend_out = 3
    return m


def interp(idblock, mode="LINEAR", easing=None, cycles=False):
    for f in fcurves(idblock):
        for k in f.keyframe_points:
            k.interpolation = mode
            if easing:
                k.easing = easing
        if cycles:
            f.modifiers.new("CYCLES")


# ------------------------------------------------------------------ material
_mat_cache = {}


def mat(name, color, rough=0.6, emit=None, strength=0.0, metal=0.0):
    key = (name, tuple(color), rough, tuple(emit) if emit else None, strength, metal)
    if key in _mat_cache:
        return _mat_cache[key]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    _mat_cache[key] = m
    return m


def aus(m, variasi=0.08, kotor=0.25, gores=0.0, celah=0.35, rembes=0.0, warna_gores=None, skala=1.0, serat=0.0):
    """Phase 4.1-C2: keausan & variasi material prosedural (PBR tetap Principled; dipakai ulang untuk semua hero asset).
      variasi : variasi nilai warna (noise lembut, koordinat objek)       kotor : kotoran menebal ke BAWAH objek
      gores   : goresan memanjang yang membuka 'warna_gores' (cat terkelupas / logam)
      celah   : kotoran di celah/sambungan (node Ambient Occlusion -- didukung Eevee)
      rembes  : noda air mengalir turun (dinding/fasad)
    Idempoten (material yang sudah diberi aus tidak diubah lagi)."""
    if m is None or not m.use_nodes or m.get("aus"):
        return m
    nt = m.node_tree; N, L = nt.nodes, nt.links
    b = N.get("Principled BSDF")
    if b is None or b.inputs["Base Color"].is_linked:
        return m
    base = tuple(b.inputs["Base Color"].default_value)
    rough = b.inputs["Roughness"].default_value
    tc = N.new("ShaderNodeTexCoord")

    def noise(scale, detail=4.0, stretch=None):
        n = N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale * skala; n.inputs["Detail"].default_value = detail
        if stretch:
            mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch
            L.new(tc.outputs["Object"], mp.inputs["Vector"]); L.new(mp.outputs[0], n.inputs["Vector"])
        else:
            L.new(tc.outputs["Object"], n.inputs["Vector"])
        return n.outputs["Fac"]

    def mathn(op, a, b_=None, clamp=False):
        n = N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for i, v in enumerate((a, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    def mixc(fac, c1, c2, blend="MIX"):
        n = N.new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = blend
        for sock, v in ((0, fac),):
            if isinstance(v, (int, float)):
                n.inputs[0].default_value = v
            else:
                L.new(v, n.inputs[0])
        for idx, c in ((6, c1), (7, c2)):
            if isinstance(c, tuple):
                n.inputs[idx].default_value = c if len(c) == 4 else (*c, 1)
            else:
                L.new(c, n.inputs[idx])
        return n.outputs[2]
    # variasi nilai: base x (1 +- variasi)
    v = mathn("ADD", mathn("MULTIPLY", mathn("SUBTRACT", noise(3.0), 0.5), 2 * variasi), 1.0)
    col = mixc(1.0, base, (1, 1, 1, 1), "MULTIPLY")
    cv = N.new("ShaderNodeCombineXYZ")
    for i in range(3):
        L.new(v, cv.inputs[i])
    col = mixc(1.0, col, cv.outputs[0], "MULTIPLY")
    if serat > 0:                                                   # serat kayu: pita memanjang (arah z & x objek)
        for st in ((0.06, 0.06, 1.0), (1.0, 0.06, 0.06)):
            w = N.new("ShaderNodeTexWave"); w.wave_type = "BANDS"; w.inputs["Scale"].default_value = 9.0 * skala
            w.inputs["Distortion"].default_value = 6.0; w.inputs["Detail"].default_value = 3.0
            w.bands_direction = "X" if st[0] < 1 else "Z"
            mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = st
            L.new(tc.outputs["Object"], mp.inputs["Vector"]); L.new(mp.outputs[0], w.inputs["Vector"])
            f = mathn("MULTIPLY", mathn("POWER", w.outputs["Fac"], 3.0), serat * 0.5)
            col = mixc(f, col, tuple(c * 0.55 for c in base[:3]) + (1,))
    dark = tuple(c * 0.45 for c in base[:3]) + (1,)
    dirt = (0.09, 0.075, 0.06, 1)
    if kotor > 0:                                                   # kotoran menebal ke bawah (z lokal objek)
        sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
        low = mathn("SUBTRACT", 1.0, mathn("MULTIPLY", sep.outputs[2], 2.2), clamp=True)
        f = mathn("MULTIPLY", mathn("MULTIPLY", low, mathn("ADD", noise(9.0, 6.0), 0.2)), kotor, clamp=True)
        col = mixc(f, col, dirt)
    if celah > 0:                                                   # celah/sambungan
        ao = N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.06; ao.samples = 8
        f = mathn("MULTIPLY", mathn("SUBTRACT", 1.0, ao.outputs["AO"]), celah * 1.6, clamp=True)
        col = mixc(f, col, dark)
    if rembes > 0:                                                  # noda air mengalir turun
        f = mathn("MULTIPLY", mathn("GREATER_THAN", noise(4.0, 2.0, (6.0, 6.0, 0.25)), 0.58), rembes)
        col = mixc(f, col, tuple(c * 0.6 for c in base[:3]) + (1,))
    rgh = mathn("ADD", rough, mathn("MULTIPLY", mathn("SUBTRACT", noise(7.0), 0.5), 0.25), clamp=True)
    if gores > 0:                                                   # goresan memanjang
        sc_ = mathn("GREATER_THAN", noise(14.0, 8.0, (1.0, 1.0, 9.0)), 1.0 - 0.12 * gores)
        col = mixc(sc_, col, warna_gores or (0.55, 0.55, 0.56, 1))
        rgh = mathn("SUBTRACT", rgh, mathn("MULTIPLY", sc_, 0.2), clamp=True)
    L.new(col, b.inputs["Base Color"])
    L.new(rgh, b.inputs["Roughness"])
    m["aus"] = 1
    return m


def glow(name, color, strength):
    return mat(name, color, 0.4, color, strength)


def srgb(c):
    """warna 0-255 (sRGB) -> linear 0-1 untuk Blender"""
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(ch(v) for v in c[:3])


# ------------------------------------------------------------------ bentuk
def _finish(o, name, material, parent):
    o.name = name
    if material:
        o.data.materials.append(material)
    if parent:
        o.parent = parent
    return o


def metric_uv(bm):
    """Studio visual overhaul: UV metrik (1 unit UV = 1 m) per sisi, diproyeksikan ke sumbu dominan normalnya.
    Tekstur PBR (engine/sets/pbr.py) memakai UV ini -> skala ubin sama di semua objek & peta normal punya tangen."""
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for lp in f.loops:
            c = lp.vert.co
            lp[uv].uv = (c.y, c.z) if ax == 0 else ((c.x, c.z) if ax == 1 else (c.x, c.y))


def _obj(name, bm, loc, rot, smooth=False):
    """buat objek langsung dari bmesh (tanpa bpy.ops: tetap cepat walau adegan berisi ribuan objek)"""
    bm.normal_update()
    metric_uv(bm)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me)
    o.location = loc; o.rotation_euler = rot
    scene().collection.objects.link(o)
    return o


BEVEL = {"on": True}                                          # matikan untuk debug cepat


def box(name, loc, size, material, rot=(0, 0, 0), parent=None, bevel=None):
    """kotak dengan tepi membulat tipis (bevel) supaya tepi menangkap cahaya seperti benda nyata.
    bevel=None -> otomatis sesuai ukuran; 0 -> tajam."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    smallest, largest = min(size), max(size)
    if bevel is None:
        bevel = 0.0 if (largest > 12 or smallest < 0.008) else min(0.02, smallest * 0.18)
    if bevel > 0 and BEVEL["on"]:
        bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bevel, segments=2, affect="EDGES",
                        profile=0.5, clamp_overlap=True)
    o = _finish(_obj(name, bm, loc, rot, smooth=bevel > 0), name, material, parent)
    if bevel > 0:                                                    # sudut halus, sisi datar tetap tajam
        try:
            o.data.shade_smooth_by_angle(angle=math.radians(35))   # Blender 4.1+
        except AttributeError:
            pass
    return o


def cyl(name, loc, r, depth, material, rot=(0, 0, 0), verts=12, parent=None, bevel=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r, radius2=r, depth=depth)
    if bevel is None:
        bevel = 0.0 if (r > 3 or depth > 12 or min(r, depth) < 0.01) else min(0.015, min(r, depth) * 0.15)
    rim = [e for e in bm.edges if abs(e.verts[0].co.z) > depth / 2 - 1e-4 and abs(e.verts[1].co.z) > depth / 2 - 1e-4
           and abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-5]
    if bevel > 0 and BEVEL["on"] and rim:
        bmesh.ops.bevel(bm, geom=rim, offset=bevel, segments=2, affect="EDGES", profile=0.5, clamp_overlap=True)
    o = _finish(_obj(name, bm, loc, rot, smooth=True), name, material, parent)
    try:
        o.data.shade_smooth_by_angle(angle=math.radians(40))
    except AttributeError:
        pass
    return o


def ball(name, loc, r, material, sub=1, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    return _finish(_obj(name, bm, loc, (0, 0, 0), smooth=True), name, material, parent)


def empty(name, loc, rot_z=0.0):
    o = bpy.data.objects.new(name, None)
    o.location = loc; o.rotation_euler = (0, 0, rot_z)
    scene().collection.objects.link(o)
    return o


def light(kind, loc, energy, color, size=0.2, rot=(0, 0, 0), spot=None, parent=None):
    ld = bpy.data.lights.new(f"L_{kind}", kind)
    ld.energy, ld.color = energy, color
    if kind in ("POINT", "SPOT"):
        ld.shadow_soft_size = size
    if spot:
        ld.spot_size, ld.spot_blend = spot
    o = bpy.data.objects.new(ld.name, ld); o.location = loc; o.rotation_euler = rot
    scene().collection.objects.link(o)
    if parent:
        o.parent = parent
    return o


def text(body, loc, size, material, face_x):
    """teks berdiri: face_x=+1 menghadap +X, -1 menghadap -X"""
    bpy.ops.object.text_add(location=loc, rotation=(math.radians(90), 0, math.radians(90 * face_x)))
    t = bpy.context.object
    t.data.body, t.data.size, t.data.extrude = body, size, 0.015
    t.data.align_x, t.data.align_y = "CENTER", "CENTER"
    t.data.materials.append(material)
    return t


def wire(points, r, material):
    cu = bpy.data.curves.new("kabel", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r
    sp = cu.splines.new("POLY"); sp.points.add(len(points) - 1)
    for p, v in zip(sp.points, points):
        p.co = (*v, 1)
    o = bpy.data.objects.new("kabel", cu); scene().collection.objects.link(o)
    cu.materials.append(material)
    return o


# ------------------------------------------------------------------ billboard tokoh 2D
def image_mat(name, image, emission=0.4, fade=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    m.surface_render_method = "DITHERED"
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image; image.alpha_mode = "STRAIGHT"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    if fade:                                                   # transparansi diatur lewat warna objek (alpha)
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], mul.inputs[0]); nt.links.new(oi.outputs["Alpha"], mul.inputs[1])
        nt.links.new(mul.outputs[0], b.inputs["Alpha"])
    else:
        nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Emission Strength"].default_value = emission
    b.inputs["Roughness"].default_value = 1.0
    b.inputs["Specular IOR Level"].default_value = 0.0
    return m


ALPHA_POLICY = "auto"          # auto | dithered | clip   (plan/latar 'alpha_tokoh' dapat menimpa; lihat blender_build)
SOFT_MAX = 0.35                # porsi piksel semi-transparan maksimum agar lapisan dianggap bertepi keras


def soft_fraction(image):
    """porsi piksel semi-transparan (0.08 < a < 0.92) di antara piksel yang tidak kosong"""
    import numpy as np
    n = image.size[0] * image.size[1]
    if n == 0:
        return 1.0
    buf = np.empty(n * 4, dtype=np.float32)
    image.pixels.foreach_get(buf)
    a = buf[3::4]
    vis = a > 0.08
    return float(np.count_nonzero(vis & (a < 0.92)) / max(1, np.count_nonzero(vis)))


def alpha_policy(image):
    """Uji A/B Phase 4D: DITHERED membuat piksel semi-transparan berbintik (perona pipi, garis tepi); BLENDED tidak menulis
    depth -> DOF mengaburkan tokoh (gagal); CLIP menghapus bintik tetapi membuat lapisan lembut keras. Maka per tekstur:
    lapisan bertepi keras -> clip, lapisan lembut (perona, bayangan) -> dithered."""
    if ALPHA_POLICY in ("dithered", "clip"):
        return ALPHA_POLICY
    return "clip" if soft_fraction(image) < SOFT_MAX else "dithered"


def char_mat(name, image, look, crop=None, flat_normal=False):
    """Shader khusus tokoh 2D (terpisah dari sprite efek/bayangan).
    warna = gambar x clamp(ambien + gain x cahaya_datang, 0, batas)
    - cahaya_datang dibaca dari Diffuse BSDF -> Shader to RGB (ikut warna lampu & bayangan, jadi tetap menyatu)
    - 'ambien' = lantai terang bertint (tokoh di sisi gelap tetap terbaca)
    - 'batas'  = plafon (wajah dekat bohlam tidak terbakar / menguning)
    - keluaran Emission murni: garis tinta & highlight mata tidak terkena spekular / AgX shoulder berlebihan."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    m.surface_render_method = "DITHERED"
    nt = m.node_tree; N, Ln = nt.nodes, nt.links
    for n in list(N):
        if n.type != "OUTPUT_MATERIAL":
            N.remove(n)
    out = next(n for n in N if n.type == "OUTPUT_MATERIAL")
    tex = N.new("ShaderNodeTexImage"); tex.image = image; image.alpha_mode = "STRAIGHT"
    tex.interpolation = "Cubic"
    dif = N.new("ShaderNodeBsdfDiffuse"); dif.inputs["Color"].default_value = (1, 1, 1, 1)
    if flat_normal:                       # non-planar ink (curve limbs): lit like a camera-facing sprite plane
        geo = N.new("ShaderNodeNewGeometry"); Ln.new(geo.outputs["Incoming"], dif.inputs["Normal"])
    s2r = N.new("ShaderNodeShaderToRGB"); Ln.new(dif.outputs[0], s2r.inputs[0])
    def math(op, a, b=None):
        n = N.new("ShaderNodeMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Ln.new(v, n.inputs[i])
        return n.outputs[0]

    def vmath(op, a, b):
        n = N.new("ShaderNodeVectorMath"); n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (tuple, list)):
                n.inputs[i].default_value = v
            else:
                Ln.new(v, n.inputs[i])
        return n.outputs[0]

    bw = N.new("ShaderNodeRGBToBW"); Ln.new(s2r.outputs["Color"], bw.inputs[0])
    lum = bw.outputs[0]
    # respons lembut: k = 1 - exp(-gain * L)  (0 di gelap, mendekati 1 di dekat lampu, tanpa terbakar)
    k = math("SUBTRACT", 1.0, math("EXPONENT", math("MULTIPLY", lum, -look.get("gain", 2.0))))
    # warna lampu dinormalkan lalu dipakai sebagian (tint_lampu)
    hue = vmath("DIVIDE", s2r.outputs["Color"], math("ADD", lum, 1e-4))
    hue = vmath("MINIMUM", hue, (1.6, 1.6, 1.6))
    t = look.get("tint_lampu", 0.5)
    mixh = N.new("ShaderNodeMix"); mixh.data_type = "VECTOR"; mixh.inputs[0].default_value = t
    mixh.inputs[4].default_value = (1, 1, 1); Ln.new(hue, mixh.inputs[5])
    amb = look.get("ambien", (0.5, 0.52, 0.6))
    top = look.get("batas", 1.0)
    span = vmath("SUBTRACT", (top, top, top), amb)               # ruang dari ambien ke batas
    lit = vmath("MULTIPLY", span, mixh.outputs[1])
    sc = N.new("ShaderNodeVectorMath"); sc.operation = "SCALE"; Ln.new(lit, sc.inputs[0]); Ln.new(k, sc.inputs["Scale"])
    shade = vmath("ADD", sc.outputs[0], amb)
    cap = N.new("ShaderNodeVectorMath"); cap.operation = "MINIMUM"; cap.inputs[1].default_value = (top * 1.1,) * 3
    Ln.new(shade, cap.inputs[0])
    mul = N.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1.0
    Ln.new(tex.outputs["Color"], mul.inputs[6]); Ln.new(cap.outputs[0], mul.inputs[7])
    col_out = mul.outputs[2]
    rims = look.get("rim") or []
    if rims and crop:
        col_out = _rim_nodes(N, Ln, math, vmath, tex, image, col_out, rims, crop, look)
    em = N.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = look.get("kuat", 1.0)
    Ln.new(col_out, em.inputs["Color"])
    tr = N.new("ShaderNodeBsdfTransparent")
    mix = N.new("ShaderNodeMixShader")
    alpha = tex.outputs["Alpha"]
    if alpha_policy(image) == "clip":                         # Phase 4D-D1: lapisan bertepi keras -> alpha ambang (tanpa bintik dither)
        alpha = math("GREATER_THAN", alpha, 0.5)
        m["alpha"] = "clip"
    else:
        m["alpha"] = "dithered"
    Ln.new(alpha, mix.inputs[0]); Ln.new(tr.outputs[0], mix.inputs[1]); Ln.new(em.outputs[0], mix.inputs[2])
    Ln.new(mix.outputs[0], out.inputs["Surface"])
    return m


def _rim_nodes(N, Ln, math, vmath, tex, image, base, rims, crop, look):
    """Phase 4.1-C1: cahaya pinggir (rim) 2D pada tokoh dari LAMPU NYATA adegan.
    Arah (u, v di ruang sprite, sudah termasuk cermin) & kekuatan per frame dihitung di Python (bl_rim.bake) dan
    dibaca lewat driver dari properti root tokoh 'rim<i>_u/_v/_k'. Pita rim = piksel ISI (bukan tinta) yang
    tetangganya sejauh 'rim_px' ke arah lampu transparan; warna = warna lampu."""
    cw, ch = max(1.0, crop[2] - crop[0]), max(1.0, crop[3] - crop[1])
    px = float(look.get("rim_px", 44))                                  # > tebal tinta+siluet (~20 px) -> pita di isi
    uvn = N.new("ShaderNodeUVMap")
    acc = base
    bw = N.new("ShaderNodeRGBToBW"); Ln.new(tex.outputs["Color"], bw.inputs[0])
    notink = N.new("ShaderNodeMapRange"); notink.interpolation_type = "SMOOTHSTEP"
    Ln.new(bw.outputs[0], notink.inputs["Value"]); notink.inputs["From Min"].default_value = 0.10; notink.inputs["From Max"].default_value = 0.22
    for i, r in enumerate(rims[:2]):
        vals = {}
        for key in ("u", "v", "k"):
            vn = N.new("ShaderNodeValue"); vn.label = f"rim{i}_{key}"; vn.outputs[0].default_value = 0.0
            vals[key] = vn.outputs[0]
        du = math("MULTIPLY", vals["u"], px / cw)
        dv = math("MULTIPLY", vals["v"], px / ch)
        off = N.new("ShaderNodeCombineXYZ"); Ln.new(du, off.inputs[0]); Ln.new(dv, off.inputs[1])
        uv2 = vmath("ADD", uvn.outputs["UV"], off.outputs[0])
        t2 = N.new("ShaderNodeTexImage"); t2.image = image; t2.interpolation = "Linear"; t2.extension = "CLIP"
        Ln.new(uv2, t2.inputs["Vector"])
        band = math("MULTIPLY", math("MULTIPLY", tex.outputs["Alpha"], math("SUBTRACT", 1.0, t2.outputs["Alpha"])), notink.outputs[0])
        # Studio: hanya tepi siluet BERTINTA. Ujung potongan sendi (lengan) sengaja tanpa tinta dan tertutup lapisan
        # lain; tanpa syarat ini rim menyala di situ dan tampak seperti bercak. Syarat: titik tengah offset = tinta.
        half = N.new("ShaderNodeVectorMath"); half.operation = "SCALE"; half.inputs["Scale"].default_value = 0.5
        Ln.new(off.outputs[0], half.inputs[0])
        t3 = N.new("ShaderNodeTexImage"); t3.image = image; t3.interpolation = "Linear"; t3.extension = "CLIP"
        Ln.new(vmath("ADD", uvn.outputs["UV"], half.outputs[0]), t3.inputs["Vector"])
        bw3 = N.new("ShaderNodeRGBToBW"); Ln.new(t3.outputs["Color"], bw3.inputs[0])
        ink3 = N.new("ShaderNodeMapRange"); ink3.interpolation_type = "SMOOTHSTEP"
        Ln.new(bw3.outputs[0], ink3.inputs["Value"]); ink3.inputs["From Min"].default_value = 0.10
        ink3.inputs["From Max"].default_value = 0.22
        ink3.inputs["To Min"].default_value = 1.0; ink3.inputs["To Max"].default_value = 0.0
        band = math("MULTIPLY", band, math("MULTIPLY", t3.outputs["Alpha"], ink3.outputs[0]))
        k = math("MULTIPLY", band, vals["k"])
        sc = N.new("ShaderNodeVectorMath"); sc.operation = "SCALE"; sc.inputs[0].default_value = tuple(r["warna"])
        Ln.new(k, sc.inputs["Scale"])
        acc = vmath("ADD", acc, sc.outputs[0])
    return acc


def vmath_dot(N, Ln, a, b):
    n = N.new("ShaderNodeVectorMath"); n.operation = "DOT_PRODUCT"
    Ln.new(a, n.inputs[0]); Ln.new(b, n.inputs[1])
    return n.outputs["Value"]


def billboard(name, material, height, aspect, cam, parent=None):
    w = height * aspect
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, height), (-w / 2, 0, height)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    me.materials.append(material)
    o = bpy.data.objects.new(name, me); scene().collection.objects.link(o)
    o.parent = parent
    c = o.constraints.new("LOCKED_TRACK")                     # selalu menghadap kamera
    c.target, c.lock_axis, c.track_axis = cam, "LOCK_Z", "TRACK_NEGATIVE_Y"
    return o
