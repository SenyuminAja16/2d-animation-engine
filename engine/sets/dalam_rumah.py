"""Lokasi 'dalam_rumah': ruangan dengan jendela (pemandangan luar ikut waktu & cuaca), pintu,
hiasan dinding, dan perabot sesuai 'isi': ruang_tamu | dapur | kamar | kosong.
Koordinat: lantai x=-4.2..4.2, y=-12..5 (dinding belakang di y=5, jendela di dinding itu), tinggi 3 m.
Kamera otomatis dibatasi di dalam ruangan."""
import math
import random

import bl_utils as B
import kit
from palette import to_rgb

W, YB, YF, H = 4.2, 5.0, -12.0, 3.0
WIN_X, WIN_W, WIN_Z0, WIN_Z1 = 1.4, 1.8, 0.9, 2.2

PRESETS = {
    "ruang_tamu": [{"jenis": "sofa", "posisi": [-3.6, 2.6], "arah": 180},
                   {"jenis": "meja", "posisi": [-2.3, 2.6], "ukuran": [1.0, 0.6]},
                   {"jenis": "kursi", "posisi": [-2.3, 1.3], "arah": 90},
                   {"jenis": "tv", "posisi": [3.85, 1.5]},
                   {"jenis": "karpet", "posisi": [-1.5, 2.2]},
                   {"jenis": "pot_tanaman", "posisi": [3.6, 4.4]},
                   {"jenis": "lemari", "posisi": [3.85, -1.5]}],
    "dapur": [{"jenis": "kompor", "posisi": [-3.85, 3.0]},
              {"jenis": "rak", "posisi": [-3.9, 0.8]},
              {"jenis": "kulkas", "posisi": [3.75, 4.3]},
              {"jenis": "galon", "posisi": [3.9, 2.9]},
              {"jenis": "meja", "posisi": [0.8, 1.5], "ukuran": [1.6, 0.9]},
              {"jenis": "kursi", "posisi": [1.5, 1.1], "arah": 0},
              {"jenis": "kursi", "posisi": [1.5, 1.9], "arah": 0}],
    "kamar": [{"jenis": "kasur", "posisi": [-3.4, 3.8]},
              {"jenis": "lemari", "posisi": [3.85, 3.6]},
              {"jenis": "meja", "posisi": [3.7, 0.5], "ukuran": [1.2, 0.6], "isi": False},
              {"jenis": "lampu_meja", "posisi": [3.75, 0.8]},
              {"jenis": "kursi", "posisi": [3.1, 0.5], "arah": 180},
              {"jenis": "karpet", "posisi": [-1.0, 1.5], "warna": "biru_tua"}],
    "kosong": [],
}


# Phase 4.2-C: art direction interior rumah Indonesia. Palet terarah per gaya (bisa ditimpa warna_* di story.yaml).
GAYA = {
    "hangat": {"dinding": (232, 220, 192), "dinding_bawah": (176, 132, 92), "lis": (120, 76, 42), "kusen": (112, 70, 38),
               "plafon": (242, 238, 228), "gorden": (150, 46, 48), "vitrase": (214, 206, 186), "aksen": (60, 96, 74),
               "keramik": (214, 206, 190)},
    "sejuk": {"dinding": (206, 222, 214), "dinding_bawah": (122, 150, 140), "lis": (236, 236, 228), "kusen": (236, 236, 228),
              "plafon": (244, 244, 240), "gorden": (60, 92, 140), "vitrase": (246, 246, 244), "aksen": (190, 120, 60),
              "keramik": (224, 222, 216)},
}
WAINSCOT = 0.95                     # tinggi pelapis dinding bawah (m)


def _c(cfg, key, pal):
    return B.srgb(to_rgb(cfg.get("warna_" + key), pal[key]))


def _roster(name, cx, z, w, y, sx, m, mdark):
    """lubang angin (roster beton berpola) di atas pintu / jendela — khas rumah Indonesia"""
    n = max(3, int(w / 0.2))
    B.box(name + "_bingkai", (cx, y, z), (w + 0.08, 0.16, 0.26), m)
    for k in range(n):
        x = cx - w / 2 + (k + 0.5) * w / n
        B.box(name + "_lubang", (x, y + sx * 0.06, z), (w / n * 0.62, 0.05, 0.16), mdark, bevel=0)


def _wall_decor(cfg, pal, M, env, info, rnd):
    y = YB - 0.03
    wood = B.mat("bingkai_jati", B.srgb((96, 60, 32)), 0.45)
    # foto keluarga (bingkai besar) di atas sofa + dua foto kecil
    for i, (hx, hz, hw, hh) in enumerate([(-3.35, 1.85, 0.9, 0.62), (-2.6, 2.15, 0.34, 0.44), (-2.6, 1.6, 0.34, 0.34)]):
        B.box("bingkai_foto", (hx, y, hz), (hw, 0.035, hh), wood)
        B.box("pasfoto", (hx, y - 0.02, hz), (hw - 0.1, 0.006, hh - 0.1), B.mat(f"foto_rumah{i}", kit.PASTEL[(i * 3 + 1) % 8], 0.55))
        for j in range(2 if i == 0 else 1):                                    # siluet orang di foto (kesan foto keluarga)
            B.ball("figur_foto", (hx - 0.12 + j * 0.24 if i == 0 else hx, y - 0.025, hz + 0.05), 0.07 if i == 0 else 0.06,
                   B.mat("figur_foto", (0.22, 0.17, 0.14), 0.6))
    # kalender dinding: kepala merah + kisi tanggal
    kx, kz = 0.05, 1.75
    B.box("kalender", (kx, y, kz), (0.42, 0.012, 0.6), B.mat("kertas_kalender", (0.96, 0.95, 0.92), 0.8))
    B.box("kalender_kepala", (kx, y - 0.008, kz + 0.2), (0.42, 0.006, 0.2), B.mat("kalender_merah", (0.72, 0.1, 0.1), 0.6))
    for r_ in range(4):
        for c_ in range(6):
            B.box("tanggal", (kx - 0.17 + c_ * 0.068, y - 0.008, kz + 0.04 - r_ * 0.07), (0.04, 0.004, 0.035),
                  B.mat("tinta_kalender", (0.75, 0.12, 0.1) if c_ == 0 else (0.18, 0.18, 0.2), 0.7), bevel=0)
    # saklar & stop kontak dekat pintu
    plate = B.mat("saklar", (0.93, 0.92, 0.88), 0.35)
    B.box("saklar", (-1.45, y, 1.3), (0.08, 0.015, 0.12), plate)
    B.box("stop_kontak", (-1.45, y, 0.35), (0.08, 0.015, 0.08), plate)
    B.box("kabel_saklar", (-1.45, y + 0.005, 2.2), (0.012, 0.01, 1.7), plate, bevel=0)


def _ceiling_fan(z, M):
    root = B.empty("kipas_plafon", (0.0, 1.2, z))
    P = dict(parent=root)
    B.cyl("batang_kipas", (0, 0, -0.18), 0.015, 0.36, M.chrome, **P)
    B.cyl("motor_kipas", (0, 0, -0.4), 0.11, 0.12, B.mat("kipas_putih", (0.92, 0.92, 0.9), 0.35), verts=20, **P)
    blade = B.mat("baling_kayu", B.srgb((120, 82, 50)), 0.5)
    for k in range(3):
        a = k * 2 * math.pi / 3
        B.box("baling", (math.cos(a) * 0.42, math.sin(a) * 0.42, -0.42), (0.6, 0.13, 0.012), blade,
              rot=(0, math.radians(6), a), **P)
    root.rotation_euler.z = 0.3
    return root


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 7))
    info = {"lamps": [], "steam": [], "bulbs": []}
    pal = GAYA.get(cfg.get("gaya_rumah", "hangat"), GAYA["hangat"])
    wall_c = B.srgb(to_rgb(cfg.get("warna_dinding"), pal["dinding"]))
    wall = kit.wall_mat("dinding_rumah", wall_c, grime=0.12, pbr=None)
    low_c = _c(cfg, "dinding_bawah", pal)
    wall_low = kit.wall_mat("dinding_bawah_rumah", low_c, grime=0.25, pbr=None)
    lis = B.mat("lis_dinding", _c(cfg, "lis", pal), 0.45)
    kusen = B.mat("kusen_jati", _c(cfg, "kusen", pal), 0.45)
    lantai = cfg.get("lantai", "keramik")
    if lantai == "kayu":
        floor = kit.ground_mat("lantai_kayu", (0.45, 0.28, 0.15), 0.0, var=0.1, bump=0.02, pattern="kayu")
    else:
        floor = kit.ground_mat("lantai_keramik", tuple(c / 255 for c in pal["keramik"]), 0.0, var=0.05, bump=0.01, pattern="keramik")
    for m in (floor,):
        m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.22
    cy = (YB + YF) / 2
    B.box("lantai", (0, cy, -0.05), (2 * W + 0.4, YB - YF, 0.1), floor)
    plaf = B.mat("plafon_gipsum", _c(cfg, "plafon", pal), 0.9)
    B.box("plafon", (0, cy, H + 0.05), (2 * W + 0.4, YB - YF, 0.1), plaf)
    # plafon gantung: bingkai turun di tengah ruang (kedalaman & garis) + lis plafon di pertemuan dinding
    B.box("plafon_turun", (0, 1.2, H - 0.06), (4.6, 4.2, 0.02), plaf, bevel=0)
    for (bx, by, bw, bd) in ((0, 1.2 + 2.1, 4.6, 0.06), (0, 1.2 - 2.1, 4.6, 0.06), (-2.3, 1.2, 0.06, 4.2), (2.3, 1.2, 0.06, 4.2)):
        B.box("tepi_plafon_turun", (bx, by, H - 0.1), (bw, bd, 0.1), plaf)
    cornice = B.mat("lis_plafon", B.srgb((248, 246, 240)), 0.6)
    for sx in (-1, 1):
        B.box("lis_plafon", (sx * (W - 0.04), cy, H - 0.05), (0.08, YB - YF, 0.1), cornice)
    B.box("lis_plafon", (0, YB - 0.04, H - 0.05), (2 * W, 0.08, 0.1), cornice)
    for sx in (-1, 1):
        B.box("dinding_samping", (sx * (W + 0.1), cy, H / 2), (0.2, YB - YF, H), wall)
        B.box("dinding_samping_bawah", (sx * (W - 0.005), cy, WAINSCOT / 2), (0.02, YB - YF, WAINSCOT), wall_low, bevel=0)
        B.box("lis_samping", (sx * (W - 0.02), cy, WAINSCOT), (0.04, YB - YF, 0.04), lis)
        B.box("plint", (sx * (W - 0.015), cy, 0.05), (0.03, YB - YF, 0.1), lis)
    B.box("dinding_depan", (0, YF - 0.1, H / 2), (2 * W + 0.4, 0.2, H), wall)
    # dinding belakang dengan lubang jendela + pelapis bawah + lis
    x0, x1 = WIN_X - WIN_W / 2, WIN_X + WIN_W / 2
    B.box("dinding_bl", ((-W + x0) / 2, YB + 0.1, H / 2), (x0 + W, 0.2, H), wall)
    B.box("dinding_br", ((W + x1) / 2, YB + 0.1, H / 2), (W - x1, 0.2, H), wall)
    B.box("dinding_bawah", (WIN_X, YB + 0.1, WIN_Z0 / 2), (WIN_W, 0.2, WIN_Z0), wall)
    B.box("dinding_atas", (WIN_X, YB + 0.1, (WIN_Z1 + H) / 2), (WIN_W, 0.2, H - WIN_Z1), wall)
    DX0, DX1 = -2.2 - 0.5, -2.2 + 0.5                                 # bukaan pintu (pelapis bawah tidak melewati pintu)
    for (a_, b_) in ((-W, DX0), (DX1, W)):
        B.box("pelapis_bawah", ((a_ + b_) / 2, YB - 0.005, WAINSCOT / 2), (b_ - a_, 0.02, WAINSCOT), wall_low, bevel=0)
        B.box("lis_belakang", ((a_ + b_) / 2, YB - 0.02, WAINSCOT), (b_ - a_, 0.04, 0.04), lis)
        B.box("plint_b", ((a_ + b_) / 2, YB - 0.015, 0.05), (b_ - a_, 0.03, 0.1), lis)
    # jendela: kusen jati, kaca, teralis besi, vitrase + gorden berlipit
    for (fx, fz, sx_, sz_) in ((WIN_X, WIN_Z0, WIN_W + 0.1, 0.08), (WIN_X, WIN_Z1, WIN_W + 0.1, 0.08), (x0, (WIN_Z0 + WIN_Z1) / 2, 0.08, WIN_Z1 - WIN_Z0),
                               (x1, (WIN_Z0 + WIN_Z1) / 2, 0.08, WIN_Z1 - WIN_Z0), (WIN_X, (WIN_Z0 + WIN_Z1) / 2, 0.06, WIN_Z1 - WIN_Z0),
                               (WIN_X, WIN_Z1 - 0.45, WIN_W, 0.05)):
        B.box("kusen", (fx, YB + 0.02, fz), (sx_, 0.12, sz_), kusen)
    B.box("ambang_jendela", (WIN_X, YB - 0.06, WIN_Z0 - 0.02), (WIN_W + 0.3, 0.14, 0.04), kusen)
    besi = B.mat("teralis", (0.06, 0.06, 0.07), 0.45, metal=0.6)
    for k in range(9):
        tx = x0 + 0.12 + k * (WIN_W - 0.24) / 8
        B.cyl("teralis", (tx, YB + 0.1, (WIN_Z0 + WIN_Z1) / 2), 0.008, WIN_Z1 - WIN_Z0, besi, verts=6)
    for tz in (WIN_Z0 + 0.35, WIN_Z1 - 0.35):
        B.box("teralis_datar", (WIN_X, YB + 0.1, tz), (WIN_W - 0.1, 0.012, 0.012), besi, bevel=0)
    curtain = B.mat("gorden", _c(cfg, "gorden", pal), 0.95)
    sheer = B.mat("vitrase", _c(cfg, "vitrase", pal), 0.95)
    B.cyl("rel_gorden", (WIN_X, YB - 0.14, WIN_Z1 + 0.32), 0.012, WIN_W + 1.3, M.chrome, rot=(0, math.radians(90), 0), verts=8)
    for sx in (-1, 1):
        for k in range(5):                                                      # lipatan gorden (silinder bergelombang)
            gx = WIN_X + sx * (WIN_W / 2 + 0.08 + k * 0.1)
            o = B.cyl("gorden", (gx, YB - 0.12 + (k % 2) * 0.03, (WIN_Z0 - 0.2 + WIN_Z1 + 0.3) / 2), 0.06,
                      WIN_Z1 + 0.5 - WIN_Z0 + 0.2, curtain, verts=10)
            B.noise(o, "rotation_euler", 1, 0.01, 50)
    for sx in (-1, 1):                                                          # vitrase tipis di kedua sisi (pemandangan tetap terlihat)
        B.box("vitrase", (WIN_X + sx * WIN_W * 0.3, YB - 0.05, (WIN_Z0 + WIN_Z1) / 2 + 0.1), (WIN_W * 0.3, 0.01, WIN_Z1 - WIN_Z0 - 0.1),
              sheer, bevel=0)
    _roster("roster_jendela", WIN_X, WIN_Z1 + 0.42, WIN_W - 0.2, YB + 0.05, -1, B.mat("roster", (0.9, 0.88, 0.82), 0.8),
            B.mat("roster_gelap", (0.08, 0.07, 0.06), 0.9))
    # pintu panel jati + kusen + roster
    B.box("pintu", (-2.2, YB - 0.02, 1.05), (0.9, 0.05, 2.1), kusen)
    for pz in (0.55, 1.5):
        B.box("panel_pintu", (-2.2, YB - 0.05, pz), (0.62, 0.02, 0.7 if pz > 1 else 0.6), B.mat("panel_jati", B.srgb((92, 56, 30)), 0.5))
    for (fx, fz, sx_, sz_) in ((-2.2, 2.14, 1.08, 0.08), (DX0 - 0.0, 1.07, 0.08, 2.14), (DX1, 1.07, 0.08, 2.14)):
        B.box("kusen_pintu", (fx, YB - 0.03, fz), (sx_, 0.1, sz_), kusen)
    B.ball("gagang", (-1.88, YB - 0.08, 1.0), 0.035, M.chrome)
    B.box("plat_gagang", (-1.88, YB - 0.055, 0.98), (0.05, 0.01, 0.18), M.chrome)
    _roster("roster_pintu", -2.2, 2.45, 0.9, YB + 0.05, -1, B.mat("roster", (0.9, 0.88, 0.82), 0.8),
            B.mat("roster_gelap", (0.08, 0.07, 0.06), 0.9))
    _wall_decor(cfg, pal, M, env, info, rnd)
    kit.build_prop({"jenis": "jam_dinding", "posisi": [-W + 0.02, 0.5], "tinggi": 2.3}, M, env, info)
    if cfg.get("kipas_plafon", True):
        _ceiling_fan(H, M)

    # pemandangan luar jendela
    out_floor = kit.ground_mat("halaman", (0.15, 0.35, 0.1), env["basah"] * 0.4)
    B.box("halaman", (0, YB + 12, -0.06), (40, 24, 0.1), out_floor)
    B.box("pagar_halaman", (0, YB + 3.2, 0.5), (14, 0.15, 1.0), B.mat("pagar_tembok", (0.85, 0.82, 0.74), 0.8))
    for i in range(5):
        kit.tree(M, rnd.uniform(-8, 10), rnd.uniform(YB + 5, YB + 14), rnd.uniform(1.0, 1.6), rnd)
    kit.house(M, env, rnd, -3, YB + 16, 6, 1, storeys=1)
    kit.house(M, env, rnd, 9, YB + 14, 5, -1, storeys=1)

    # perabot
    isi = cfg.get("isi", "ruang_tamu")
    for p in PRESETS.get(isi, []):
        if any(abs(p["posisi"][0] - a[0]) < 0.6 and abs(p["posisi"][1] - a[1]) < 0.6 for a in avoid):
            continue
        kit.build_prop(dict(p), M, env, info)
    # lampu gantung + cahaya pengisi
    kit.build_prop({"jenis": "lampu_gantung", "posisi": [1.6, 1.5], "tinggi": H}, M, env, info)
    if env["malam"]:
        info["bulbs"].append((1.6, 1.5, H - 0.7))
    B.light("AREA", (0, -2, H - 0.05), 400 if not env["gelap"] else 120, (1.0, 0.92, 0.82), rot=(0, 0, 0)).data.size = 4
    if not env["gelap"]:
        # cahaya matahari sore masuk lewat jendela: bidang terang hangat + bayangan teralis di lantai (motivasi kunci)
        B.light("AREA", (WIN_X, YB + 0.6, 1.6), 160, (1.0, 0.95, 0.85), rot=(math.radians(-90), 0, 0)).data.size = 1.6
        if cfg.get("sinar_jendela", True):
            sun = B.light("SUN", (WIN_X, YB + 3, 3.5), float(cfg.get("sinar_kuat", 2.2)), (1.0, 0.86, 0.66),
                          rot=(math.radians(-58), 0, math.radians(200)))
            sun.data.angle = math.radians(1.5)
    return info
