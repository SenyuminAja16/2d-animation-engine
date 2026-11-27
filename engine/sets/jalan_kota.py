"""Lokasi 'jalan_kota': jalan raya dengan trotoar, deretan ruko warna-warni, papan neon, lampu jalan.
Koordinat: aspal x=-4..4, trotoar x=±4..±7 (tinggi 0.15), muka ruko x=±7.5, jalan sepanjang Y."""
import math
import random

import bl_utils as B
import kit

NEON = [(1.0, 0.1, 0.55), (0.1, 0.85, 1.0), (0.2, 1.0, 0.3), (1.0, 0.75, 0.1), (0.6, 0.3, 1.0)]
SHOP_NAMES = ["KOPI", "APOTEK", "LAUNDRY", "BAKSO", "SERVIS HP", "FOTOKOPI", "WARNET", "SALON", "BENGKEL",
              "SEMBAKO", "MIE AYAM", "JAMU", "PULSA", "SATE", "MARTABAK", "BAKERY"]
Y0, Y1 = -25, 90


_CANOPY = {}


def _canopy_mat(c):
    if c not in _CANOPY:
        _CANOPY[c] = kit.corrugated_mat(f"kanopi_{len(_CANOPY)}", c, rust=0.3)
    return _CANOPY[c]


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 7))
    info = {"lamps": [], "steam": [], "bulbs": []}
    night = env["malam"]
    asphalt = kit.ground_mat("aspal", (0.03, 0.03, 0.035) if night else (0.09, 0.09, 0.1), env["basah"], pbr="asphalt_02", tile=2.2)
    side_m = kit.ground_mat("trotoar", (0.32, 0.31, 0.3) if night else (0.5, 0.5, 0.48), env["basah"] * 0.6, var=0.1, pattern="paving", cracks=False,
                            pbr="concrete_pavers_02", tile=1.6)
    curb = [B.mat("kanstin", (0.55, 0.52, 0.2), 0.6), B.mat("kanstin2", (0.05, 0.05, 0.05), 0.6)]
    walls = [kit.wall_cached(c, 1.0, brick=(i == 4)) for i, c in enumerate(
        [(0.55, 0.32, 0.22), (0.2, 0.42, 0.48), (0.62, 0.52, 0.3), (0.45, 0.28, 0.42), (0.3, 0.45, 0.3), (0.7, 0.66, 0.55)])]
    shutters = [kit.shutter_mat(f"rolling{i}", c, i * 1.7) for i, c in enumerate(
        [(0.08, 0.45, 0.55), (0.6, 0.12, 0.1), (0.75, 0.55, 0.08), (0.12, 0.42, 0.18), (0.18, 0.22, 0.6), (0.3, 0.3, 0.32)])]
    if not cfg.get("warna_warni", True):
        walls = [kit.wall_cached((0.25, 0.24, 0.23), 1.0)]
        shutters = [B.mat("rolling_polos", (0.25, 0.26, 0.28), 0.45, metal=0.3)]
    names = list(cfg.get("nama_toko", SHOP_NAMES)); rnd.shuffle(names)

    B.box("aspal", (0, (Y0 + Y1) / 2, -0.05), (8, Y1 - Y0, 0.1), asphalt)
    for sx in (-1, 1):
        B.box("trotoar", (sx * 5.5, (Y0 + Y1) / 2, 0.075), (3, Y1 - Y0, 0.15), side_m)
        for i, y in enumerate(range(Y0, Y1)):
            B.box("kanstin", (sx * 4.05, y + 0.5, 0.09), (0.12, 1.0, 0.18), curb[i % 2])
    for y in range(Y0, Y1, 5):
        B.box("marka", (0, y, 0.003), (0.15, 2.4, 0.01), M.paint)

    shop_i = 0
    rnd_wall_trim = B.mat("lis_fasad_beton", (0.62, 0.6, 0.56), 0.8)
    for sx in (-1, 1):
        y = Y0
        while y < Y1:
            w = rnd.uniform(4, 7); h = rnd.uniform(4.5, 10); cy = y + w / 2
            B.box("ruko", (sx * 10.5, cy, h / 2), (6, w - 0.15, h), rnd.choice(walls))
            fx, nx = sx * 7.5, -sx
            dw = w * rnd.uniform(0.55, 0.75)                           # lebar & bukaan pintu bervariasi tiap ruko
            opn = rnd.choice([0, 0, 0, 0.35, 0.8]) if night else rnd.choice([0, 1.6, 2.1])
            dh = 2.5 - opn
            if opn > 0:                                               # celah terbuka: ruang dalam gelap/remang
                B.box("dalam_ruko", (fx - nx * 0.3, cy, opn / 2), (0.05, dw, opn), B.mat("ruang_gelap", (0.02, 0.018, 0.015), 0.9))
            B.box("rolling_door", (fx + nx * 0.02, cy, opn + dh / 2 + 0.1), (0.05, dw, dh), rnd.choice(shutters))
            B.box("kotak_gulung", (fx + nx * 0.12, cy, 2.72), (0.22, dw + 0.1, 0.26), B.mat("kotak_gulung", (0.2, 0.2, 0.21), 0.5, metal=0.4))
            for dy_ in (-1, 1):                                        # rel samping
                B.box("rel_rolling", (fx + nx * 0.05, cy + dy_ * dw / 2, 1.35), (0.06, 0.05, 2.6), B.mat("rel", (0.25, 0.25, 0.26), 0.4, metal=0.6))
            B.box("gembok", (fx + nx * 0.06, cy, opn + 0.2), (0.04, 0.06, 0.08), B.mat("gembok", (0.55, 0.45, 0.2), 0.3, metal=0.8))
            B.box("lis_lantai", (fx + nx * 0.02, cy, 2.95), (0.12, w - 0.15, 0.25), M.white)
            dr = random.Random(int(cy * 997) + sx * 31 + 5)          # RNG dekorasi terpisah: tata letak ruko tidak berubah
            if dr.random() < 0.55:                                    # tanaman pot di depan ruko (model CC0)
                for k in range(dr.randint(1, 2)):
                    py = cy + dr.uniform(-w * 0.45, -dw / 2 - 0.1) if dr.random() < 0.5 else cy + dr.uniform(dw / 2 + 0.1, w * 0.45)
                    if kit.ext_model(dr.choice(["potted_plant_01", "potted_plant_02", "potted_plant_04"]),
                                     (fx + nx * 0.35, py, 0.15), dr.uniform(0, 6.28), height=dr.uniform(0.55, 1.0)) is None:
                        kit.potted(M, fx + nx * 0.35, py, dr, 0.15)
            if rnd.random() < 0.6:                                    # kanopi bergaris
                cA, cB = rnd.choice([((0.7, 0.05, 0.05), (0.9, 0.9, 0.88)), ((0.05, 0.3, 0.6), (0.9, 0.9, 0.88)),
                                     ((0.1, 0.45, 0.2), (0.9, 0.85, 0.3)), ((0.85, 0.4, 0.05), (0.95, 0.9, 0.8))])
                n = max(4, int(w * 0.75 / 0.4))
                for k in range(n):
                    B.box("kanopi", (fx + nx * 0.45, cy - w * 0.37 + (k + 0.5) * w * 0.74 / n, 2.75), (0.9, w * 0.74 / n, 0.03),
                          _canopy_mat(cA if k % 2 else cB), rot=(0, nx * math.radians(-18), 0))
            ac_old = h > 6 and rnd.random() < 0.5                      # (pemakaian rnd lama dipertahankan)
            ay0 = y + rnd.uniform(0.8, w - 0.8) if ac_old else None
            if (ac_old or (h > 5.5 and dr.random() < 0.5)):           # unit AC (model CC0) + siku penyangga + pipa
                for k in range(dr.randint(1, 2)):
                    ay = ay0 if (k == 0 and ay0 is not None) else y + dr.uniform(0.9, w - 0.9)
                    az = dr.uniform(3.7, min(h - 0.8, 6.5))
                    o = kit.ext_model("exterior_aircon_unit", (fx + nx * 0.24, ay, az), math.radians(90) * nx, width=0.82)
                    if o is None:
                        B.box("ac", (fx + nx * 0.2, ay, az + 0.25), (0.3, 0.75, 0.5), B.mat("ac", (0.85, 0.85, 0.82), 0.4))
                    for dy_ in (-0.28, 0.28):
                        B.box("siku_ac", (fx + nx * 0.22, ay + dy_, az - 0.03), (0.42, 0.03, 0.03), M.pole)
                    B.cyl("pipa_ac", (fx + nx * 0.06, ay + 0.45, az - 0.6), 0.02, 1.3, B.mat("pipa_ac", (0.85, 0.85, 0.82), 0.5))
            B.box("parapet", (sx * 10.5, cy, h + 0.25), (6.1, w - 0.1, 0.5), rnd.choice(walls))
            if rnd.random() < 0.35:
                B.cyl("tandon", (sx * 9.5, cy, h + 1.0), 0.6, 1.3, B.mat("tandon", (0.2, 0.35, 0.65), 0.4), verts=16)
            if cfg.get("neon", True) and rnd.random() < 0.6 and -8 < y < 70:
                c = rnd.choice(NEON)
                B.box("papan", (fx + nx * 0.06, cy, 3.1), (0.06, min(w * 0.75, 3.6), 0.75), M.board)
                lit = night and rnd.random() < float(cfg.get("toko_buka", 1.0))      # toko tutup -> papan mati
                k_neon = float(cfg.get("terang_neon", 1.0))
                tm = B.glow(f"neon{shop_i}", c, 12 * k_neon) if lit else B.mat(f"huruf{shop_i}", tuple(v * 0.6 for v in c), 0.5)
                B.text(names[shop_i % len(names)], (fx + nx * 0.11, cy, 3.1), 0.48, tm, nx)
                if lit:
                    B.light("POINT", (fx + nx * 0.9, cy, 3.0), 70 * k_neon, c, 0.4)
                shop_i += 1
            for fl in range(1, int(h // 3)):
                for k in range(max(1, int(w // 2))):
                    wy = y + 1.0 + k * 2.0
                    if wy > y + w - 0.8:
                        continue
                    on = night and rnd.random() < float(cfg.get("jendela_nyala", 0.45))
                    B.box("jendela", (fx + nx * 0.03, wy, fl * 3 + 1.4), (0.05, 1.0, 1.3), rnd.choice(M.win_on) if on else M.win_off)
                    for dz_ in (-0.68, 0.68):                             # Phase 4.1-C2: kusen + ambang jendela
                        B.box("kusen_jendela", (fx + nx * 0.06, wy, fl * 3 + 1.4 + dz_), (0.08, 1.12, 0.06), M.white)
                    for dy__ in (-0.53, 0.53):
                        B.box("kusen_jendela", (fx + nx * 0.06, wy + dy__, fl * 3 + 1.4), (0.08, 0.06, 1.36), M.white)
                    B.box("ambang_jendela", (fx + nx * 0.12, wy, fl * 3 + 0.7), (0.16, 1.22, 0.05), M.white)
            for fl in range(1, int(h // 3) + 1):                         # Phase 4.1-C2: lis lantai & pilaster tiap ruko
                if fl * 3 < h - 0.3:
                    B.box("lis_fasad", (fx + nx * 0.06, cy, fl * 3 - 0.05), (0.14, w - 0.15, 0.12), rnd_wall_trim)
            for yy in (y + 0.1, y + w - 0.1):
                B.box("pilaster", (fx + nx * 0.07, yy, h / 2), (0.16, 0.22, h), rnd_wall_trim)
            y += w
    B.box("ujung_jalan", (0, Y1 + 2, 5), (30, 2, 10), walls[0])
    if night and cfg.get("lampu_jauh", True):                        # Phase 4.1-C1: practical jauh -> bokeh & kedalaman
        bk = random.Random(int(cfg.get("acak", 7)) * 13 + 1)
        pal = [(1.0, 0.62, 0.3), (1.0, 0.78, 0.5), (0.55, 0.75, 1.0), (1.0, 0.45, 0.25), (0.6, 1.0, 0.7)]
        mats = [B.glow(f"bokeh_jauh{i}", c, 6.0) for i, c in enumerate(pal)]
        for end, sgn in ((Y1 + 0.9, 1), (Y0 - 0.9, -1)):              # jendela & lampu di gedung ujung jalan
            for k in range(46):
                B.box("jendela_jauh", (bk.uniform(-13, 13), end, bk.uniform(1.2, 9.5)), (0.5, 0.05, 0.45) if bk.random() < 0.7 else (0.08, 0.05, 0.08),
                      mats[bk.randrange(len(mats))], bevel=0)
        dark = B.mat("gedung_jauh", (0.025, 0.03, 0.04), 0.9)
        for sx in (-1, 1):                                          # gedung lebih jauh di balik deretan ruko: siluet + jendela
            yy = Y0
            while yy < Y1:
                w_, h_ = bk.uniform(6, 14), bk.uniform(9, 22)
                gx = sx * bk.uniform(17, 24)
                B.box("gedung_jauh", (gx, yy + w_ / 2, h_ / 2), (4, w_ - 0.5, h_), dark, bevel=0)
                for k in range(int(w_ * h_ / 9)):
                    if bk.random() < 0.35:
                        B.box("jendela_jauh", (gx - sx * 2.03, yy + bk.uniform(0.6, w_ - 0.6), bk.uniform(1.5, h_ - 0.8)), (0.05, 0.7, 0.6),
                              mats[bk.randrange(len(mats))], bevel=0)
                yy += w_

    flick = cfg.get("lampu_berkedip", True)
    for i, y in enumerate(cfg.get("lampu_kiri", [1.5, 15, 29, 43, 57, 71])):
        info["lamps"].append(kit.street_lamp(M, env, -4.3, y, -1, warm=i % 2 == 0))
    for i, y in enumerate(cfg.get("lampu_kanan", [8, 22, 36, 50, 64])):
        info["lamps"].append(kit.street_lamp(M, env, 4.3, y, 1, warm=i % 2 == 1, flicker=flick and i == 1))

    lh = cfg.get("lampu_hias", True)
    if lh:
        for y in (lh if isinstance(lh, list) else [6.5, 19, 33, 47]):
            kit.string_lights(M, env, y)
    uu = cfg.get("umbul_umbul", True)
    if uu:
        for j, y in enumerate(uu if isinstance(uu, list) else [12.5, 26, 40]):
            kit.bunting(M, y, colorful=j % 2 == 1)

    if cfg.get("hiasan", True):
        # motor parkir di tepi trotoar, kantong sampah, kerucut
        for i in range(10):
            sx = rnd.choice((-1, 1)); y = rnd.uniform(-6, 40)
            if any(abs(sx * 3.4 - a[0]) < 1.4 and abs(y - a[1]) < 1.8 for a in avoid):
                continue
            kit.build_prop({"jenis": "motor", "posisi": [sx * 3.4, y], "arah": rnd.choice([0, 180]) + rnd.uniform(-20, 20),
                            "warna": rnd.choice(["merah", "biru", "hitam", "putih", "abu"])}, M, env, info)
        for i in range(8):
            sx = rnd.choice((-1, 1)); y = rnd.uniform(-6, 40)
            if any(abs(sx * 7.0 - a[0]) < 1.2 and abs(y - a[1]) < 1.2 for a in avoid):
                continue
            for k in range(rnd.randint(1, 3)):
                o = B.ball("kantong_sampah", (sx * 7.1 + rnd.uniform(-0.2, 0.2), y + k * 0.45, 0.35), 0.28, B.mat("plastik_hitam", (0.02, 0.02, 0.025), 0.25), 2)
                o.scale = (1, 1, 0.8)
        for i in range(12):
            sx = rnd.choice((-1, 1)); y = rnd.uniform(-8, 30)
            if any(abs(sx * 6.7 - a[0]) < 1.5 and abs(y - a[1]) < 1.5 for a in avoid):
                continue
            kit.build_prop({"jenis": rnd.choice(["tong_sampah", "pot_tanaman", "pot_tanaman"]), "posisi": [sx * 6.7, y]}, M, env, info, lambda x: 0.15)
    return info
