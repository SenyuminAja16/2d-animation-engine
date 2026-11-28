"""Location 'city_street' (studio Style 01, international) -- VISUAL OVERHAUL kit (2026-11-28).

A dense downtown block: modular apartment facades (CC0 kit, re-skinned plaster colours / red brick) with storefronts,
fire escapes, AC units and wall lights; classic street lamps, hydrants, bins, benches, utility boxes, manholes,
parked cars at the kerb; a modelled skyline beyond; real sky (HDRI) with a sun aligned to it.

Coordinates unchanged (existing productions keep working): asphalt x=-4..4, sidewalks x=+-4..+-7.5 (0.15 m kerb),
facades at x=+-7.5, street along Y (-25..90), crosswalk at y=crosswalk_y (default 6), lamp poles at x=+-4.5.
Options: shop_names (list), crosswalk_y, bus_stop (bool), lamps_left / lamps_right (y lists),
         color_palette (warm|cool), parked_cars (bool, default true), storeys [min, max] (default [3, 5]),
         fire_escapes (bool, default true), dressing (0..1), street_trees (bool, default true),
         feature = the story's hero shop {kind: cafe|grocer|florist|plain, side: left|right, y, name, sign: [lines],
                   sign_at: [x, y], sign_rot, tables, blade}.
Street life (streetscape.py): every shop dresses its pavement by type (cafe terrace, fruit stand, florist), the kerb
carries trees, bike hoops, newspaper boxes, parking signs, bins and hydrants."""
import math
import random

import assetlib as A
import bl_utils as B
import kit
import pbr
import streetscape as SS

SHOPS = ["CAFE", "BOOKS", "PHARMACY", "BAKERY", "FLOWERS", "DELI", "BIKES", "RECORDS", "GROCERY", "TAILOR",
         "NOODLE BAR", "OPTICIAN", "GALLERY", "LAUNDROMAT", "TEA HOUSE", "HARDWARE"]
Y0, Y1 = -25, 90
FX = 7.5                                    # facade plane |x|
BAY = 3.0                                   # facade kit bay width (m) == storey height
FAC = "modular_urban_apartments_facade"
PAINT = {"warm": [(0.86, 0.8, 0.68), (0.62, 0.68, 0.58), (0.86, 0.66, 0.42), (0.9, 0.88, 0.84), (0.7, 0.44, 0.36)],
         "cool": [(0.6, 0.66, 0.74), (0.88, 0.88, 0.86), (0.5, 0.58, 0.6), (0.74, 0.78, 0.84), (0.42, 0.44, 0.5)]}
AWNING = [(40, 74, 62), (150, 46, 48), (36, 52, 86), (196, 150, 60), (60, 60, 64)]
WINDOWS = ["centered_large", "centered_small", "centered_double"]

FOREGROUND = ["street_lamp_01", "fire_hydrant", "metal_trash_can"]   # shot.foreground: auto

LOOK = {
    # 'sunny storefront' profile: warm low-ish key sun raking the left (shop) side, deep blue sky fill, a cool shade side,
    # character faces lifted (ambient floor) so every skin tone reads in shade; colour comes from awnings/fruit/flowers
    # sun from the north-east, 40 deg up, raking down the street (light travels -y, -x): clears the right-hand roofs
    # so the left (shop) pavement is sunlit, rims characters in north-facing shots, side-lights faces in west-facing
    # ones; the HDRI is rotated so its sun glow sits where the light comes from (kloofendal rz0 = 235.6)
    "pagi":  {"hdri": "kloofendal_48d_partly_cloudy_puresky", "hdri_putar": 80, "hdri_kuat": 0.9, "hdri_latar": 1.1,
              "hdri_saturasi": 1.35, "hdri_matahari": False, "elev_matahari": 40, "azim_matahari": 155,
              "kuat_matahari": 7.5, "warna_matahari": [1.0, 0.86, 0.68], "eksposur": 0.3, "efek": [],
              "tokoh_cahaya": {"ambien": [0.74, 0.72, 0.74], "gain": 1.25, "batas": 1.05, "tint_lampu": 0.4}},
    "siang": {"hdri": "kloofendal_48d_partly_cloudy_puresky", "hdri_putar": 195, "hdri_kuat": 0.9, "hdri_latar": 1.1,
              "hdri_saturasi": 1.35, "hdri_matahari": False, "elev_matahari": 52, "azim_matahari": 36,
              "kuat_matahari": 7.5, "warna_matahari": [1.0, 0.92, 0.8], "eksposur": 0.15, "efek": [],
              "tokoh_cahaya": {"ambien": [0.74, 0.73, 0.74], "gain": 1.1, "batas": 1.05, "tint_lampu": 0.3}},
    "senja": {"hdri": "the_sky_is_on_fire", "hdri_putar": 24, "hdri_kuat": 0.8, "hdri_latar": 1.25, "hdri_saturasi": 1.25,
              "hdri_matahari": False, "elev_matahari": 7, "azim_matahari": 182, "kuat_matahari": 6.0, "eksposur": 0.25,
              "efek": []},            # golden hour straight down the street: backlight, long shadows, glowing far end
    "malam": {"hdri": "shanghai_bund", "hdri_putar": 0, "hdri_kuat": 0.35, "hdri_latar": 0.6, "hdri_matahari": False,
              "kuat_matahari": 0.1, "eksposur": 0.3},
}


# ------------------------------------------------------------------ helpers
def _frame(sx, y_lo, y_hi):
    """facade placement for a bay spanning y_lo..y_hi on side sx: (origin y, rotation). Kit pieces face -Y with their
    origin at the right-bottom-front corner; rot 90 faces +x (left side), -90 faces -x (right side)."""
    return (y_hi, 90.0) if sx < 0 else (y_lo, -90.0)


def _skins(env, palette):
    """per-building wall skins: kit plaster (as authored), tinted plasters, red brick (PBR, wall-projected)"""
    out = [None]
    if not A.available(FAC):
        return out
    A.part_collection(FAC, ["wall_standard_standard_01"], "origin")
    import bpy
    base = next((m for m in bpy.data.materials if FAC in m.name and "plaster" in m.name), None)
    if base is not None:
        out += [{"_plaster": A.tinted(base, c, repaint=True)} for c in PAINT.get(palette, PAINT["warm"])]
    brick = pbr.material("street_brick", "red_brick_03", tile=None, coords="wall", rough=0.85, normal=1.0, antitile=0.3,
                         macro=0.12, ao=0.6, sat=1.1)
    if brick is not None:
        out.insert(3, {"_plaster": brick})
    return out


def _interior_mat(night, seed):
    """what you see behind the window glass: a dark room, some windows lit at night"""
    import backdrop
    return backdrop._tower_mat(f"room_behind{seed}", "stone", (0.05, 0.045, 0.04), night, (0.0, 0.0, 0.0), 1e5, 2e5,
                               lit=0.4, seed=seed)


def _building(env, rnd, sx, y0, nb, storeys, skin, shop, name, mats, dens, fire_escape, plain_awning=True):
    """one building of nb bays starting at y0 on side sx. -> (y_end, info)"""
    night = env["gelap"]
    wtype = rnd.choice(WINDOWS)
    y1 = y0 + nb * BAY
    xf = sx * FX
    top = storeys * BAY
    # massing behind the facade: interior backing (dark rooms / lit at night), then the building body & roof
    z0 = BAY if shop else 0.0                                              # shops: open ground floor (see _shopfront)
    B.box("room_backing", (sx * (FX + 0.7), (y0 + y1) / 2, (z0 + top) / 2), (0.05, nb * BAY, top - z0), mats["rooms"], bevel=0)
    body = mats["side"] if skin is None else next(iter(skin.values()))
    B.box("building_body", (sx * (FX + 6.5), (y0 + y1) / 2, (z0 + top) / 2), (11.5, nb * BAY - 0.02, top - z0), body, bevel=0)
    if shop:
        B.box("building_body", (sx * (FX + 7.3), (y0 + y1) / 2, BAY / 2), (9.9, nb * BAY - 0.02, BAY), body, bevel=0)
        for yy in (y0 + 0.1, y1 - 0.1):
            B.box("shop_side", (sx * (FX + 1.2), yy, BAY / 2), (2.4, 0.2, BAY), mats["shop_back"], bevel=0)
    B.box("roof", (sx * (FX + 4.0), (y0 + y1) / 2, top + 0.05), (8.0, nb * BAY, 0.1), mats["roof"], bevel=0)
    for yy in (y0 + 0.02, y1 - 0.02):                                     # close the gap facade -> body at the ends
        B.box("building_end", (sx * (FX + 0.4), yy, top / 2), (0.75, 0.04, top), body, bevel=0)
    door_bay = rnd.randrange(nb)
    for k in range(nb):
        oy, rot = _frame(sx, y0 + k * BAY, y0 + (k + 1) * BAY)
        for s in range(storeys):
            z = s * BAY
            if s == 0:
                if shop:
                    continue
                if k == door_bay:
                    A.place(FAC, (xf, oy, z), rot, parts=["wall_door_centered_large_01", "door_centered_large_01"],
                            anchor="origin", skin=skin)
                    A.place("security_light", A.local_to_world((xf, oy, 0), rot, (-1.5, 0.05, 3.1)), rot)
                    if night:
                        p = A.local_to_world((xf, oy, 0), rot, (-1.5, -0.45, 2.75))
                        B.light("POINT", p, 40, (1.0, 0.76, 0.48), 0.08)
                else:
                    A.place(FAC, (xf, oy, z), rot, parts=["wall_standard_standard_01"], anchor="origin", skin=skin)
                    r = rnd.random()
                    if r < 0.35:
                        A.place("rollershutter_door", A.local_to_world((xf, oy, 0), rot, (-1.5, -0.02, 0)), rot,
                                parts="graffiti" if rnd.random() < 0.35 else "plain", scale=1.15)
                    elif r < 0.55:
                        A.place("utility_box_01", A.local_to_world((xf, oy, 0), rot, (-1.5, -0.3, 0)), rot)
                A.place(FAC, (xf, oy, 0), rot, parts=["base_standard_01"], anchor="origin", skin=skin)
                continue
            suf = "_01" if s == 1 else ("_03" if s == storeys - 1 else "_02")
            A.place(FAC, (xf, oy, z), rot, parts=[f"wall_window_{wtype}{suf}", f"window_{wtype}{suf}"], anchor="origin",
                    skin=skin)
            if 0 < s < storeys - 1 and rnd.random() < 0.18 * dens:        # AC unit under a window
                A.place("exterior_aircon_unit", A.local_to_world((xf, oy, 0), rot, (-0.75 - rnd.random() * 1.2, -0.3, z + 0.15)),
                        rot, parts="rusted" if rnd.random() < 0.4 else "clean")
        # band course between shop level and the flats, cornice + crown on top
        A.place(FAC, (xf, oy, BAY - 0.25), rot, parts=["dado_standard_standard_01"], anchor="origin", skin=skin)
        A.place(FAC, (xf, oy, top - 0.2), rot, parts=["cornice_standard_standard_01"], anchor="origin", skin=skin)
        A.place(FAC, (xf, oy, top), rot, parts=["crown_standard_standard_01"], anchor="origin", skin=skin)
    if shop:
        _shopfront(env, rnd, sx, y0, y1, name, mats, awning=plain_awning)
    if fire_escape and storeys >= 3 and nb >= 2 and A.available("modular_fire_escape"):
        _fire_escape(sx, y0 + BAY * (1 + rnd.randrange(nb - 1)), storeys, rnd)
    return y1


def _fire_escape(sx, yc, storeys, rnd):
    rot = 90.0 if sx < 0 else -90.0
    out = 0.72                                          # asset centre -> wall distance (wall side at local +y 0.77)
    x = sx * (FX - out)
    for s in range(1, storeys):
        deck = s * BAY + 0.02
        A.place("modular_fire_escape", (x, yc, deck - 0.77), rot, parts=["modular_fire_escape_platform_bottom"])
        A.place("modular_fire_escape", (x, yc, deck), rot, parts=["modular_fire_escape_railing_bottom"])
        if s < storeys - 1:
            A.place("modular_fire_escape", (x, yc + 0.0, deck), rot, parts=["modular_fire_escape_stairs"])


def _shopfront(env, rnd, sx, y0, y1, name, mats, awning=True):
    """ground-floor shop across the building: glass, mullions, lit interior with shelves, fascia sign, awning"""
    night = env["gelap"]
    nx = -sx
    xf = sx * FX
    w = y1 - y0
    yc = (y0 + y1) / 2
    gw = w - 0.5
    B.box("shop_pier", (xf + sx * 0.05, y0 + 0.12, 1.5), (0.3, 0.24, 3.0), mats["stone"])
    B.box("shop_pier", (xf + sx * 0.05, y1 - 0.12, 1.5), (0.3, 0.24, 3.0), mats["stone"])
    B.box("shop_interior", (xf + sx * 2.2, yc, 1.4), (0.05, gw, 2.8), mats["shop_back"], bevel=0)
    B.box("shop_floor", (xf + sx * 1.1, yc, 0.01), (2.2, gw, 0.02), mats["shop_floor"], bevel=0)
    B.box("shop_ceiling", (xf + sx * 1.1, yc, 2.78), (2.2, gw, 0.04),
          B.glow("shop_ceiling_light", (1.0, 0.86, 0.66), 3.0 if night else 1.6), bevel=0)
    for k in range(max(1, int(gw / 1.6))):                                # shelves with goods
        yy = y0 + 0.5 + (k + 0.5) * gw / max(1, int(gw / 1.6))
        B.box("shop_shelf", (xf + sx * 1.9, yy, 0.9), (0.4, 1.2, 1.8), mats["shelf"])
        for zz in (0.5, 0.95, 1.4):
            B.box("goods", (xf + sx * 1.75, yy, zz + 0.12), (0.2, 1.05, 0.22), mats["goods"][(k + int(zz * 10)) % 3], bevel=0)
    B.box("shop_glass", (xf + nx * 0.02, yc, 1.55), (0.02, gw, 2.5), mats["glass"], bevel=0)
    n = max(2, int(gw / 1.4))
    for k in range(n + 1):
        B.box("shop_mullion", (xf + nx * 0.03, y0 + 0.25 + k * gw / n, 1.55), (0.06, 0.05, 2.55), mats["frame"])
    B.box("shop_frame_top", (xf + nx * 0.03, yc, 2.84), (0.08, gw + 0.05, 0.08), mats["frame"])
    B.box("shop_stallriser", (xf + nx * 0.02, yc, 0.15), (0.1, gw, 0.3), mats["frame"])
    sign = mats["sign"][rnd.randrange(len(mats["sign"]))]
    B.box("fascia", (xf + nx * 0.06, yc, 3.05), (0.1, gw, 0.42), sign)
    t = B.text(name, (xf + nx * 0.12, yc, 3.05), 0.27, B.glow("sign_letters", (1.0, 0.97, 0.9), 6) if night
               else B.mat("sign_letters_day", (0.97, 0.96, 0.92), 0.4), nx)
    t.data.body = name
    if awning and rnd.random() < 0.65:                                    # sloped fabric awning
        B.box("awning", (xf + nx * 0.62, yc, 2.62), (1.25, gw, 0.04), mats["awning"][rnd.randrange(len(mats["awning"]))],
              rot=(0, math.radians(-16 * sx), 0))
    if night:
        B.light("AREA", (xf + sx * 1.0, yc, 2.6), 120, (1.0, 0.86, 0.66)).data.size = 1.5


def _lamp(env, x, y, sx):
    if not A.place("street_lamp_01", (x, y, 0.15), 90 if sx < 0 else -90):
        B.cyl("lamp_pole", (x, y, 2.0), 0.06, 4.0, B.mat("lamp_black", (0.02, 0.02, 0.02), 0.4), verts=10)
    if env["malam"]:
        B.light("POINT", (x, y, 3.6), 260, (1.0, 0.78, 0.5), 0.12)


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 13))
    info = {"lamps": [], "steam": [], "bulbs": []}
    night = env["malam"]
    dens = float(cfg.get("dressing", 1.0))
    asphalt = kit.ground_mat("city_asphalt", (0.05, 0.05, 0.055) if night else (0.13, 0.13, 0.14), env["basah"], pbr="asphalt_02", tile=2.2)
    walk = kit.ground_mat("city_sidewalk", (0.38, 0.38, 0.37) if night else (0.7, 0.63, 0.54), env["basah"] * 0.6, var=0.06,
                          pattern="paving", cracks=False, pbr="concrete_pavers_02", tile=1.4)
    kerb = B.mat("granite_kerb", (0.42, 0.42, 0.42), 0.6)
    B.box("asphalt", (0, (Y0 + Y1) / 2, -0.05), (8, Y1 - Y0 + 260, 0.1), asphalt, bevel=0)
    for sx in (-1, 1):
        B.box("sidewalk", (sx * 5.75, (Y0 + Y1) / 2, 0.075), (3.5, Y1 - Y0, 0.15), walk, bevel=0)
        B.box("kerb", (sx * 4.05, (Y0 + Y1) / 2, 0.09), (0.14, Y1 - Y0, 0.18), kerb)
    paint = B.mat("road_paint", (0.8, 0.79, 0.74), 0.55)
    for y in range(Y0, Y1, 6):
        B.box("lane_dash", (0, y, 0.003), (0.12, 3.0, 0.01), paint, bevel=0)
    for sx in (-1, 1):                                                      # parking lane edge
        B.box("lane_edge", (sx * 2.2, (Y0 + Y1) / 2, 0.003), (0.1, Y1 - Y0, 0.01), paint, bevel=0)
    cw = float(cfg.get("crosswalk_y", 6.0))
    for k in range(9):
        B.box("crosswalk", (-3.6 + k * 0.9, cw, 0.004), (0.5, 3.0, 0.01), paint, bevel=0)
    for sx in (-1, 1):
        B.box("stop_line", (sx * 2.0, cw - 2.0 * sx, 0.004), (3.8, 0.3, 0.01), paint, bevel=0)
    for y in (cw + 9.0, cw - 13.0, cw + 30.0):
        A.place("water_manhole_cover", (rnd.uniform(-1.6, 1.6), y, 0.0), rnd.uniform(0, 90))

    mats = {
        "rooms": _interior_mat(env["gelap"], 3),
        "side": B.mat("building_side", B.srgb((206, 196, 180)), 0.9),
        "roof": B.mat("roof_tar", (0.06, 0.06, 0.065), 0.9),
        "stone": B.mat("shop_stone", B.srgb((70, 66, 62)), 0.6),
        "frame": B.mat("shop_frame", B.srgb((30, 32, 34)), 0.35, metal=0.6),
        "glass": kit.glass_mat("shop_window", (0.9, 0.95, 0.98), 0.03),
        # interior back wall: warm and dim by day (a lit white box read as an empty gallery), glowing at night
        "shop_back": B.mat("shop_back", B.srgb((196, 172, 142)), 0.8, B.srgb((255, 226, 186)), 0.8 if env["gelap"] else 0.12),
        "shop_floor": B.mat("shop_floor", B.srgb((150, 130, 110)), 0.4),
        "shelf": B.mat("shop_shelf", B.srgb((190, 160, 120)), 0.6),
        "goods": [B.mat(f"goods{i}", B.srgb(c), 0.6) for i, c in enumerate([(200, 80, 60), (60, 120, 170), (230, 200, 90)])],
        "sign": [B.mat(f"fascia{i}", B.srgb(c), 0.5) for i, c in enumerate([(28, 32, 38), (90, 36, 32), (24, 60, 50), (40, 50, 90)])],
        "awning": [B.mat(f"awning{i}", B.srgb(c), 0.9) for i, c in enumerate(AWNING)],
    }
    skins = _skins(env, cfg.get("color_palette", "warm"))
    names = list(cfg.get("shop_names", SHOPS))
    rnd.shuffle(names)
    smin, smax = cfg.get("storeys", [3, 5])
    feat = dict(cfg.get("feature") or {})
    fside = {"left": -1, "right": 1}.get(feat.get("side"), feat.get("side", -1))
    lamps = {-1: cfg.get("lamps_left", [4, 22, 40, 58]), 1: cfg.get("lamps_right", [13, 31, 49, 67])}
    shops = {-1: [], 1: []}
    i = 0
    for sx in (-1, 1):
        y = Y0 + (0 if sx < 0 else 1.5)
        while y < Y1:
            nb = rnd.randint(2, 5)
            shop = rnd.random() < 0.7
            name = names[i % len(names)]
            hero = bool(feat) and sx == fside and y <= float(feat.get("y", 6.0)) < y + nb * BAY
            if hero:                                    # the story's shop: always a shop, wide enough for its frontage
                shop, nb = True, max(nb, 3, int((float(feat.get("y", 6.0)) - y) // BAY) + 2)
                name = feat.get("name", name)
            kind = (feat.get("kind") or SS.kind_for(name)) if hero else SS.kind_for(name)
            y0 = y
            y = _building(env, rnd, sx, y, nb, rnd.randint(smin, smax), skins[i % len(skins)], shop, name,
                          mats, dens, cfg.get("fire_escapes", True) and rnd.random() < 0.45, plain_awning=kind == "plain")
            if shop and dens > 0:
                SS.frontage(kind, env, rnd, sx, FX, 0.15, y0, y, name, avoid, feat if hero else None)
                if kind != "plain":
                    shops[sx].append((y0, y))
            i += 1
    for sx in (-1, 1):
        for y in lamps[sx]:
            _lamp(env, sx * 4.5, y, sx)
    clear = lambda x, y, r=0.9: not any(abs(x - a[0]) < r and abs(y - a[1]) < r for a in avoid)  # noqa: E731
    cw_y = float(cfg.get("crosswalk_y", 6.0))
    for sx in (-1, 1):                                  # kerb zone: trees, bike hoops, news boxes, signs, bins
        if dens > 0:
            SS.kerb(env, rnd, sx, 0.15, 4.0, (Y0 + 3, Y1 - 2), avoid, lamps[sx], shops[sx], cw_y,
                    trees=cfg.get("street_trees", True), dens=dens)
    if cfg.get("parked_cars", True):
        for sx in (-1, 1):
            for y in range(Y0 + 8, Y1 - 10, 11):
                if rnd.random() < 0.35 or not clear(sx * 3.0, y, 2.6) or abs(y - cw) < 6:
                    continue
                kit.build_prop({"jenis": "mobil", "posisi": [sx * 3.05, y + rnd.uniform(-1.5, 1.5)], "arah": 90 if sx > 0 else 270,
                                "warna": rnd.choice(["putih", "merah", "biru", "hitam", "silver"])}, M, env, info)
    if cfg.get("bus_stop", False):
        p = {"jenis": "bus_stop", "posisi": [-5.6, 20.0], "arah": 180, "panjang": 3.0, "nama": "bus_stop"}
        if clear(-5.6, 20.0, 1.8):
            kit.build_prop(p, M, env, info)
    import backdrop
    backdrop.skyline(env, seed=int(cfg.get("acak", 13)) + 5, x_span=(-200.0, 200.0), y_range=(Y1 + 8.0, Y1 + 300.0),
                     ground_z=-0.12, count=60, keep_clear=(-12.0, 12.0), height_bias=8.0)
    backdrop.skyline(env, seed=int(cfg.get("acak", 13)) + 9, x_span=(-130.0, 130.0), y_range=(Y0 - 40.0, Y1 + 20.0),
                     ground_z=-0.12, count=50, keep_clear=(-24.0, 24.0), height_bias=14.0, ground=False)
    # bounce light (sunlit pavement/facades -> shade side, under awnings) around where stories are staged
    fy = float(feat.get("y", cw_y)) if feat else cw_y
    info["lookdev"] = {"samples": 64, "gi_jarak": 6.0, "probe_bounds": (-7.6, 7.6, fy - 14.0, fy + 14.0, 0.0, 9.0)}
    return info
