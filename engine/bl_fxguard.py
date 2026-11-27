"""Phase 4D-D5: efek atmosfer (uap, daun jatuh, partikel) TIDAK boleh menutupi wajah tokoh.

Umum (tidak khusus warung): setiap objek efek didaftarkan dengan jari-jari dunianya. Per frame, posisi efek dan
kepala tiap tokoh yang pusat wajahnya TERLIHAT di bingkai diproyeksikan ke layar kamera aktif. Bila efek berada DI DEPAN kepala (lebih dekat ke kamera) dan
lingkarannya beririsan dengan elips wajah, efek dipudarkan (properti objek 'jaga_wajah' 1 -> 0 dalam 4 frame,
dikalikan ke alpha material) — atau disembunyikan bila materialnya tidak mendukung pudar.
Laporan: jumlah frame-efek yang dipudarkan per jenis + sisa tumpang-tindih (harus 0)."""
import math

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

PROP = "jaga_wajah"
FADE = 4


def add_fade_input(mat):
    """kalikan alpha material dengan atribut objek 'jaga_wajah' (bawaan 1)"""
    nt = mat.node_tree
    b = nt.nodes.get("Principled BSDF")
    link = next((l for l in nt.links if l.to_node == b and l.to_socket.name == "Alpha"), None)
    if link is None:
        return False
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_type = "OBJECT"; at.attribute_name = PROP
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    src = link.from_socket
    nt.links.remove(link)
    nt.links.new(src, mul.inputs[0]); nt.links.new(at.outputs["Fac"], mul.inputs[1]); nt.links.new(mul.outputs[0], b.inputs["Alpha"])
    return True


def guard(fx, rigs, cam, end, cuts=()):
    """fx: [(obj, jari_jari_m, jenis, bisa_pudar)]. -> laporan"""
    sc = bpy.context.scene
    for o, _, _, fade in fx:
        if fade:
            o[PROP] = 1.0
    hits = {id(o): set() for o, *_ in fx}
    for f in range(1, end + 1):
        sc.frame_set(f)
        C = cam.matrix_world.translation
        heads = []
        for r in rigs:
            if r.root.hide_render or getattr(r, "face", None) is None:
                continue
            hw = r.head.matrix_world
            m = r.meta
            ey = m.get("eye", [500, 455])[1]
            cz = (r.H - ey) * r.u                                   # pusat wajah kira-kira setinggi mata
            p = hw @ Vector((0, 0, cz - (r.H - m["neck"][1]) * r.u))
            sc_ = hw.to_scale()
            rad = 190 * r.u * abs(sc_.x)                            # jari-jari wajah (kanvas ~190 px)
            v = world_to_camera_view(sc, cam, p)
            if v.z <= 0 or not (0.0 <= v.x <= 1.0 and 0.0 <= v.y <= 1.0):
                continue                                            # wajah tidak terlihat di bingkai: efek dibiarkan
            e = world_to_camera_view(sc, cam, p + cam.matrix_world.to_3x3() @ Vector((rad, 0, 0)))
            heads.append((v, abs(e.x - v.x), (p - C).length))
        if not heads:
            continue
        aspect = sc.render.resolution_x / sc.render.resolution_y
        for o, rr, kind, fade in fx:
            if o.hide_render:
                continue
            P = o.matrix_world.translation
            v = world_to_camera_view(sc, cam, P)
            if v.z <= 0:
                continue
            s = rr * max(o.matrix_world.to_scale())
            e = world_to_camera_view(sc, cam, P + cam.matrix_world.to_3x3() @ Vector((s, 0, 0)))
            ro = abs(e.x - v.x)
            d = (P - C).length
            for hv, hr, hd in heads:
                if d < hd and math.hypot((v.x - hv.x), (v.y - hv.y) / aspect) < hr + ro:
                    hits[id(o)].add(f)
                    break
    rep = {}
    for o, rr, kind, fade in fx:
        hs = hits[id(o)]
        rep.setdefault(kind, {"objek": 0, "frame_dipudarkan": 0})
        rep[kind]["objek"] += 1
        rep[kind]["frame_dipudarkan"] += len(hs)
        if not hs:
            continue
        if fade:
            w = {}
            for f in hs:
                for k in range(-FADE, FADE + 1):
                    w[f + k] = min(w.get(f + k, 1.0), 0.0 if k == 0 else min(1.0, abs(k) / FADE))
            o[PROP] = 1.0
            o.keyframe_insert(f'["{PROP}"]', frame=1)
            for f in sorted(w):
                if 1 <= f <= end:
                    o[PROP] = w[f]
                    o.keyframe_insert(f'["{PROP}"]', frame=f)
        else:
            last = None
            for f in range(1, end + 1):
                h = f in hs
                if h != last:
                    o.hide_render = h
                    o.keyframe_insert("hide_render", frame=f)
                    last = h
    return rep
