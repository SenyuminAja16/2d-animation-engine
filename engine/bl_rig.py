"""Rig tokoh 2D berlapis di Blender (dipanggil blender_build.py).

Hierarki:
  akar (posisi, jalan)                      <- keyframe lokasi dari plan
   ├─ bayangan_kontak (di tanah, tidak ikut menghadap kamera)
   └─ hadap (LOCKED_TRACK ke kamera; naik-turun saat duduk, napas, 'pop')
        ├─ kaki_*, badan, belakang*         (lapisan datar, urut kedalaman)
        ├─ pivot_kepala (leher)  -> kepala, wajah, grup_mata (melirik) -> mata_*, alis_*, mulut_*, fx_peluit_*
        └─ pivot_lengan_kiri/kanan (bahu) -> lengan_*, benda yang dipegang

Keadaan per frame berasal dari 'events' (nama varian lama: talk, smile, point, walkA, back, ...)
yang diterjemahkan lewat rig.json, ditambah 'rig_acts' (duduk, pegang, makan, masak, melirik)."""
import json
import math
import random
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

import bl_utils as B

DEPTH = {"kaki": 0.0, "badan": -0.004, "kepala": -0.008, "wajah": -0.010, "mata": -0.012, "alis": -0.012,
         "mulut": -0.012, "fx": -0.014, "lengan_kiri": -0.016, "lengan_kanan": -0.017, "belakang": 0.0,
         "lutut": -0.005}                    # paha & lutut saat duduk: di depan badan, di belakang lengan
FAR_ARM = 0.003                             # tampak 3/4: lengan sisi jauh di belakang badan
VIEW_FRONT, VIEW_BACK = 38, 140             # batas sudut (derajat) arah badan vs arah ke kamera
PROFILE_BAND = (72, 108)                    # Phase 4.1-B: di dalam pita 3/4 ini -> lapisan PROFIL (_s) bila tersedia
STOOL_R = 0.14                              # jari-jari dudukan dingklik (m)
STOOL_GAP = 0.04                            # jarak tepi dudukan ke bidang sprite (di belakang tokoh, relatif kamera)
MIN_SEG = 8                                 # tampak tidak berganti lebih cepat dari ini (frame)


def _ik(meta, side, target, shoulder, hint=None):
    """IK dua ruas di kanvas (sama dengan rig2d.ik) -> [sudut_bahu, tekuk_siku] konvensi Blender (derajat).
    hint: solusi frame sebelumnya -> cabang siku yang sama dipertahankan (Phase 4.1: tanpa loncatan siku saat lengan
    melipat penuh, mis. gelas ke mulut). Tanpa hint: siku keluar & ke bawah."""
    sx, sy = shoulder
    E, Hd = meta["elbow"], meta["hand"]
    e0 = (side * E[0], -E[1]); h0 = (side * Hd[0], -Hd[1])
    f0 = (h0[0] - e0[0], h0[1] - e0[1])
    L1, L2 = math.hypot(*e0), math.hypot(*f0)
    tx, tz = target[0] - sx, -(target[1] - sy)
    d = max(1e-6, min(math.hypot(tx, tz), L1 + L2 - 1e-3))
    base = math.atan2(tz, tx)
    ca = max(-1, min(1, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)))
    w = lambda a: math.atan2(math.sin(a), math.cos(a))
    best = None
    for sgn in (1, -1):
        a1 = base + sgn * math.acos(ca)
        ex, ez = L1 * math.cos(a1), L1 * math.sin(a1)
        a2 = math.atan2(tz - ez, tx - ex)
        r1 = a1 - math.atan2(e0[1], e0[0])
        r2 = (a2 - a1) - (math.atan2(f0[1], f0[0]) - math.atan2(e0[1], e0[0]))
        ang = [-math.degrees(w(r1)), -math.degrees(w(r2))]
        if hint is not None:
            sc = -sum(abs(math.degrees(w(math.radians(x - y)))) for x, y in zip(ang, hint))
        else:
            sc = side * ex - 0.3 * ez
        if best is None or sc > best[0]:
            best = (sc, ang)
    return best[1]


def _eval(obj, path, idx, f, default):
    ad = obj.animation_data
    if ad and ad.action:
        fc = ad.action.fcurves.find(path, index=idx)
        if fc:
            return fc.evaluate(f)
    return default
TRANS = 4                                   # frame transisi gerak lengan


def _plane(name, mat, u, origin, canvas, crop=None):
    """bidang seukuran kotak 'crop' (kanvas px; default seluruh kanvas); titik asal objek = titik kanvas 'origin'"""
    W, H = canvas; ox, oy = origin
    cx0, cy0, cx1, cy1 = crop or (0, 0, W, H)
    me = bpy.data.meshes.new(name)
    x0, x1 = (cx0 - ox) * u, (cx1 - ox) * u
    z0, z1 = (oy - cy1) * u, (oy - cy0) * u
    me.from_pydata([(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me); B.scene().collection.objects.link(o)
    return o


def _empty(name, parent, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, None); B.scene().collection.objects.link(o)
    o.parent = parent; o.location = loc
    o.empty_display_size = 0.1
    return o


_shadow_img = None


def contact_shadow(name, root, width):
    """bayangan lembut di bawah kaki: menapakkan tokoh ke tanah"""
    global _shadow_img
    if _shadow_img is None:
        n = 128
        yy, xx = np.mgrid[0:n, 0:n]
        r = np.sqrt(((xx - 63.5) / 64) ** 2 + ((yy - 63.5) / 64) ** 2)
        a = np.clip(1 - r, 0, 1) ** 1.6 * 0.75
        _shadow_img = bpy.data.images.new("bayangan_kontak", n, n, alpha=True)
        _shadow_img.pixels = np.dstack([np.zeros_like(a)] * 3 + [a]).ravel().tolist(); _shadow_img.pack()
    m = bpy.data.materials.get("M_bayangan_kontak")
    if m is None:
        m = B.image_mat("M_bayangan_kontak", _shadow_img, 0.0)
        m.surface_render_method = "BLENDED"          # visual overhaul: smooth gradient (dithered = grainy speckle at feet)
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
        for l in list(m.node_tree.links):
            if l.to_socket.name in ("Base Color", "Emission Color"):
                m.node_tree.links.remove(l)
    me = bpy.data.meshes.new(name)
    w, d = width * 0.62, width * 0.32
    me.from_pydata([(-w, -d, 0), (w, -d, 0), (w, d, 0), (-w, d, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    me.materials.append(m)
    o = bpy.data.objects.new(name, me); B.scene().collection.objects.link(o)
    o.parent = root; o.location = (0, 0, 0.006)
    o.visible_shadow = False
    return o


# ------------------------------------------------------------------ benda yang bisa dipegang
def held_prop(kind, parent, loc):
    """benda kecil 3D di tangan tokoh"""
    root = _empty(f"pegang_{kind}", parent, loc)
    P = dict(parent=root)
    glass = B.mat("kaca_gelas", (0.85, 0.9, 0.95), 0.05)
    bsdf = glass.node_tree.nodes["Principled BSDF"]
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.9
    # Phase 4.1-D: logam alat makan/masak = baja tergosok (kasar 0.5), BUKAN cermin: cermin berkedip putih saat berputar
    # di dekat lampu (temuan qa_render flicker f210-215 klip P4-c0c3601a53)
    steel = B.aus(B.mat("baja_tergosok", (0.62, 0.62, 0.64), 0.5, metal=0.85), variasi=0.04, kotor=0.1, gores=0.4, celah=0.0, skala=4.0)
    if kind == "kopi":                                         # visual overhaul: coffee in a glazed ceramic mug (same grip size)
        import kit
        glaze = B.mat("mug_glaze", (0.86, 0.83, 0.78), 0.18)
        gb = glaze.node_tree.nodes["Principled BSDF"]
        if "Coat Weight" in gb.inputs:
            gb.inputs["Coat Weight"].default_value = 0.6
        B.cyl("mug", (0, 0, 0.0), 0.041, 0.115, glaze, verts=28, **P)
        B.cyl("mug_coffee", (0, 0, 0.049), 0.036, 0.004, B.mat("coffee_surface", (0.09, 0.04, 0.015), 0.08), verts=24, bevel=0, **P)
        kit.ring("mug_handle", (0.05, 0, 0.0), 0.024, 0.0065, glaze, root, rot=(math.radians(90), 0, 0), seg=20, tseg=8)
    elif kind in ("gelas", "teh"):
        B.cyl("gelas", (0, 0, 0.0), 0.04, 0.12, glass, verts=16, **P)
        B.cyl("isi", (0, 0, -0.01), 0.036, 0.09, B.mat("teh_isi", (0.45, 0.12, 0.02) if kind != "kopi" else (0.12, 0.05, 0.02), 0.1), verts=16, **P)
    elif kind in ("piring", "nasi_goreng"):                   # piring + nasi goreng + telur ceplok + timun + kerupuk
        import kit
        plate = B.mat("keramik_putih", (0.92, 0.92, 0.9), 0.15)
        B.cyl("piring", (0, 0, 0.0), 0.13, 0.012, plate, verts=32, **P)                        # pusat piring = titik asal
        B.cyl("bibir_piring", (0, 0, 0.008), 0.13, 0.006, B.mat("garis_piring", (0.3, 0.55, 0.75), 0.2), verts=32, bevel=0, **P)
        kit.ring("tepi_piring", (0, 0, 0.012), 0.124, 0.006, plate, root, seg=40, tseg=8)          # bibir menggulung (r luar tetap 0.13)
        kit.ring("garis_tepi", (0, 0, 0.0165), 0.124, 0.0022, B.mat("garis_piring", (0.3, 0.55, 0.75), 0.2), root, seg=40, tseg=6)
        kit.nasi_goreng("nasi_piring", root, (-0.015, 0, 0.006), 0.075, 0.04, 0.8)
        egg = B.cyl("putih_telur", (0.035, -0.015, 0.04), 0.042, 0.006, B.mat("putih_telur", (0.97, 0.96, 0.92), 0.3), verts=14, **P)
        egg.scale = (1, 0.8, 1); egg.rotation_euler = (0.25, -0.2, 0)
        B.ball("kuning_telur", (0.04, -0.02, 0.046), 0.015, B.mat("kuning_telur", (1.0, 0.55, 0.05), 0.2), 1, **P).scale = (1, 1, 0.6)
        for k in range(3):                                      # irisan timun
            B.cyl("timun", (-0.085 + k * 0.012, 0.065 - k * 0.004, 0.01), 0.016, 0.004, B.mat("timun", (0.75, 0.85, 0.5), 0.3), verts=12, **P)
        kp = B.box("kerupuk", (-0.06, -0.05, 0.03), (0.07, 0.05, 0.006), B.mat("kerupuk", (0.95, 0.78, 0.45), 0.6), rot=(0.5, 0.3, 0.4), **P)
    elif kind == "sutil":                                       # genggaman = titik asal, bilah ke +Z (ujung di z=0.19)
        B.cyl("gagang_sutil", (0, 0, -0.01), 0.012, 0.13, B.mat("kayu_sutil", (0.35, 0.2, 0.08), 0.6), verts=8, **P)
        B.cyl("leher_sutil", (0, 0, 0.1), 0.006, 0.1, steel, verts=6, **P)
        B.box("sutil", (0, 0, 0.19), (0.085, 0.006, 0.075), steel, rot=(0.35, 0, 0), **P)
    elif kind == "sendok":                                      # genggaman = titik asal, cekungan di ujung +Z
        B.cyl("gagang_sendok", (0, 0, 0.045), 0.006, 0.1, steel, verts=6, **P)
        o = B.ball("sendok", (0, 0, 0.115), 0.022, steel, 1, **P); o.scale = (1, 0.4, 1.3)
    elif kind == "hp":
        B.box("hp", (0, 0, 0.0), (0.075, 0.012, 0.15), B.mat("hp", (0.03, 0.03, 0.04), 0.2), **P)
        B.box("layar_hp", (0, -0.007, 0.0), (0.065, 0.002, 0.135), B.glow("layar_hp", (0.6, 0.8, 1.0), 3), **P)
    elif kind == "kantong":
        o = B.ball("kantong", (0, 0, -0.14), 0.13, B.mat("plastik_merah", (0.8, 0.08, 0.05), 0.35), 2, **P); o.scale = (1, 0.8, 1.2)
    elif kind == "mangkok":
        B.cyl("mangkok", (0, -0.02, 0), 0.09, 0.06, B.mat("keramik_putih", (0.92, 0.92, 0.9), 0.15), verts=20, **P)
        B.cyl("kuah", (0, -0.02, 0.026), 0.082, 0.01, B.mat("kuah", (0.55, 0.3, 0.1), 0.05), verts=20, **P)
    elif kind == "helm":
        o = B.ball("helm", (0, -0.05, -0.1), 0.15, B.mat("helm_hijau", (0.05, 0.45, 0.15), 0.25), 2, **P); o.scale = (1, 1, 0.85)
    elif kind == "bungkus":                                     # nasi bungkus kertas cokelat + karet
        o = B.box("bungkus", (0, -0.02, 0.0), (0.14, 0.1, 0.07), B.mat("kertas_minyak", (0.55, 0.38, 0.2), 0.7), **P)
        B.box("karet", (0, -0.02, 0.0), (0.145, 0.105, 0.008), B.mat("karet_merah", (0.8, 0.1, 0.08), 0.5), **P)
    else:
        raise ValueError(f"benda '{kind}' tidak dikenal. Pilihan: gelas, teh, kopi, piring, nasi_goreng, sutil, sendok, hp, kantong, mangkok, helm, bungkus")
    return root


def stool(name, parent, h, color=None):
    """dingklik plastik pendek bundar (pusat = titik asal)"""
    root = _empty(name, parent, (0, 0, 0))
    P = dict(parent=root)
    m = B.mat(f"plastik_dingklik_{color or 'merah'}", {"biru": (0.03, 0.15, 0.6), "hijau": (0.05, 0.45, 0.15)}.get(color, (0.7, 0.04, 0.03)), 0.3)
    B.cyl("dudukan", (0, 0, h - 0.02), STOOL_R, 0.04, m, verts=28, **P)
    B.cyl("bibir_dudukan", (0, 0, h - 0.045), STOOL_R - 0.005, 0.03, B.mat("plastik_dingklik_gelap", (0.04, 0.04, 0.05), 0.4), verts=28, bevel=0, **P)
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        o = B.box("kaki_dingklik", (math.cos(a) * 0.095, math.sin(a) * 0.095, (h - 0.04) / 2), (0.035, 0.035, h - 0.04), m, **P)
        o.rotation_euler = (-math.sin(a) * 0.12, math.cos(a) * 0.12, a)            # kaki sedikit melebar ke bawah
    B.cyl("cincin", (0, 0, 0.05), STOOL_R - 0.01, 0.015, m, verts=20, **P)
    import kit
    kit.ring("tepi_dudukan", (0, 0, h - 0.005), STOOL_R - 0.006, 0.008, m, root, seg=32, tseg=6)      # bibir dudukan membulat
    B.box("lubang_angkat", (0, 0, h + 0.0005), (0.09, 0.022, 0.002), B.mat("plastik_dingklik_gelap", (0.04, 0.04, 0.05), 0.4), bevel=0, **P)
    return root


# ------------------------------------------------------------------ rig
class Rig:
    """Rig tokoh 2D v2.
    akar (posisi) -> hadap (LOCKED_TRACK ke kamera = cara sprite ditampilkan) -> cermin (scale.x +-1: tampak 3/4 kiri/kanan)
      -> kaki/badan, pivot_kepala -> kepala/wajah/mata/alis/mulut, bahu -> lengan_atas -> siku -> lengan_bawah -> tangan -> benda.
    Arah BADAN (dunia) terpisah: c['facing'] = [[frame, [x, y] | None]]; dari sudut badan vs kamera dipilih tampak
    depan / 3/4 / belakang. Benda pegangan & dingklik memakai orientasi dunia (tidak ikut berputar bersama kamera)."""

    def __init__(self, c, rig_dir, cam, emission, look=None):
        self.c, self.look = c, look
        self.meta = json.loads((Path(rig_dir) / "rig.json").read_text())
        if not self.meta.get("arm2"):
            raise RuntimeError(f"rig.json tokoh '{c['name']}' versi lama; jalankan langkah 'tokoh' lagi")
        self.u = c["height"] / self.meta["canvas"][1]
        self.cam, self.emission, self.dir = cam, emission, Path(rig_dir)
        self.vis = {}

    # ---------------------------------------------------------- bangun
    def build(self):
        c, u, (W, H) = self.c, self.u, self.meta["canvas"]
        self.W, self.H = W, H
        self.root = B.empty(c["name"], c["loc"][0][1:])
        for f, x, y, z in c["loc"]:
            self.root.location = (x, y, z); self.root.keyframe_insert("location", frame=f)
        B.interp(self.root, "LINEAR")
        contact_shadow(f"bayangan_{c['name']}", self.root, c["height"] * W / H * 0.75)
        self.base_z = -(H - self.meta["foot_y"]) * u
        # Phase 4B-B5: presentasi (skala seragam thd kamera; layar identik) di antara akar dan 'hadap'.
        # Dipakai saat duduk agar bidang sprite berada di depan dudukan DUNIA (dudukan tidak lagi ikut kamera).
        self.pres = _empty(f"presentasi_{c['name']}", self.root)
        self.pres_k = {}
        self.face = _empty(f"hadap_{c['name']}", self.pres, (0, 0, self.base_z))
        con = self.face.constraints.new("LOCKED_TRACK")
        con.target, con.lock_axis, con.track_axis = self.cam, "LOCK_Z", "TRACK_NEGATIVE_Y"
        self.mirror = _empty(f"cermin_{c['name']}", self.face)
        to_local = lambda px, py: ((px - W / 2) * u, (H - py) * u)
        self.to_local = to_local
        nx, nz = to_local(*self.meta["neck"])
        self.head = _empty(f"kepala_{c['name']}", self.mirror, (nx, DEPTH["kepala"], nz))
        # Phase 4C: 'fitur' = wajah/mata/alis/mulut (bukan tengkorak); digeser turun saat menunduk (pitch kepala 2D)
        self.fitur = _empty(f"fitur_{c['name']}", self.head)
        self.eyes = _empty(f"mata_{c['name']}", self.fitur, (0, DEPTH["mata"] - DEPTH["kepala"], 0))
        E, Hd = self.meta["elbow"], self.meta["hand"]
        Wr = self.meta.get("wrist", Hd)
        self.arms, self.elbows, self.hands, self.wrists, self.overlay = {}, {}, {}, {}, {}
        for side in (-1, 1):
            sx, sz = to_local(*self.meta["shoulder"][str(side)])
            nm = "lengan_kiri" if side < 0 else "lengan_kanan"
            self.arms[side] = _empty(f"bahu_{nm}_{c['name']}", self.mirror, (sx, DEPTH[nm], sz))
            self.elbows[side] = _empty(f"siku_{nm}_{c['name']}", self.arms[side], (side * E[0] * u, -0.0006, -E[1] * u))
            self.hands[side] = _empty(f"tangan_{nm}_{c['name']}", self.elbows[side],
                                      (side * (Hd[0] - E[0]) * u, -0.01, -(Hd[1] - E[1]) * u))
            # pergelangan (Phase 4B): tangan genggam berlapis berputar di sini; sedikit DI BELAKANG lengan bawah
            # (manset menutup sambungan saat tangan ditekuk)
            self.wrists[side] = _empty(f"pergelangan_{nm}_{c['name']}", self.elbows[side],
                                       (side * (Wr[0] - E[0]) * u, 0.0003, -(Wr[1] - E[1]) * u))
        self.L = {}
        crops = self.meta.get("crops", {})
        for name in self.meta["layers"]:
            grp = name.split("_")[0]
            overlay = None
            if name.startswith("tangan_"):                              # tangan genggam berlapis
                _, style, nm_s, layer = name.split("_")
                side = -1 if nm_s == "kiri" else 1
                S = self.meta["shoulder"][str(side)]
                origin = (S[0] + side * Wr[0], S[1] + Wr[1])
                if layer == "b":
                    parent, dy = self.wrists[side], 0
                else:
                    parent, dy, overlay = self.mirror, 0, (style, side)
            elif name.startswith("lengan_atas_") or name.startswith("lengan_bawah_"):
                side = -1 if "_kiri" in name else 1
                S = self.meta["shoulder"][str(side)]
                if name.startswith("lengan_atas_"):
                    parent, origin = self.arms[side], S
                else:
                    parent, origin = self.elbows[side], (S[0] + side * E[0], S[1] + E[1])
                dy = 0
            elif grp in ("kepala", "wajah", "alis", "mulut", "fx"):
                parent = self.head if grp == "kepala" else self.fitur
                origin, dy = self.meta["neck"], DEPTH.get(grp, -0.01) - DEPTH["kepala"]
            elif grp == "mata":
                parent, origin, dy = self.eyes, self.meta["neck"], 0
            elif grp == "lengan":                                       # lapisan lengan lama (tidak dipakai)
                continue
            else:
                parent, origin, dy = self.mirror, (W / 2, H), DEPTH.get(grp, 0)
            img = bpy.data.images.load(str(self.dir / f"{name}.png"))
            img.colorspace_settings.name = "sRGB"
            rim_crop = None if grp in ("wajah", "mata", "alis", "mulut", "fx") else crops.get(name)   # fitur wajah: bukan siluet
            mat = B.char_mat(f"M_{c['name']}_{name}", img, self.look, rim_crop) if self.look else B.image_mat(f"M_{c['name']}_{name}", img, self.emission)
            o = _plane(f"{c['name']}_{name}", mat, u, origin, (W, H), crops.get(name))
            o.parent = parent; o.location.y = dy
            if grp in ("wajah", "mata", "alis", "mulut", "fx", "tangan"):
                o.visible_shadow = False
            if overlay:                                                    # jari depan: diatur per frame oleh Director
                o.location = (0, 0, 0)
                o.hide_render = o.hide_viewport = True
                o.keyframe_insert("hide_render", frame=1); o.keyframe_insert("hide_viewport", frame=1)
                self.overlay[overlay] = o
                continue
            self.L[name] = o
        return self

    # ---------------------------------------------------------- arah badan -> tampak per frame
    def _xy(self, f):
        return (_eval(self.root, "location", 0, f, self.root.location.x), _eval(self.root, "location", 1, f, self.root.location.y))

    def _cam_xy(self, f):
        return (_eval(self.cam, "location", 0, f, self.cam.location.x), _eval(self.cam, "location", 1, f, self.cam.location.y))

    def views(self, end):
        """-> {frame: (tampak, cermin, lirik)} hanya pada frame perubahan"""
        fac = sorted(self.c.get("facing") or [], key=lambda k: k[0])
        raw = []
        for f in range(1, end + 1):
            tgt = None
            for kf, t in fac:
                if kf <= f:
                    tgt = t
            if tgt is None:
                raw.append(("front", 1, 0, 0)); continue
            px, py = self._xy(f); cx, cy = self._cam_xy(f)
            dx, dy = tgt[0] - px, tgt[1] - py
            vx, vy = cx - px, cy - py
            if math.hypot(dx, dy) < 1e-3:
                raw.append(("front", 1, 0, 0)); continue
            ang = math.degrees(math.atan2(vx * dy - vy * dx, vx * dx + vy * dy))
            right = dx * (-vy) + dy * vx                       # >0: badan menghadap ke kanan layar
            m = 1 if right >= 0 else -1
            a = abs(ang)
            if a < VIEW_FRONT:
                raw.append(("front", 1, m if a > 12 else 0, 0))
            elif a < VIEW_BACK:
                prof = 1 if (self.has_profile and PROFILE_BAND[0] <= a <= PROFILE_BAND[1]) else 0
                raw.append(("q", m, 0, prof))
            else:
                raw.append(("back", 1, 0, 0))
        # buang segmen pendek (hindari kedip tampak)
        segs = []
        for f, v in enumerate(raw, start=1):
            if segs and segs[-1][1] == v:
                continue
            segs.append([f, v])
        clean = []
        for i, (f, v) in enumerate(segs):
            nxt = segs[i + 1][0] if i + 1 < len(segs) else end + 1
            if clean and nxt - f < MIN_SEG and v[0] != clean[-1][1][0]:
                continue
            if clean and clean[-1][1] == v:
                continue
            clean.append([f, v])
        return {f: v for f, v in clean}

    # ---------------------------------------------------------- keadaan per frame
    def states(self, end):
        import bl_interact as BI
        V = self.meta["variants"]
        ev = self.c["events"]
        acts = self.c.get("rig_acts", [])
        self.view_keys = self.views(end)
        import schedule as SCH
        eat_cuts = set()
        for a in acts:
            if a["type"] == "eat":
                cyc = a.get("siklus") or [[c0, BI.EAT_CYCLE] for c0 in range(a["f0"], min(a.get("f1", end + 1), end + 1), BI.EAT_CYCLE)]
                for c0, L in cyc:
                    q = lambda k: c0 + int(round(k * L / BI.EAT_CYCLE))
                    eat_cuts |= {q(BI.MOUTH_OPEN[0]), q(BI.MOUTH_OPEN[1]), q(BI.CHEW[1])}
                    eat_cuts |= {q(k) for k in range(BI.MOUTH_OPEN[1], BI.CHEW[1], 4)}   # fase kunyah bergantian
        extra = self.director.change_frames(self) if getattr(self, "director", None) else set()
        import performance as PF
        perf = self.c.get("perf") or {}
        for key in ("mata", "alis"):
            extra |= {f for f, _ in perf.get(key, [])}
        for g0, g1, _, _ in perf.get("gestur", []):
            extra |= {g0, g1}
        cuts = sorted({f for f, _ in ev} | {a["f0"] for a in acts} | {a["f1"] for a in acts if a.get("f1")} | set(self.view_keys)
                      | {f for f in eat_cuts | extra if 1 <= f <= end})
        out, cur, view = [], "none", ("front", 1, 0, 0)
        evi = dict(ev)
        for f in cuts:
            cur = evi.get(f, cur)
            view = self.view_keys.get(f, view)
            if cur == "none":
                st = {"hidden": True}
            else:
                st = dict(V[cur]); st["hidden"] = False
            if not st["hidden"] and st.get("view") == "front":
                st["view"], st["mirror"], st["autolook"], st["profil"] = view
            if not st["hidden"] and st.get("view") != "back":             # kanal performa (Phase 4C)
                ov = PF.override_at(perf.get("mata", []), f)
                if ov == "closed" and st.get("eyes") in ("open", "wide", "happy"):
                    st["eyes"] = "closed"
                elif ov == "open" and st.get("eyes") == "happy":
                    st["eyes"] = "open"
                ob = PF.override_at(perf.get("alis", []), f)
                if ob and st.get("brows") in ("calm", "soft"):
                    st["brows"] = ob
                for g0, g1, hs, g in perf.get("gestur", []):
                    if g0 <= f < g1:
                        st["gestur_" + str(hs)] = g
            sitting = any(a["type"] == "sit" and a["f0"] <= f < a.get("f1", 10 ** 9) for a in acts)
            if not st["hidden"] and st.get("view") == "back":
                st["mirror"] = 1
                legs = st.get("legs", "") if st.get("legs", "").startswith("walk") else ""
                st["sprite"] = "belakang_sit" if sitting else "belakang" + ("_" + legs if legs else "")
                st["sit"] = sitting
            for a in acts:
                if a["f0"] <= f < a.get("f1", 10 ** 9) and not st.get("hidden"):
                    t = a["type"]
                    if t == "sit":
                        st["sit"] = True
                        if st.get("view") != "back":
                            st["legs"] = "sit"
                    if st.get("view") == "back":
                        continue
                    m = st.get("mirror", 1)                      # sisi badan (dunia) -> lengan sprite
                    if t in ("hold", "eat", "cook"):
                        st["arm_" + str(a["side"] * m)] = t
                        if t == "eat" and a.get("benda") in ("piring", "nasi_goreng", "mangkok"):
                            st["arm_" + str(-a["side"] * m)] = "hold"          # tangan lain memegang piring
                            ph = SCH.cycle_at(f, a.get("siklus") or [[a["f0"], BI.EAT_CYCLE * 1000]])
                            k = ph[0] if ph else None
                            if k is None:
                                pass
                            elif BI.MOUTH_OPEN[0] <= k < BI.MOUTH_OPEN[1]:
                                st["mouth"] = "open"
                            elif BI.MOUTH_OPEN[1] <= k < BI.CHEW[1]:
                                st["mouth"] = "chew" if int((k - BI.MOUTH_OPEN[1]) // 4) % 2 == 0 else "chew2"
                    elif t == "look":
                        st["look"] = a.get("dir", 1)
            out.append((f, st))
        self.state_list = out
        return out

    # ---------------------------------------------------------- kueri per frame (dipakai bl_interact)
    def _state_at(self, f):
        cur = None
        for ff, st in self.state_list:
            if ff <= f:
                cur = st
            else:
                break
        return cur or {"hidden": True}

    def view_at(self, f):
        st = self._state_at(f)
        return st.get("view", "front"), st.get("mirror", 1)

    def profile_at(self, f):
        """Phase 4.1-B: True bila tampak profil (lapisan _s) aktif pada frame f"""
        st = self._state_at(f)
        return bool(st.get("view") == "q" and st.get("profil"))

    @property
    def has_profile(self):
        return "badan_s" in getattr(self, "L", {}) and not self.c.get("tanpa_profil")

    def hidden_at(self, f):
        return bool(self._state_at(f).get("hidden"))

    def look_act_at(self, f):
        for a in self.c.get("rig_acts", []):
            if a["type"] == "look" and a["f0"] <= f < a.get("f1", 10 ** 9):
                return a.get("dir", 1)
        return None

    def facing_at(self, f):
        tgt = None
        for kf, t in sorted(self.c.get("facing") or [], key=lambda k: k[0]):
            if kf <= f:
                tgt = t
        return tgt

    def key_vis(self, o, hide, f):
        if self.vis.get(o.name) == hide:
            return
        o.hide_render = o.hide_viewport = hide
        o.keyframe_insert("hide_render", frame=f); o.keyframe_insert("hide_viewport", frame=f)
        self.vis[o.name] = hide

    @staticmethod
    def _key_const(o, path, idx, f, val):
        getattr(o, path)[idx] = val
        o.keyframe_insert(path, index=idx, frame=f)
        fc = B.fc(o, path, idx)
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"

    # ---------------------------------------------------------- animasi
    def _normalize_acts(self):
        """'pegang' tepat setelah 'makan' dengan benda sama -> tetap di tangan yang memegang piring"""
        acts = self.c.get("rig_acts", [])
        for a in acts:
            if a["type"] == "hold" and a.get("benda"):
                eat = next((e for e in acts if e["type"] == "eat" and e.get("benda") == a["benda"]
                            and abs(e.get("f1", 0) - a["f0"]) <= 2), None)
                if eat and a["benda"] in ("piring", "nasi_goreng", "mangkok"):
                    a["side"] = -eat["side"]

    def animate(self, end):
        P = self.meta["poses"]
        self._normalize_acts()
        states = self.states(end)
        u = self.u
        arm_keys = {-1: [], 1: []}                           # (frame, [bahu, siku])
        look_keys, sit_keys = [], []
        D = getattr(self, "director", None)
        for i, (f, st) in enumerate(states):
            f_next = states[i + 1][0] if i + 1 < len(states) else end + 1
            show = set()
            if not st["hidden"]:
                if st["view"] == "back":
                    show.add(st["sprite"])
                    self._key_const(self.mirror, "scale", 0, f, 1)
                else:
                    sfx = "_q" if st["view"] == "q" else ""
                    fs = "_s" if (sfx and st.get("profil")) else sfx      # lapisan kepala/wajah/badan profil (lengan tetap 3/4)
                    if st["legs"] == "sit":
                        show |= {"lutut_sit_q"} if sfx else {"kaki_sit", "lutut_sit"}
                    else:
                        show.add(f"kaki_{st['legs']}")
                    show |= {"badan" + fs, "kepala" + fs, "wajah" + fs, f"mata_{st['eyes']}{fs}",
                             f"alis_{st['brows']}{fs}", f"mulut_{st['mouth']}{fs}"}
                    if st.get("fx") is not None and not sfx:
                        show.add(f"fx_peluit_{st['fx']}")
                    self._key_const(self.mirror, "scale", 0, f, st.get("mirror", 1))
                    for side, nm in ((-1, "kiri"), (1, "kanan")):
                        pose = st["left" if side < 0 else "right"]
                        act = st.get("arm_" + str(side))
                        gest = st.get("gestur_" + str(side * st.get("mirror", 1)))
                        if gest and not act and not (D and side * st.get("mirror", 1) in D.grip_hs(self, f)):
                            pose = gest                                  # gestur dialog pada tangan bebas
                        styles = D.grip_styles(self, f) if D else {}
                        sty = styles.get(side * st.get("mirror", 1))
                        if sty and f"tangan_{sty}_{nm}_b" in self.L:          # tangan genggam berlapis (Phase 4B)
                            show |= {f"lengan_atas_{nm}", f"lengan_bawah_{nm}_lepas", f"tangan_{sty}_{nm}_b"}
                        else:
                            hand = "_tunjuk" if pose == "point" and not act else ("_genggam" if sty else "")
                            show |= {f"lengan_atas_{nm}", f"lengan_bawah_{nm}{hand}"}
                        arm_keys[side] += self.arm_motion(side, act or pose, f, f_next, st, P)
                        # bahu: posisi depan vs 3/4; lengan sisi jauh di belakang badan
                        S = self.meta[("shoulder_s" if (fs == "_s" and "shoulder_s" in self.meta) else "shoulder_q") if sfx else "shoulder"][str(side)]
                        sx, sz = self.to_local(*S)
                        far = sfx and side == 1
                        for idx, val in ((0, sx), (1, FAR_ARM if far else DEPTH[f"lengan_{nm}"])):
                            self._key_const(self.arms[side], "location", idx, f, val)
                    look_keys.append((f, st.get("look", 0) or st.get("autolook", 0)))
                if not st["hidden"]:
                    sit_keys.append((f, 1 if st.get("sit") else 0))
            for name, o in self.L.items():
                self.key_vis(o, name not in show, f)
        # lengan FK: transisi halus antar pose
        for side, keys in arm_keys.items():
            prev = None
            for f, (a1, a2) in keys:
                if prev is not None and f - TRANS > prev[0]:
                    self._key_arm(side, f, prev[1]); f = f + TRANS             # tahan pose lama, lalu transisi
                self._key_arm(side, max(1, f), (a1, a2))
                prev = (f, (a1, a2))
            B.interp(self.arms[side], "SINE", "EASE_IN_OUT"); B.interp(self.elbows[side], "SINE", "EASE_IN_OUT")
        lp = self.meta["look_px"] * u
        for f, lk in look_keys:
            self.eyes.location.x = lk * lp; self.eyes.keyframe_insert("location", index=0, frame=f)
        self._seat_prepare()
        drop = self.seat_drop
        last = None
        for f, s in sit_keys:
            if s != last:
                if last is not None:
                    self.face.location.z = self.base_z - drop * last; self.face.keyframe_insert("location", index=2, frame=max(1, f - 1))
                self.face.location.z = self.base_z - drop * s; self.face.keyframe_insert("location", index=2, frame=f)
                last = s
        self.face.location.z = self.base_z
        self._seat(end)
        tilt = (self.c.get("perf") or {}).get("kepala_miring", [])
        last = 0.0
        for f, deg in tilt:                                           # miring kepala: transisi 8 frame
            if 1 <= f <= end:
                self.head.rotation_euler = (0, math.radians(last), 0); self.head.keyframe_insert("rotation_euler", index=1, frame=max(1, f))
                self.head.rotation_euler = (0, math.radians(deg), 0); self.head.keyframe_insert("rotation_euler", index=1, frame=min(end, f + 8))
                last = deg
        if tilt:
            for fc_ in B.fcurves(self.head):
                if fc_.data_path == "rotation_euler":
                    for kp in fc_.keyframe_points:
                        kp.interpolation = "SINE"; kp.easing = "EASE_IN_OUT"
        self.head.rotation_euler = (0, 0, 0)
        B.noise(self.head, "rotation_euler", 1, 0.035, random.uniform(45, 70))
        B.noise(self.face, "scale", 2, 0.012, 28)
        for a, b in self.c["shakes"]:
            B.noise(self.face, "location", 0, 0.03, 1.5, a, b)
        for a, b in self.c["walking"]:
            B.noise(self.face, "location", 2, 0.025, 3, a, b)
        for f in self.c["pops"]:
            for ff, s in ((f - 1, 1.0), (f + 2, 1.04), (f + 7, 1.0)):
                self.face.scale = (s, s, s); self.face.keyframe_insert("scale", frame=max(1, ff))
        self.face.scale = (1, 1, 1)
        return self

    def _key_arm(self, side, f, ang):
        self.arms[side].rotation_euler = (0, math.radians(ang[0]), 0)
        self.arms[side].keyframe_insert("rotation_euler", index=1, frame=f)
        self.elbows[side].rotation_euler = (0, math.radians(ang[1]), 0)
        self.elbows[side].keyframe_insert("rotation_euler", index=1, frame=f)

    def arm_motion(self, side, pose, f0, f1, st, P):
        T = P[str(side)]
        if pose == "wave":
            base = T["wave"]; ks = []
            for k, f in enumerate(range(f0, max(f0 + 1, f1), 7)):
                ks.append((f, [base[0] + (10 if k % 2 else -10) * -side, base[1] + (12 if k % 2 else -12) * -side]))
            return ks
        if pose == "eat":                                      # suap: dari piring ke mulut, lalu kembali
            ks = []
            for f in range(f0, max(f0 + 1, f1), 48):
                ks += [(f, T["pegang"]), (f + 16, T["mulut"]), (f + 26, T["mulut"]), (f + 40, T["pegang"])]
            return [(f, a) for f, a in ks if f < f1] or [(f0, T["pegang"])]
        if pose == "cook":
            return [(f0, T["masak"])]                          # diganti IK dunia di _cook_ik
        if pose == "hold":
            return [(f0, T["pegang"])]
        legs = st.get("legs", "stand")
        if legs.startswith("walk") and pose == "down":
            swing = {"walkA": 12, "walkB": 0, "walkC": -12, "walkD": 0}[legs] * side
            return [(f0, [T["down"][0] + swing, -swing * 0.5])]
        return [(f0, T.get(pose, T["down"]))]

    # ---------------------------------------------------------- tempat duduk DUNIA (Phase 4B-B5)
    def _sit_acts(self):
        return [a for a in self.c.get("rig_acts", []) if a["type"] == "sit"]

    def _seat_prepare(self):
        """tinggi duduk dari dudukan: jangkar dunia ('kursi: <properti>.duduk') atau dingklik bawaan setinggi garis
        pantat sprite. Badan turun sejauh yang diperlukan agar garis pantat tepat di permukaan dudukan."""
        m, u = self.meta, self.u
        self.seat_drop = m["sit_drop"] * u
        self.seat_scale_legs = 1.0
        for a in self._sit_acts():
            jk = a.get("kursi_jangkar")
            if not jk:
                continue
            ground = self.c["loc"][0][3]
            h = jk["pos"][2] - ground
            self.seat_drop = (m["foot_y"] - m["seat_y"]) * u - h
            knee = 1060
            sit_floor = m["foot_y"] - m["sit_drop"]
            self.seat_scale_legs = max(0.5, min(2.2, ((m["foot_y"] - knee) * u - self.seat_drop) / ((sit_floor - knee) * u)))

    def _seat(self, end):
        """Dudukan TETAP di dunia (tidak ikut kamera). Tokoh menyesuaikan diri:
          - tinggi badan dari dudukan (_seat_prepare), betis diregang/dipendekkan bila dudukan bukan dingklik bawaan
          - tampak 3/4: sprite digeser ke arah hadap agar pinggul tepat di atas pusat dudukan
          - presentasi: bidang sprite disajikan di depan dudukan (skala seragam thd kamera -> layar identik),
            menggantikan cara Phase 3 yang MEMINDAHKAN dingklik di belakang bidang sprite tiap ganti kamera."""
        u = self.u
        for a in self._sit_acts():
            if a.get("kursi", "dingklik") == "tidak":
                continue
            f0, f1 = a["f0"], a.get("f1", end + 1)
            jk = a.get("kursi_jangkar")
            if jk:
                seat_xy, half = Vector(jk["pos"][:2]), float(jk.get("lebar", STOOL_R))
                self.stool_obj, self.stool_h = None, jk["pos"][2]
            else:
                seat_h = (self.meta["foot_y"] - self.meta["sit_drop"] - self.meta["seat_y"]) * u
                x, y, z = self.c["loc"][0][1:4]
                st = stool(f"dingklik_{self.c['name']}", None, seat_h, a.get("warna_kursi"))
                st.location = (x, y, z)                                  # dunia; TANPA constraint ke kamera
                seat_xy, half = Vector((x, y)), STOOL_R
                self.stool_obj, self.stool_h = st, seat_h
                for ch in [st] + list(st.children):
                    for ff, hide in ((1, f0 > 1), (f0, False), (min(f1, end + 1), True)):
                        ch.hide_render = ch.hide_viewport = hide
                        ch.keyframe_insert("hide_render", frame=max(1, ff)); ch.keyframe_insert("hide_viewport", frame=max(1, ff))
            # pinggul di atas dudukan pada tampak 3/4 (lutut_sit_q: pinggul ~36 px di belakang garis tengah)
            keys = sorted(set(self.view_keys) | {f for f in (f0, f1) if 1 <= f <= end})
            for f in keys:
                view, m = (self.view_keys[max(k for k in self.view_keys if k <= f)] if any(k <= f for k in self.view_keys)
                           else ("front", 1, 0, 0))[:2]
                self._key_const(self.mirror, "location", 0, f, 36 * u * m if (view == "q" and f0 <= f < f1) else 0.0)
            if abs(self.seat_scale_legs - 1) > 1e-3:                    # betis menyesuaikan tinggi dudukan
                # Phase 4.2-D: pivot regangan di garis LUTUT (kanvas y ~1050), bukan titik asal lapisan (dasar kanvas):
                # sebelumnya skala 2,2 (bangku 0,475 m) mengangkat kaki ke z 0,64-1,17 m -> tersembunyi di belakang badan
                Hc = self.meta["canvas"][1]
                z_knee = (Hc - 1050) * u
                for nm in ("kaki_sit", "lutut_sit_q"):
                    o = self.L.get(nm)
                    if o is not None:
                        self._key_const(o, "scale", 2, f0, self.seat_scale_legs)
                        self._key_const(o, "location", 2, f0, z_knee * (1 - self.seat_scale_legs))
            gap = half + STOOL_GAP
            self.seat_gap = gap
            for f in range(max(1, f0 - 1), min(f1, end + 1) + 1):
                sitting = f0 <= f < f1
                cx = _eval(self.cam, "location", 0, f, self.cam.location.x)
                cy = _eval(self.cam, "location", 1, f, self.cam.location.y)
                cz = _eval(self.cam, "location", 2, f, self.cam.location.z)
                px, py = self._xy(f)
                pz = _eval(self.root, "location", 2, f, self.root.location.z)
                dh = math.hypot(cx - seat_xy.x, cy - seat_xy.y)
                gap = half + STOOL_GAP
                box = jk.get("setengah") if jk else None
                if box and dh > 1e-3:
                    # Phase 4.2-D: dudukan memanjang (bangku): bidang sprite di depan SELURUH jejak dudukan sepanjang
                    # arah pandang (fungsi tumpu kotak), bukan jari-jari -> kaki tidak tertutup badan bangku saat serong
                    ra = math.radians(jk.get("arah", 0.0))
                    vx, vy = (cx - seat_xy.x) / dh, (cy - seat_xy.y) / dh
                    lx, ly = vx * math.cos(ra) + vy * math.sin(ra), -vx * math.sin(ra) + vy * math.cos(ra)
                    gap = abs(lx) * box[0] + abs(ly) * box[1] + STOOL_GAP
                self.seat_gap = max(self.seat_gap, gap) if sitting else self.seat_gap
                k = max(0.5, 1 - gap / dh) if (sitting and dh > gap * 1.5) else 1.0
                self.pres_k[f] = k
                self.pres.location = ((cx - px) * (1 - k), (cy - py) * (1 - k), (cz - pz) * (1 - k))
                self.pres.scale = (k, k, k)
                self.pres.keyframe_insert("location", frame=f); self.pres.keyframe_insert("scale", frame=f)
            B.interp(self.pres, "LINEAR")
