"""Location 'city_street' (studio Style 01, international): downtown street -- glass storefronts with English
signage, mid-rise facades, crosswalk, LED street lamps, planters, bus stop, hydrant.

Coordinates (same convention as jalan_kota): asphalt x=-4..4, sidewalks x=+-4..+-7 (0.15 m kerb),
storefronts at x=+-7.5, street runs along Y (-25..90). Crosswalk at y=crosswalk_y (default 6).
Options: shop_names (list), crosswalk_y, bus_stop (bool), lamps_left / lamps_right (y lists), color_palette (warm|cool)."""
import math
import random

import bl_utils as B
import kit

SHOPS = ["CAFE", "BOOKS", "PHARMACY", "BAKERY", "FLOWERS", "DELI", "BIKES", "RECORDS", "GROCERY", "TAILOR",
         "NOODLE BAR", "OPTICIAN", "GALLERY", "LAUNDROMAT", "TEA HOUSE", "HARDWARE"]
Y0, Y1 = -25, 90
FACADES = {"warm": [(196, 110, 82), (232, 214, 186), (150, 92, 70), (214, 190, 150), (120, 110, 100), (236, 228, 214)],
           "cool": [(120, 136, 150), (208, 212, 214), (86, 96, 110), (176, 186, 190), (60, 66, 74), (226, 228, 228)]}
AWNING = [(40, 74, 62), (150, 46, 48), (36, 52, 86), (196, 150, 60), (60, 60, 64)]


def _led_lamp(M, env, x, y, side):
    """slim LED street lamp: tapered pole + flat head; cool-white at night (no large glow sprites)"""
    pole = M.pole
    B.cyl("led_pole", (x, y, 3.0), 0.06, 6.0, pole, verts=10)
    B.box("led_arm", (x - side * 0.7, y, 6.0), (1.4, 0.07, 0.06), pole)
    head = B.glow("led_head", (0.88, 0.94, 1.0), 18) if env["malam"] else B.mat("led_head_off", (0.8, 0.82, 0.84), 0.3)
    B.box("led_head", (x - side * 1.35, y, 5.97), (0.6, 0.22, 0.05), head)
    if env["malam"]:
        s = B.light("SPOT", (x - side * 1.35, y, 5.9), 900, (0.86, 0.92, 1.0), 0.12, spot=(math.radians(120), 0.8))
        B.light("POINT", (x - side * 1.35, y, 5.6), 30, (0.86, 0.92, 1.0), 0.3)
        return s
    return None


def _storefront(M, env, rnd, sx, y, w, h, wall_m, name, glass, frame, awning_m, sign_m, night):
    fx, nx = sx * 7.5, -sx
    B.box("facade", (sx * 10.5, y + w / 2, h / 2), (6, w - 0.12, h), wall_m)
    gw = w - 0.6
    # ground-floor shopfront: dark interior box + glass + slim frame + door
    B.box("shop_interior", (fx + sx * 0.6, y + w / 2, 1.5), (1.0, gw, 2.9),
          B.glow("shop_glow", (1.0, 0.86, 0.66), 2.2) if night else B.mat("shop_inside", (0.16, 0.14, 0.12), 0.8))
    B.box("shop_glass", (fx + sx * 0.02, y + w / 2, 1.5), (0.02, gw, 2.9), glass, bevel=0)
    for k in range(3):
        B.box("shop_mullion", (fx, y + 0.3 + k * gw / 2, 1.5), (0.06, 0.05, 2.95), frame)
    B.box("shop_frame_top", (fx, y + w / 2, 2.98), (0.08, gw + 0.05, 0.08), frame)
    B.box("shop_stallriser", (fx, y + w / 2, 0.2), (0.1, gw, 0.4), frame)
    # fascia sign with the shop name (English), lit at night
    B.box("fascia", (fx + nx * 0.04, y + w / 2, 3.35), (0.08, gw, 0.55), sign_m)
    t = B.text(name, (fx + nx * 0.1, y + w / 2, 3.35), 0.32, B.glow("sign_letters", (1.0, 0.97, 0.9), 6) if night
               else B.mat("sign_letters_day", (0.97, 0.96, 0.92), 0.4), nx)
    t.data.body = name
    if rnd.random() < 0.6:                                                  # fabric awning
        B.box("awning", (fx + nx * 0.55, y + w / 2, 3.0), (1.1, gw, 0.04), awning_m, rot=(0, math.radians(-14 * sx), 0))
    # upper floors: window grid
    for f in range(1, int((h - 3.8) / 2.9) + 1):
        z = 3.8 + (f - 0.5) * 2.9
        n = max(2, int(w / 1.6))
        for k in range(n):
            wy = y + (k + 0.5) * w / n
            lit = night and rnd.random() < 0.45
            B.box("upper_window", (fx + nx * 0.02, wy, z), (0.04, w / n * 0.55, 1.5),
                  M.win_on[rnd.randrange(len(M.win_on))] if lit else M.win_off, bevel=0)
            B.box("window_sill", (fx + nx * 0.06, wy, z - 0.8), (0.08, w / n * 0.6, 0.05), frame)


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 13))
    info = {"lamps": [], "steam": [], "bulbs": []}
    night = env["malam"]
    asphalt = kit.ground_mat("city_asphalt", (0.05, 0.05, 0.055) if night else (0.12, 0.12, 0.13), env["basah"], pbr="asphalt_02", tile=2.2)
    walk = kit.ground_mat("city_sidewalk", (0.38, 0.38, 0.37) if night else (0.6, 0.6, 0.58), env["basah"] * 0.6, var=0.06,
                          pattern="paving", cracks=False, pbr="concrete_pavers_02", tile=1.4)
    kerb = B.mat("granite_kerb", (0.42, 0.42, 0.42), 0.6)
    B.box("asphalt", (0, (Y0 + Y1) / 2, -0.05), (8, Y1 - Y0, 0.1), asphalt)
    for sx in (-1, 1):
        B.box("sidewalk", (sx * 5.5, (Y0 + Y1) / 2, 0.075), (3, Y1 - Y0, 0.15), walk)
        B.box("kerb", (sx * 4.05, (Y0 + Y1) / 2, 0.09), (0.14, Y1 - Y0, 0.18), kerb)
    paint = B.mat("road_paint", (0.82, 0.82, 0.78), 0.5)
    for y in range(Y0, Y1, 6):                                              # dashed centre line
        B.box("lane_dash", (0, y, 0.003), (0.12, 3.0, 0.01), paint, bevel=0)
    cw = float(cfg.get("crosswalk_y", 6.0))
    for k in range(9):                                                      # zebra crosswalk
        B.box("crosswalk", (-3.6 + k * 0.9, cw, 0.004), (0.5, 3.0, 0.01), paint, bevel=0)
    for sx in (-1, 1):
        B.box("stop_line", (sx * 2.0, cw - 2.0 * sx, 0.004), (3.8, 0.3, 0.01), paint, bevel=0)

    pal = FACADES.get(cfg.get("color_palette", "warm"), FACADES["warm"])
    walls = [kit.wall_mat(f"facade{i}", B.srgb(c), grime=0.15, pbr=None, rough=0.85) for i, c in enumerate(pal)]
    glass = kit.glass_mat("shop_window", (0.86, 0.92, 0.96), 0.03)
    frame = B.mat("shop_frame", B.srgb((40, 42, 46)), 0.35, metal=0.5)
    awn = [B.mat(f"awning{i}", B.srgb(c), 0.9) for i, c in enumerate(AWNING)]
    signs = [B.mat(f"fascia{i}", B.srgb(c), 0.5) for i, c in enumerate([(30, 34, 40), (60, 40, 34), (24, 52, 46), (80, 70, 60)])]
    names = list(cfg.get("shop_names", SHOPS))
    rnd.shuffle(names)
    i = 0
    for sx in (-1, 1):
        y = Y0
        while y < Y1:
            w = rnd.uniform(5, 8)
            h = rnd.uniform(9, 16)
            _storefront(M, env, rnd, sx, y, w, h, walls[i % len(walls)], names[i % len(names)], glass, frame,
                        awn[i % len(awn)], signs[i % len(signs)], night)
            y += w
            i += 1
    for sx, ys in ((-1, cfg.get("lamps_left", [4, 22, 40, 58])), (1, cfg.get("lamps_right", [13, 31, 49, 67]))):
        for y in ys:
            _led_lamp(M, env, sx * 4.5, y, sx)
    # street furniture on the sidewalks (skipped near characters)
    furn = [{"jenis": "planter", "posisi": [-6.2, y], "ukuran": 0.7} for y in (-6, 10, 26, 44)] + \
           [{"jenis": "planter", "posisi": [6.2, y], "ukuran": 0.7} for y in (0, 18, 36, 54)] + \
           [{"jenis": "hydrant", "posisi": [4.6, 9.0]}, {"jenis": "tong_sampah", "posisi": [-4.6, 15.0]}]
    if cfg.get("bus_stop", True):
        furn.append({"jenis": "bus_stop", "posisi": [-5.6, 20.0], "arah": 180, "panjang": 3.0, "nama": "bus_stop"})
    for p in furn:
        if any(abs(p["posisi"][0] - a[0]) < 0.9 and abs(p["posisi"][1] - a[1]) < 0.9 for a in avoid):
            continue
        kit.build_prop(dict(p), M, env, info)
    # skyline far end + sky fill
    for k in range(8):
        h = rnd.uniform(25, 60)
        B.box("far_tower", (rnd.uniform(-20, 20), Y1 + 20 + k * 6, h / 2), (rnd.uniform(6, 10), 6, h),
              B.mat(f"far_tower{k % 3}", [(0.3, 0.34, 0.4), (0.4, 0.42, 0.46), (0.25, 0.28, 0.32)][k % 3], 0.8))
    if not night:
        B.light("AREA", (0, 4, 8), 300, (0.95, 0.97, 1.0)).data.size = 12
    return info
