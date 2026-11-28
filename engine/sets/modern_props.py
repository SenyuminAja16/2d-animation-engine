"""Modern (international) props for the hybrid_cartoon style -- studio Style 01 art direction.

Dispatched from kit.build_prop (same contract: local coordinates under the prop's root empty; +X is the prop's
"back" for seats, matching kit's chair/sofa convention). Table-like props register world anchors '<name>.meja[k]'
(kit_anchors kind 'meja') for pick/put; seats come from engine/seats.py (modern_sofa).
Palette: muted, contemporary (oak, charcoal, sage, terracotta, cream) -- clean lines, small bevels, no grime.
"""
import math

import assetlib as A
import bl_utils as B
import pbr

KINDS = ("kitchen_island", "cafe_table", "modern_sofa", "bar_stool", "floor_lamp", "bookshelf", "wall_art",
         "coffee_machine", "planter", "bus_stop", "hydrant",
         "chalkboard", "fruit_stand", "flower_box", "delivery_stack", "cafe_set")      # street life (streetscape.py)

OAK = (176, 134, 92)
CHARCOAL = (52, 54, 58)
CREAM = (236, 230, 218)
SAGE = (128, 150, 124)
TERRACOTTA = (190, 104, 72)
ART = [(214, 120, 84), (66, 104, 148), (232, 196, 96), (120, 156, 128), (190, 92, 110), (238, 226, 206)]


def _table_anchors(p, x, y, gz, rot, top_z, offsets):
    import kit_anchors
    nm = p.get("nama", p["jenis"])
    for k, (lx, ly) in enumerate(offsets):
        wx = x + lx * math.cos(rot) - ly * math.sin(rot)
        wy = y + lx * math.sin(rot) + ly * math.cos(rot)
        kit_anchors.add("meja", f"{nm}.meja" + (f"{k}" if k else ""), (wx, wy, gz + top_z))


def build(kind, p, M, env, info, root, x, y, gz, rot, c, rnd):
    P = dict(parent=root)
    import streetscape
    if kind in streetscape.PROPS:
        streetscape.prop(kind, p, root, rnd, env)
        return
    if kind == "kitchen_island":
        # counter 0.92 m: cabinet body + overhanging stone top; long axis = local y
        w, d = p.get("ukuran", [1.8, 0.8])
        h = float(p.get("tinggi", 0.92))
        # visual overhaul: lacquered body + real marble top (PBR, CC0); legacy flat colours when textures are absent
        body = B.mat("island_cabinet_" + str(p.get("warna", "")), c((48, 62, 58)), 0.42)
        top = pbr.material("island_marble", "marble_01", tile=1.2, rough=0.18, rough_mul=0.3, normal=0.3, antitile=0.4,
                           macro=0.04, coat=0.3) or B.mat("island_quartz", B.srgb(CREAM), 0.25)
        B.box("island_body", (0.06, 0, (h - 0.04) / 2), (d - 0.12, w - 0.04, h - 0.04), body, **P)
        B.box("island_top", (0, 0, h - 0.02), (d, w, 0.04), top, **P)
        B.box("island_kick", (0.06, 0, 0.04), (d - 0.18, w - 0.1, 0.08), B.mat("plinth_dark", B.srgb(CHARCOAL), 0.6), **P)
        for k in range(3):                                                     # door seams + bar pulls (cabinet side)
            yy = -w / 2 + (k + 0.5) * w / 3
            B.box("island_seam", (0.06 + (d - 0.12) / 2 + 0.002, yy - w / 6, h / 2 - 0.02), (0.004, 0.006, h - 0.16),
                  B.mat("seam", B.srgb((96, 112, 94)), 0.7), bevel=0, **P)
            B.box("island_pull", (0.06 + (d - 0.12) / 2 + 0.012, yy, h - 0.16), (0.012, 0.2, 0.012), M.chrome, **P)
        if p.get("isi", True):
            B.cyl("fruit_bowl", (-0.05, w * 0.28, h + 0.04), 0.14, 0.07, B.mat("bowl_white", (0.92, 0.92, 0.9), 0.3), verts=20, **P)
            for k in range(3):
                B.ball("fruit", (-0.05 + 0.05 * math.cos(k * 2.1), w * 0.28 + 0.05 * math.sin(k * 2.1), h + 0.1), 0.04,
                       B.mat(f"fruit{k}", B.srgb([(222, 120, 40), (200, 40, 40), (232, 200, 60)][k]), 0.5), **P)
        fe = -d / 2 + 0.16                                                    # put/pick points near the open (front) edge
        _table_anchors(p, x, y, gz, rot, h, [(fe, 0.0), (fe, -w * 0.3), (fe, w * 0.3)])
        return
    if kind == "cafe_table":
        h = float(p.get("tinggi", 0.74))
        r = float(p.get("radius", 0.36))
        top = B.mat("cafe_top", c(OAK), 0.4)
        B.cyl("cafe_top", (0, 0, h - 0.015), r, 0.03, top, verts=32, **P)
        B.cyl("cafe_stem", (0, 0, h / 2), 0.03, h - 0.04, B.mat("black_metal", B.srgb(CHARCOAL), 0.35, metal=0.6), verts=12, **P)
        B.cyl("cafe_base", (0, 0, 0.012), 0.24, 0.024, B.mat("black_metal", B.srgb(CHARCOAL), 0.35, metal=0.6), verts=24, **P)
        _table_anchors(p, x, y, gz, rot, h, [(0.0, 0.0), (0.0, -r * 0.5), (0.0, r * 0.5)])
        return
    if kind == "modern_sofa":
        # visual overhaul: licensed leather sofa (CC0) + throw pillows when downloaded. Prop front = local -x
        # (asset front = -y -> asset rot -90 under the prop root). Seat anchors stay in engine/seats.py.
        if A.available("sofa_02") and p.get("stil", "asset") == "asset":
            A.place("sofa_02", (0.0, 0.0, 0.0), -90, fit={"width": 2.0}, parent=root, name=p.get("nama", "sofa"))
            for k, dy in enumerate((-0.62, 0.66)):
                A.place("throw_pillows_01", (0.12, dy, 0.42), -90 + (8 if k else -10), parts=["throw_pillows_01_pillow0" + str(k + 1)],
                        scale=0.62, parent=root, tilt=(0, -14, 0))
            return
        # low, boxy fabric sofa; seat top 0.46 m (seats.py 'modern_sofa'); back at +x
        fab = B.mat("sofa_fabric_" + str(p.get("warna", "grey")), c((132, 136, 140)), 0.95)
        dark = B.mat("sofa_leg", B.srgb((60, 44, 32)), 0.5)
        L = 2.1
        B.box("sofa_base", (0, 0, 0.27), (0.92, L, 0.22), fab, **P)
        for k in range(3):                                                     # three seat cushions
            B.box("sofa_cushion", (-0.04, -L / 2 + 0.1 + (k + 0.5) * (L - 0.2) / 3, 0.425), (0.8, (L - 0.2) / 3 - 0.02, 0.1), fab, **P)
        B.box("sofa_back", (0.38, 0, 0.62), (0.18, L, 0.5), fab, **P)
        for dy in (-1, 1):
            B.box("sofa_arm", (0, dy * (L / 2 - 0.08), 0.5), (0.92, 0.16, 0.26), fab, **P)
        for dx in (-0.38, 0.38):
            for dy in (-0.95, 0.95):
                B.cyl("sofa_leg", (dx, dy, 0.08), 0.022, 0.16, dark, verts=8, **P)
        acc = [B.mat("throw_pillow_a", B.srgb(TERRACOTTA), 0.9), B.mat("throw_pillow_b", B.srgb((226, 200, 120)), 0.9)]
        for k, dy in enumerate((-0.7, 0.72)):
            B.box("throw_pillow", (0.22, dy, 0.64), (0.14, 0.38, 0.34), acc[k], rot=(0, math.radians(-12), 0), **P)
        return
    if kind == "bar_stool":
        h = float(p.get("tinggi", 0.66))
        metal = B.mat("black_metal", B.srgb(CHARCOAL), 0.35, metal=0.6)
        B.cyl("stool_seat", (0, 0, h), 0.18, 0.05, B.mat("stool_wood", c(OAK), 0.45), verts=24, **P)
        for k in range(4):
            a = k * math.pi / 2 + math.pi / 4
            B.cyl("stool_leg", (math.cos(a) * 0.12, math.sin(a) * 0.12, h / 2), 0.012, h, metal, verts=8, **P)
        B.cyl("stool_ring", (0, 0, h * 0.35), 0.15, 0.012, metal, verts=24, **P)
        return
    if kind == "floor_lamp":
        metal = B.mat("brass", B.srgb((176, 146, 90)), 0.3, metal=0.9)
        B.cyl("lamp_base", (0, 0, 0.015), 0.16, 0.03, metal, verts=20, **P)
        B.cyl("lamp_pole", (0, 0, 0.78), 0.012, 1.5, metal, verts=8, **P)
        shade = B.mat("lamp_shade", B.srgb(CREAM), 0.8, B.srgb((255, 226, 180)), 0.6 if env["gelap"] else 0.15)
        s = B.cyl("lamp_shade", (0, 0, 1.55), 0.2, 0.26, shade, verts=24, **P)
        s.visible_shadow = False
        lamp = B.light("POINT", (0, 0, 1.5), 60 if env["gelap"] else 15, (1.0, 0.82, 0.6), 0.12, parent=root)
        lamp.data.use_shadow = False
        return
    if kind == "bookshelf":
        w, h = float(p.get("lebar", 1.2)), float(p.get("tinggi", 1.9))
        wood = B.mat("shelf_oak", c(OAK), 0.5)
        for sx in (-1, 1):
            B.box("shelf_side", (0, sx * w / 2, h / 2), (0.32, 0.03, h), wood, **P)
        B.box("shelf_back", (0.15, 0, h / 2), (0.02, w, h), B.mat("shelf_back", B.srgb((210, 200, 186)), 0.8), bevel=0, **P)
        n = 5
        for k in range(n):
            z = 0.04 + k * (h - 0.06) / (n - 1)
            B.box("shelf_board", (0, 0, z), (0.32, w, 0.025), wood, **P)
            if k == n - 1:
                break
            yy = -w / 2 + 0.05
            while yy < w / 2 - 0.08:                                           # books of varying size/colour
                bw = rnd.uniform(0.025, 0.05)
                bh = rnd.uniform(0.2, 0.3)
                if rnd.random() < 0.12:
                    yy += 0.1
                    continue
                B.box("book", (0.02, yy + bw / 2, z + 0.0125 + bh / 2), (0.22, bw, bh),
                      B.mat(f"book{rnd.randrange(6)}", B.srgb(ART[rnd.randrange(6)]), 0.7), bevel=0, **P)
                yy += bw + 0.004
        return
    if kind == "wall_art":
        # framed abstract print hung on a wall: local +x = wall side; size [w, h]; centre height 'tinggi'
        w, h = p.get("ukuran", [0.9, 0.65])
        z = float(p.get("tinggi", 1.6))
        frame = B.mat("art_frame", B.srgb(CHARCOAL if p.get("bingkai") != "oak" else OAK), 0.5)
        B.box("art_frame", (0, 0, z), (0.03, w, h), frame, **P)
        B.box("art_canvas", (-0.017, 0, z), (0.004, w - 0.08, h - 0.08), B.mat("art_paper", B.srgb((244, 238, 226)), 0.9), bevel=0, **P)
        k0 = int(p.get("motif", rnd.randrange(6)))
        for k in range(3):                                                     # simple geometric composition
            col_ = ART[(k0 + k * 2) % 6]
            B.box("art_shape", (-0.021, (k - 1) * w * 0.22, z + (k % 2 - 0.5) * h * 0.2),
                  (0.003, w * 0.24, h * (0.5 - 0.1 * k)), B.mat(f"art_shape{(k0 + k * 2) % 6}", B.srgb(col_), 0.85), bevel=0, **P)
        return
    if kind == "coffee_machine":
        z0 = float(p.get("tinggi", 0.92))                                      # sits on a counter
        body = B.mat("machine_steel", B.srgb((196, 198, 200)), 0.25, metal=0.8)
        B.box("machine_body", (0, 0, z0 + 0.19), (0.3, 0.26, 0.38), body, **P)
        B.box("machine_top", (0, 0, z0 + 0.39), (0.3, 0.26, 0.02), B.mat("black_metal", B.srgb(CHARCOAL), 0.35, metal=0.6), **P)
        B.cyl("group_head", (-0.16, 0, z0 + 0.25), 0.035, 0.05, M.chrome, rot=(0, math.radians(90), 0), verts=12, **P)
        B.box("drip_tray", (-0.17, 0, z0 + 0.015), (0.1, 0.22, 0.03), B.mat("black_metal", B.srgb(CHARCOAL), 0.35, metal=0.6), **P)
        B.ball("power_led", (-0.151, 0.09, z0 + 0.33), 0.008, B.glow("led_green", (0.3, 1.0, 0.4), 6), **P)
        return
    if kind == "planter":
        s = float(p.get("ukuran", 0.6))
        B.box("planter_box", (0, 0, s * 0.4), (s, s, s * 0.8), B.mat("planter_concrete", c((168, 166, 160)), 0.85), **P)
        B.box("planter_soil", (0, 0, s * 0.8 + 0.005), (s - 0.06, s - 0.06, 0.01), B.mat("soil", (0.08, 0.05, 0.03), 0.95), bevel=0, **P)
        if p.get("pohon", True):
            B.cyl("planter_trunk", (0, 0, s * 0.8 + 0.6), 0.04, 1.2, M.trunk, verts=8, **P)
            for k in range(4):
                B.ball("planter_leaves", (rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), s * 0.8 + 1.25 + rnd.uniform(-0.1, 0.25)),
                       rnd.uniform(0.28, 0.4), M.green if k % 2 else M.green2, sub=2, **P)
        else:
            for k in range(5):
                B.ball("planter_shrub", (rnd.uniform(-0.15, 0.15), rnd.uniform(-0.15, 0.15), s * 0.8 + 0.15), 0.18, M.green2, sub=2, **P)
        return
    if kind == "bus_stop":
        # shelter: back glass panel at +x, roof, bench (decor), route sign. Length along local y.
        L = float(p.get("panjang", 3.0))
        frame = B.mat("shelter_frame", B.srgb((70, 74, 80)), 0.35, metal=0.7)
        glass = __import__("kit").glass_mat("shelter_glass", (0.85, 0.92, 0.95), 0.05)
        for dy in (-L / 2, L / 2):
            B.box("shelter_post", (0.35, dy, 1.25), (0.06, 0.06, 2.5), frame, **P)
        B.box("shelter_glass", (0.35, 0, 1.3), (0.02, L - 0.08, 1.9), glass, bevel=0, **P)
        B.box("shelter_roof", (0.0, 0, 2.52), (0.95, L + 0.2, 0.06), frame, **P)
        B.box("shelter_bench", (0.15, 0, 0.45), (0.36, L * 0.7, 0.04), B.mat("bench_slat", B.srgb(OAK), 0.5), **P)
        for dy in (-L * 0.3, L * 0.3):
            B.box("bench_leg", (0.15, dy, 0.22), (0.05, 0.05, 0.44), frame, **P)
        B.box("ad_panel", (0.36, L / 2 - 0.55, 1.25), (0.06, 0.9, 1.5), B.glow("ad_light", (0.95, 0.95, 0.92), 3 if env["gelap"] else 1.2), **P)
        B.box("ad_print", (0.325, L / 2 - 0.55, 1.25), (0.004, 0.8, 1.38), B.mat("ad_print", B.srgb((66, 104, 148)), 0.6), bevel=0, **P)
        B.cyl("stop_pole", (-0.4, -L / 2 - 0.3, 1.3), 0.03, 2.6, frame, verts=8, **P)
        B.box("stop_sign", (-0.4, -L / 2 - 0.3, 2.45), (0.04, 0.45, 0.32), B.mat("stop_sign_blue", B.srgb((30, 92, 168)), 0.4), **P)
        t = B.text("BUS", (-0.43, -L / 2 - 0.3, 2.45), 0.14, B.mat("sign_white", (0.95, 0.95, 0.95), 0.4), -1)
        t.parent = root
        t.location = (-0.43, -L / 2 - 0.3, 2.45)
        return
    if kind == "hydrant":
        if A.place("fire_hydrant", (0, 0, 0), float(p.get("putar", 0)), parts=p.get("varian"), parent=root):
            return
        red = B.mat("hydrant_red", c((188, 36, 30)), 0.45)
        B.cyl("hydrant_body", (0, 0, 0.3), 0.1, 0.5, red, verts=16, **P)
        B.cyl("hydrant_base", (0, 0, 0.04), 0.14, 0.08, red, verts=16, **P)
        B.ball("hydrant_cap", (0, 0, 0.56), 0.105, red, **P)
        for sy in (-1, 1):
            B.cyl("hydrant_nozzle", (0, sy * 0.12, 0.38), 0.045, 0.08, red, rot=(math.radians(90), 0, 0), verts=12, **P)
        return
    raise ValueError(f"modern prop '{kind}' not implemented")
