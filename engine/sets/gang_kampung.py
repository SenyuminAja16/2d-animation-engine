"""Lokasi 'gang_kampung': gang sempit di antara rumah petak warna-warni, selokan, tiang listrik
dengan kabel semrawut, jemuran melintang, lampu dinding.
Koordinat: lorong x=-1.8..1.8, muka rumah x=±2.05, gang sepanjang Y."""
import random

from mathutils import Vector

import bl_utils as B
import kit

Y0, Y1 = -25, 80


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 7))
    info = {"lamps": [], "steam": [], "bulbs": []}
    floor = kit.ground_mat("cor_semen", (0.42, 0.41, 0.38), env["basah"], var=0.3)
    B.box("lantai_gang", (0, (Y0 + Y1) / 2, -0.05), (3.7, Y1 - Y0, 0.1), floor)
    gutter = B.mat("selokan", (0.04, 0.05, 0.04), 0.1)
    for sx in (-1, 1):
        B.box("selokan", (sx * 1.93, (Y0 + Y1) / 2, -0.04), (0.22, Y1 - Y0, 0.1), gutter)

    # rumah-rumah di kiri & kanan
    houses = []
    for sx in (-1, 1):
        y = Y0
        while y < Y1:
            w = rnd.uniform(3.2, 5.5)
            h = kit.house(M, env, rnd, sx * 2.05, y, w, -sx, avoid=avoid)
            houses.append((sx, y, w, h))
            if rnd.random() < 0.5:
                kit.wall_lamp(M, env, sx * 2.05, y + w * 0.5, 2.5, -sx)
                if env["malam"]:
                    info["lamps"].append((sx * 1.75, y + w * 0.5, 2.4))
            if cfg.get("hiasan", True) and rnd.random() < 0.55:
                px, py = sx * 1.75, y + w * 0.85
                if not any(abs(px - a[0]) < 1.0 and abs(py - a[1]) < 1.2 for a in avoid):
                    kit.build_prop({"jenis": rnd.choice(["pot_tanaman", "pot_tanaman", "ember", "sepeda"]), "posisi": [px, py],
                                    "warna": rnd.choice(["biru", "merah", "hijau", "kuning"])}, M, env, info)
            y += w
    # Phase 4.2: sedikit dimundurkan/dikecilkan agar tidak sebidang dgn dinding rumah terakhir (cek_sebidang: z-fighting)
    B.box("ujung_gang", (0, Y1 + 1.02, 2.49), (5.96, 1, 4.98), kit.wall_cached((0.85, 0.75, 0.6)))
    grate = B.mat("jeruji", (0.08, 0.08, 0.08), 0.5, metal=0.6)
    for sx in (-1, 1):                                              # tutup selokan berjeruji di beberapa titik
        for y in range(Y0, Y1, 7):
            for k in range(8):
                B.box("jeruji", (sx * 1.93, y + k * 0.1, 0.0), (0.22, 0.025, 0.02), grate)
    # barang-barang warga di tepi gang
    if cfg.get("hiasan", True):
        chair = [B.mat(f"kursi_plastik{i}", c, 0.4) for i, c in enumerate([(0.7, 0.05, 0.05), (0.05, 0.25, 0.65), (0.1, 0.5, 0.2)])]
        for i in range(26):
            sx = rnd.choice((-1, 1)); y = rnd.uniform(-8, 45); x = sx * rnd.uniform(1.35, 1.6)
            if any(abs(x - a[0]) < 0.9 and abs(y - a[1]) < 1.3 for a in avoid):
                continue
            kind = rnd.random()
            if kind < 0.18:
                kit.build_prop({"jenis": "motor", "posisi": [sx * 1.3, y], "arah": rnd.uniform(-15, 15),
                                "warna": rnd.choice(["merah", "biru", "hitam", "putih"])}, M, env, info)
            elif kind < 0.4:                                         # kursi plastik
                cm = rnd.choice(chair)
                B.box("kursi_plastik", (x, y, 0.42), (0.42, 0.42, 0.04), cm)
                B.box("sandaran", (x + sx * 0.2, y, 0.68), (0.04, 0.42, 0.5), cm)
                for dx in (-0.17, 0.17):
                    for dy in (-0.17, 0.17):
                        B.cyl("kaki", (x + dx, y + dy, 0.21), 0.02, 0.42, cm)
            elif kind < 0.55:
                kit.build_prop({"jenis": "ember", "posisi": [x, y], "warna": rnd.choice(["biru", "merah", "hijau", "kuning"])}, M, env, info)
            elif kind < 0.7:                                         # sepasang sandal
                sm = B.mat(f"sandal{rnd.randint(0, 2)}", rnd.choice([(0.05, 0.2, 0.6), (0.6, 0.05, 0.05), (0.05, 0.05, 0.05)]), 0.6)
                for dd in (-0.06, 0.06):
                    B.box("sandal", (x, y + dd, 0.01), (0.25, 0.09, 0.02), sm, rot=(0, 0, rnd.uniform(-0.3, 0.3)))
            elif kind < 0.82:
                kit.build_prop({"jenis": "galon", "posisi": [x, y]}, M, env, info)
            else:
                kit.potted(M, x, y, rnd)

    # tiang listrik + kabel semrawut
    if cfg.get("tiang_listrik", True):
        tops = [kit.power_pole(M, 1.7, y) for y in range(-6, Y1, 14)]
        for a, b in zip(tops, tops[1:]):
            for i in range(3):
                kit.cable(M, a[i], b[i], rnd.uniform(0.5, 1.0))
        for t in tops:                                          # kabel ke rumah
            for k in range(2):
                sx = rnd.choice((-1, 1))
                kit.cable(M, t[rnd.randint(0, 2)], Vector((sx * 2.05, t[0].y + rnd.uniform(-4, 4), 3.0)), 0.4, 8)

    # jemuran melintang gang
    jm = cfg.get("jemuran", True)
    for y in (jm if isinstance(jm, list) else ([5, 19, 33] if jm else [])):
        kit.jemuran(M, -2.0, 2.0, y, 2.9, rnd)
    if cfg.get("umbul_umbul"):
        for y in (cfg["umbul_umbul"] if isinstance(cfg["umbul_umbul"], list) else [10, 26]):
            kit.bunting(M, y, 3.6, -2.05, 2.05, 0.3, 10)
    if cfg.get("lampu_hias"):
        for y in (cfg["lampu_hias"] if isinstance(cfg["lampu_hias"], list) else [8, 22]):
            kit.string_lights(M, env, y, 3.8, -2.05, 2.05, 0.35, 14)
    return info
