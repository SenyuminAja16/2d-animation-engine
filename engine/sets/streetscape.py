"""Street life layer (visual transformation, 2026-11-28): designed frontages and a dressed kerb zone for street sets.

A street reads as lived-in when every shop spills onto the pavement in a way that says what it sells, and the kerb
carries the clutter of a working city. This module does that generically for any street set:

  frontage(kind, ...)   the ~2 m strip in front of a shopfront, by shop type
      cafe     striped awning + valance, bistro tables with cups, A-frame chalkboard, flower boxes, blade sign
      grocer   striped awning, two-tier fruit stand (crates of apples/limes/pomegranates/kiwis), stacked crates
      florist  striped awning, flower boxes and zinc buckets of flowers, potted shrubs
      plain    door planters, sometimes delivery clutter (hand truck, boxes) or bin bags
  kerb(...)             trees in grates (in front of non-shop bays), bike hoops, newspaper boxes, parking signs, bins,
                        hydrants, benches between the lamps
  prop kinds            'chalkboard' (A-frame with custom chalk text), 'fruit_stand', 'flower_box', 'delivery_stack',
                        'cafe_set' -- placeable from production.yaml setting.props like any kit prop

All placement is seeded, keeps clear of the characters' blocking (`avoid`) and of lamp poles, and degrades to simple
procedural shapes when an asset is not downloaded (assetlib records the fallback). Coordinates: side sx = -1 / +1,
facade plane at x = sx * fx, pavement top z = zw, the road is toward -sx."""
from __future__ import annotations

import math
import random
from pathlib import Path

import bpy

import assetlib as A
import bl_utils as B

ROOT = Path(__file__).resolve().parents[2]
CHALK_FONT = ROOT / "assets/fonts/PermanentMarker-Regular.ttf"

KIND_BY_NAME = {"CAFE": "cafe", "TEA HOUSE": "cafe", "NOODLE BAR": "cafe", "BAKERY": "cafe", "COFFEE": "cafe",
                "GROCERY": "grocer", "DELI": "grocer", "MARKET": "grocer", "FRUIT": "grocer",
                "FLOWERS": "florist", "FLORIST": "florist", "GARDEN": "florist"}
# awning stripe pairs (sRGB): cream + accent. Saturated on purpose: the street's colour comes from its shops.
STRIPES = {"cafe": [((238, 230, 212), (28, 98, 74)), ((238, 230, 212), (178, 38, 44))],
           "grocer": [((238, 230, 212), (40, 120, 60)), ((246, 196, 70), (238, 230, 212))],
           "florist": [((238, 230, 212), (36, 70, 130)), ((238, 230, 212), (200, 90, 120))]}
FRUIT = ["food_apple_01", "food_lime_01", "food_pomegranate_01", "food_kiwi_01"]
FLOWERS = [("flower_gazania", "abcdefgh"), ("flower_ursinia", "abcde")]
PROPS = ("chalkboard", "fruit_stand", "flower_box", "delivery_stack", "cafe_set")


def kind_for(name):
    n = (name or "").upper()
    for k, v in KIND_BY_NAME.items():
        if k in n:
            return v
    return "plain"


# ------------------------------------------------------------------ materials & text
_MATS = {}


def _m(name, rgb, rough=0.6, metal=0.0):
    if name not in _MATS:
        _MATS[name] = B.mat(name, B.srgb(rgb), rough, metal=metal)
    return _MATS[name]


def stripes(name, c1, c2, width=0.22):
    """canvas stripes in object space along local Y (perpendicular to the facade when the awning runs along it)"""
    if name in _MATS:
        return _MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])
    div = N.new("ShaderNodeMath"); div.operation = "DIVIDE"; div.inputs[1].default_value = width
    L.new(sep.outputs["Y"], div.inputs[0])
    mod = N.new("ShaderNodeMath"); mod.operation = "FLOORED_MODULO"; mod.inputs[1].default_value = 2.0
    L.new(div.outputs[0], mod.inputs[0])
    gt = N.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 1.0
    L.new(mod.outputs[0], gt.inputs[0])
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"
    L.new(gt.outputs[0], mix.inputs["Factor"])
    mix.inputs[6].default_value = (*B.srgb(c1), 1)
    mix.inputs[7].default_value = (*B.srgb(c2), 1)
    L.new(mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.85
    b.inputs["Sheen Weight"].default_value = 0.3
    # canvas lets some sun through: a touch of translucency glow under the awning
    b.inputs["Subsurface Weight"].default_value = 0.0
    _MATS[name] = m
    return m


def label(body, loc, size, mat, rot, font=None, extrude=0.003, align="CENTER"):
    """free-standing text object; rot = (rx, ry, rz) degrees. Text faces +Z before rotation (rx=90 -> faces -Y)."""
    cu = bpy.data.curves.new("label", "FONT")
    cu.body, cu.size, cu.extrude = body, size, extrude
    cu.align_x, cu.align_y = align, "CENTER"
    if font and Path(font).exists():
        cu.font = bpy.data.fonts.load(str(font), check_existing=True)
    o = bpy.data.objects.new("label", cu)
    o.location = loc
    o.rotation_euler = tuple(math.radians(a) for a in rot)
    cu.materials.append(mat)
    bpy.context.scene.collection.objects.link(o)
    return o


def _cup(loc, parent=None):
    cer = _m("cafe_cup", (244, 242, 236), 0.25)
    B.cyl("cup", loc, 0.04, 0.09, cer, verts=16, parent=parent)
    B.cyl("cup_coffee", (loc[0], loc[1], loc[2] + 0.041), 0.034, 0.008, _m("coffee", (60, 34, 20), 0.15), verts=16, parent=parent)
    B.cyl("saucer", (loc[0], loc[1], loc[2] - 0.045), 0.075, 0.01, cer, verts=20, parent=parent)


# ------------------------------------------------------------------ hero props
def chalkboard(loc, rot, lines, parent=None, scale=0.78):
    """A-frame pavement sign with chalk lettering on both faces. lines = ["FREE COFFEE", "TOMORROW", ...]
    (alternating white / yellow / pink chalk). Board face: legs at local y=+-0.38 (z=0) meeting at the top (z=1.51)."""
    root = B.empty("chalkboard", loc, math.radians(rot))
    if parent is not None:
        root.parent = parent
    root.scale = (scale, scale, scale)
    if not A.place("standing_chalkboard_01", (0, 0, 0), 0, parent=root):
        frame = _m("chalk_frame", (120, 84, 50), 0.6)
        for s in (-1, 1):
            B.box("board", (0, s * 0.21, 0.78), (0.86, 0.03, 1.4), _m("chalk_black", (28, 30, 30), 0.9),
                  rot=(math.radians(13 * s), 0, 0), parent=root)
            B.box("board_rim", (0, s * 0.215, 1.45), (0.9, 0.04, 0.06), frame, parent=root)
    if isinstance(lines, str):
        lines = [x for x in lines.split("\n") if x.strip()]
    inks = [_m("chalk_white", (236, 236, 228), 0.95), _m("chalk_yellow", (250, 214, 90), 0.95),
            _m("chalk_pink", (246, 150, 170), 0.95)]
    lean = 13.0                                                    # face tilt from vertical
    zc, span = 0.95, 0.72                                          # board panel centre & usable height
    n = max(1, len(lines))
    sz = min(0.16, span / (n * 1.25))
    for face in (-1, 1):
        for i, ln in enumerate(lines):
            z = zc + span / 2 - (i + 0.5) * span / n
            y = face * (0.38 - 0.35 * z / 1.51 + 0.012)           # on the board surface, just proud of it
            size = sz * (1.0 if len(ln) > 7 else 1.25)
            t = label(ln, (0, y, z), size, inks[i % len(inks)], (90 - lean, 0, 0 if face < 0 else 180), CHALK_FONT,
                      extrude=0.0)
            t.parent = root
            if len(ln) * size * 0.66 > 0.6:                        # keep long lines inside the board (~0.66 m panel)
                k = 0.6 / (len(ln) * size * 0.66)
                t.scale = (k, k, k)
    return root


def flower_box(loc, rot, rnd, parent=None, length=0.91):
    """wooden planter box overflowing with flowers"""
    root = B.empty("flower_box", loc, math.radians(rot))
    if parent is not None:
        root.parent = parent
    if not A.place("planter_box_01", (0, 0, 0), 0, parent=root, fit={"width": length}):
        B.box("planter_box", (0, 0, 0.2), (length, 0.4, 0.4), _m("planter_wood", (120, 86, 56), 0.7), parent=root)
    aid, letters = FLOWERS[rnd.randrange(len(FLOWERS))]
    for k in range(5):
        p = A.place(aid, (-length * 0.38 + k * length * 0.19, rnd.uniform(-0.08, 0.08), 0.36), rnd.uniform(0, 360),
                    parts=f"{aid}_{rnd.choice(letters)}_LOD0", scale=rnd.uniform(1.3, 1.7), parent=root)
        if p is None:
            B.ball("flowers", (-length * 0.38 + k * length * 0.19, 0, 0.45), 0.1,
                   _m("flower_fallback", (240, 140, 40), 0.7), parent=root)
    return root


def fruit_stand(loc, rot, rnd, parent=None, length=2.4):
    """two-tier stand of fruit crates; local +x = toward the customer. length along local y."""
    root = B.empty("fruit_stand", loc, math.radians(rot))
    if parent is not None:
        root.parent = parent
    wood = _m("stand_wood", (122, 88, 58), 0.7)
    B.box("stand_base", (0.0, 0, 0.2), (1.2, length, 0.4), wood, parent=root)
    B.box("stand_riser", (-0.32, 0, 0.52), (0.56, length, 0.25), wood, parent=root)
    n = max(1, int(length / 1.18))
    for row, (dx, z0) in enumerate(((0.3, 0.4), (-0.32, 0.65))):
        for k in range(n):
            y = -length / 2 + (k + 0.5) * length / n
            ok = A.place("wooden_crate_02", (dx, y, z0), 0, parts="wooden_crate_02_crate", parent=root)
            if ok is None:
                B.box("crate", (dx, y, z0 + 0.15), (0.5, 1.1, 0.3), wood, parent=root)
            fruit = FRUIT[(row * n + k + rnd.randrange(4)) % len(FRUIT)]
            top = z0 + (0.4 if ok else 0.3)
            for i in range(4):                                     # a heaped layer of fruit
                for j in range(10):
                    fx = dx - 0.18 + i * 0.12 + rnd.uniform(-0.02, 0.02)
                    fy = y - 0.5 + j * 0.11 + rnd.uniform(-0.02, 0.02)
                    hz = top + 0.03 * math.sin(math.pi * (i + 0.5) / 4) * math.sin(math.pi * (j + 0.5) / 10) * 2
                    if A.place(fruit, (fx, fy, hz), rnd.uniform(0, 360), parent=root, scale=rnd.uniform(0.95, 1.1)) is None:
                        B.ball("fruit", (fx, fy, hz + 0.04), 0.045, _m("fruit_fb", (200, 50, 40), 0.4), parent=root)
    return root


def delivery_stack(loc, rot, rnd, parent=None):
    """hand truck with boxes, a couple of boxes on the ground"""
    root = B.empty("delivery_stack", loc, math.radians(rot))
    if parent is not None:
        root.parent = parent
    A.place("hand_truck", (0, 0, 0), 0, parent=root)
    for k in range(rnd.randint(2, 3)):
        A.place("cardboard_box_01", (0.0, -0.08, 0.06 + k * 0.34), rnd.uniform(-8, 8), parent=root)
    for k in range(rnd.randint(1, 3)):
        A.place("cardboard_box_01", (0.55 + rnd.uniform(0, 0.2), 0.3 * k - 0.3, k % 2 * 0.0), rnd.uniform(0, 360), parent=root)
    return root


def cafe_set(loc, rot, rnd, parent=None, cups=2):
    root = B.empty("cafe_set", loc, math.radians(rot))
    if parent is not None:
        root.parent = parent
    if not A.place("outdoor_table_chair_set_01", (0, 0, 0), 0, parent=root):
        B.cyl("cafe_table", (0, 0, 0.72), 0.32, 0.03, _m("bistro_top", (150, 110, 70), 0.5), verts=24, parent=root)
        B.cyl("cafe_leg", (0, 0, 0.36), 0.03, 0.72, _m("bistro_leg", (30, 30, 30), 0.4), parent=root)
    for k in range(cups):
        _cup((rnd.uniform(-0.15, 0.15), -0.12 + k * 0.24, 0.785), parent=root)
    return root


def prop(kind, p, root, rnd, env):
    """kit prop entry (setting.props): chalkboard (text), fruit_stand (size), flower_box, delivery_stack, cafe_set"""
    if kind == "chalkboard":
        chalkboard((0, 0, 0), 0, p.get("tulisan") or ["TODAY", "FRESH COFFEE"], parent=root)
    elif kind == "fruit_stand":
        fruit_stand((0, 0, 0), 0, rnd, parent=root, length=float((p.get("ukuran") or [2.4])[0]))
    elif kind == "flower_box":
        flower_box((0, 0, 0), 0, rnd, parent=root)
    elif kind == "delivery_stack":
        delivery_stack((0, 0, 0), 0, rnd, parent=root)
    elif kind == "cafe_set":
        cafe_set((0, 0, 0), 0, rnd, parent=root, cups=int(p.get("jumlah", 2)))


# ------------------------------------------------------------------ frontages
def awning(sx, fx, y0, y1, colors, name, depth=1.75, z_top=2.88, drop=0.5):
    """sloped striped canvas awning + scalloped valance across a shopfront (stripes run toward the street)"""
    nx = -sx
    m = stripes(f"awning_{name}", *colors)
    w = y1 - y0 - 0.5
    ang = math.atan2(drop, depth)
    xc = sx * fx + nx * depth / 2
    B.box("awning", (xc, (y0 + y1) / 2, z_top - drop / 2), (math.hypot(depth, drop), w, 0.03), m, bevel=0,
          rot=(0, -ang * sx, 0))
    x_edge = sx * fx + nx * depth
    B.box("awning_valance", (x_edge, (y0 + y1) / 2, z_top - drop - 0.12), (0.02, w, 0.26), m, bevel=0)
    arm = _m("awning_arm", (30, 30, 32), 0.4, metal=0.7)
    for yy in (y0 + 0.35, y1 - 0.35):
        B.box("awning_arm", (xc, yy, z_top - drop / 2 - 0.05), (math.hypot(depth, drop), 0.03, 0.03), arm,
              rot=(0, -ang * sx, 0))


def blade_sign(sx, fx, y, z, text, color, font=None):
    """projecting sign perpendicular to the facade, lettered on both faces (reads from down the street)"""
    nx = -sx
    arm = _m("blade_arm", (24, 24, 26), 0.4, metal=0.8)
    B.box("blade_bracket", (sx * fx + nx * 0.5, y, z + 0.34), (1.0, 0.04, 0.04), arm)
    panel = _m(f"blade_{color}", color, 0.45)
    B.box("blade_panel", (sx * fx + nx * 0.6, y, z), (0.78, 0.06, 0.5), panel)
    ink = _m("blade_ink", (246, 240, 226), 0.4)
    for f in (-1, 1):
        t = label(text, (sx * fx + nx * 0.6, y + f * 0.035, z), 0.15 if len(text) < 7 else 0.11, ink,
                  (90, 0, 0 if f < 0 else 180), font, extrude=0.004)
        if len(text) * 0.09 > 0.68:
            k = 0.68 / (len(text) * 0.09)
            t.scale = (k, k, k)


def cafe_interior(env, rnd, sx, fx, y0, y1):
    """what you see through a cafe window: warm wood counter with a marble top, espresso machine, pastry case,
    glowing pendants, chalk menu on the back wall, shelves of cups. Interior depth: facade -> fx + 2.2."""
    xi = lambda d: sx * (fx + d)                                                               # noqa: E731
    gw = y1 - y0 - 0.6
    yc = (y0 + y1) / 2
    ln = min(3.6, gw * 0.62)
    wood = _m("counter_wood", (118, 74, 44), 0.55)
    try:
        import pbr
        top = pbr.material("cafe_marble", "marble_01", tile=None) or _m("counter_top", (230, 228, 222), 0.25)
    except Exception:                                                                          # noqa: BLE001
        top = _m("counter_top", (230, 228, 222), 0.25)
    B.box("cafe_counter", (xi(1.35), yc, 0.5), (0.55, ln, 1.0), wood)
    B.box("cafe_counter_top", (xi(1.33), yc, 1.02), (0.62, ln + 0.06, 0.04), top)
    chrome = _m("chrome", (200, 202, 206), 0.15, metal=1.0)
    B.box("espresso", (xi(1.4), yc - ln * 0.28, 1.24), (0.4, 0.55, 0.4), chrome)
    B.box("espresso_top", (xi(1.4), yc - ln * 0.28, 1.46), (0.42, 0.57, 0.04), _m("espresso_red", (170, 30, 34), 0.3))
    case = _m("pastry_glass", (230, 240, 245), 0.05)
    B.box("pastry_case", (xi(1.3), yc + ln * 0.25, 1.2), (0.45, 0.9, 0.32), case)
    for k in range(6):
        B.ball("pastry", (xi(1.3), yc + ln * 0.25 - 0.35 + k * 0.14, 1.1), 0.05, _m("pastry", (214, 150, 70), 0.5))
    board = _m("menu_board", (24, 26, 26), 0.9)
    B.box("menu_board", (xi(2.15), yc, 2.0), (0.04, min(2.2, gw * 0.5), 0.9), board)
    ink = _m("chalk_white", (236, 236, 228), 0.95)
    for i, ln_ in enumerate(["ESPRESSO  3", "LATTE  4", "CROISSANT  3"]):
        label(ln_, (xi(2.12), yc, 2.25 - i * 0.24), 0.13, ink, (90, 0, -90 * sx), CHALK_FONT, extrude=0.0)
    for k in range(3):                                                 # glowing pendants over the counter
        yy = yc - ln / 2 + (k + 0.5) * ln / 3
        B.cyl("pendant_cord", (xi(1.35), yy, 2.55), 0.005, 0.5, _m("cord", (20, 20, 20), 0.5), verts=6)
        B.ball("pendant", (xi(1.35), yy, 2.27), 0.11, B.glow("pendant_glow", (1.0, 0.72, 0.42), 9.0))
    shelf = _m("cafe_shelf", (150, 104, 66), 0.6)
    cup = _m("cafe_cup", (244, 242, 236), 0.25)
    for z in (1.55, 1.9):
        B.box("cafe_shelf", (xi(2.05), yc - gw * 0.33, z), (0.25, 0.9, 0.03), shelf)
        for k in range(5):
            B.cyl("shelf_cup", (xi(2.05), yc - gw * 0.33 - 0.36 + k * 0.18, z + 0.06), 0.04, 0.09, cup, verts=12)
    B.light("POINT", (xi(1.0), yc, 2.4), 60 if not env["gelap"] else 150, (1.0, 0.78, 0.55), 0.3)


def frontage(kind, env, rnd, sx, fx, zw, y0, y1, name, avoid, feature=None):
    """dress the pavement in front of a shopfront y0..y1 on side sx. feature (dict) = the story's hero shop:
    {'sign': [lines], 'sign_at': [x, y], 'sign_rot': deg, 'tables': n}"""
    feature = feature or {}
    nx = -sx
    clear = lambda x, y, r=0.85: not any(abs(x - a[0]) < r and abs(y - a[1]) < r for a in avoid)  # noqa: E731
    at = lambda d, y: (sx * (fx - d), y)                                                       # noqa: E731
    pal = STRIPES.get(kind)
    if pal:
        awning(sx, fx, y0, y1, pal[rnd.randrange(len(pal))], f"{kind}{rnd.randrange(99)}")
    w = y1 - y0
    if kind == "cafe":
        cafe_interior(env, rnd, sx, fx, y0, y1)
        n = int(feature.get("tables", max(1, int((w - 1.2) / 2.0))))
        for k in range(n):
            y = y0 + 0.9 + (k + 0.5) * (w - 1.8) / max(1, n)
            x, _ = at(1.05, y)
            if clear(x, y, 0.95):
                cafe_set((x, y, zw), rnd.uniform(-10, 10), rnd, cups=rnd.randint(1, 2))
        for yy in (y0 + 0.45, y1 - 0.45):
            x, _ = at(0.3, yy)
            if clear(x, yy):
                flower_box((x, yy, zw), 90, rnd, length=0.7)
        sy = feature.get("sign_at", [None, y0 + 0.5])[1]
        sxw = feature.get("sign_at", [sx * (fx - 2.35), None])[0]
        if feature.get("sign") or ("sign" not in feature and rnd.random() < 0.7):   # sign: false = placed as a prop
            if feature.get("sign") or clear(sxw, sy):
                chalkboard((sxw, sy, zw), feature.get("sign_rot", 0 if sx < 0 else 180),
                           feature.get("sign") or rnd.choice([["TODAY", "FLAT WHITE", "$3"], ["FRESH", "CROISSANTS"],
                                                              ["COFFEE", "& CAKE"]]))
        blade_sign(sx, fx, y0 + 0.7, 3.85, feature.get("blade", "CAFE"), (28, 98, 74) if pal is None else (28, 70, 60),
                   CHALK_FONT)
    elif kind == "grocer":
        yc = (y0 + y1) / 2
        ln = min(4.8, w - 1.4)
        x, _ = at(1.0, yc)
        if clear(x, yc, 1.0):
            fruit_stand((x, yc, zw), 0 if sx < 0 else 180, rnd, length=ln)
        for yy in (y0 + 0.4, y1 - 0.4):
            x, _ = at(0.4, yy)
            if clear(x, yy):
                for k in range(rnd.randint(2, 4)):
                    A.place(rnd.choice(["plastic_crate_01", "plastic_crate_02"]), (x, yy, zw + k * 0.3), rnd.uniform(-6, 6))
        blade_sign(sx, fx, y0 + 0.7, 3.85, name.split()[0][:8], (170, 60, 30), CHALK_FONT)
    elif kind == "florist":
        k = 0
        y = y0 + 0.7
        while y < y1 - 0.6:
            x, _ = at(0.35, y)
            if clear(x, y):
                flower_box((x, y, zw), 90, rnd)
            x2, _ = at(1.15, y + 0.4)
            if k % 2 == 0 and clear(x2, y + 0.4):
                zinc = _m("zinc", (150, 156, 160), 0.35, metal=0.8)
                for b in range(3):
                    bx, by = x2 + nx * 0.0, y + 0.1 + b * 0.32
                    B.cyl("bucket", (bx, by, zw + 0.17), 0.13, 0.34, zinc, verts=16)
                    aid, letters = FLOWERS[(k + b) % 2]
                    A.place(aid, (bx, by, zw + 0.3), rnd.uniform(0, 360), parts=f"{aid}_{rnd.choice(letters)}_LOD0", scale=1.6)
            y += 1.05
            k += 1
        blade_sign(sx, fx, y0 + 0.7, 3.85, "FLOWERS", (190, 70, 110), CHALK_FONT)
    else:
        if rnd.random() < 0.35:
            yy = rnd.uniform(y0 + 0.8, y1 - 0.8)
            x, _ = at(0.55, yy)
            if clear(x, yy, 1.0):
                delivery_stack((x, yy, zw), rnd.uniform(0, 360), rnd)
    # potted shrubs by the door on every shop
    for yy in (y0 + 0.25,):
        x, _ = at(0.25, yy)
        if clear(x, yy) and rnd.random() < 0.6:
            A.place("planter_pot_clay", (x, yy, zw), 0, scale=1.3)
            A.place(rnd.choice(["potted_plant_01", "potted_plant_02"]), (x, yy, zw + 0.05), rnd.uniform(0, 360), scale=1.4)


def kerb(env, rnd, sx, zw, kx, ys, avoid, lamps, shops, crosswalk, trees=True, dens=1.0):
    """kerb furniture along side sx at x = sx*kx..: trees in grates in front of non-shop bays, bike hoops, newspaper
    boxes, parking signs, bins, hydrants. ys = (y_start, y_end)."""
    clear = lambda x, y, r=0.95: not any(abs(x - a[0]) < r and abs(y - a[1]) < r for a in avoid)  # noqa: E731
    in_shop = lambda y: any(a - 0.5 < y < b + 0.5 for a, b in shops)                             # noqa: E731
    steel = _m("kerb_steel", (40, 42, 44), 0.35, metal=0.8)
    y = ys[0] + rnd.uniform(0, 2)
    last_tree = -99.0
    while y < ys[1]:
        x = sx * (kx + 0.55)
        if any(abs(y - ly) < 1.4 for ly in lamps) or abs(y - crosswalk) < 2.5 or not clear(x, y):
            y += 1.6
            continue
        r = rnd.random()
        if trees and not in_shop(y) and y - last_tree > 8.0 and A.available("island_tree_02"):
            B.box("tree_grate", (x, y, zw + 0.004), (1.2, 1.2, 0.01), _m("grate", (28, 28, 30), 0.5, metal=0.6), bevel=0)
            B.box("tree_soil", (x, y, zw + 0.002), (1.0, 1.0, 0.01), _m("soil", (70, 52, 38), 0.95), bevel=0)
            A.place("island_tree_02", (x + sx * 0.05, y, zw - 0.02), rnd.uniform(0, 360), scale=rnd.uniform(1.0, 1.15))
            last_tree = y
            y += 4.5
            continue
        if r < 0.2 * dens:                                           # bike hoops
            for k in range(2):
                yy = y + k * 0.8
                B.wire([(x, yy - 0.3, zw), (x, yy - 0.3, zw + 0.8), (x, yy + 0.3, zw + 0.8), (x, yy + 0.3, zw)], 0.025, steel)
        elif r < 0.38 * dens:                                        # newspaper boxes in a row
            cols = [(196, 40, 40), (40, 84, 170), (238, 190, 40), (40, 130, 80)]
            for k in range(rnd.randint(2, 3)):
                c = cols[(k + rnd.randrange(4)) % 4]
                yy = y + k * 0.5
                B.box("news_box", (x, yy, zw + 0.68), (0.42, 0.44, 0.62), _m(f"news{c}", c, 0.35))
                B.box("news_window", (x - sx * 0.215, yy, zw + 0.78), (0.01, 0.34, 0.24), _m("news_glass", (20, 24, 28), 0.08))
                for dy in (-0.16, 0.16):
                    B.box("news_leg", (x, yy + dy, zw + 0.18), (0.3, 0.03, 0.36), steel)
        elif r < 0.5 * dens:                                         # parking sign
            B.cyl("sign_pole", (x, y, zw + 1.25), 0.03, 2.5, steel, verts=10)
            B.box("parking_plate", (x, y, zw + 2.25), (0.03, 0.42, 0.52), _m("parking_blue", (30, 70, 160), 0.4))
            for f in (-1, 1):
                label("P", (x + f * 0.02, y, zw + 2.25), 0.36, _m("sign_white", (245, 245, 245), 0.4),
                      (90, 0, 90 * f), None, extrude=0.002)
        elif r < 0.64 * dens:
            A.place("metal_trash_can", (x, y, zw), rnd.uniform(0, 360), parts="rust" if rnd.random() < 0.3 else "clean")
            if rnd.random() < 0.5:
                A.place("trashbag", (x + sx * 0.1, y + 0.55, zw), rnd.uniform(0, 360))
        elif r < 0.74 * dens:
            A.place("fire_hydrant", (x, y, zw), (90 if sx < 0 else -90) + rnd.uniform(-20, 20),
                    parts="aged" if rnd.random() < 0.4 else "clean")
        y += rnd.uniform(3.2, 5.0)
