"""Lokasi 'pasar': lorong pasar tradisional dengan lapak di kiri-kanan (buah, sayur, kemasan),
terpal warna-warni, peti & karung, spanduk nama pasar.
Koordinat: lorong x=-2.5..2.5, meja lapak di x=±3.3, dinding pasar x=±4.8, lorong sepanjang Y."""
import random

import bl_utils as B
import kit

Y0, Y1 = -20, 60


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 7))
    info = {"lamps": [], "steam": [], "bulbs": []}
    floor = kit.ground_mat("lantai_pasar", (0.34, 0.33, 0.3), max(env["basah"], 0.4), var=0.35)
    B.box("lantai", (0, (Y0 + Y1) / 2, -0.05), (10, Y1 - Y0, 0.1), floor)
    wall = kit.wall_cached((0.45, 0.55, 0.5), 1.0)
    roof = B.mat("atap_pasar", (0.35, 0.35, 0.37), 0.5, metal=0.5)
    for sx in (-1, 1):
        B.box("dinding", (sx * 4.9, (Y0 + Y1) / 2, 2.5), (0.2, Y1 - Y0, 5), wall)
        for y in range(Y0, Y1, 6):
            B.cyl("tiang_pasar", (sx * 4.6, y, 2.6), 0.12, 5.2, M.concrete)
    B.box("atap", (0, (Y0 + Y1) / 2, 5.4), (10, Y1 - Y0, 0.15), roof)
    for y in range(Y0, Y1, 4):                                    # celah cahaya di atap
        B.box("rangka", (0, y, 5.25), (10, 0.12, 0.12), M.pole)
    for sx in (-1, 1):
        y = Y0 + 1.5
        while y < Y1 - 2:
            if not any(abs(sx * 3.3 - a[0]) < 1.4 and abs(y - a[1]) < 1.6 for a in avoid):
                kit.lapak(M, env, sx * 3.3, y, -sx, rnd)
            if rnd.random() < 0.5:
                kit.build_prop({"jenis": rnd.choice(["peti", "karung", "keranjang"]), "posisi": [sx * 2.35, y + 1.45],
                                "jumlah": rnd.randint(1, 3)}, M, env, info)
            y += 3.2
    nama = cfg.get("nama_pasar", "PASAR RAKYAT")
    for y in cfg.get("spanduk", [12, 34]):
        B.box("spanduk", (0, y, 4.2), (4.8, 0.03, 0.7), B.mat("kain_spanduk", (0.95, 0.85, 0.15), 0.8))
        t = B.text(nama, (0, y - 0.03, 4.2), 0.42, B.mat("huruf_spanduk", (0.7, 0.05, 0.05), 0.6), 1)
        t.rotation_euler = (1.5708, 0, 0)
    # lampu neon tabung di plafon (siang redup, malam terang)
    tube = B.glow("lampu_tl", (0.9, 0.95, 1.0), 15 if env["malam"] else 4)
    for y in range(Y0 + 3, Y1, 7):
        B.box("lampu_tl", (0, y, 5.2), (0.08, 1.2, 0.05), tube)
        B.light("POINT", (0, y, 4.9), 300 if env["malam"] else 120, (0.9, 0.95, 1.0), 0.4)
        info["lamps"].append((0, y, 5.0))
    if cfg.get("lampu_hias"):
        for y in (cfg["lampu_hias"] if isinstance(cfg["lampu_hias"], list) else [5, 20, 35]):
            kit.string_lights(M, env, y, 4.6, -4.7, 4.7, 0.5, 18)
    return info
