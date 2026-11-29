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
CURVE_FLAT = 0.04                           # curve limbs: tube flattened to a ribbon (depth ~1 mm, below DEPTH steps)
FAR_ARM = 0.003                             # tampak 3/4: lengan sisi jauh di belakang badan
VIEW_FRONT, VIEW_BACK = 38, 140             # batas sudut (derajat) arah badan vs arah ke kamera
PROFILE_BAND = (72, 108)                    # Phase 4.1-B: di dalam pita 3/4 ini -> lapisan PROFIL (_s) bila tersedia
STOOL_R = 0.14                              # jari-jari dudukan dingklik (m)
STOOL_GAP = 0.04                            # jarak tepi dudukan ke bidang sprite (di belakang tokoh, relatif kamera)
MIN_SEG = 8                                 # tampak tidak berganti lebih cepat dari ini (frame)


SEAT_TURN = 60.0                          # max body turn away from the seat's forward direction (deg)


def _ik(meta, side, target, shoulder, hint=None, up=False):
    """IK dua ruas di kanvas (sama dengan rig2d.ik) -> [sudut_bahu, tekuk_siku] konvensi Blender (derajat).
    hint: solusi frame sebelumnya -> cabang siku yang sama dipertahankan (Phase 4.1: tanpa loncatan siku saat lengan
    melipat penuh, mis. gelas ke mulut). Tanpa hint: target below the shoulder -> elbow hangs down; above -> out."""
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
        if up:                                           # extended arm (point): elbow ABOVE the shoulder-hand line,
            sc = ez                                      # a slight convex arc -- the other branch sags into a U
        elif hint is not None:
            sc = -sum(abs(math.degrees(w(math.radians(x - y)))) for x, y in zip(ang, hint))
        elif tz < 0:                                     # hand below the shoulder (hold, carry, rest): the elbow
            sc = -ez + 0.35 * side * ex                  # hangs (down, slightly out) -- no raised "chicken wing"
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
        if not self.meta.get("arm2") or not self.meta.get("arm3"):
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
        self._ease_walks()
        self._ease_glides()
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
        # natural articulation (2026-11): pelvis (walk bob, sit descent) -> waist (lean, weight shift) carry the
        # upper body; legs hang from the pelvis. Both are identity at rest, so all canvas->local maps are unchanged.
        self.pelvis = _empty(f"panggul_{c['name']}", self.mirror)
        self.waist = _empty(f"pinggang_{c['name']}", self.pelvis)
        to_local = lambda px, py: ((px - W / 2) * u, (H - py) * u)
        self.to_local = to_local
        nx, nz = to_local(*self.meta["neck"])
        self.head = _empty(f"kepala_{c['name']}", self.waist, (nx, DEPTH["kepala"], nz))
        # Phase 4C: 'fitur' = wajah/mata/alis/mulut (bukan tengkorak); digeser turun saat menunduk (pitch kepala 2D)
        self.fitur = _empty(f"fitur_{c['name']}", self.head)
        self.eyes = _empty(f"mata_{c['name']}", self.fitur, (0, DEPTH["mata"] - DEPTH["kepala"], 0))
        E, Hd = self.meta["elbow"], self.meta["hand"]
        Wr = self.meta.get("wrist", Hd)
        self.arms, self.elbows, self.hands, self.wrists, self.overlay = {}, {}, {}, {}, {}
        for side in (-1, 1):
            sx, sz = to_local(*self.meta["shoulder"][str(side)])
            nm = "lengan_kiri" if side < 0 else "lengan_kanan"
            self.arms[side] = _empty(f"bahu_{nm}_{c['name']}", self.waist, (sx, DEPTH[nm], sz))
            self.elbows[side] = _empty(f"siku_{nm}_{c['name']}", self.arms[side], (side * E[0] * u, -0.0006, -E[1] * u))
            self.hands[side] = _empty(f"tangan_{nm}_{c['name']}", self.elbows[side],
                                      (side * (Hd[0] - E[0]) * u, -0.01, -(Hd[1] - E[1]) * u))
            # pergelangan (Phase 4B): tangan genggam berlapis berputar di sini; sedikit DI BELAKANG lengan bawah
            # (manset menutup sambungan saat tangan ditekuk)
            self.wrists[side] = _empty(f"pergelangan_{nm}_{c['name']}", self.elbows[side],
                                       (side * (Wr[0] - E[0]) * u, 0.0003, -(Wr[1] - E[1]) * u))
        self.hips, self.knees, self.ankles = {}, {}, {}
        if self.meta.get("leg3"):
            for side in (-1, 1):
                lg = self.meta["legs"][str(side)]
                (hx, hz), (kx, kz), (ax, az) = (to_local(*lg[k]) for k in ("hip", "knee", "ankle"))
                nm = "kaki_kiri" if side < 0 else "kaki_kanan"
                self.hips[side] = _empty(f"pinggul_{nm}_{c['name']}", self.pelvis, (hx, DEPTH["kaki"], hz))
                self.__dict__.setdefault("hip_rest_x", {})[side] = hx
                self.knees[side] = _empty(f"lutut_{nm}_{c['name']}", self.hips[side], (kx - hx, -0.0004, kz - hz))
                self.ankles[side] = _empty(f"tumit_{nm}_{c['name']}", self.knees[side], (ax - kx, 0.0008, az - kz))
        self.L = {}
        self.vis_alias = {}                                                # extra objects that follow a layer's visibility
        self.curve_limbs = self.meta.get("limbs") == "curve" and bool(self.hips)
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
            elif name.startswith("lengan_utuh_"):                       # continuous deformable sleeve
                side = -1 if name.endswith("_kiri") else 1
                parent, origin, dy = self.arms[side], self.meta["shoulder"][str(side)], 0
            elif name.startswith("kaki_utuh_"):                         # continuous deformable leg
                side = -1 if name.endswith("_kiri") else 1
                parent, origin, dy = self.hips[side], self.meta["legs"][str(side)]["hip"], 0
            elif name.startswith("sepatu_"):                            # shoe on the ankle pivot
                side = -1 if name.endswith("_kiri") else 1
                parent, origin, dy = self.ankles[side], self.meta["legs"][str(side)]["ankle"], 0
            elif grp == "badan":                                        # torso rides the waist
                parent, origin, dy = self.waist, (W / 2, H), DEPTH["badan"]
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
            # face features: not a silhouette. Arms/hands rotate with their joints, so a rim offset computed in the
            # body's frame lands on the wrong edge (pale streaks along the sleeve) -> no rim on limbs.
            rim_crop = None if (grp in ("wajah", "mata", "alis", "mulut", "fx") or name.startswith(("lengan_utuh_", "tangan_", "kaki_utuh_", "sepatu_"))) \
                else crops.get(name)
            mat = B.char_mat(f"M_{c['name']}_{name}", img, self.look, rim_crop) if self.look else B.image_mat(f"M_{c['name']}_{name}", img, self.emission)
            if self.curve_limbs and name.startswith(("lengan_utuh_", "kaki_utuh_")):
                o = self._limb_curve(name, side)
            elif name.startswith("lengan_utuh_"):
                S_ = self.meta["shoulder"][str(side)]
                J_, E_ = (S_[0] + side * E[0], S_[1] + E[1]), (S_[0] + side * Wr[0], S_[1] + Wr[1])
                o = self._limb_mesh(f"{c['name']}_{name}", mat, crops.get(name) or (0, 0, W, H), S_, J_, E_,
                                    self.arms[side], self.elbows[side],
                                    self._bend_zone(S_, J_, E_, 0.8 * self.meta.get("arm_width", [52, 44, 37])[1]))
            elif name.startswith("kaki_utuh_"):
                lg = self.meta["legs"][str(side)]
                o = self._limb_mesh(f"{c['name']}_{name}", mat, crops.get(name) or (0, 0, W, H), lg["hip"], lg["knee"],
                                    lg["ankle"], self.hips[side], self.knees[side],
                                    self._bend_zone(lg["hip"], lg["knee"], lg["ankle"], 0.9 * self.meta["leg_width"][2]))
            else:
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

    WALK_EASE = 6                      # frames: the body accelerates / decelerates at walk start / stop

    def _ease_walks(self):
        """Body acceleration at walk start / stop. Root keys are linear (instant full speed), while the stride ramps in:
        the planted foot slid by (1 - ramp) x the body speed (measured 10 px/frame at Sam's start). For every walk span
        whose ends are root keys, the body now eases in and out over WALK_EASE frames with the SAME arrival time
        (cruise speed D / (T - E)); _walk_at derives the stride from this real speed, so the stance foot stays planted."""
        E = self.WALK_EASE
        keys = {k[0]: k[1:] for k in self.c["loc"]}
        for a, b in self.c.get("walking", []):
            if a not in keys or b not in keys or b - a < 2 * E + 4:
                continue
            p0, p1 = Vector(keys[a]), Vector(keys[b])
            if any(a < f < b for f in keys) or (p1 - p0).length < 1e-4:
                continue
            vel = (p1 - p0) / (b - a - E)                                # cruise speed per frame
            for f, val in ((a + E, p0 + vel * (E / 2)), (b - E, p1 - vel * (E / 2))):
                self.root.location = val; self.root.keyframe_insert("location", frame=f)
            for fc_ in B.fcurves(self.root):
                if fc_.data_path != "location":
                    continue
                i = fc_.array_index
                for kp in fc_.keyframe_points:
                    fk = round(kp.co.x)
                    if fk not in (a, a + E, b - E, b):
                        continue
                    kp.handle_left_type = kp.handle_right_type = "FREE"
                    vi = vel[i]
                    if fk == a:                                          # rest -> accelerate (flat out-handle)
                        kp.interpolation = "BEZIER"
                        kp.handle_right = (fk + E / 3, kp.co.y)
                    elif fk == a + E:                                    # reach cruise speed, then linear
                        kp.handle_left = (fk - E / 3, kp.co.y - vi * E / 3)
                        kp.handle_right = (fk + E / 3, kp.co.y + vi * E / 3)
                        kp.interpolation = "LINEAR"
                    elif fk == b - E:                                    # cruise -> decelerate
                        kp.interpolation = "BEZIER"
                        kp.handle_right = (fk + E / 3, kp.co.y + vi * E / 3)
                    else:                                                # arrive at rest (flat in-handle)
                        kp.handle_left = (fk - E / 3, kp.co.y)
                fc_.update()

    def _ease_glides(self):
        """non-walking root moves (stand-up rise): ease in and out (rest -> rest), the feet stay planted"""
        keys = {k[0] for k in self.c["loc"]}
        for a, b in self.c.get("glides", []):
            if a not in keys or b not in keys:
                continue
            for fc_ in B.fcurves(self.root):
                if fc_.data_path != "location":
                    continue
                for kp in fc_.keyframe_points:
                    fk = round(kp.co.x)
                    if fk == a:
                        kp.interpolation = "BEZIER"
                        kp.handle_right_type = "FREE"; kp.handle_right = (fk + (b - a) / 3, kp.co.y)
                    elif fk == b:
                        kp.handle_left_type = "FREE"; kp.handle_left = (fk - (b - a) / 3, kp.co.y)
                fc_.update()

    WALK_P_MIN = 16                    # fastest cadence (frames per cycle)

    def _hip_x(self, sd, f):
        """hip joint x (mirror-local, m) at frame f: front spacing, or Q_HIP of it in 3/4 eased out while walking
        (one formula for the hip keys AND the walk's foot planting, so a hip-spacing ramp never drags a planted foot)"""
        st = self._state_at(f)
        hx = self.hip_rest_x[sd]
        y = self.side_weight(f, st)                     # directional: continuous in the relative angle
        if y <= 0.0:
            return hx
        wks = self.c.get("walking", [])
        ww = sum(1.0 for g in range(f - 3, f + 4) if any(a <= g < b for a, b in wks)) / 7.0
        return hx * (1.0 - (1.0 - self.Q_HIP) * y) * (1.0 - ww * y)

    def _walk_period(self, a, b, Lt):
        """frames per walk cycle for this walk: WALK_P unless the cruise speed needs a longer half stride than the leg
        allows (0.375 Lt) -> faster cadence. A planted foot travels speed * STANCE * P relative to the hip; with a
        capped stride and a fixed period the stance leg over-reached and the swing leg popped (preflight limb_pop)."""
        fm = (a + b) // 2
        (x0, y0), (x1, y1) = self._xy(fm - 1), self._xy(fm + 1)
        sp = math.hypot(x1 - x0, y1 - y0) / 2
        if sp < 1e-6:
            return self.WALK_P
        cap = 0.375 * Lt * self.u
        return max(self.WALK_P_MIN, min(self.WALK_P, 2 * cap / (sp * self.STANCE)))

    def _card_point(self, P, f):
        """world point P -> (x, y_up) in canvas px on the character's card at frame f: the camera ray through P meets the
        vertical card plane through the root (screen-identical; x along the card's +x incl. the mirror)"""
        x_, y_ = self._xy(f)
        R = Vector((x_, y_, _eval(self.root, "location", 2, f, self.root.location.z)))
        cx, cy = self._cam_xy(f)
        C = Vector((cx, cy, _eval(self.cam, "location", 2, f, self.cam.location.z)))
        nrm = Vector((C.x - R.x, C.y - R.y, 0.0))
        if nrm.length < 1e-6:
            return 0.0, 0.0
        nrm.normalize()
        den = (P - C).dot(nrm)
        t = (R - C).dot(nrm) / den if abs(den) > 1e-9 else 1.0
        Q = C + (P - C) * t
        ax, ay = R.x - C.x, R.y - C.y
        nn = math.hypot(ax, ay) or 1.0
        xa = Vector((ay / nn, -ax / nn, 0.0))
        m = 1 if self._state_at(f).get("mirror", 1) >= 0 else -1
        return (Q - R).dot(xa) / self.u * m, (Q.z - R.z) / self.u

    def _lateral_px(self, fa, fb):
        """root travel from frame fa to fb across the screen, in canvas px along the card's +x (facing side)"""
        (x0, y0), (x1, y1) = self._xy(fa), self._xy(fb)
        px, py = self._xy(fb); cx, cy = self._cam_xy(fb)
        ax, ay = px - cx, py - cy
        n = math.hypot(ax, ay) or 1.0
        m = 1 if self._state_at(fb).get("mirror", 1) >= 0 else -1
        return ((x1 - x0) * (ay / n) + (y1 - y0) * (-ax / n)) / self.u * m

    def _limb_curve(self, name, side):
        """Continuous curved limb (Style 01 'curve'): ONE cubic Bezier ink stroke from the shoulder / hip to the wrist /
        ankle whose two inner handles both sit on the elbow / knee joint. The stroke leaves the torso along the upper
        arm / thigh and enters the hand / shoe along the forearm / shin (exact end tangents, so hands and shoes attach
        naturally), and bends as one smooth, monotonic arc: no hinge, no visible elbow or knee, no S-wiggle, no seam.
        Every control point is HOOKED to the existing joint empties, so poses, IK, grips and walk/sit solvers keep
        driving the same joints and the stroke follows live, at render time, deterministically (no baking).
        Rubber-hose by construction: at a 90 deg bend the stroke is ~10 % shorter than the bones and passes ~0.18 of a
        segment inside the joint; the preflight measures this (limb_length_ratio). The ends run a few px into the
        torso / hem and the hand / shoe so no cut end shows; round caps (discs) close both ends."""
        u, c = self.u, self.c
        ls = self.meta.get("limb_stroke") or {}
        leg = name.startswith("kaki_utuh_")
        if leg:
            S, E, W, parent = self.hips[side], self.knees[side], self.ankles[side], self.pelvis
            w_px, ext0, ext1 = ls.get("leg", 20), 34.0, 12.0
        else:
            S, E, W, parent = self.arms[side], self.elbows[side], self.wrists[side], self.waist
            w_px, ext0, ext1 = ls.get("arm", 18), 0.0, 6.0
        ink = tuple(v / 255 for v in (ls.get("ink") or (38, 30, 32))) + (1.0,)
        # end points: a child of the root joint on the upper segment line (ext0 px behind the joint, toward the torso),
        # and a child of the middle joint on the lower segment line, ext1 px beyond the end joint (into hand / shoe)
        ev = E.location.copy(); wv = W.location.copy()
        L1, L2 = max(1e-6, Vector((ev.x, ev.z)).length), max(1e-6, Vector((wv.x, wv.z)).length)
        a0 = _empty(f"{c['name']}_{name}_awal", S, (-ev.x * ext0 * u / L1, 0.0, -ev.z * ext0 * u / L1))
        a1 = _empty(f"{c['name']}_{name}_ujung", E, (wv.x * (1 + ext1 * u / L2), wv.y, wv.z * (1 + ext1 * u / L2)))
        cd = bpy.data.curves.new(f"{c['name']}_{name}", "CURVE")
        cd.dimensions = "3D"
        cd.resolution_u = 24
        cd.render_resolution_u = 24
        cd.bevel_depth = 0.5 * w_px * u
        cd.bevel_resolution = 3
        cd.use_fill_caps = False
        sp = cd.splines.new("BEZIER"); sp.bezier_points.add(1)
        o = bpy.data.objects.new(f"{c['name']}_{name}", cd); B.scene().collection.objects.link(o)
        o.parent = parent
        o.scale = (1.0, CURVE_FLAT, 1.0)                                   # flat ribbon in the sprite plane
        bpy.context.view_layer.update()
        inv = o.matrix_world.inverted()
        P0, P1 = sp.bezier_points
        for p in (P0, P1):
            p.handle_left_type = p.handle_right_type = "FREE"
        P0.co = inv @ a0.matrix_world.translation
        P0.handle_right = inv @ E.matrix_world.translation
        P0.handle_left = 2 * P0.co - P0.handle_right
        P1.co = inv @ a1.matrix_world.translation
        P1.handle_left = inv @ E.matrix_world.translation
        P1.handle_right = 2 * P1.co - P1.handle_left
        for k, (hook, idx) in enumerate(((a0, [0, 1]), (E, [2, 3]), (a1, [4, 5]))):
            m = o.modifiers.new(f"kait{k}", "HOOK"); m.object = hook
            m.vertex_indices_set(idx)
            m.matrix_inverse = hook.matrix_world.inverted() @ o.matrix_world
        mat = self._ink_mat(ink)
        cd.materials.append(mat)
        for k, hook in enumerate((a0, a1)):                               # round caps (discs) on both stroke ends
            r = 0.5 * w_px * u
            me = bpy.data.meshes.new(f"{c['name']}_{name}_tutup{k}")
            n = 16
            me.from_pydata([(0, 0, 0)] + [(r * math.cos(2 * math.pi * i / n), 0, r * math.sin(2 * math.pi * i / n)) for i in range(n)],
                           [], [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)])
            me.materials.append(mat)
            cap = bpy.data.objects.new(me.name, me); B.scene().collection.objects.link(cap)
            cap.parent = hook
            cap.visible_shadow = False
            self.L[me.name] = cap
            self.vis_alias[me.name] = name
        o.visible_shadow = False
        return o

    def _ink_mat(self, rgba):
        """flat ink material for curve limbs: the character look (toon lighting + grade) of a solid-colour layer"""
        key = "M_" + self.c["name"] + "_tinta"
        m = bpy.data.materials.get(key)
        if m:
            return m
        img = bpy.data.images.new(key, 4, 4, alpha=True)
        img.pixels = list(rgba) * 16
        img.pack()
        return B.char_mat(key, img, self.look, None, flat_normal=True) if self.look else B.image_mat(key, img, self.emission)

    def _bend_zone(self, root, joint, end, sleeve_blend):
        """half-length (canvas px) of the skinning blend around the elbow / knee. Stick limbs (rig2d.STICK): a wide
        zone -> the stroke bends as one soft rubber-hose curve; sleeves: a short zone (fabric crease at the joint)."""
        if self.meta.get("limbs") == "stick":
            return self.meta.get("limb_bend", 0.36) * min(math.dist(root, joint), math.dist(joint, end))
        return sleeve_blend

    def _limb_mesh(self, name, mat, crop, root, joint, end, parent, bend, blend):
        """Continuous limb (sleeve or pant leg): a grid over the straight drawing, skinned to two bones (upper /
        lower segment) with dual-quaternion blending around the middle joint -> the limb bends as ONE shape (no hinge,
        seam or joint disc). The lower bone follows the EXISTING joint empty 'bend' (rotation + depth) through
        drivers, so poses, IK and interaction solvers keep driving the same joints; the skeleton stays internal."""
        u = self.u
        cx0, cy0, cx1, cy1 = crop
        NX, NY = 3, 72
        verts, uvs, wf = [], [], []
        for j in range(NY + 1):
            py = cy0 + (cy1 - cy0) * j / NY
            t = min(1.0, max(0.0, (py - (joint[1] - blend)) / (2 * blend)))
            for i in range(NX + 1):
                px = cx0 + (cx1 - cx0) * i / NX
                verts.append(((px - root[0]) * u, 0.0, (root[1] - py) * u))
                uvs.append(((px - cx0) / (cx1 - cx0), (cy1 - py) / (cy1 - cy0)))
                wf.append(t * t * (3 - 2 * t))
        row = NX + 1
        faces = [((j + 1) * row + i, (j + 1) * row + i + 1, j * row + i + 1, j * row + i) for j in range(NY) for i in range(NX)]
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        uv = me.uv_layers.new()
        for poly in me.polygons:
            for li in poly.loop_indices:
                uv.data[li].uv = uvs[me.loops[li].vertex_index]
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me); B.scene().collection.objects.link(o)
        gu, gf = o.vertex_groups.new(name="up"), o.vertex_groups.new(name="lo")
        for k, w in enumerate(wf):
            if w < 1:
                gu.add([k], 1 - w, "REPLACE")
            if w > 0:
                gf.add([k], w, "REPLACE")
        ad = bpy.data.armatures.new(name + "_tulang")
        ao = bpy.data.objects.new(name + "_tulang", ad); B.scene().collection.objects.link(ao)
        ao.parent = parent
        ao.hide_render = True
        vl = bpy.context.view_layer
        prev = vl.objects.active
        vl.objects.active = ao
        bpy.ops.object.mode_set(mode="EDIT")
        jx, jz = (joint[0] - root[0]) * u, (root[1] - joint[1]) * u
        ex, ez = (end[0] - root[0]) * u, (root[1] - end[1]) * u
        b1 = ad.edit_bones.new("up"); b1.head = (0, 0, 0); b1.tail = (jx, 0, jz)
        b2 = ad.edit_bones.new("lo"); b2.head = (jx, 0, jz); b2.tail = (ex, 0, ez)
        for bb in (b1, b2):
            bb.align_roll(Vector((0, 1, 0)))                              # bone Z = sprite-plane normal
        b2.parent = b1; b2.use_connect = False
        bpy.ops.object.mode_set(mode="OBJECT")
        vl.objects.active = prev
        pb = ao.pose.bones["lo"]; pb.rotation_mode = "XYZ"
        rest_y = bend.location.y
        for path, idx, src in (("rotation_euler", 2, "rotation_euler[1]"), ("location", 2, "location[1]")):
            dr = pb.driver_add(path, idx).driver; dr.type = "AVERAGE"
            var = dr.variables.new(); var.type = "SINGLE_PROP"
            var.targets[0].id_type = "OBJECT"; var.targets[0].id = bend; var.targets[0].data_path = src
        if abs(rest_y) > 0:                                               # rest depth of the joint is not an offset
            pb.location = (0, 0, 0)
        mod = o.modifiers.new("tungkai", "ARMATURE"); mod.object = ao
        mod.use_deform_preserve_volume = True; mod.use_vertex_groups = True
        return o

    # ---------------------------------------------------------- arah badan -> tampak per frame
    def _xy(self, f):
        return (_eval(self.root, "location", 0, f, self.root.location.x), _eval(self.root, "location", 1, f, self.root.location.y))

    def _cam_xy(self, f):
        return (_eval(self.cam, "location", 0, f, self.cam.location.x), _eval(self.cam, "location", 1, f, self.cam.location.y))

    def views(self, end):
        """-> {frame: (view, mirror, autolook, profile, yaw)} on change frames only. Directional rigs (rig.json
        yaw_steps): camera-aware selection from the physical heading (views_directional); legacy rigs: the original
        three-drawing thresholds (views_legacy)."""
        if self.directional:
            return self.views_directional(end)
        return {f: (*v, None) for f, v in self.views_legacy(end).items()}

    # Camera-aware 2.5D directional model (2026-11-29). The PHYSICAL heading (world yaw the body faces) comes from the
    # story only (facing targets, seat limits) and turns at a finite rate; the camera never changes it. The drawing is
    # a REPRESENTATION chosen per frame from the heading relative to the camera, so a character turn and a camera
    # orbit / pan / track / dolly use the same ladder of drawings. Eight horizontal directions (relative angle |a|):
    DIRECTIONS = (("front", 22.5), ("front_3q", 67.5), ("side", 112.5), ("rear_3q", 157.5), ("back", 180.01))
    YAW_DEG = {0.0: 0.0, 0.25: 11.0, 0.5: 22.0, 0.75: 33.0, 1.0: 45.0}    # drawing yaw -> represented angle (deg)
    VIEW_BACK_DIR = 120.0              # directional rigs: rear-3/4 and beyond -> back drawing (face never shown)
    TURN_RATE = 10.0                   # deg / frame at the middle of an eased body turn (90 deg ~ 10 frames)
    HYST = 3.0                         # deg hysteresis on every drawing boundary (no flicker at an edge)

    @classmethod
    def direction_class(cls, a):
        """|relative angle| (deg) -> one of the eight-direction classes (left/right from the sign)"""
        x = abs(a)
        for name, lim in cls.DIRECTIONS:
            if x < lim:
                return name
        return "back"

    def direction_support(self):
        """which direction classes have their own drawings on this rig (reported by QC before production)"""
        return {"front": "supported", "front_3q": "supported (y25 / y50 / y75 / 3/4 drawings)",
                "side": "supported (profile drawing)" if self.has_profile else "approximate: 3/4 drawing (no profile)",
                "rear_3q": "NOT_SUPPORTED: back drawing used (no rear-3/4 drawing)", "back": "supported (back drawing)"}

    def _target_heading(self, f, fac, seats):
        """story heading at frame f (deg, world): direction to the facing target, limited to +-SEAT_TURN about the
        seat's forward direction while seated. No target (facing None = 'face the audience') -> toward the AUDIENCE
        point, a fixed world point (plan 'audience', default the first plan camera position): physical, so a camera
        move never turns the body. None only without any audience point (legacy callers)."""
        tgt = None
        for kf, t in fac:
            if kf <= f:
                tgt = t
        if tgt is None:
            tgt = getattr(self, "audience", None)
            if tgt is None:
                return None
        px, py = self._xy(f)
        dx, dy = tgt[0] - px, tgt[1] - py
        if math.hypot(dx, dy) < 1e-3:
            return None
        h = math.atan2(dy, dx)
        for s0, s1, mj in seats:
            if s0 <= f < s1:
                am = math.atan2(mj[1], mj[0])
                da = math.atan2(math.sin(h - am), math.cos(h - am))
                h = am + max(-math.radians(SEAT_TURN), min(math.radians(SEAT_TURN), da))
        return math.degrees(h)

    def headings(self, end):
        """physical heading per frame {f: deg | None}: the story heading with every jump (a new facing target) turned
        as an eased body rotation centred on the change, TURN_RATE deg/frame at its middle (shortest way). Camera
        independent by construction (QC qc.multiangle compares it across diagnostic cameras)."""
        if getattr(self, "_head_cache", None) and self._head_cache[0] == end:
            return self._head_cache[1]
        fac = sorted(self.c.get("facing") or [], key=lambda k: k[0])
        seats = [(a["f0"], a.get("f1", end + 1) + self.STAND_UP, a["kursi_jangkar"]["maju"])
                 for a in self._sit_acts() if (a.get("kursi_jangkar") or {}).get("maju")]
        raw = {f: self._target_heading(f, fac, seats) for f in range(1, end + 1)}
        off = {f: 0.0 for f in raw}
        for f in range(2, end + 1):
            h0, h1 = raw[f - 1], raw[f]
            if h0 is None or h1 is None:
                continue
            d = (h1 - h0 + 180.0) % 360.0 - 180.0
            if abs(d) < 6.0:                                  # continuous drift (walking past a target): follow it
                continue
            T = max(6, int(round(abs(d) / self.TURN_RATE * 1.5)))
            a = f - T // 2
            for g in range(max(1, a), min(end, a + T) + 1):
                k = (g - a) / T
                e = k * k * (3 - 2 * k)                       # smoothstep ease in / out
                off[g] += (-d * (1 - e)) if g >= f else (d * e)
        out = {f: (None if raw[f] is None else raw[f] + off[f]) for f in raw}
        self._head_cache = (end, out)
        return out

    def rel_angle(self, f, heading):
        """signed angle (deg) between the physical heading and the direction to the camera at frame f: 0 = faces the
        camera, + = faces screen right, +-180 = faces away"""
        px, py = self._xy(f); cx, cy = self._cam_xy(f)
        vx, vy = cx - px, cy - py
        dx, dy = math.cos(math.radians(heading)), math.sin(math.radians(heading))
        ang = math.degrees(math.atan2(vx * dy - vy * dx, vx * dx + vy * dy))
        right = dx * (-vy) + dy * vx
        return abs(ang) if right >= 0 else -abs(ang)

    def views_directional(self, end):
        steps = sorted(float(t) for t in self.meta["yaw_steps"])
        ladder = [0.0] + steps + [1.0]
        cent = [self.YAW_DEG.get(y, 45.0 * y) for y in ladder]
        edges = [(cent[i] + cent[i + 1]) / 2 for i in range(len(cent) - 1)]
        prof_lo, prof_hi = PROFILE_BAND
        H = self.headings(end)
        self.orient = {}
        per, cur = {}, None
        # frames where a pointing arm rises / is held / lowers: a mirror flip on the (symmetric) front drawing is
        # deferred there -- the canvas arm channels step at a flip, which would cut an ease in progress (multi-angle
        # orbit: Sam f219 hand jump). Leaving the front drawing still forces the flip (one frame before).
        busy = {g for a_ in self.c.get("rig_acts", []) if a_["type"] == "point"
                for g in range(a_["f0"] - 2, a_.get("f1", a_["f0"]) + self.POINT_SETTLE)}
        for f in range(1, end + 1):
            if H[f] is None:
                v = ("front", 1, 0, 0, 0.0)
                self.orient[f] = [None, None, "front", "front"]
                per[f] = v; cur = v
                continue
            a = self.rel_angle(f, H[f])
            x = abs(a)
            m = 1 if a >= 0 else -1
            was_back = bool(cur and cur[0] == "back")
            was_prof = bool(cur and cur[0] == "q" and cur[3])
            if x >= self.VIEW_BACK_DIR + (-self.HYST if was_back else self.HYST):
                v = ("back", 1, 0, 0, None)
            elif self.has_profile and (prof_lo - (self.HYST if was_prof else -self.HYST)) <= x:
                v = ("q", m, 0, 1, 1.0)                               # side: profile drawing (up to the back band)
            else:
                k = sum(1 for e in edges if x >= e)
                py_ = cur[4] if (cur and cur[0] in ("front", "q") and not cur[3]) else None
                if cur and cur[0] == "q" and cur[3]:                  # leaving the profile: re-enter the ladder at the
                    py_ = 1.0                                         # 3/4 drawing, then one step per frame (review:
                    cur = ("q", cur[1], 0, 0, 1.0)                    # Free Coffee Tomorrow Priya f226 -> f227 pop)
                if py_ in ladder:                                     # hysteresis: a neighbouring drawing is kept
                    j = ladder.index(py_)                             # until HYST past the boundary between them
                    if k == j + 1 and x < edges[j] + self.HYST or k == j - 1 and x >= edges[k] - self.HYST:
                        k = j
                    k = max(j - 1, min(j + 1, k))                     # ONE drawing step per frame (never skips)
                    if cur[1] != m and j > 0:                         # sign change: only through the front drawing
                        k = j - 1
                        m = cur[1]
                    elif cur[1] != m and j == 0 and k > 0:            # leave the front drawing only on the side its
                        k = 0                                         # mirror already shows: flip ON front first
                y = ladder[k]
                if y == 0.0:                                          # front: symmetric drawing, the mirror sign
                    pm = cur[1] if (cur and cur[0] == "front") else m  # follows the side with hysteresis (arm
                    leaving = k < sum(1 for e in edges if x >= e)
                    fm = m if (leaving or (x > self.HYST and f not in busy)) else pm   # (channels step here)
                    v = ("front", fm, m if x > 3 else 0, 0, 0.0)
                else:
                    v = ("q", m, 0, 0, y)
            per[f] = v; cur = v
            dname = "back" if v[0] == "back" else ("profile" if v[3] else ("front" if v[4] == 0 else f"yaw{int(v[4] * 100)}"))
            self.orient[f] = [round(H[f], 2), round(a, 2), self.direction_class(a), dname]
        # a 1-2 frame excursion that returns to the same drawing is noise (hysteresis normally prevents it)
        fr = sorted(per)
        for i in range(1, len(fr) - 2):
            if per[fr[i]] != per[fr[i - 1]] and per[fr[i + 1]] == per[fr[i - 1]]:
                per[fr[i]] = per[fr[i - 1]]
        out, last = {}, None
        for f in fr:
            if per[f] != last:
                out[f] = per[f]; last = per[f]
        return out

    def views_legacy(self, end):
        """legacy rigs (no directional drawings): -> {frame: (tampak, cermin, lirik, profil)} hanya pada frame perubahan"""
        fac = sorted(self.c.get("facing") or [], key=lambda k: k[0])
        # a seated body faces along its seat (+- SEAT_TURN): talking to someone behind the chair turns the head, not
        # the hips -- otherwise the character is drawn sitting backwards with the legs over the seat back / cushion
        seats = [(a["f0"], a.get("f1", end + 1) + self.STAND_UP, a["kursi_jangkar"]["maju"])
                 for a in self._sit_acts() if (a.get("kursi_jangkar") or {}).get("maju")]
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
            for s0, s1, mj in seats:
                if s0 <= f < s1 and math.hypot(dx, dy) > 1e-3:
                    am = math.atan2(mj[1], mj[0])
                    da = math.atan2(math.sin(math.atan2(dy, dx) - am), math.cos(math.atan2(dy, dx) - am))
                    a2 = am + max(-math.radians(SEAT_TURN), min(math.radians(SEAT_TURN), da))
                    dx, dy = math.cos(a2), math.sin(a2)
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
            if clean and ((nxt - f < MIN_SEG and v[0] != clean[-1][1][0]) or nxt - f < 3):
                continue                                               # also no 1-2 frame mirror / profile flashes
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
        out, cur, view = [], "none", ("front", 1, 0, 0, None)
        evi = dict(ev)
        for f in cuts:
            cur = evi.get(f, cur)
            view = self.view_keys.get(f, view)
            if cur == "none":
                st = {"hidden": True}
            else:
                st = dict(V[cur]); st["hidden"] = False
            if not st["hidden"] and st.get("view") == "front":
                st["view"], st["mirror"], st["autolook"], st["profil"], yw = view
                if yw is not None and st["view"] != "back":
                    st["yaw"] = yw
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

    # ---------------------------------------------------------- directional turns (2026-11-29)
    @property
    def directional(self):
        """intermediate directional drawings available (rig.json yaw_steps) and not opted out (look putar: squash)"""
        return bool(self.meta.get("yaw_steps")) and self.c.get("putar") != "squash"

    def layer_sfx(self, st):
        """(arm/leg/sit group suffix, head/face/body layer suffix) for a state: '' front, '_q' 3/4, '_s' profile,
        '_yNN' an intermediate directional drawing (group '_q' from yaw 0.5 on)"""
        y = st.get("yaw")
        if y is not None and 0.0 < y < 1.0:
            return ("_q" if y >= 0.5 else ""), f"_y{int(round(y * 100))}"
        sfx = "_q" if st.get("view") == "q" else ""
        return sfx, ("_s" if (sfx and st.get("profil")) else sfx)

    def yaw_of_state(self, st):
        """0 front .. 1 3/4 (profile counts as 1)"""
        if st.get("yaw") is not None:
            return float(st["yaw"])
        return 1.0 if st.get("view") == "q" else 0.0

    def yaw_at(self, f):
        return self.yaw_of_state(self._state_at(f))

    def shoulder_for(self, st, side):
        """canvas shoulder of canvas arm 'side': front / 3/4 / profile table, interpolated by the drawing yaw during a
        directional turn (the shoulder slides with the body drawing instead of jumping)"""
        sfx, fs = self.layer_sfx(st)
        y = st.get("yaw")
        if y is not None and 0.0 < y < 1.0:
            a, b = self.meta["shoulder"][str(side)], self.meta["shoulder_q"][str(side)]
            return (a[0] + (b[0] - a[0]) * y, a[1] + (b[1] - a[1]) * y)
        key = ("shoulder_s" if (fs == "_s" and "shoulder_s" in self.meta) else "shoulder_q") if sfx else "shoulder"
        return tuple(self.meta[key][str(side)])

    def shoulder_at(self, f, side):
        return self.shoulder_for(self._state_at(f), side)

    def side_weight(self, f, st=None):
        """0 = body square to the camera .. 1 = side-on (3/4 or more), CONTINUOUS in the relative angle for directional
        rigs (|rel| / 45 deg), so hip spacing and the seated-leg solve never step when the drawing changes; legacy
        rigs: 1 in the 3/4 view, else 0"""
        st = st if st is not None else self._state_at(f)
        if st.get("hidden") or st.get("view") == "back":
            return 0.0
        o = (getattr(self, "orient", None) or {}).get(f)
        if self.directional and o and o[1] is not None:
            return min(1.0, abs(o[1]) / 45.0)
        return 1.0 if st.get("view") == "q" else 0.0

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
        self.arm_breaks = self._mirror_flips(states)         # before the arms are keyed (canvas-side channel steps)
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
                    sfx, fs = self.layer_sfx(st)                          # '' / _q / _s (profil) / _yNN (turn drawing)
                    if st["legs"] == "sit" and not self.curve_limbs:
                        show |= {"lutut_sit_q"} if sfx else {"kaki_sit", "lutut_sit"}
                    elif self.hips:                                      # continuous rigged legs (stand / walk)
                        show |= {"kaki_utuh_kiri", "kaki_utuh_kanan", "sepatu_kiri", "sepatu_kanan"}
                    else:
                        show.add(f"kaki_{st['legs']}")
                    show |= {"badan" + fs, "kepala" + fs, "wajah" + fs, f"mata_{st['eyes']}{fs}",
                             f"alis_{st['brows']}{fs}", f"mulut_{st['mouth']}{fs}"}
                    if st.get("fx") is not None and not sfx:
                        show.add(f"fx_peluit_{st['fx']}")
                    self._key_const(self.mirror, "scale", 0, f, st.get("mirror", 1))
                    pt = self._point_at(f, st, sfx, fs)                   # (canvas side, angles) or None
                    if pt:
                        st["look"] = pt[0]                               # eyes follow the pointing hand
                    for side, nm in ((-1, "kiri"), (1, "kanan")):
                        # directional rigs: the variant's left/right poses belong to PHYSICAL arms (canvas side x
                        # mirror sign), so a mirror flip on the front drawing never trades poses between the arms
                        ps = side * (1 if st.get("mirror", 1) >= 0 else -1) if self.directional else side
                        pose = st["left" if ps < 0 else "right"]
                        if pose == "point":                              # legacy fixed point -> relaxed (see act)
                            pose = "down"
                        act = st.get("arm_" + str(side))
                        gest = st.get("gestur_" + str(side * st.get("mirror", 1)))
                        if gest and self._in_body_transition(f):
                            gest = None                                  # no talk gestures while rising / sitting / setting off
                        if gest and not act and not (D and side * st.get("mirror", 1) in D.grip_hs(self, f)):
                            pose = gest                                  # gestur dialog pada tangan bebas
                        styles = D.grip_styles(self, f) if D else {}
                        sty = styles.get(side * st.get("mirror", 1))
                        kside = side
                        if pt and pt[0] == side and not act and not sty:
                            show |= {f"lengan_utuh_{nm}", f"tangan_point_{nm}_b"}
                            arm_keys[kside].append((f, [*pt[1], 0.0]))
                        else:
                            if sty and f"tangan_{sty}_{nm}_b" in self.L:      # tangan genggam berlapis (Phase 4B)
                                hand = f"tangan_{sty}_{nm}_b"
                            else:
                                shape = (self.meta.get("pose_hand", {}).get(act or pose) or ["relaxed", 0])[0]
                                hand = f"tangan_{'half' if sty else shape}_{nm}_b"
                            show |= {f"lengan_utuh_{nm}", hand}
                            arm_keys[kside] += [(k[0], [*k[1], self._wrist_for(side, act or pose, k[1])], *k[2:])
                                                for k in self.arm_motion(side, act or pose, f, f_next, st, P)]
                        # bahu: posisi depan vs 3/4; lengan sisi jauh di belakang badan
                        sx, sz = self.to_local(*self.shoulder_for(st, side))
                        far = sfx and side == 1
                        for idx, val in ((0, sx), (1, FAR_ARM if far else DEPTH[f"lengan_{nm}"])):
                            self._key_const(self.arms[side], "location", idx, f, val)
                    look_keys.append((f, st.get("look", 0) or st.get("autolook", 0)))
                if not st["hidden"]:
                    sit_keys.append((f, 1 if st.get("sit") else 0))
            for name, o in self.L.items():
                self.key_vis(o, self.vis_alias.get(name, name) not in show, f)
        # FK arms: shoulder leads, elbow and wrist follow (overlap), eased with anticipation and settle
        for side, keys in arm_keys.items():
            self._key_arm_curve(side, keys)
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
        self._body_motion(end, states)                                # legs, walk, pelvis, waist lean
        if not self.directional:                                      # legacy rigs / look putar: squash
            self._turn_squash(states)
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
        if not self.hips:                                             # legacy sprite legs only (rigged legs:
            for a, b in self.c["walking"]:                            # the bob comes from the planted stance leg)
                B.noise(self.face, "location", 2, 0.025, 3, a, b)
        for f in self.c["pops"]:
            for ff, s in ((f - 1, 1.0), (f + 2, 1.04), (f + 7, 1.0)):
                self.face.scale = (s, s, s); self.face.keyframe_insert("scale", frame=max(1, ff))
        self.face.scale = (1, 1, 1)
        return self

    def _wrist_for(self, side, pose, ang):
        """wrist flex for a free hand in 'pose' (+ = toward the body), clamped to the cartoon range"""
        spec = self.meta.get("pose_hand", {}).get(pose) or ["relaxed", 8]
        lo, hi = self.meta.get("wrist_limit", [-75, 80])
        return side * max(lo, min(hi, float(spec[1])))

    def _key_arm_curve(self, side, keys):
        """Key shoulder/elbow/wrist from pose changes [(frame, [shoulder, elbow, wrist])]:
        - duration grows with the size of the move (5-12 frames), never longer than the time to the next pose
        - large moves: small anticipation away from the target, then overshoot and settle (follow-through)
        - overlap: elbow starts 1 frame after the shoulder, wrist 2 frames after and overshoots the most
        - Bezier (auto-clamped) easing; holds stay still (no idle jitter)."""
        segs, dense = [], set()
        brk_set = set(getattr(self, "arm_breaks", ()))
        for k_ in sorted(keys, key=lambda k: k[0]):
            f, v = max(1, k_[0]), k_[1]
            if len(k_) > 2 and k_[2]:
                dense.add(f)
            if segs and f == segs[-1][0]:
                segs[-1] = (f, v); continue
            # a key ON a mirror-flip frame is never dropped as a duplicate: without it the channel step at the flip
            # jumped to the NEXT different pose (a gesture 70 frames later; preflight limb_discontinuity Omar f82)
            if segs and all(abs(a - b) < 0.05 for a, b in zip(v, segs[-1][1])) and f not in dense and f not in brk_set:
                continue
            segs.append((f, v))
        if not segs:
            return
        chans = ((self.arms[side], 0, 0.05, 0), (self.elbows[side], 1, 0.09, 1), (self.wrists[side], 2, 0.16, 2))
        # canvas side s draws the OTHER physical arm after a mirror sign flip (self.arm_breaks, set by _turn_squash):
        # the channel must STEP there (both arms keep their own poses), never ease from one arm's pose to the other's
        # (that eased a fake swing across the body: review f232-236).
        brk = sorted(getattr(self, "arm_breaks", ()))
        steps = set()
        for obj, k, ovs, delay in chans:
            pts = [(segs[0][0], segs[0][1][k])]
            for i in range(1, len(segs)):
                f, v = segs[i]
                prev, tgt = segs[i - 1][1][k], v[k]
                fb = next((b for b in brk if segs[i - 1][0] < b <= f), None)
                if fb is not None:                                         # hold, then step at the flip frame
                    pts.append((fb - 1, prev)); pts.append((fb, tgt)); steps.add((obj.name, fb - 1))
                    if f > fb:
                        pts.append((f, tgt))
                    continue
                if f in dense and segs[i - 1][0] in dense:                 # continuous cycle (walk): key as is
                    pts.append((f + delay, tgt)); continue
                size = max(abs(v[j] - segs[i - 1][1][j]) for j in range(3))
                T = int(min(16, max(7, 5 + size / 9)))                     # large swings (150 deg) get 16 frames
                # time available = until the next key that CHANGES this channel: a state change that keeps the same
                # target (eyes, mouth, look) used to cut a 90 deg point to 2-3 frames (review: Sam f105 -> f108)
                # (a re-aim within RE_AIM deg -- pointing while the shoulder slides through a turn -- is not a new move)
                nxt = next((g for g, w in segs[i + 1:] if abs(w[k] - tgt) > (self.RE_AIM if size > 30 else 0.5)), None)
                span = (nxt - f) if nxt is not None else 10 ** 6
                T = max(2, min(T, span - delay - 1))
                f0 = f + delay
                dv = tgt - prev
                pts.append((f0, prev))
                if size > 30 and T >= 8 and abs(dv) > 3:
                    pts.append((f0 + round(T * 0.15), prev - 0.07 * dv))       # anticipation (short: keeps the main travel long)
                if abs(dv) > 4 and T >= 6:
                    pts.append((f0 + round(T * 0.8), tgt + ovs * dv))          # overshoot (late: <= ~20 deg/frame on 150 deg)
                pts.append((f0 + T, tgt))
            fc_last = None
            for f, val in pts:
                if fc_last is not None and f <= fc_last:
                    continue
                obj.rotation_euler = (0, math.radians(val), 0)
                obj.keyframe_insert("rotation_euler", index=1, frame=f)
                fc_last = f
            fc = B.fc(obj, "rotation_euler", 1)
            if fc is not None:
                for kp in fc.keyframe_points:
                    kp.interpolation = "CONSTANT" if (obj.name, round(kp.co.x)) in steps else "BEZIER"
                    kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
                fc.update()

    RE_AIM = 6.0                                          # deg: smaller follow-up changes do not shorten a large move

    def _point_at(self, f, st, sfx, fs):
        """'point' act -> (canvas arm side, [shoulder, elbow]) aimed at the target ('ke': [x, y, z]) or a screen
        direction ('dir' +1 = screen right). The arm on the target's side of the screen points; the arm rises/drops
        with the target height; the elbow keeps a slight bend."""
        acts = [a for a in self.c.get("rig_acts", []) if a["type"] == "point" and a["f0"] <= f < a.get("f1", 10 ** 9)]
        if not acts or st.get("hidden") or st.get("view") == "back":
            return None
        a, m = acts[-1], st.get("mirror", 1)
        px, py = self._xy(f); cx, cy = self._cam_xy(f)
        ax, ay = px - cx, py - cy
        n = math.hypot(ax, ay) or 1.0
        X = (ay / n, -ax / n)                                         # screen-right direction at the character
        u = self.u
        if a.get("ke"):
            tx, ty, tz = a["ke"]
            lx = (tx - px) * X[0] + (ty - py) * X[1]
            pz = _eval(self.root, "location", 2, f, self.root.location.z)
            sz = pz + self.base_z + (self.H - self.shoulder_for(st, 1)[1]) * u
            dz = tz - sz
        else:
            lx, dz = float(a.get("dir", 1)), 0.25
        side = 1 if lx * m >= 0 else -1
        if self.directional and a.get("ke") and getattr(self, "_head_cache", None):
            # camera-aware rigs: the PHYSICAL arm on the target's side of the BODY points, chosen once per act, so a
            # moving camera (orbit, mirror flip mid-gesture) never hands the gesture to the other arm. Physical +1 =
            # canvas +1 at mirror +1 = the character's own left.
            key = (a["f0"], tuple(a["ke"]))
            cache = self.__dict__.setdefault("_point_phys", {})
            ps = cache.get(key)
            if ps is None:
                H = self._head_cache[1]
                g = min(max(a["f0"], 1), max(H))
                h = H.get(g)
                if h is None:
                    ps = side * m
                else:
                    qx, qy = self._xy(g)
                    lb = (tx - qx) * -math.sin(math.radians(h)) + (ty - qy) * math.cos(math.radians(h))
                    ps = 1 if lb >= 0 else -1
                cache[key] = ps
            side = ps * (1 if m >= 0 else -1)
        S = self.shoulder_for(st, side)
        e = max(-0.55, min(0.7, math.atan2(dz, max(0.35, abs(lx)))))
        E, Hd = self.meta["elbow"], self.meta["hand"]
        Lf = math.hypot(E[0], E[1]) + math.hypot(Hd[0] - E[0], Hd[1] - E[1])
        L = Lf * 0.95
        if a.get("ke"):                                   # never INTO the pointed-at object (review: hand on the
            d_px = math.hypot(lx, dz) / u                 # plant f95-99): the hand stops POINT_CLEAR short of it
            L = max(0.55 * Lf, min(L, d_px - self.POINT_CLEAR / u))
        tgt = (S[0] + side * math.cos(e) * L, S[1] - math.sin(e) * L)
        return side, _ik(self.meta, side, tgt, S, up=True)

    POINT_CLEAR = 0.12                                    # m: pointing hand stops this far from its target
    POINT_SETTLE = 16                                     # frames after a point act while the arm still eases down

    WALK_P = 26                                                       # frames per walk cycle (2 steps)
    ARM_SWING, ARM_SWING_DEPTH = 22.0, 9.0                            # walk arm swing amplitude (deg)
    WALK_DROP = 0.012                                                 # pelvis drop below reach while walking (x Lt)
    STANCE = 0.6                                                      # stance share of the cycle per foot

    def _leg_dims(self):
        lg = self.meta["legs"]
        L1 = lg["1"]["knee"][1] - lg["1"]["hip"][1]
        L2 = lg["1"]["ankle"][1] - lg["1"]["knee"][1]
        return L1, L2

    def _walk_at(self, f):
        """procedural walk at frame f -> feet as (card x, height on the card) in canvas px: world-planted stance feet
        and world-space swing arcs projected through the camera onto the card (see the body); the lift eases in over 6
        frames. None if not walking. Front/back-on walks get a depth stride (legs shorten to the foot height)."""
        if not self.hips:
            return None
        wr = next(((a, b) for a, b in self.c.get("walking", []) if a <= f < b), None)
        if not wr:
            return self._settle_at(f)
        st = self._state_at(f)
        if st.get("hidden") or st.get("view") == "back" or st.get("legs") == "sit":
            return None
        a, b = wr
        r = max(0.0, min(1.0, (f - a + 1) / 6, (b - f) / 6))
        ramp = r * r * (3 - 2 * r)
        m, u = st.get("mirror", 1), self.u
        (x0, y0), (x1, y1) = self._xy(max(1, f - 1)), self._xy(f + 1)
        px, py = self._xy(f); cx, cy = self._cam_xy(f)
        ax, ay = px - cx, py - cy
        n = math.hypot(ax, ay) or 1.0
        v = (((x1 - x0) / 2) * (ay / n) + ((y1 - y0) / 2) * (-ax / n)) / u * m   # canvas px / frame (+ right)
        L1, L2 = self._leg_dims()
        Lt = L1 + L2
        P = self._walk_period(a, b, Lt)
        p = ((f - a) / P) % 1.0
        # side-on vs front-on (drawing style, arm swing) is decided by the walk's CRUISE speed
        fm = (a + b) // 2
        (xm0, ym0), (xm1, ym1) = self._xy(fm - 1), self._xy(fm + 1)
        vm = (((xm1 - xm0) / 2) * (ay / n) + ((ym1 - ym0) / 2) * (-ax / n)) / u
        lateral = min(abs(vm) * self.STANCE * P, 0.75 * Lt) > 0.12 * Lt and st.get("view") == "q"
        # WORLD-PLANTED FEET (2026-11-29): a stance foot is a fixed ground point (set at touchdown, half a stride ahead
        # of the root along its real eased velocity); the swing foot eases from the lift-off point to the next
        # touchdown point. Each frame the world foot is projected through the camera ray onto the card plane ->
        # (card x, height on the card). Screen slide of a planted foot is zero by construction in EVERY view (front-on
        # walks get a depth stride: the back foot sits higher on the card), camera moves included. Before, feet lived
        # in card space: front-on walks drew no stride (feet rode with the body) and stride changes slid the stance foot.
        half_max = 0.375 * Lt * u

        def rootw(g):
            g = max(a, min(b, g))
            x_, y_ = self._xy(g)
            return Vector((x_, y_, _eval(self.root, "location", 2, g, self.root.location.z)))

        def card_x(g):                                   # card +x in world at frame g (incl. the mirror sign)
            R_ = rootw(g); cxg, cyg = self._cam_xy(g)
            ax_, ay_ = R_.x - cxg, R_.y - cyg
            nn_ = math.hypot(ax_, ay_) or 1.0
            return Vector((ay_ / nn_, -ax_ / nn_, 0.0)) * (1 if self._state_at(g).get("mirror", 1) >= 0 else -1)

        msign = lambda g: 1 if self._state_at(g).get("mirror", 1) >= 0 else -1          # noqa: E731
        phys = self.directional                          # legs / phases by PHYSICAL leg (survive a mirror flip)

        def hip_off(g, sd):                              # this leg's hip offset in world at frame g
            return card_x(g) * self._hip_x(sd * msign(g) if phys else sd, g)

        def plant(g, sd):
            """touchdown point of side sd's step landing at frame g: half a stride ahead of the root plus this leg's hip
            offset. A step whose stance would outlast the walk is the LAST step: it lands under the stop point at
            the standing hip spacing (the stance pose then needs no slide or fade). Directional rigs: sd is the
            PHYSICAL leg (canvas side x mirror sign), so a mirror flip on the front drawing keeps every foot."""
            if g + self.STANCE * P >= b - 1:
                return rootw(b) + card_x(b) * self._hip_x(sd * msign(b) if phys else sd, b + 3)
            g = max(a, min(b, g))
            dv = rootw(g + 1) - rootw(g - 1)
            dv.z = 0.0
            sp = dv.length / 2
            half = min(sp * self.STANCE * P / 2, half_max)
            return (rootw(g) + (dv.normalized() * half if dv.length > 1e-6 else Vector((0, 0, 0)))
                    + hip_off(g, sd))

        feet, qd = {}, {}
        for sd in (-1, 1):
            ps = sd * msign(f) if phys else sd           # physical leg drawn by canvas leg sd at this frame
            q = (p + (0.0 if ps == -1 else 0.5)) % 1.0
            qd[sd] = q
            if q < self.STANCE:
                W_ = plant(f - round(q * P), ps)
                lift = 0.0
            else:
                t = (q - self.STANCE) / (1 - self.STANCE)
                flo = f - round((q - self.STANCE) * P)
                P0 = plant(flo - round(self.STANCE * P), ps)
                P1 = plant(flo + round((1 - self.STANCE) * P), ps)
                W_ = P0.lerp(P1, t * t * (3 - 2 * t))
                lift = math.sin(math.pi * t) * (0.15 if lateral else 0.12) * Lt * ramp
            W_.z = rootw(f).z
            # declared floor point for QC (the plant point already holds the hip offset)
            self.__dict__.setdefault("foot_state", {}).setdefault(f, {})[sd] = [1 if q < self.STANCE else 0,
                                                                                round(W_.x, 4), round(W_.y, 4)]
            x, yup = self._card_point(W_, f)
            x -= self._hip_x(sd, f) / u * abs(m)          # IK target relative to THIS leg's hip (the leg hangs there)
            feet[sd] = (x, lift + yup)
        stride = abs(feet[-1][0] - feet[1][0]) if lateral else 0.0
        return {"feet": feet, "stride": stride, "lateral": lateral, "fwd": 1 if v >= 0 else -1, "ramp": ramp,
                "p": p, "q": qd, "Lt": Lt}

    SETTLE = 12                        # frames after a walk: each foot steps from its last plant to the standing pose

    def _settle_at(self, f):
        """Settle step after a walk (2026-11-29): the walk ends with the feet where the last strides put them; the
        standing pose wants them at the hip spacing of the CURRENT view (which may be mid-turn). Instead of snapping
        (a 3-4 cm one-frame slide, preflight Sam f77), each foot that is > 1 cm from its standing point lifts and steps
        there: the larger move over frames 0-8, the other over 4-12, in the walk's own leg mode (side-on IK or
        front-on depth stride; switching mode mid-step popped the knee, preflight Omar f259). Feet are world points projected onto the card
        (same model as the walk), so a camera move never slides them. None outside a settle window."""
        wk = sorted(self.c.get("walking", []))
        end_w = next((b for a, b in wk if b <= f < b + self.SETTLE and not any(a2 <= f < b2 + 1 for a2, b2 in wk if a2 > b - 1 and a2 <= f)), None)
        if end_w is None or not self.hips:
            return None
        st = self._state_at(f)
        if st.get("hidden") or st.get("view") == "back" or st.get("legs") == "sit" or any(
                a["type"] == "sit" and a["f0"] - self.SIT_DOWN <= f for a in self._sit_acts() if a["f0"] >= end_w):
            return None
        fs = getattr(self, "foot_state", {}).get(end_w - 1)
        if fs is None:
            self._walk_at(end_w - 1)
            fs = self.foot_state.get(end_w - 1)
        if not fs:
            return None
        u, m = self.u, st.get("mirror", 1)
        L1, L2 = self._leg_dims()
        Lt = L1 + L2
        x_, y_ = self._xy(f)
        R = Vector((x_, y_, _eval(self.root, "location", 2, f, self.root.location.z)))
        cxg, cyg = self._cam_xy(f)
        nn_ = math.hypot(R.x - cxg, R.y - cyg) or 1.0
        cx_ = Vector(((R.y - cyg) / nn_, -(R.x - cxg) / nn_, 0.0)) * (1 if m >= 0 else -1)
        tgt = {sd: R + cx_ * self._hip_x(sd, end_w + self.SETTLE) for sd in (-1, 1)}
        mf = (1 if m >= 0 else -1) * (1 if self._state_at(end_w - 1).get("mirror", 1) >= 0 else -1)
        start = {sd: Vector((fs[sd * mf][1], fs[sd * mf][2], R.z)) for sd in (-1, 1)}   # same physical foot
        dist = {sd: (tgt[sd] - start[sd]).xy.length for sd in (-1, 1)}
        first = max((-1, 1), key=lambda sd: dist[sd])
        k = f - end_w
        feet = {}
        for sd in (-1, 1):
            a0 = 0 if sd == first else 4
            t = max(0.0, min(1.0, (k - a0) / 8.0))
            e = t * t * (3 - 2 * t)
            moving = dist[sd] > 0.01 and 0.0 < t < 1.0
            W_ = start[sd].lerp(tgt[sd], e) if dist[sd] > 0.01 else tgt[sd]
            W_.z = R.z
            lift = math.sin(math.pi * t) * 0.05 * Lt if dist[sd] > 0.01 else 0.0
            self.__dict__.setdefault("foot_state", {}).setdefault(f, {})[sd] = [0 if moving else 1, round(W_.x, 4), round(W_.y, 4)]
            x, yup = self._card_point(W_, f)
            x -= self._hip_x(sd, f) / u * abs(m)
            feet[sd] = (x, lift + yup)
        lw = self._walk_at(end_w - 1)
        lateral = bool(lw and lw["lateral"])
        return {"feet": feet, "stride": abs(feet[-1][0] - feet[1][0]) if lateral else 0.0, "lateral": lateral,
                "fwd": 1 if m >= 0 else -1, "ramp": 0.0, "p": 0.0, "q": {-1: 0.0, 1: 0.0}, "Lt": Lt, "settle": True}

    SIT_DOWN, STAND_UP, SIT_LEAN, SIT_FEET, SIT_FLEX = 12, 18, 13.0, 0.22, 0.16
    SIT_UNLOCK = 0.7                   # sit/stand: above this fraction of standing the leg eases to straight by angle
    Q_HIP = 0.3                                                        # 3/4-view hip spacing (fraction of front)

    def _sit_transition(self, f, f0, f1, st, sit_d, L1, L2, pel_z, hip, knee, ank, hsc):
        """Coordinated sit-down (f0 - SIT_DOWN .. f0) and stand-up (f1 .. f1 + STAND_UP) on the rigged legs; returns the
        waist lean (deg, + = forward in the 3/4 drawing). Stand-up: anticipation lean while still seated, weight shifts
        forward over the feet (feet pulled in under the knees), then the pelvis rises on an eased arc while the lean
        unwinds to upright. Side (3/4) view: two-bone leg IK with the feet planted and the knees forward; front view:
        the legs shorten with the knees bowing slightly outward (a forward knee cannot be drawn in the front plane).
        Sit-down is the mirror image."""
        u, Lt = self.u, L1 + L2
        sm = lambda x: (lambda c: c * c * (3 - 2 * c))(max(0.0, min(1.0, x)))   # noqa: E731
        lateral = st.get("view") == "q" and not st.get("hidden")
        lean = 0.0
        if f0 + 2 < f1 - 6 <= f < f1:                                        # anticipation (seated)
            lean += self.SIT_LEAN * 0.6 * sm((f - (f1 - 6)) / 6)
        if f0 + 1 < f0 + 6 < f1 and f0 <= f < f0 + 6:                         # settle after landing
            lean += self.SIT_LEAN * 0.6 * (1 - sm((f - f0) / 6))
        spans = [(f0 - self.SIT_DOWN, f0, False), (f1, f1 + self.STAND_UP, True)]
        if self.curve_limbs:                     # curve limbs: the seated legs ARE the rig legs (held sv = 0 pose), so
            spans.append((f0, f1, None))         # sit-down, seated and stand-up are one continuous leg (no sprite swap)
        for a_, b_, up in spans:
            if not a_ <= f < b_:
                continue
            if up is None:                       # seated hold: the body is already lowered by the seat drop (face z)
                sv, dd, flex = 0.0, sit_d, 0.0
            else:
                t = (f - a_) / (b_ - a_)
                sv = t if up else 1.0 - t                                     # 0 = seated, 1 = standing
                rise = sm((sv - 0.18) / 0.82)                                 # weight shift first, then the rise
                dd = sit_d * (1.0 - rise)
                # knee flex: the body dips into bent knees and pushes up (stand) / lowers onto them (sit), feet planted.
                # Short cartoon legs barely clear the seat when straight, so the flex is what makes the knees read.
                flex = self.SIT_FLEX * math.sin(math.pi * sv) * Lt
                pel_z[f] += -dd - flex * u
                lean += self.SIT_LEAN * ((0.6 + 0.4 * math.sin(math.pi / 2 * sv / 0.3)) if sv < 0.3 else 1 - sm((sv - 0.3) / 0.7))
            if st.get("hidden") or st.get("view") == "back":
                continue
            wv = self.side_weight(f, st)                                      # 0 front .. 1 side-on (continuous)
            for sd in (-1, 1):
                fr_vals = None
                if wv < 1.0:                                                  # front: shorten + slight outward bow
                    hs_f = min(hsc[sd][f], max(0.35, (Lt * u - dd - flex * u) / (Lt * u)))
                    bow = 16.0 * dd / max(1e-6, sit_d) + 40.0 * flex / Lt
                    fr_vals = (-sd * bow, sd * 2 * bow, -sd * bow, hs_f)
                if wv <= 0.0:
                    hip[sd][f], knee[sd][f], ank[sd][f], hsc[sd][f] = fr_vals
                    continue
                if True:                                                      # side-on: planted feet, knees forward
                    # first frame matches the seated 3/4 drawing (thigh level, shin down, feet a thigh-length forward);
                    # the feet then tuck in under the knees over the first 30 % before the weight comes over them
                    ty0 = Lt - sit_d / u
                    tx_seat = L1 + math.sqrt(max(0.0, L2 * L2 - ty0 * ty0))
                    tx = (self.SIT_FEET * Lt * (1 - sm(sv / 0.6)) + 0.06 * Lt
                          + (tx_seat - (self.SIT_FEET + 0.06) * Lt) * (1 - sm(sv / 0.3)))
                    if up:
                        # the hips glide forward over the feet while rising (plan RISE glide): the planted feet move
                        # back in the drawing exactly by the root's screen travel; any remaining distance to "feet
                        # under the hips" is a short tuck in the first 30 % (feet pulled in, a real-world foot move)
                        adv_end = max(0.0, self._lateral_px(a_, b_))
                        adv = max(0.0, self._lateral_px(a_, f))
                        tuck = max(0.0, tx_seat - 0.06 * Lt - adv_end)
                        tx = max(0.06 * Lt, tx_seat - adv - tuck * sm(sv / 0.3))
                    ty = Lt - dd / u - flex
                    # the seated drawing stretches the shins to the seat height: when the planted foot is out of reach the
                    # leg lengthens the same way (hsc, ankle counter-scaled) and keeps a slight knee bend instead of
                    # locking straight and snapping into a bend once the target comes within reach
                    sl = 1.0 + max(0.0, math.hypot(tx, ty) / (0.96 * Lt) - 1.0) * (1 - sm(sv / 0.3))   # tuck phase only
                    l1, l2 = L1 * sl, L2 * sl
                    d = max(1e-3, min(math.hypot(tx, ty), l1 + l2 - 1e-3))
                    base = math.atan2(ty, tx)
                    ca = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)))
                    cands = [(base + sg * math.acos(ca)) for sg in (1, -1)]
                    a1 = max(cands, key=lambda a: math.cos(a))                # knee toward the facing (+x)
                    kx, ky = l1 * math.cos(a1), l1 * math.sin(a1)
                    h = self._rot_from_down(kx, ky)
                    k = self._rot_from_down(tx - kx, ty - ky) - h
                    # near full extension the IK knee angle collapses (~ sqrt of the remaining reach): the last ~26 deg
                    # unwound in one frame (knee pop at the end of the rise / start of the sit). Above SIT_UNLOCK the
                    # thigh and knee angles ease to straight instead (the foot lifts < 1 cm meanwhile).
                    if sv > self.SIT_UNLOCK:
                        e_ = 1.0 - sm((sv - self.SIT_UNLOCK) / (1.0 - self.SIT_UNLOCK))
                        h, k = h * e_, k * e_
                    lat_vals = (h, k, -(h + k), sl)
                    if fr_vals is None:
                        hip[sd][f], knee[sd][f], ank[sd][f], hsc[sd][f] = lat_vals
                    else:                                                     # blend through a turn (directional)
                        hip[sd][f], knee[sd][f], ank[sd][f], hsc[sd][f] = (fv_ + (lv_ - fv_) * wv for fv_, lv_ in zip(fr_vals, lat_vals))
        if self.directional:
            return lean * self.side_weight(f, st)
        return lean if lateral else 0.0

    @staticmethod
    def _rot_from_down(dx, dy):
        """Blender Y rotation (deg, + = clockwise on screen) turning a hanging (0, +1) canvas segment to (dx, dy)"""
        return math.degrees(math.atan2(-dx, dy))

    def _body_motion(self, end, states):
        """Per-frame keys for the rigged legs, pelvis and waist:
          walk: two-bone leg IK to the planted / swinging foot; pelvis height from the stance leg (natural bob, feet
                stay on the ground); forward lean + counter-sway of the upper body
          sit:  the body lowers over 8 frames before the seated sprites take over (legs fold), rises after standing
          lean: the upper body leans toward a pointing target and the gesturing hand, forward when angry (3/4)
        Shoes stay level (ankle counter-rotates)."""
        if not self.hips:
            return
        u = self.u
        L1, L2 = self._leg_dims()
        Lt = L1 + L2
        F = range(1, end + 1)
        hip = {sd: {} for sd in (-1, 1)}; knee = {sd: {} for sd in (-1, 1)}; ank = {sd: {} for sd in (-1, 1)}
        hsc = {sd: {} for sd in (-1, 1)}
        pel_z, pel_x, lean = {}, {}, {}
        sit_d = getattr(self, "seat_drop", self.meta["sit_drop"] * u)
        sits = [(a["f0"], a.get("f1", end + 1)) for a in self.c.get("rig_acts", []) if a["type"] == "sit"]
        D = 8
        # pelvis drop while walking: the hip must come down until every STANCE foot is in reach. Taking the per-frame
        # requirement directly jumped at each touchdown (a new front foot enters stance) -> both knees popped every
        # half cycle (preflight limb_pop, 2026-11-29). Smoothed = average over +-2 frames of the max over +-2 frames:
        # still >= the requirement on every frame (reach kept), but continuous.
        self.foot_state = {}                                     # (re)filled by _walk_at below
        req = {}
        for f in F:
            w = self._walk_at(f)
            if w:
                r_ = 0.0
                for sd in (-1, 1):                                   # BOTH feet: a swing foot about to strike is
                    x, lift = w["feet"][sd]                          # out ahead with little lift; leaving it out
                    r_ = max(r_, Lt - lift - math.sqrt(max(1.0, Lt * Lt - x * x)))   # clamped the knee straight (pop)
                req[f] = r_ + self.WALK_DROP * Lt * w["ramp"]
        # 2026-11-29 (review: crouched walk, stance knee median 43 deg): two repairs failed and were reverted -- a +-1
        # window and a 0.6 % margin both brought the heel-strike knee pops back (limb_pop Sam f10/29/48/67) for 2 deg
        # less flex. The crouch is reported (KNOWN_LIMITATIONS); a fix needs a different stride / bob model.
        wmax = {f: max(req.get(g, 0.0) for g in range(f - 2, f + 3)) for f in req}
        drop_s = {f: sum(wmax.get(g, req[f]) for g in range(f - 2, f + 3)) / 5.0 for f in req}
        for f in F:
            st = self._state_at(f)
            for sd in (-1, 1):
                hip[sd][f] = knee[sd][f] = ank[sd][f] = 0.0; hsc[sd][f] = 1.0
            pel_z[f] = pel_x[f] = 0.0
            lz = 0.0
            w = self._walk_at(f)
            if w:
                drop = max(drop_s.get(f, 0.0), req.get(f, 0.0))          # smoothed (see above), never below reach
                for sd in (-1, 1):
                    x, lift = w["feet"][sd]
                    if w["lateral"]:
                        tx, ty = x, Lt - drop - lift                     # foot relative to the hip (canvas)
                        d = max(1e-3, min(math.hypot(tx, ty), L1 + L2 - 1e-3))
                        base = math.atan2(ty, tx)
                        ca = max(-1.0, min(1.0, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)))
                        best = None
                        for sg in (1, -1):                               # knee toward the walking direction
                            a1 = base + sg * math.acos(ca)
                            kx, ky = L1 * math.cos(a1), L1 * math.sin(a1)
                            sc = kx * w["fwd"]
                            if best is None or sc > best[0]:
                                best = (sc, kx, ky)
                        _, kx, ky = best
                        h = self._rot_from_down(kx, ky)
                        k = self._rot_from_down(tx - kx, ty - ky) - h
                        hip[sd][f], knee[sd][f], ank[sd][f] = h, k, -(h + k)
                    else:                                                # toward / away from camera: the leg shortens
                        ty = Lt - drop - lift                            # to the foot's height on the card (depth stride
                        hsc[sd][f] = max(0.6, math.hypot(x, ty) / Lt)    # + lift) and leans to its x (world-planted)
                        h = max(-20.0, min(20.0, self._rot_from_down(x, ty)))
                        hip[sd][f], knee[sd][f], ank[sd][f] = h, 0.0, -h
                pel_z[f] = -drop * u
                if w["lateral"]:
                    lz += 2.5 * w["fwd"] * w["ramp"]
                else:
                    sway = math.sin(2 * math.pi * w["p"]) * w["ramp"]
                    pel_x[f] = 0.012 * Lt * sway * u
                    lz += -1.2 * sway
            for f0, f1 in sits:                                          # sit down before f0 / stand up after f1
                lz += self._sit_transition(f, f0, f1, st, sit_d, L1, L2, pel_z, hip, knee, ank, hsc)
            if not st.get("hidden") and st.get("view") != "back":
                sfx, fs = self.layer_sfx(st)
                pt = self._point_at(f, st, sfx, fs)
                if pt:
                    lz += 3.0 * pt[0]                                    # lean into the point
                for hs in (-1, 1):
                    if st.get("gestur_" + str(hs)):
                        lz += 1.2 * hs * st.get("mirror", 1)             # weight toward the gesturing hand
                if st.get("brows") == "angry" and st.get("view") == "q":
                    lz += 2.0                                            # angry: forward into the facing direction
            lean[f] = lz
        # smooth the lean (eased transitions, no snapping) and write dense keys
        fr = list(F)
        ls = {}
        for i, f in enumerate(fr):
            win = [lean[g] for g in fr[max(0, i - 4):i + 5]]
            ls[f] = sum(win) / len(win)
        zw = (self.H - self.meta["legs"]["1"]["hip"][1]) * u               # waist pivot height (hip line)

        def dense(obj, path, idx, vals, conv=lambda v: v):
            obj.keyframe_insert(path, index=idx, frame=1)
            fc = B.fc(obj, path, idx)
            fc.keyframe_points.clear()
            fc.keyframe_points.add(len(fr))
            co = []
            for f in fr:
                co += [f, conv(vals[f])]
            fc.keyframe_points.foreach_set("co", co)
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
            fc.update()

        rad = math.radians
        for sd in (-1, 1):
            dense(self.hips[sd], "rotation_euler", 1, hip[sd], rad)
            dense(self.knees[sd], "rotation_euler", 1, knee[sd], rad)
            dense(self.ankles[sd], "rotation_euler", 1, ank[sd], rad)
            dense(self.hips[sd], "scale", 2, hsc[sd])
            dense(self.ankles[sd], "scale", 2, {f: 1.0 / hsc[sd][f] for f in fr})
        dense(self.pelvis, "location", 2, pel_z)
        dense(self.pelvis, "location", 0, pel_x)
        dense(self.waist, "rotation_euler", 1, ls, rad)
        dense(self.waist, "location", 0, {f: -zw * math.sin(rad(ls[f])) for f in fr})
        dense(self.waist, "location", 2, {f: zw * (1 - math.cos(rad(ls[f]))) for f in fr})
        # 3/4 view: far leg behind the near leg, and the hips drawn close together (seen from the side the two hip
        # joints nearly overlap; at the front-view spacing the striding legs cross low and read as a scissor)
        # While WALKING in 3/4 the two hips share one pivot (inverted-V stride: two pivots any distance apart cross
        # into an X mid-stride); the spacing ramps over ~7 frames at walk start/stop so the legs never pop.
        cur = False
        sts = dict(states)
        for f in fr:
            if f in sts:
                cur = sts[f].get("view") == "q" and not sts[f].get("hidden")
                self._key_const(self.hips[1], "location", 1, f, DEPTH["kaki"] + (0.0012 if cur else 0.0))
        for sd in (-1, 1):
            dense(self.hips[sd], "location", 0, {f: self._hip_x(sd, f) for f in fr}, float)
        # declared foot state for QC (preflight): {frame: {side: [stance 0/1, world x, world y]}}
        if getattr(self, "orient", None):                             # {f: [heading, rel angle, class, drawing]}
            self.root["orient"] = json.dumps({str(k): v for k, v in self.orient.items()})
            self.root["orient_support"] = json.dumps(self.direction_support())
        self.root["walk_feet"] = json.dumps({str(f): {str(k): v for k, v in d.items()} for f, d in self.foot_state.items()})
        self.body_report = {"walk_frames": sum(1 for f in fr if (w_ := self._walk_at(f)) and not w_.get("settle")),
                            "lean_max_deg": round(max((abs(v) for v in ls.values()), default=0), 2)}

    def _mirror_flips(self, states):
        """frames where an in-shot turn flips the mirror sign (same conditions as _turn_squash)"""
        cuts = getattr(self, "cut_frames", set())
        out, prev = set(), None
        for f, st in states:
            cur = None if (st.get("hidden") or st.get("view") == "back") else (st.get("view"), st.get("mirror", 1))
            if prev and cur and cur != prev and f > 3 and not any(c in cuts for c in range(f - 2, f + 3)) \
                    and prev[1] * cur[1] < 0:
                out.add(f)
            prev = cur
        return out

    def _turn_squash(self, states):
        """turning on the spot within a shot: the sprite squashes through the profile (mirror flip) or eases through
        a front <-> 3/4 swap instead of popping. Camera cuts swap directly."""
        cuts = getattr(self, "cut_frames", set())
        prev = None
        for f, st in states:
            cur = None if (st.get("hidden") or st.get("view") == "back") else (st.get("view"), st.get("mirror", 1))
            if prev and cur and cur != prev and f > 3 and not any(c in cuts for c in range(f - 2, f + 3)):
                m0, m1 = prev[1], cur[1]
                # only a 3/4 -> 3/4 turn passes through the profile; the front drawing is symmetric, so 3/4 <-> front
                # (whose mirror sign may differ) eases like a same-side swap instead of thinning to an edge-on sliver
                # 2026-11-29: ANY change that flips the mirror sign (3/4 <-> 3/4 and 3/4 <-> front) squashes through 0.4
                # width over 5 frames with the drawing switch at the narrow point: a front <-> 3/4 switch at 0.9 width
                # with a sign flip was a one-frame pop (head, arms and legs all changed at once; review f147, f233).
                # 0.4 is a turn, not an edge-on sliver. Same-sign front <-> 3/4 changes keep the short 0.9 ease.
                flip = m0 * m1 < 0
                seq = ([(f - 2, 0.72 * m0), (f - 1, 0.4 * m0), (f, 0.4 * m1), (f + 1, 0.72 * m1), (f + 2, float(m1))]
                       if flip else [(f - 1, 0.9 * m0), (f, 0.9 * m1), (f + 1, float(m1))])
                if flip:
                    self.arm_breaks.add(f)
                for ff, val in seq:
                    self._key_const(self.mirror, "scale", 0, ff, val)
            prev = cur

    def _in_body_transition(self, f):
        """sit-down, stand-up (+ settle) and walk start/stop: the whole body is busy, so dialogue hand gestures wait
        (an open-palms gesture during a rise read as arms flapping for balance; review f234-240)"""
        for a in self._sit_acts():
            f0, f1 = a["f0"], a.get("f1")
            if f0 - self.SIT_DOWN <= f < f0 or (f1 and f1 - 6 <= f < f1 + self.STAND_UP + 8):
                return True
        return any(w0 - 2 <= f < w0 + self.WALK_EASE + 4 or w1 - self.WALK_EASE <= f < w1 + 2
                   for w0, w1 in self.c.get("walking", []))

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
        # rigged legs walk from the plan's walking ranges, whatever the expression variant's legs say (an expression
        # change during a walk kept legs 'stand' -> no arm swing at all, preflight arm_swing Omar f235)
        rig_walk = self.hips and any(a < f1 and f0 < b for a, b in self.c.get("walking", []))
        if (legs.startswith("walk") or rig_walk) and pose == "down":
            if self.hips:                                             # counter-swing to the same-side leg (dense)
                ks = []
                for f in range(f0, max(f0 + 1, f1)):
                    w = self._walk_at(f)
                    sw = 0.0
                    if w:
                        x, _ = w["feet"][side]
                        # side-on: counter-swing follows the same-side foot's card x over a FIXED half stride (the old
                        # x / (stride/2) ratio blew up and flipped sign at the passing pose: 32 deg/frame arm pops)
                        # amplitudes 2026-11-29 (review: arms barely swing): side-on 22 deg, toward / away 9 deg
                        sw = (self.ARM_SWING * max(-1.0, min(1.0, x / (0.375 * w["Lt"]))) if w["lateral"]
                              else self.ARM_SWING_DEPTH * side * w["ramp"] * math.sin(2 * math.pi * w["q"][side]))
                    ks.append((f, [T["down"][0] + sw, T["down"][1] + side * abs(sw) * 0.35], True))
                return ks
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
            knee = m.get("sit_knee_y") or 1060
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
                # (curve limbs: the seated legs are the rig's own legs, whose hip is already over the seat -> no shift)
                self._key_const(self.mirror, "location", 0, f,
                                36 * u * m if (view == "q" and f0 <= f < f1 and not self.curve_limbs) else 0.0)
            if abs(self.seat_scale_legs - 1) > 1e-3:                    # betis menyesuaikan tinggi dudukan
                # Phase 4.2-D: pivot regangan di garis LUTUT (kanvas y ~1050), bukan titik asal lapisan (dasar kanvas):
                # sebelumnya skala 2,2 (bangku 0,475 m) mengangkat kaki ke z 0,64-1,17 m -> tersembunyi di belakang badan
                Hc = self.meta["canvas"][1]
                z_knee = (Hc - (self.meta.get("sit_knee_y") or 1050)) * u
                for nm in ("kaki_sit", "lutut_sit_q"):
                    o = self.L.get(nm)
                    if o is not None:
                        self._key_const(o, "scale", 2, f0, self.seat_scale_legs)
                        self._key_const(o, "location", 2, f0, z_knee * (1 - self.seat_scale_legs))
            gap = half + STOOL_GAP
            self.seat_gap = gap
            # world seat anchors: the character is also presented in front of the seat while it stands inside the
            # seat footprint -- sitting down, standing up and stepping out -- and eases back once it is clear
            # (otherwise the chair's front rails and legs are drawn over the legs: the plane sits inside the chair)
            clear_r, rel = half + 0.12, None
            last_f = min(end, f1 + 120) if jk else min(f1, end + 1)
            for f in range(max(1, (1 if jk else f0) - 1), last_f + 1):
                sitting = f0 <= f < f1
                if jk and not sitting:
                    qx, qy = self._xy(f)
                    inside = math.hypot(qx - seat_xy.x, qy - seat_xy.y) < clear_r
                    sitting = inside and rel is None and (f < f0 or f >= f1)
                    if f >= f1 and not sitting and rel is None:
                        rel = (f, self.pres_k.get(f - 1, 1.0))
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
                # seen from behind, the body is BEYOND the seat (the cushion, apron and back occlude the hips and legs):
                # the plane goes just past the seat's far side (k > 1, screen-identical) instead of in front of it
                vk = [kf for kf in self.view_keys if kf <= f]
                back = bool(vk) and self.view_keys[max(vk)][0] == "back"
                k = ((1 + gap / dh) if back else max(0.5, 1 - gap / dh)) if (sitting and dh > gap * 1.5) else 1.0
                if rel and f >= rel[0]:                                    # clear of the seat: ease back over 8 frames
                    e_ = min(1.0, (f - rel[0] + 1) / 8)
                    k = rel[1] + (1.0 - rel[1]) * e_ * e_ * (3 - 2 * e_)
                self.pres_k[f] = k
                self.pres.location = ((cx - px) * (1 - k), (cy - py) * (1 - k), (cz - pz) * (1 - k))
                self.pres.scale = (k, k, k)
                self.pres.keyframe_insert("location", frame=f); self.pres.keyframe_insert("scale", frame=f)
                if rel and k >= 1.0 and f > rel[0] + 8:
                    break
            B.interp(self.pres, "LINEAR")
