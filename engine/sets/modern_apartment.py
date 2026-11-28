"""Location 'modern_apartment' (studio Style 01, international): open-plan city apartment -- living area + kitchen,
floor-to-ceiling window with a skyline view that follows time & weather, oak floor, warm-white walls.

Coordinates: floor x=-4.4..4.4, y=-11..5 (window wall at y=5, cameras look toward +y), ceiling 2.9 m.
Options (story.yaml latar / production setting.options):
  layout       living_kitchen (default) | living | kitchen | empty
  wall_color   / warna_dinding   colour name or [r,g,b]
  accent_color                    left wall accent (default sage)
  city_view    true|false        skyline outside the window
Props from the layout are skipped near character start positions (avoid), like dalam_rumah."""
import math
import random

import bl_utils as B
import kit
from palette import to_rgb

W, YB, YF, H = 4.4, 5.0, -11.0, 2.9
WX0, WX1, WZ0, WZ1 = -3.7, 0.5, 0.25, 2.7          # window opening on the back wall

LAYOUTS = {
    "living_kitchen": [
        {"jenis": "modern_sofa", "posisi": [-3.55, 2.3], "arah": 180, "nama": "sofa"},
        {"jenis": "meja", "posisi": [-2.45, 2.3], "ukuran": [1.0, 0.55], "tinggi": 0.42, "taplak": False, "isi": False,
         "warna": [176, 134, 92], "nama": "coffee_table"},
        {"jenis": "karpet", "posisi": [-2.5, 2.2], "warna": [150, 160, 146]},
        {"jenis": "floor_lamp", "posisi": [-3.9, 4.3]},
        {"jenis": "wall_art", "posisi": [-4.37, 2.3], "arah": 180, "ukuran": [1.1, 0.7], "tinggi": 1.65, "motif": 0},
        {"jenis": "kitchen_island", "posisi": [1.7, 2.3], "arah": 90, "ukuran": [1.9, 0.85], "nama": "island"},
        {"jenis": "coffee_machine", "posisi": [2.4, 2.5], "arah": 90, "tinggi": 0.92},
        {"jenis": "bar_stool", "posisi": [1.2, 2.95]},
        {"jenis": "bar_stool", "posisi": [2.1, 2.95]},
        {"jenis": "bookshelf", "posisi": [4.2, -0.6], "arah": 0, "lebar": 1.3},
        {"jenis": "planter", "posisi": [4.0, 1.0], "ukuran": 0.45, "pohon": True},
    ],
    "living": [
        {"jenis": "modern_sofa", "posisi": [-3.55, 2.3], "arah": 180, "nama": "sofa"},
        {"jenis": "meja", "posisi": [-2.45, 2.3], "ukuran": [1.0, 0.55], "tinggi": 0.42, "taplak": False, "isi": False,
         "warna": [176, 134, 92], "nama": "coffee_table"},
        {"jenis": "karpet", "posisi": [-2.5, 2.2], "warna": [150, 160, 146]},
        {"jenis": "floor_lamp", "posisi": [-3.9, 4.3]},
        {"jenis": "wall_art", "posisi": [-4.37, 2.3], "arah": 180, "ukuran": [1.1, 0.7], "tinggi": 1.65, "motif": 0},
        {"jenis": "bookshelf", "posisi": [4.2, 1.5], "arah": 0, "lebar": 1.3},
        {"jenis": "planter", "posisi": [3.9, 3.9], "ukuran": 0.5, "pohon": True},
        {"jenis": "cafe_table", "posisi": [1.6, 2.0], "nama": "side_table"},
    ],
    "kitchen": [
        {"jenis": "kitchen_island", "posisi": [0.2, 2.2], "arah": 90, "ukuran": [2.2, 0.9], "nama": "island"},
        {"jenis": "coffee_machine", "posisi": [1.0, 2.45], "arah": 90, "tinggi": 0.92},
        {"jenis": "bar_stool", "posisi": [-0.5, 2.9]},
        {"jenis": "bar_stool", "posisi": [0.5, 2.9]},
        {"jenis": "planter", "posisi": [-4.0, 4.2], "ukuran": 0.45, "pohon": True},
        {"jenis": "wall_art", "posisi": [-4.37, 1.5], "arah": 180, "ukuran": [0.8, 1.0], "tinggi": 1.6, "motif": 3},
    ],
    "empty": [],
}

WALL = (238, 233, 224)
ACCENT = (150, 166, 146)
OAK_FLOOR = (0.52, 0.36, 0.22)


def _skyline(env, M, rnd):
    """towers beyond the window: simple massing + lit window bands at night (no bloom-heavy emitters by day)"""
    night = env["gelap"]
    tones = [(0.32, 0.36, 0.42), (0.42, 0.44, 0.48), (0.26, 0.3, 0.36), (0.5, 0.5, 0.52), (0.36, 0.4, 0.38)]
    glass_day = B.mat("tower_glass_day", (0.24, 0.34, 0.44), 0.08, metal=0.3)
    for k in range(16):
        x = -26 + k * 3.6 + rnd.uniform(-0.8, 0.8)
        y = YB + rnd.uniform(16, 46)
        w, d, h = rnd.uniform(3.5, 7), rnd.uniform(4, 8), rnd.uniform(12, 48)
        B.box("tower", (x, y, h / 2 - 6), (w, d, h), B.mat(f"tower{k % 5}", tones[k % 5], 0.7))
        floors = int(h / 3.4)
        for f in range(1, floors):
            z = f * 3.4 - 6
            if z < -1:
                continue
            if night:
                m = M.win_on[rnd.randrange(len(M.win_on))] if rnd.random() < 0.55 else M.win_off
            else:
                m = glass_day
            B.box("tower_band", (x, y - d / 2 - 0.02, z), (w * 0.86, 0.02, 1.4), m, bevel=0)
    B.box("terrace_rail", (WX0 / 2 + WX1 / 2, YB + 1.2, 0.55), (WX1 - WX0 + 1.0, 0.04, 0.05), M.pole)
    B.box("terrace_deck", (WX0 / 2 + WX1 / 2, YB + 0.8, -0.06), (WX1 - WX0 + 1.4, 1.6, 0.1), B.mat("terrace_deck", (0.4, 0.38, 0.36), 0.8))
    for k in range(9):
        B.cyl("terrace_post", (WX0 - 0.4 + k * (WX1 - WX0 + 0.8) / 8, YB + 1.2, 0.28), 0.015, 0.56, M.pole, verts=6)


def _kitchen_run(M, env, wood):
    """base + wall cabinets along the back wall right of the window (x 1.1..4.4)"""
    x0, x1 = 1.1, W
    cab = B.mat("kitchen_cabinet", B.srgb((240, 238, 232)), 0.5)
    top = B.mat("kitchen_counter", B.srgb((70, 72, 76)), 0.3)
    B.box("counter_base", ((x0 + x1) / 2, YB - 0.32, 0.44), (x1 - x0, 0.6, 0.88), cab)
    B.box("counter_top", ((x0 + x1) / 2, YB - 0.33, 0.9), (x1 - x0, 0.64, 0.04), top)
    for k in range(int((x1 - x0) / 0.6)):
        cx = x0 + 0.3 + k * 0.6
        B.box("cabinet_seam", (cx + 0.3, YB - 0.625, 0.44), (0.006, 0.004, 0.8), B.mat("seam_light", B.srgb((206, 204, 198)), 0.7), bevel=0)
        B.box("cabinet_pull", (cx, YB - 0.64, 0.8), (0.18, 0.012, 0.012), M.chrome)
    tile = kit.ground_mat("backsplash", (0.86, 0.86, 0.84), 0.0, var=0.03, bump=0.004, pattern="keramik", cracks=False)
    B.box("backsplash", ((x0 + x1) / 2, YB - 0.015, 1.2), (x1 - x0, 0.02, 0.58), tile, bevel=0)
    B.box("open_shelf", ((x0 + x1) / 2, YB - 0.14, 1.75), (x1 - x0 - 0.2, 0.26, 0.04), wood)
    for k in range(6):                                                       # jars + plates on the shelf
        B.cyl("shelf_jar", (x0 + 0.35 + k * 0.5, YB - 0.14, 1.85), 0.05, 0.16 if k % 2 else 0.11,
              B.mat(f"jar{k % 3}", [(0.85, 0.85, 0.82), (0.2, 0.22, 0.24), (0.7, 0.5, 0.36)][k % 3], 0.4), verts=12)
    B.box("wall_cabinet", ((x0 + x1) / 2, YB - 0.18, 2.4), (x1 - x0, 0.34, 0.7), cab)
    B.cyl("sink_tap", (x0 + 1.0, YB - 0.2, 1.05), 0.012, 0.3, M.chrome, verts=8)
    B.box("hob", (x0 + 2.3, YB - 0.33, 0.925), (0.6, 0.5, 0.01), B.mat("hob_glass", (0.02, 0.02, 0.025), 0.08), bevel=0)
    B.box("fridge", (x0 - 0.42, YB - 0.36, 1.0), (0.7, 0.68, 2.0), B.mat("fridge_steel", B.srgb((190, 192, 194)), 0.3, metal=0.7))


def _pendants(M, env, xs, y):
    shade = B.mat("pendant_black", B.srgb((34, 34, 36)), 0.4, metal=0.4)
    for x in xs:
        B.cyl("pendant_cord", (x, y, H - 0.3), 0.004, 0.6, M.black, verts=6)
        s = B.cyl("pendant_shade", (x, y, H - 0.68), 0.14, 0.18, shade, verts=20)
        s.visible_shadow = False
        B.ball("pendant_bulb", (x, y, H - 0.8), 0.04, B.glow("pendant_bulb", (1.0, 0.82, 0.6), 12 if env["gelap"] else 3))
        L_ = B.light("POINT", (x, y, H - 0.85), 70 if env["gelap"] else 20, (1.0, 0.82, 0.62), 0.08)
        L_.data.use_shadow = False


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 11))
    info = {"lamps": [], "steam": [], "bulbs": []}
    layout = cfg.get("layout", cfg.get("isi", "living_kitchen"))
    if layout not in LAYOUTS:
        raise ValueError(f"modern_apartment layout '{layout}' unknown; choose {', '.join(LAYOUTS)}")
    wall_c = B.srgb(to_rgb(cfg.get("wall_color", cfg.get("warna_dinding")), WALL))
    wall = kit.wall_mat("apartment_wall", wall_c, grime=0.03, pbr=None, rough=0.9)
    accent = kit.wall_mat("apartment_accent", B.srgb(to_rgb(cfg.get("accent_color"), ACCENT)), grime=0.03, pbr=None, rough=0.9)
    wood = B.mat("apartment_oak", B.srgb((176, 134, 92)), 0.45)
    floor = kit.ground_mat("apartment_floor", OAK_FLOOR, 0.0, var=0.06, bump=0.01, pattern="kayu", cracks=False)
    floor.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.32
    cy = (YB + YF) / 2
    B.box("floor", (0, cy, -0.05), (2 * W + 0.4, YB - YF, 0.1), floor)
    ceil = B.mat("apartment_ceiling", B.srgb((246, 245, 242)), 0.9)
    B.box("ceiling", (0, cy, H + 0.05), (2 * W + 0.4, YB - YF, 0.1), ceil)
    skirting = B.mat("skirting", B.srgb((246, 244, 240)), 0.5)
    B.box("wall_left", (-(W + 0.1), cy, H / 2), (0.2, YB - YF, H), accent)
    B.box("wall_right", (W + 0.1, cy, H / 2), (0.2, YB - YF, H), wall)
    B.box("wall_front", (0, YF - 0.1, H / 2), (2 * W + 0.4, 0.2, H), wall)
    for sx in (-1, 1):
        B.box("skirting", (sx * (W - 0.012), cy, 0.05), (0.024, YB - YF, 0.1), skirting)
    # back wall with the window opening
    B.box("wall_back_l", ((-W + WX0) / 2, YB + 0.1, H / 2), (WX0 + W, 0.2, H), wall)
    B.box("wall_back_r", ((W + WX1) / 2, YB + 0.1, H / 2), (W - WX1, 0.2, H), wall)
    B.box("wall_back_low", ((WX0 + WX1) / 2, YB + 0.1, WZ0 / 2), (WX1 - WX0, 0.2, WZ0), wall)
    B.box("wall_back_top", ((WX0 + WX1) / 2, YB + 0.1, (WZ1 + H) / 2), (WX1 - WX0, 0.2, H - WZ1), wall)
    frame = B.mat("window_frame_black", B.srgb((30, 31, 33)), 0.35, metal=0.5)
    for fx in [WX0 + k * (WX1 - WX0) / 4 for k in range(5)]:
        B.box("mullion", (fx, YB + 0.03, (WZ0 + WZ1) / 2), (0.05, 0.08, WZ1 - WZ0), frame)
    for fz in (WZ0, WZ1):
        B.box("transom", ((WX0 + WX1) / 2, YB + 0.03, fz), (WX1 - WX0 + 0.05, 0.08, 0.05), frame)
    B.box("window_glass", ((WX0 + WX1) / 2, YB + 0.06, (WZ0 + WZ1) / 2), (WX1 - WX0, 0.01, WZ1 - WZ0),
          kit.glass_mat("window_glass", (0.92, 0.96, 1.0), 0.02), bevel=0)
    sheer = B.mat("sheer_curtain", B.srgb((244, 242, 236)), 0.95)
    for sx, cx in ((-1, WX0 - 0.25), (1, WX1 + 0.25)):
        for k in range(4):
            o = B.cyl("curtain_fold", (cx + sx * k * 0.08, YB - 0.1 + (k % 2) * 0.025, (WZ1 + 0.15) / 2 + 0.05), 0.05, WZ1 + 0.1,
                      sheer, verts=10)
            B.noise(o, "rotation_euler", 1, 0.008, 60)
    B.cyl("curtain_rail", ((WX0 + WX1) / 2, YB - 0.12, WZ1 + 0.12), 0.01, WX1 - WX0 + 1.0, frame,
          rot=(0, math.radians(90), 0), verts=8)
    # door + switch on the right wall (front part of the room)
    B.box("door", (W - 0.02, -2.5, 1.05), (0.04, 0.92, 2.1), B.mat("door_oak", B.srgb((160, 120, 82)), 0.45))
    B.box("door_frame", (W - 0.03, -2.5, 2.13), (0.05, 1.02, 0.06), skirting)
    B.cyl("door_handle", (W - 0.07, -2.15, 1.0), 0.012, 0.14, M.chrome, rot=(0, 0, math.radians(90)), verts=8)
    B.box("switch_plate", (W - 0.015, -1.85, 1.25), (0.012, 0.08, 0.08), B.mat("switch_white", (0.94, 0.94, 0.92), 0.3))
    if cfg.get("city_view", True):
        _skyline(env, M, rnd)
    else:
        B.box("backdrop", (0, YB + 8, H), (40, 0.2, 20), B.mat("backdrop_sky", (0.6, 0.7, 0.8), 0.9))
    if layout in ("living_kitchen", "kitchen"):
        _kitchen_run(M, env, wood)
    for p in LAYOUTS[layout]:
        if any(abs(p["posisi"][0] - a[0]) < 0.6 and abs(p["posisi"][1] - a[1]) < 0.6 for a in avoid):
            continue
        kit.build_prop(dict(p), M, env, info)
    isl = next((p for p in LAYOUTS[layout] if p["jenis"] == "kitchen_island"), None)
    if isl:
        _pendants(M, env, [isl["posisi"][0] - 0.55, isl["posisi"][0] + 0.55], isl["posisi"][1])
    # recessed downlights (small, low-glow discs) + soft fill
    for dx in (-2.6, 0.0, 2.6):
        for dy in (-2.0, 2.0):
            B.cyl("downlight", (dx, dy, H - 0.002), 0.05, 0.004, B.glow("downlight", (1.0, 0.95, 0.88), 4 if env["gelap"] else 1.5),
                  verts=16, bevel=0)
    B.light("AREA", (0, 0.5, H - 0.05), 320 if not env["gelap"] else 160, (1.0, 0.94, 0.86)).data.size = 5
    if not env["gelap"]:
        B.light("AREA", ((WX0 + WX1) / 2, YB + 0.5, 1.5), 260, (0.92, 0.96, 1.0), rot=(math.radians(-90), 0, 0)).data.size = 3.5
        if cfg.get("sun_through_window", cfg.get("sinar_jendela", True)):
            sun = B.light("SUN", ((WX0 + WX1) / 2, YB + 3, 3.5), float(cfg.get("sun_strength", 1.8)), (1.0, 0.9, 0.74),
                          rot=(math.radians(-55), 0, math.radians(195)))
            sun.data.angle = math.radians(2.0)
    return info
