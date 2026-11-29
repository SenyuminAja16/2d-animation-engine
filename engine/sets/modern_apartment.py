"""Location 'modern_apartment' (studio Style 01, international) -- VISUAL OVERHAUL kit (2026-11-28).

A dressed open-plan loft: steel-grid window wall onto a real city sky (HDRI), oak laminate floor, plaster walls, marble
kitchen with open shelving, leather sofa / lounge chair / sideboard / shelves / plants / lamps (licensed CC0 models via
assetlib), practical lights that actually light the room, sunlight through the window, baked bounce light.

Same coordinate frame and anchors as before (existing productions keep working):
  floor x=-4.4..4.4, y=-11..5 (window wall at y=5, cameras look toward +y), ceiling 2.9 m.
  named props: sofa (seats sofa.duduk*), coffee_table (coffee_table.meja), island (island.meja*).
Options (production setting.options / story latar):
  layout        living_kitchen (default) | living | kitchen | empty
  wall_color    colour name or [r,g,b] (plaster keeps its texture)      accent_color  left feature wall
  city_view     true|false (HDRI sky through the window)
  dressing      0..1 density of small set dressing (default 1)
Every asset has a procedural fallback; a missing download only lowers richness (reported in assetlib.REPORT)."""
import math
import random

import assetlib as A
import bl_utils as B
import kit
import pbr
from palette import to_rgb

W, YB, YF, H = 4.4, 5.0, -11.0, 2.9
WX0, WX1, WZ0, WZ1 = -4.0, 0.9, 0.1, 2.72            # window opening on the back wall
KX0 = 1.25                                            # kitchen run starts here (back wall, right of the window)

WALL = (236, 230, 220)
ACCENT = (132, 152, 128)                              # sage feature wall
OAK = (176, 134, 92)

# look defaults per time of day (merged under explicit story/production values by blender_build)
FOREGROUND = ["potted_plant_01", "potted_plant_02", "modern_arm_chair_01"]   # shot.foreground: auto

LOOK = {
    "pagi":  {"hdri": "kloofendal_48d_partly_cloudy_puresky", "hdri_putar": 22, "hdri_saturasi": 1.1, "hdri_kuat": 0.75, "hdri_latar": 1.1, "hdri_matahari": False,
              "elev_matahari": 24, "azim_matahari": 214, "kuat_matahari": 9.0, "eksposur": 0.3, "efek": []},
    "siang": {"hdri": "kloofendal_48d_partly_cloudy_puresky", "hdri_putar": 36, "hdri_saturasi": 1.1, "hdri_kuat": 0.8, "hdri_latar": 1.1, "hdri_matahari": False,
              "elev_matahari": 50, "azim_matahari": 200, "kuat_matahari": 8.0, "eksposur": 0.15, "efek": []},
    "senja": {"hdri": "the_sky_is_on_fire", "hdri_putar": 8, "hdri_kuat": 0.5, "hdri_latar": 1.0, "hdri_matahari": False,
              "elev_matahari": 9, "azim_matahari": 196, "kuat_matahari": 3.2, "eksposur": 0.2, "efek": []},
    "malam": {"hdri": "shanghai_bund", "hdri_putar": 90, "hdri_kuat": 0.25, "hdri_latar": 1.6, "hdri_matahari": False,
              "kuat_matahari": 0.15, "eksposur": 0.3, "efek": []},
}

LAYOUTS = {
    "living_kitchen": [
        # positions & names identical to v1.1 (anchors sofa.duduk*, island.meja*, coffee_table.meja keep working)
        {"jenis": "modern_sofa", "posisi": [-3.55, 2.3], "arah": 180, "nama": "sofa"},
        {"jenis": "kitchen_island", "posisi": [1.7, 2.3], "arah": 90, "ukuran": [1.9, 0.85], "nama": "island"},
        {"jenis": "coffee_machine", "posisi": [2.4, 2.5], "arah": 90, "tinggi": 0.92},
        {"jenis": "bar_stool", "posisi": [1.2, 2.95]},
        {"jenis": "bar_stool", "posisi": [2.1, 2.95]},
    ],
    "living": [
        {"jenis": "modern_sofa", "posisi": [-3.55, 2.3], "arah": 180, "nama": "sofa"},
        {"jenis": "cafe_table", "posisi": [1.6, 2.0], "nama": "side_table"},
    ],
    "kitchen": [
        {"jenis": "kitchen_island", "posisi": [0.2, 2.2], "arah": 90, "ukuran": [2.2, 0.9], "nama": "island"},
        {"jenis": "coffee_machine", "posisi": [1.0, 2.45], "arah": 90, "tinggi": 0.92},
        {"jenis": "bar_stool", "posisi": [-0.5, 2.9]},
        {"jenis": "bar_stool", "posisi": [0.5, 2.9]},
    ],
    "empty": [],
}
# asset dressing per layout: (asset, x, y, z, rot, extra)   rot = front direction (0 faces -y, 90 faces +x, -90 faces -x)
DRESS = {
    "living": [
        ("modern_coffee_table_01", -2.45, 2.3, 0.0, 0, {"nama": "coffee_table", "meja": 0.39}),
        ("side_table_01", -3.75, 3.75, 0.0, 90, {}),
        ("desk_lamp_arm_01", -3.8, 3.75, 0.55, 120, {"lamp": (0.0, -0.2, 0.62)}),
        ("mid_century_lounge_chair", -1.5, 3.7, 0.0, -53, {}),
        ("potted_plant_01", -3.85, 4.5, 0.0, 30, {}),
        ("potted_plant_02", -1.2, 4.55, 0.0, 0, {}),
        ("modern_wooden_cabinet", -4.12, -0.6, 0.0, 90, {"top": 0.68}),
        ("hanging_picture_frame_02", -4.37, 2.45, 1.25, 90, {"fit": {"width": 1.3}}),
        ("hanging_picture_frame_02", -4.37, -0.6, 1.2, 90, {"fit": {"width": 0.9}}),
        ("modern_arm_chair_01", -3.7, 0.75, 0.0, 60, {}),
    ],
    "kitchen": [
        ("modern_ceiling_lamp_01", None, None, None, 0, {"pendants": True}),
        ("wooden_display_shelves_01", 4.2, 0.0, 0.0, 180, {"shelf": -90}),
        ("potted_plant_02", 4.0, -1.4, 0.0, 0, {}),
    ],
}
DRESS["living_kitchen"] = DRESS["living"] + DRESS["kitchen"]
DRESS["empty"] = []


# ------------------------------------------------------------------ materials
def _mats(cfg, env):
    wall_c = B.srgb(to_rgb(cfg.get("wall_color", cfg.get("warna_dinding")), WALL))
    acc_c = B.srgb(to_rgb(cfg.get("accent_color"), ACCENT))
    m = {}
    m["floor"] = pbr.material("loft_floor", "laminate_floor_02", tile="x1.0", rough=0.5, rough_mul=0.8, normal=0.6,
                              antitile=0.7, macro=0.1, bright=0.72, sat=1.35) or \
        kit.ground_mat("apartment_floor", (0.52, 0.36, 0.22), 0.0, var=0.06, bump=0.01, pattern="kayu", cracks=False)
    m["wall"] = pbr.material("loft_wall", "white_plaster_02", tile=1.6, tint=wall_c, rough=0.9, detail=0.3,
                             normal=0.25, antitile=0.5, macro=0.03, ao=0.1) or B.mat("apartment_wall", wall_c, 0.9)
    m["accent"] = pbr.material("loft_accent", "white_plaster_02", tile=1.6, tint=acc_c, rough=0.92, detail=0.45,
                               normal=0.35, antitile=0.5, macro=0.04, ao=0.15) or B.mat("apartment_accent", acc_c, 0.9)
    m["ceiling"] = pbr.material("loft_ceiling", "white_plaster_02", tile=2.0, tint=B.srgb((246, 244, 240)), rough=0.95,
                                detail=0.05, normal=0.0, antitile=0.3, macro=0.0, ao=0.0) or \
        B.mat("apartment_ceiling", B.srgb((246, 245, 242)), 0.9)
    m["marble"] = pbr.material("loft_marble", "marble_01", tile=1.2, rough=0.18, rough_mul=0.3, normal=0.3, antitile=0.4,
                               macro=0.04, coat=0.3) or B.mat("kitchen_counter", B.srgb((228, 226, 222)), 0.25)
    m["veneer"] = pbr.material("loft_veneer", "laminate_floor_02", tile=1.2, rotate=90, rough=0.45, normal=0.3,
                               antitile=0.3, macro=0.05, bright=1.08) or B.mat("apartment_oak", B.srgb(OAK), 0.45)
    m["rug"] = pbr.material("loft_rug", "fabric_pattern_07", tile=0.22, tint=B.srgb(to_rgb(cfg.get("rug_color"), (176, 98, 66))),
                            detail=0.35, rough=0.95, normal=0.8, antitile=0.0, macro=0.05) or B.mat("rug", B.srgb((176, 98, 66)), 0.95)
    m["trim"] = B.mat("loft_trim", B.srgb((244, 242, 236)), 0.45)
    m["steel"] = B.mat("loft_steel", B.srgb((26, 27, 29)), 0.38, metal=0.75)
    m["cabinet"] = B.mat("loft_cabinet", B.srgb((48, 62, 58)), 0.42)                    # deep green-grey lacquer
    m["stainless"] = B.mat("loft_stainless", B.srgb((196, 198, 200)), 0.28, metal=0.9)
    m["black_glass"] = B.mat("loft_hob", (0.01, 0.01, 0.012), 0.06)
    m["sheer"] = _sheer_mat()
    return m


def _sheer_mat():
    m = B.mat("loft_sheer", B.srgb((246, 243, 236)), 0.9)
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Alpha"].default_value = 0.55
    bsdf.inputs["Subsurface Weight"].default_value = 0.0
    # BLENDED (sorted, deterministic) instead of DITHERED: dithered partial alpha is a per-sample stochastic mask, which
    # at 32 TAA samples leaves a moving speckle ("shimmer") on the sheer in front of the bright window. No transmission
    # (noisy in Eevee); one sorted layer per object, back faces culled so the sheet does not blend over itself.
    try:
        m.surface_render_method = "BLENDED"
        m.use_transparency_overlap = False
        m.use_backface_culling = True
    except AttributeError:
        pass
    return m


# ------------------------------------------------------------------ helpers
class _Clear:
    """keeps dressing out of the characters' blocking circles"""

    def __init__(self, avoid, r=0.55):
        self.avoid, self.r = list(avoid), r

    def ok(self, x, y, hx=0.3, hy=0.3):
        return not any(abs(x - a[0]) < hx + self.r and abs(y - a[1]) < hy + self.r for a in self.avoid)


def _curtain(name, x, y, width, height, mat, folds=7, depth=0.06):
    """sheer curtain panel: a vertically folded sheet (sine pleats), hanging from height down to the floor"""
    import bmesh
    bm = bmesh.new()
    n = folds * 6
    cols = []
    for i in range(n + 1):
        t = i / n
        px = -width / 2 + width * t
        py = math.sin(t * folds * 2 * math.pi) * depth
        cols.append((bm.verts.new((px, py, 0.0)), bm.verts.new((px, py, height))))
    for i in range(n):
        bm.faces.new((cols[i][0], cols[i + 1][0], cols[i + 1][1], cols[i][1]))
    o = B._obj(name, bm, (x, y, 0.02), (0, 0, 0), smooth=True)
    o.data.materials.append(mat)
    o.visible_shadow = True
    return o


def _book_row(x, y, z, length, rot, rnd, scale=1.0):
    """books along a shelf (asset when available, else procedural spines)"""
    if A.available("book_encyclopedia_set_01") and length > 0.3:
        A.place("book_encyclopedia_set_01", A.local_to_world((x, y, z), rot, (0, 0, 0)), rot + rnd.uniform(-2, 2),
                scale=scale * min(1.0, length / 0.55))
        return
    cols = [(120, 40, 36), (36, 60, 90), (210, 190, 150), (60, 90, 70), (30, 30, 34), (180, 120, 60)]
    k, off = 0, -length / 2
    while off < length / 2 - 0.03:
        w = rnd.uniform(0.02, 0.045)
        h = rnd.uniform(0.18, 0.26)
        c = cols[k % len(cols)]
        p = A.local_to_world((x, y, z), rot, (off + w / 2, 0, h / 2))
        B.box("book", p, (w, 0.15, h), B.mat(f"book{k % 6}", B.srgb(c), 0.6), rot=(0, 0, math.radians(rot)))
        off += w + 0.002
        k += 1


def _dress_surface(x, y, z, length, rot, rnd, dens=1.0):
    """a shelf / sideboard top: books + a vase + a small plant, varied by rnd"""
    items = ["books", "vase", "plant", "vase2"]
    rnd.shuffle(items)
    n = max(1, int(round(3 * dens)))
    slot = length / n
    for i, it in enumerate(items[:n]):
        lx = -length / 2 + slot * (i + 0.5) + rnd.uniform(-0.05, 0.05)
        p = A.local_to_world((x, y, z), rot, (lx, 0.0, 0.0))
        if it == "books":
            _book_row(p[0], p[1], z, min(0.45, slot * 0.8), rot, rnd, 0.9)
        elif it == "vase":
            if not A.place("ceramic_vase_01", p, rnd.uniform(0, 360), scale=rnd.uniform(0.55, 0.75)):
                B.cyl("vase", (p[0], p[1], z + 0.11), 0.06, 0.22, B.mat("vase_white", (0.85, 0.84, 0.8), 0.3), verts=16)
        elif it == "vase2":
            A.place("ceramic_vase_03", p, rnd.uniform(0, 360), scale=rnd.uniform(0.6, 0.8))
        else:
            A.place("potted_plant_04", p, rnd.uniform(0, 360), scale=1.2)


# ------------------------------------------------------------------ architecture
def _shell(m, cfg, layout):
    cy = (YB + YF) / 2
    B.box("floor", (0, cy, -0.05), (2 * W + 0.4, YB - YF, 0.1), m["floor"], bevel=0)
    B.box("ceiling", (0, cy, H + 0.05), (2 * W + 0.4, YB - YF, 0.1), m["ceiling"], bevel=0)
    B.box("wall_left", (-(W + 0.1), cy, H / 2), (0.2, YB - YF, H), m["accent"] if layout != "kitchen" else m["wall"], bevel=0)
    B.box("wall_right", (W + 0.1, cy, H / 2), (0.2, YB - YF, H), m["wall"], bevel=0)
    B.box("wall_front", (0, YF - 0.1, H / 2), (2 * W + 0.4, 0.2, H), m["wall"], bevel=0)
    B.box("wall_back_l", ((-W + WX0) / 2, YB + 0.1, H / 2), (WX0 + W, 0.2, H), m["wall"], bevel=0)
    B.box("wall_back_r", ((W + WX1) / 2, YB + 0.1, H / 2), (W - WX1, 0.2, H), m["wall"], bevel=0)
    B.box("wall_back_low", ((WX0 + WX1) / 2, YB + 0.1, WZ0 / 2), (WX1 - WX0, 0.2, WZ0), m["wall"], bevel=0)
    B.box("wall_back_top", ((WX0 + WX1) / 2, YB + 0.1, (WZ1 + H) / 2), (WX1 - WX0, 0.2, H - WZ1), m["wall"], bevel=0)
    # skirting + crown cove (trims catch light: the difference between a box room and a finished room)
    for sx in (-1, 1):
        B.box("skirting", (sx * (W - 0.01), cy, 0.06), (0.02, YB - YF, 0.12), m["trim"])
        B.box("cove", (sx * (W - 0.03), cy, H - 0.04), (0.06, YB - YF, 0.08), m["trim"])
    for xs, xe in ((-W, WX0), (WX1, W)):
        B.box("skirting", ((xs + xe) / 2, YB - 0.01, 0.06), (xe - xs, 0.02, 0.12), m["trim"])
    B.box("cove", (0, YB - 0.03, H - 0.04), (2 * W, 0.06, 0.08), m["trim"])
    B.box("skirting", (0, YF + 0.01, 0.06), (2 * W, 0.02, 0.12), m["trim"])
    # exposed ceiling beams (loft): rhythm + depth cues in every upward-looking shot
    for y in (3.2, 0.2, -2.8, -5.8):
        B.box("beam", (0, y, H - 0.11), (2 * W, 0.22, 0.22), m["veneer"])
    # entry door + switch on the right wall
    door = m["veneer"]
    B.box("door", (W - 0.02, -2.6, 1.05), (0.04, 0.92, 2.1), door)
    B.box("door_frame", (W - 0.03, -2.6, 2.13), (0.05, 1.02, 0.06), m["trim"])
    for dy in (-0.48, 0.48):
        B.box("door_jamb", (W - 0.03, -2.6 + dy, 1.06), (0.05, 0.06, 2.12), m["trim"])
    B.cyl("door_handle", (W - 0.07, -2.25, 1.0), 0.012, 0.14, m["stainless"], rot=(0, 0, math.radians(90)), verts=8)
    B.box("switch_plate", (W - 0.015, -1.95, 1.25), (0.012, 0.08, 0.08), B.mat("switch_white", (0.94, 0.94, 0.92), 0.3))


def _window(m, cfg):
    f = m["steel"]
    n = 6
    for k in range(n + 1):                                                    # mullions
        fx = WX0 + k * (WX1 - WX0) / n
        B.box("mullion", (fx, YB + 0.02, (WZ0 + WZ1) / 2), (0.045 if 0 < k < n else 0.08, 0.07, WZ1 - WZ0), f)
    for fz in (WZ0, 0.95, 2.15, WZ1):                                         # transoms (industrial grid)
        B.box("transom", ((WX0 + WX1) / 2, YB + 0.02, fz), (WX1 - WX0 + 0.06, 0.07, 0.045 if fz not in (WZ0, WZ1) else 0.08), f)
    B.box("window_glass", ((WX0 + WX1) / 2, YB + 0.05, (WZ0 + WZ1) / 2), (WX1 - WX0, 0.01, WZ1 - WZ0),
          kit.glass_mat("window_glass", (0.94, 0.97, 1.0), 0.02), bevel=0)
    B.box("window_sill", ((WX0 + WX1) / 2, YB - 0.06, WZ0 - 0.01), (WX1 - WX0 + 0.1, 0.16, 0.03), m["marble"])
    B.cyl("curtain_rail", ((WX0 + WX1) / 2, YB - 0.16, WZ1 + 0.1), 0.012, WX1 - WX0 + 0.9, f,
          rot=(0, math.radians(90), 0), verts=10)
    _curtain("curtain_l", WX0 + 0.05, YB - 0.16, 0.7, WZ1 + 0.06, m["sheer"])
    _curtain("curtain_r", WX1 + 0.12, YB - 0.16, 0.55, WZ1 + 0.06, m["sheer"])
    # terrace beyond the glass: rail + deck (anchors the city view in space)
    B.box("terrace_deck", ((WX0 + WX1) / 2, YB + 1.0, -0.06), (WX1 - WX0 + 3, 2.0, 0.1), B.mat("terrace_deck", (0.32, 0.3, 0.28), 0.85))
    B.box("terrace_rail", ((WX0 + WX1) / 2, YB + 1.85, 1.02), (WX1 - WX0 + 3, 0.04, 0.05), f)
    B.box("terrace_glass", ((WX0 + WX1) / 2, YB + 1.85, 0.52), (WX1 - WX0 + 3, 0.015, 0.95),
          kit.glass_mat("rail_glass", (0.85, 0.95, 0.95), 0.05), bevel=0)


def _city_view(env, cfg):
    """upper-floor view: modelled towers (reflect the HDRI sky, lit windows at night) below/around eye level, so the
    window never shows the ground-level photo plaza of the HDRI"""
    import backdrop
    backdrop.skyline(env, seed=int(cfg.get("acak", 3)) + 11, x_span=(-150.0, 120.0), y_range=(YB + 26.0, YB + 230.0),
                     ground_z=-42.0, count=80, slope=0.12)   # city below eye level, sky above the horizon


def _kitchen(m, env, rnd, dens):
    x0, x1 = KX0, W - 0.78                                                   # tall fridge closes the run at the corner
    cx = (x0 + x1) / 2
    d = 0.62
    B.box("counter_base", (cx, YB - d / 2, 0.44), (x1 - x0, d - 0.02, 0.86), m["cabinet"])
    B.box("counter_top", (cx, YB - d / 2 - 0.01, 0.89), (x1 - x0, d + 0.02, 0.04), m["marble"])
    B.box("counter_kick", (cx, YB - d + 0.06, 0.05), (x1 - x0, 0.02, 0.1), m["steel"], bevel=0)
    for k in range(int((x1 - x0) / 0.6)):                                    # door seams + slim pulls
        sx = x0 + 0.3 + k * 0.6
        B.box("cabinet_seam", (sx + 0.3, YB - d - 0.001, 0.46), (0.004, 0.003, 0.76), m["steel"], bevel=0)
        B.box("cabinet_pull", (sx, YB - d - 0.012, 0.8), (0.22, 0.012, 0.014), m["stainless"])
    B.box("backsplash", (cx, YB - 0.012, 1.22), (x1 - x0, 0.02, 0.62), m["marble"], bevel=0)
    # open shelving with dressing (the frame-filling detail the reference shots rely on)
    for z in (1.66, 2.12):
        sx0, sx1 = x0 + 0.08, x0 + 1.55                                      # left of the hood
        B.box("open_shelf", ((sx0 + sx1) / 2, YB - 0.14, z), (sx1 - sx0, 0.26, 0.035), m["veneer"])
        _dress_surface((sx0 + sx1) / 2, YB - 0.14, z + 0.018, sx1 - sx0 - 0.2, 0, rnd, dens)
    B.cyl("sink_tap", (x0 + 0.9, YB - 0.18, 1.06), 0.012, 0.32, m["stainless"], verts=10)
    B.box("sink", (x0 + 0.9, YB - 0.33, 0.9), (0.5, 0.4, 0.012), m["stainless"], bevel=0)
    B.box("hob", (x0 + 2.0, YB - 0.33, 0.915), (0.6, 0.5, 0.008), m["black_glass"], bevel=0)
    B.box("hood", (x0 + 2.0, YB - 0.22, 2.35), (0.62, 0.42, 0.5), m["stainless"])
    B.box("fridge", (W - 0.39, YB - 0.36, 1.0), (0.74, 0.68, 2.0), m["stainless"])
    B.box("fridge_handle", (W - 0.7, YB - 0.71, 1.2), (0.02, 0.03, 0.8), m["steel"])
    B.box("fridge_split", (W - 0.39, YB - 0.705, 1.25), (0.72, 0.004, 0.006), m["steel"], bevel=0)
    # small appliances & props on the counter
    B.box("kettle_base", (x0 + 1.5, YB - 0.3, 0.92), (0.16, 0.16, 0.02), m["steel"])
    B.cyl("kettle", (x0 + 1.5, YB - 0.3, 1.02), 0.075, 0.2, B.mat("kettle_cream", B.srgb((232, 222, 200)), 0.3), verts=20)
    A.place("potted_plant_04", (x1 - 0.3, YB - 0.3, 0.91), 20, scale=1.3)
    B.box("cutting_board", (x0 + 0.35, YB - 0.08, 1.07), (0.32, 0.02, 0.42), m["veneer"], rot=(math.radians(-8), 0, 0))


def _pendants(m, env, xs, y):
    night = env["gelap"]
    drop = A.dims("modern_ceiling_lamp_01").z if A.available("modern_ceiling_lamp_01") else 0.95
    for x in xs:
        o = A.place("modern_ceiling_lamp_01", (x, y, H - drop), 0)
        if o is None:
            shade = B.mat("pendant_black", B.srgb((34, 34, 36)), 0.4, metal=0.4)
            B.cyl("pendant_cord", (x, y, H - 0.3), 0.004, 0.6, m["steel"], verts=6)
            B.cyl("pendant_shade", (x, y, H - 0.68), 0.14, 0.18, shade, verts=20)
        lz = H - drop + 0.2
        L_ = B.light("POINT", (x, y, lz), 90 if night else 22, (1.0, 0.8, 0.58), 0.1)
        L_.data.use_shadow = True


def _practical(x, y, z, energy, color=(1.0, 0.72, 0.45), size=0.06, spot_down=False):
    if spot_down:
        L_ = B.light("SPOT", (x, y, z), energy, color, size, spot=(math.radians(110), 0.6))
    else:
        L_ = B.light("POINT", (x, y, z), energy, color, size)
    return L_


def _living(m, env, clear, rnd, layout, dens):
    if layout in ("living", "living_kitchen"):                               # rug under the living group (flat: never
        B.box("rug", (-2.65, 2.3, 0.004), (2.6, 3.2, 0.008), m["rug"], bevel=0)  # blocks blocking)
    for aid, x, y, z, rot, ex in DRESS.get(layout, []):
        if ex.get("pendants"):
            continue
        hx, hy = (0.3, 0.3)
        if A.available(aid):
            hx, hy = A.footprint(aid, rot, scale=1.0)
        if z == 0.0 and not clear.ok(x, y, hx, hy):
            continue
        o = A.place(aid, (x, y, z), rot, fit=ex.get("fit"), name=ex.get("nama"))
        if o is None:
            continue
        if ex.get("meja"):                                                    # table anchors for pick/put
            import kit_anchors
            for k, dy in enumerate((0.0, 0.3, -0.3)):
                kit_anchors.add("meja", f"{ex['nama']}.meja" + (str(k) if k else ""), (x, y + dy, ex["meja"]))
        if ex.get("top"):                                                     # row runs along the asset's width
            _dress_surface(x, y, ex["top"], 2.0, rot, rnd, dens)
        if ex.get("shelf") is not None:                                       # value = row/front direction
            for zz in (0.42, 0.8, 1.17, 1.56):
                _dress_surface(x, y, zz, 0.9, ex["shelf"], rnd, dens * 0.8)
        if ex.get("lamp"):
            p = A.local_to_world((x, y, z), rot, ex["lamp"])
            _practical(p[0], p[1], p[2], 30 if env["gelap"] else 12, size=0.05)


def _dining_and_divider(m, env, clear, rnd, dens):
    """front half of the room (seen in every reverse / over-the-shoulder shot): a dining table under a pendant and an
    open shelving divider full of books & objects, so reverse angles have foreground, midground and background."""
    ty = -3.4
    if clear.ok(-1.8, ty, 0.95, 0.6):
        B.box("dining_top", (-1.8, ty, 0.74), (1.7, 0.9, 0.04), m["veneer"])
        for dx in (-0.75, 0.75):
            for dy in (-0.36, 0.36):
                B.box("dining_leg", (-1.8 + dx, ty + dy, 0.36), (0.05, 0.05, 0.72), m["steel"])
        for k, (dx, dy, r) in enumerate(((-0.4, 0.75, 180), (0.4, 0.75, 180), (-0.4, -0.75, 0), (0.4, -0.75, 0))):
            A.place("modern_arm_chair_01", (-1.8 + dx, ty + dy, 0.0), r, scale=0.92)
        A.place("ceramic_vase_01", (-1.75, ty + 0.05, 0.76), 0, scale=0.7)
        A.place("potted_plant_04", (-2.25, ty - 0.1, 0.76), 40, scale=1.2)
        _pendants(m, env, [-1.8], ty)
    # shelving divider at y=-5.6: two-sided open shelves (books face both ways)
    dy0 = -5.6
    x0, x1 = -3.4, 0.6
    for xx in (x0, (x0 + x1) / 2, x1):
        B.box("divider_post", (xx, dy0, 1.05), (0.04, 0.34, 2.1), m["steel"])
    for z in (0.05, 0.55, 1.05, 1.55, 2.08):
        B.box("divider_shelf", ((x0 + x1) / 2, dy0, z), (x1 - x0, 0.34, 0.03), m["veneer"])
        if z < 2.0:
            for half in (-1, 1):
                cx = (x0 + x1) / 2 + half * (x1 - x0) / 4
                _dress_surface(cx, dy0 + 0.06, z + 0.015, (x1 - x0) / 2 - 0.2, 180 if rnd.random() < 0.5 else 0, rnd, dens)
    A.place("potted_plant_01", (1.3, dy0, 0.0), 0)
    A.place("potted_plant_02", (-4.0, -4.4, 0.0), 0)
    A.place("hanging_picture_frame_02", (W - 0.03, -0.9, 1.3), -90, fit={"width": 1.1})


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 11))
    info = {"lamps": [], "steam": [], "bulbs": []}
    layout = cfg.get("layout", cfg.get("isi", "living_kitchen"))
    if layout not in LAYOUTS:
        raise ValueError(f"modern_apartment layout '{layout}' unknown; choose {', '.join(LAYOUTS)}")
    dens = float(cfg.get("dressing", 1.0))
    m = _mats(cfg, env)
    clear = _Clear(avoid)
    _shell(m, cfg, layout)
    _window(m, cfg)
    if cfg.get("city_view", True):
        _city_view(env, cfg)
    if layout in ("living_kitchen", "kitchen"):
        _kitchen(m, env, rnd, dens)
    for p in LAYOUTS[layout]:
        if any(abs(p["posisi"][0] - a[0]) < 0.6 and abs(p["posisi"][1] - a[1]) < 0.6 for a in avoid):
            continue
        kit.build_prop(dict(p), M, env, info)
    _living(m, env, clear, rnd, layout, dens)
    if layout != "empty" and cfg.get("dining", True):
        _dining_and_divider(m, env, clear, rnd, dens)
    isl = next((p for p in LAYOUTS[layout] if p["jenis"] == "kitchen_island"), None)
    if isl:                                       # island arah 90: long axis along world x -> pendants spaced along x
        ix, iy = isl["posisi"]
        along_x = abs(math.sin(math.radians(isl.get("arah", 0)))) > 0.7
        _pendants(m, env, [ix - 0.5, ix + 0.5] if along_x else [ix], iy if along_x else iy - 0.5)
        if not along_x:
            _pendants(m, env, [ix], iy + 0.5)
    night = env["gelap"]
    # recessed downlights (visible fixtures; practical light only at night/evening)
    for dx in (-2.4, 0.4, 3.0):
        for dy in (-4.2, -1.3):
            B.cyl("downlight", (dx, dy, H - 0.002), 0.045, 0.004, B.glow("downlight", (1.0, 0.94, 0.85), 6 if night else 1.2),
                  verts=16, bevel=0)
            if night or env["malam"]:
                _practical(dx, dy, H - 0.05, 35, (1.0, 0.85, 0.66), 0.05, spot_down=True)
    if not night:
        # window light: soft sky light entering through the glass (a portal-like area light filling the window)
        L_ = B.light("AREA", ((WX0 + WX1) / 2, YB - 0.05, (WZ0 + WZ1) / 2), float(cfg.get("window_light", 300)),
                     (0.86, 0.92, 1.0), rot=(math.radians(-90), 0, 0))
        L_.data.shape = "RECTANGLE"
        L_.data.size, L_.data.size_y = WX1 - WX0, WZ1 - WZ0
    else:
        B.light("AREA", (0, -1.0, H - 0.1), 60, (1.0, 0.8, 0.62)).data.size = 3.0      # low warm room fill
    info["lookdev"] = {"probe_bounds": (-W, W, -6.0, YB, 0.0, H), "samples": 64}
    return info
