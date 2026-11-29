"""Rig 2D berlapis (layered sprites) untuk tokoh manusia.

Alih-alih satu gambar utuh per pose, tokoh dipecah jadi lapisan yang digambar di kanvas yang sama
(1000 x 1400) sehingga semuanya pas ditumpuk:

  kaki_<pose>      berdiri / jalanA-D / duduk
  badan            torso, rompi, celemek, tas, handuk
  lengan_kiri/kanan (+ _tunjuk)   lengan lurus ke bawah; diputar di bahu (pivot) oleh Blender
  kepala           telinga, kepala, rambut, hijab, topi; diputar di leher (miring kepala)
  wajah            pipi merah, kacamata
  mata_<bentuk>    open / closed / happy / wide / squint  (melirik = lapisan 'open' digeser)
  alis_<bentuk>    calm / raised / soft / sad / angry
  mulut_<bentuk>   flat / smile / frown / open / opensmile / whistle (+ kumis)
  fx_peluit_0/1    gelombang bunyi peluit
  belakang*        tampak belakang (gambar utuh, dipakai saat membelakangi kamera)

Gaya gambar sama persis dengan chars.draw_human (fungsi gambarnya dipakai ulang).
rig.json menjelaskan pivot, sudut pose lengan, dan cara menerjemahkan nama varian lama
(talk, smile, point, wave, walkA, back, ...) ke kombinasi lapisan, sehingga plan.json tidak berubah."""
import json
import math
from contextlib import contextmanager

from PIL import ImageDraw

from . import chars as C
from .chars import EXPR, HX, Canvas

# Phase 4.1-B: bawah = FOKUS menatap ke bawah (mata terbuka, kilau bawah) -- dibedakan dari ngantuk/sedih/closed/happy
EYES = ["open", "closed", "happy", "wide", "squint", "bawah", "ngantuk", "sedih"]
BROWS = ["calm", "raised", "soft", "sad", "angry", "fokus"]
MOUTHS = ["flat", "smile", "frown", "open", "opensmile", "whistle", "chew", "chew2"]
LEGS = ["stand", "walkA", "walkB", "walkC", "walkD", "sit"]
FOOT_Y = 1336                        # dasar sepatu saat berdiri (y kanvas) -> diletakkan tepat di tanah
SIT_DROP = 120                       # duduk di dingklik pendek: badan turun 120 px; lutut setinggi pinggul, betis tegak
SEAT_Y = 1088                        # garis pantat (y kanvas): tinggi dudukan = (FOOT_Y - SIT_DROP - SEAT_Y) px
SIT_FLOOR = FOOT_Y - SIT_DROP        # lantai (y kanvas) saat duduk
MOUTH = (500, 612)                   # titik mulut (y + yo bila berhijab): tujuan sendok
EYE = (500, 455)                     # pusat mata: titik acuan arah pandang

SHOULDER = {-1: (360, 760), 1: (640, 760)}
NECK = (500, 720)
HAND = (12, 228)                     # ujung tangan relatif bahu saat lengan lurus ke bawah (x dikali sisi)
WRIST = (12, 198)                    # pergelangan relatif bahu (Phase 4B: tangan genggam berputar di sini)
# tangan genggam berlapis (Phase 4B): titik genggam relatif pergelangan saat tangan menggantung (px kanvas)
GRIP_HAND = {"power": (0, 42), "pinch": (0, 30), "wrap": (0, 46), "palm": (0, 34), "hook": (0, 50)}
ELBOW = (16, 116)                    # siku relatif bahu (x dikali sisi)
TURN_PX = 70                         # tampak 3/4: fitur wajah bergeser sekian px ke arah hadap
PROFILE_SQUASH = 0.66                # tampak profil (Phase 4.1-B): badan lebih ramping lagi
Q_SQUASH = 0.88                      # tampak 3/4: badan sedikit lebih ramping
# Directional turn drawings (2026-11-29): intermediate yaws between front (0) and 3/4 (1). A turn plays these real
# drawings (head, hair, ears, face, eyes, brows, mouth, body) in order instead of squashing a flat card through an
# edge-on sliver. The ladder is generic: side (profile, 2) and rear drawings can be added as further steps.
YAW_STEPS = (0.25, 0.5, 0.75)


def yaw_sfx(t):
    """layer suffix of an intermediate directional drawing (0.25 -> '_y25')"""
    return f"_y{int(round(t * 100))}"
SHOULDER_Q = {-1: (382, 760), 1: (610, 760)}
SHOULDER_S = {-1: (452, 760), 1: (560, 760)}   # tampak profil (Phase 4.1-B): kedua bahu mendekati garis tengah badan ramping   # bahu pada tampak 3/4 (menghadap kanan layar; kiri = cermin)
LOOK_PX = 30                         # geseran mata saat melirik


def _face_part(c, eyes="-", brows="-", mouth="-", mustache=False, glasses=False, blush=False, yo=0, detail=None, turn=0):
    EXPR["__part"] = (eyes, brows, mouth)
    try:
        C.face(c, "__part", mustache, glasses, blush, yo, detail, turn)
    finally:
        del EXPR["__part"]


def _segment(c, a, b, w, fill, cap_a="round", cap_b="round", side=1):
    """ruas lengan berlapis dengan ujung sendi yang tidak menimbulkan garis sambungan saat diputar.
    cap: round = garis tepi melingkar penuh | outer = garis tepi hanya di setengah sisi luar (bahu menempel badan)
    | none = garis tepi berhenti datar di pusat sendi (ruas yang menumpuk di atas ruas lain).
    Isi ujung selalu bulat, jadi sendi tetap mulus ketika ditekuk."""
    S, OL, INK = C.S, C.OL * ((PROF or {}).get("ol", 1.0)), C.INK
    d = c.d
    pa, pb = (a[0] * S, a[1] * S), (b[0] * S, b[1] * S)
    ro = (w / 2 + OL) * S
    d.line([pa, pb], fill=INK, width=int(2 * ro))
    for (x, y), cap in ((pa, cap_a), (pb, cap_b)):
        box = [x - ro, y - ro, x + ro, y + ro]
        if cap == "round":
            d.ellipse(box, fill=INK)
        elif cap == "outer":                                   # setengah lingkaran sisi luar + atas
            d.pieslice(box, 230, 410, fill=INK) if side > 0 else d.pieslice(box, 130, 310, fill=INK)
    d.line([pa, pb], fill=fill, width=int(w * S))
    for x, y in (pa, pb):
        r = w / 2 * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


# ------------------------------------------------------------------ continuous arm (natural articulation, 2026-11)
# One sleeve from shoulder to wrist, drawn straight with a single silhouette (tapered, one outline, cuff). Blender bends
# it smoothly at the elbow (bl_rig: deformed mesh, dual-quaternion skinning), so there is no hinge, seam or exposed
# joint cap. Hands are separate layers pivoting at the wrist (hand_shape / grip_hand), tucked under the cuff.
ARM_TAPER = (52, 44, 37)             # sleeve width (px, x ARM_W) at shoulder / elbow / wrist
CUFF = 16                            # cuff band length above the wrist (px)
ELBOW_FRAC = 0.54                    # elbow position along shoulder->wrist for proportion profiles (upper ~ forearm)

# ------------------------------------------------------------------ stick limbs (Style 01 default since 2026-11-29)
# Slim Hybrid with stickman-inspired limbs: every arm and leg is ONE ink stroke of constant width (no sleeve, cuff,
# outline or joint shape), bent by Blender as a soft rubber-hose curve (bl_rig: wide skinning zone 'limb_bend'), ending
# in a simple mitten hand / small rounded shoe. The joints, anchors, IK and grip hands are unchanged, so every pose,
# walk and interaction solver keeps working. 'sleeve' (look.limbs) = the previous Slim Hybrid construction (legacy).
# Curve-limb colour (2026-11-29 user choice "option 1"): a warm charcoal slightly lighter than the outline ink. The
# character shading multiplies albedo by ambient 0.5 .. lit 1.0, so the old ink (38,30,32) rendered at ~19-38 luma and
# vanished on dark sets (floating hands); this renders at ~38-76: readable on dark sets, still a dark line on bright
# ones. One colour for every frame (no per-frame switching), no outline.
CURVE_INK = (76, 64, 60, 255)
CURVE = False                        # curve limbs: Blender builds the front/3-4 limbs as Bezier strokes (bl_rig)
STICK = False                        # active while drawing a character whose look asks for stick limbs (write())
STICK_ARM, STICK_LEG = 18, 20        # stroke width (canvas px; the outline weight is 12) -- 2026-11-29 refinement +20 %
STICK_EDGE, STICK_EDGE_COL = 2.0, (172, 164, 154, 255)   # thin mid-tone edge: the dark stroke stays readable on dark sets
STICK_SHOULDER = (9, 10)             # arm root moved inward / down (canvas px): the stroke starts inside the torso
STICK_BEND = 0.36                    # soft bend zone, fraction of the shorter segment (rounded elbow / knee)
STICK_HANG = 18                      # rest wrist/hand moved outward (canvas px): the arm hangs clear of the torso


def _stroke(c, pts, w, col=None, smooth=3, edge=True):
    """one ink stroke through pts: Chaikin-rounded corners, round caps, constant width, thin light edge"""
    col = col or C.INK
    for _ in range(smooth if len(pts) > 2 else 0):
        q = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            q += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        q.append(pts[-1])
        pts = q
    if edge and not CURVE:              # curve limbs: no light edge (it read as a grey cable outline)
        _blob(c, [("l", pts, w + 2 * STICK_EDGE)], STICK_EDGE_COL, 0)
    _blob(c, [("l", pts, w)], col, 0)


def _stick_foot(c, x, y_bottom, side, shoes):
    """small rounded shoe, toe toward the outer side (front view) / forward (3/4); sole on y_bottom"""
    _blob(c, [("e", x + side * 13, y_bottom - 16, 29, 16)], shoes, 0.75 * C.OL)


def _path(pts, widths, n=56):
    """resample a polyline -> [(point, width, unit direction)]"""
    seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    tot = sum(seg)
    out = []
    for i in range(n + 1):
        s, acc = tot * i / n, 0.0
        for k, L in enumerate(seg):
            if s <= acc + L or k == len(seg) - 1:
                t = (s - acc) / L if L else 0.0
                (x0, y0), (x1, y1) = pts[k], pts[k + 1]
                out.append(((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t), widths[k] + (widths[k + 1] - widths[k]) * t,
                            ((x1 - x0) / L, (y1 - y0) / L)))
                break
            acc += L
    return out


def _tube_poly(path, grow, cap0=True, ext1=0.0):
    """outline polygon of a tapered tube: round cap at the start, flat end (extended by ext1 along the direction)"""
    left = [(p[0] - d[1] * (w / 2 + grow), p[1] + d[0] * (w / 2 + grow)) for p, w, d in path]
    right = [(p[0] + d[1] * (w / 2 + grow), p[1] - d[0] * (w / 2 + grow)) for p, w, d in path]
    if ext1:
        (p, w, d) = path[-1]
        left[-1] = (left[-1][0] + d[0] * ext1, left[-1][1] + d[1] * ext1)
        right[-1] = (right[-1][0] + d[0] * ext1, right[-1][1] + d[1] * ext1)
    cap = []
    if cap0:
        (p, w, d), r = path[0], path[0][1] / 2 + grow
        n = (-d[1], d[0])
        for k in range(1, 18):
            th = math.pi * (1 - k / 18)                          # right edge -> behind the start -> left edge
            cap.append((p[0] + r * (math.cos(th) * n[0] - math.sin(th) * d[0]),
                        p[1] + r * (math.cos(th) * n[1] - math.sin(th) * d[1])))
    return [right[0]] + cap + left + right[::-1][:-1]


def _fill_poly(c, pts, col):
    c.d.polygon([(x * C.S, y * C.S) for x, y in pts], fill=col)


def _sleeve(c, side, sleeve):
    """whole arm: shoulder cap (outline only on the outer half: it merges into the torso), tapered sleeve, cuff"""
    S = C.S
    sx, sy = SHOULDER[side]
    E = (sx + side * ELBOW[0], sy + ELBOW[1])
    Wr = (sx + side * WRIST[0], sy + WRIST[1])
    if STICK:                                                        # one straight stroke; Blender bends it softly
        _stroke(c, [(sx, sy), (Wr[0], Wr[1] + 6)], STICK_ARM)
        return
    w = [v * ARM_W for v in ARM_TAPER]
    ow = C.OL * ((PROF or {}).get("ol", 1.0))
    path = _path([(sx, sy), E, Wr], w)
    _fill_poly(c, _tube_poly(path, ow, ext1=ow), C.INK)
    _fill_poly(c, _tube_poly(path, 0), sleeve)
    r = w[0] / 2 + ow + 1                                            # shoulder: no outline on the inner-top quarter
    a0, a1 = (176, 292) if side > 0 else (248, 364)
    c.d.pieslice([(sx - r) * S, (sy - r) * S, (sx + r) * S, (sy + r) * S], a0, a1, fill=sleeve)
    # folds: inner elbow crease + a soft fold on the upper arm (they bend with the sleeve)
    ein = -side
    C.taper(c, [(E[0] + ein * (w[1] / 2 - 5), E[1] - 14), (E[0] + ein * (w[1] / 2 - 15), E[1] + 2),
                (E[0] + ein * (w[1] / 2 - 9), E[1] + 12)], 4.5, 1.2, C.darker(sleeve, 0.72))
    C.taper(c, [(sx - side * 2, sy + ELBOW[1] * 0.45), (sx + side * 10, sy + ELBOW[1] * 0.58)], 3.5, 1, C.darker(sleeve, 0.82))
    # cuff: slightly wider band at the wrist (covers the wrist pivot when the hand bends)
    cuff = _path([(Wr[0] - side * 0.4, Wr[1] - CUFF), Wr], [w[2] + 7, w[2] + 9], n=6)
    _fill_poly(c, _tube_poly(cuff, ow, cap0=False, ext1=ow * 0.6), C.INK)
    _fill_poly(c, _tube_poly(cuff, 0, cap0=False), C.darker(sleeve, 0.8))
    m = c.im.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    c.shade(mask=m, dx=15, dy=4, k=0.8, blur=6)                  # soft form shade on one edge; no light streak


# ------------------------------------------------------------------ hand library (wrist-pivoted layers)
# Drawn hanging from the wrist (fingers down, thumb on the inner side = in front, like the arms-down front view).
# The wrist rotation (rig) orients them per pose; every shape has a wrist stub that tucks under the cuff.
HAND_SHAPES = ["relaxed", "open", "point", "fist", "half", "talk", "ask", "tense", "reach"]


def _blob(c, prims, fill, ow):
    """one silhouette from several primitives: all outlines first, then all fills (no inner joint lines)"""
    S = C.S
    for col, g in ((C.INK, ow), (fill, 0)):
        for pr in prims:
            k = pr[0]
            if k == "e":
                _, x, y, rx, ry = pr
                c.d.ellipse([(x - rx - g) * S, (y - ry - g) * S, (x + rx + g) * S, (y + ry + g) * S], fill=col)
            elif k == "r":
                _, x0, y0, x1, y1, rad = pr
                c.d.rounded_rectangle([(min(x0, x1) - g) * S, (y0 - g) * S, (max(x0, x1) + g) * S, (y1 + g) * S],
                                      radius=(rad + g) * S, fill=col)
            elif k == "l":
                _, pts, wd = pr
                ww = wd + 2 * g
                c.d.line([(x * S, y * S) for x, y in pts], fill=col, width=int(ww * S), joint="curve")
                for x, y in (pts[0], pts[-1]):
                    c.d.ellipse([(x - ww / 2) * S, (y - ww / 2) * S, (x + ww / 2) * S, (y + ww / 2) * S], fill=col)


def _stick_hand(c, side, skin, shape):
    """stick-limb hands: small mittens hanging from the wrist (stroke end), the same 9 shapes, few inner lines"""
    sx, sy = SHOULDER[side]
    wx, wy = sx + side * WRIST[0], sy + WRIST[1]
    X = lambda dx: wx + side * dx                                   # noqa: E731  (dx > 0: outer side)
    ow = 0.45 * C.OL
    K = 1.1                                                          # mitten scale (balances the thicker stroke)
    e = lambda x, y, rx, ry: ("e", X(x * K), wy + y * K, rx * K, ry * K)             # noqa: E731
    r = lambda x0, y0, x1, y1, rad: ("r", X(x0 * K), wy + y0 * K, X(x1 * K), wy + y1 * K, rad * K)   # noqa: E731
    ln = lambda pts, wd: ("l", [(X(x * K), wy + y * K) for x, y in pts], wd * K)  # noqa: E731
    sh = C.darker(skin, 0.7)
    fingers = lambda spec, wd=7.5: [ln([(x0, 20), (x1, y1)], wd) for x0, x1, y1 in spec]   # noqa: E731
    prims = {
        "relaxed": [e(1, 21, 18, 20), e(-15, 17, 6, 9)],
        "half": [e(1, 20, 18, 18), e(-15, 16, 6, 8)],
        "fist": [e(0, 19, 18, 18)],
        "tense": [e(0, 19, 18, 18), e(15, 11, 6, 6), e(17, 21, 6, 6), e(15, 31, 6, 6)],
        "point": [e(2, 16, 16, 15), ln([(-4, 22), (-5, 60)], 8.5), e(-13, 12, 5, 7)],
        "open": [e(0, 15, 16, 14)] + fingers(((-8, -11, 42), (0, 0, 46), (8, 11, 42))) + [ln([(-12, 9), (-25, 22)], 8.5)],
        "ask": [e(0, 14, 16, 13)] + fingers(((-9, -17, 38), (0, -1, 45), (9, 15, 38))) + [ln([(-12, 8), (-28, 15)], 8.5)],
        "reach": [e(0, 15, 16, 14)] + fingers(((-8, -13, 50), (0, -1, 54), (8, 9, 50))) + [ln([(-12, 8), (-27, 22)], 8.5)],
        "talk": [r(-15, 0, 15, 42, 14), ln([(-12, 8), (-23, 25)], 8.5)],
    }[shape]
    _blob(c, prims, skin, ow)
    if shape in ("fist", "tense"):
        C.taper(c, [(X(15), wy + 16), (X(4), wy + 19)], 3.5, 1, sh)
    elif shape == "talk":
        C.taper(c, [(X(-4), wy + 30), (X(-4), wy + 40)], 3, 1, sh); C.taper(c, [(X(5), wy + 30), (X(5), wy + 40)], 3, 1, sh)


def hand_shape(c, side, skin, shape):
    """non-grip hand poses: relaxed | open | point | fist | half | talk | ask | tense | reach"""
    if STICK:
        return _stick_hand(c, side, skin, shape)
    sx, sy = SHOULDER[side]
    wx, wy = sx + side * WRIST[0], sy + WRIST[1]
    X = lambda dx: wx + side * dx                                   # noqa: E731  (dx > 0: outer side)
    ow = 0.8 * C.OL * ((PROF or {}).get("ol", 1.0))
    sh = C.darker(skin, 0.68)
    pal = tuple(min(255, int(v * 1.12 + 8)) for v in skin[:3]) + (255,)
    stub = ("l", [(wx, wy - 18), (wx, wy + 6)], 27)
    e = lambda x, y, rx, ry: ("e", X(x), wy + y, rx, ry)             # noqa: E731
    r = lambda x0, y0, x1, y1, rad: ("r", X(x0), wy + y0, X(x1), wy + y1, rad)   # noqa: E731
    ln = lambda pts, wd: ("l", [(X(x), wy + y) for x, y in pts], wd)  # noqa: E731
    line = lambda pts, w0, w1, col=sh: C.taper(c, [(X(x), wy + y) for x, y in pts], w0, w1, col)   # noqa: E731
    if shape == "relaxed":                                            # fingers softly curled toward the palm side
        _blob(c, [stub, r(-17, 0, 17, 38, 15), e(2, 42, 18, 17), e(-6, 52, 10, 9)], skin, ow)
        line([(11, 40), (5, 54)], 4, 1); line([(2, 44), (-4, 56)], 4, 1)
        _blob(c, [e(-13, 27, 8, 14)], skin, ow * 0.7)                                       # thumb resting in front
    elif shape == "open":                                             # flat open hand, fingers spread a little
        _blob(c, [stub, r(-19, 0, 19, 36, 14)] + [ln([(x0, 30), (x1, y1)], 11.5) for x0, x1, y1 in
                                                ((-12, -16, 62), (-4, -5, 70), (5, 6, 70), (13, 18, 62))]
              + [ln([(-14, 12), (-30, 30)], 12.5)], skin, ow)
        line([(-8, 18), (8, 30)], 3, 1)
    elif shape == "point":                                            # fist + index finger along the hand axis
        _blob(c, [stub, r(-16, 0, 17, 34, 13), e(5, 34, 14, 10), ln([(-8, 26), (-9, 92)], 14)], skin, ow)
        line([(15, 16), (4, 20)], 3.5, 1); line([(15, 27), (5, 30)], 3.5, 1)
        _blob(c, [e(-6, 20, 7, 10)], skin, ow * 0.7)                                        # thumb tucked on the fist
    elif shape == "fist":
        _blob(c, [stub, r(-19, 0, 19, 46, 16)], skin, ow)
        for y in (14, 25, 36):
            line([(19, y), (6, y + 2)], 4, 1)
        _blob(c, [ln([(-15, 18), (-1, 30)], 13)], skin, ow * 0.7)
    elif shape == "half":                                             # loose fist (hand on hip / resting)
        _blob(c, [stub, r(-18, 0, 18, 36, 14), e(2, 42, 18, 15)], skin, ow)
        line([(14, 36), (8, 48)], 4, 1); line([(5, 40), (-1, 52)], 4, 1)
        _blob(c, [e(-13, 28, 8, 14)], skin, ow * 0.7)
    elif shape == "talk":                                             # conversational: fingers together, palm toward camera
        _blob(c, [stub, r(-19, 0, 19, 38, 15), r(-17, 28, 17, 66, 13), ln([(-15, 12), (-29, 30)], 12.5)], skin, ow)
        c.ellipse(X(0), wy + 22, 11, 12, pal, outline=False)
        line([(-6, 50), (-6, 63)], 3, 1); line([(2, 50), (2, 64)], 3, 1); line([(10, 50), (10, 62)], 3, 1)
        line([(-10, 16), (9, 28)], 3, 1)
    elif shape == "ask":                                              # palm up / open question: spread fingers, light palm
        _blob(c, [stub, r(-20, 0, 20, 36, 15)] + [ln([(x0, 30), (x1, y1)], 11) for x0, x1, y1 in
                                                ((-12, -19, 60), (-4, -7, 68), (5, 6, 68), (13, 20, 60))]
              + [ln([(-15, 10), (-33, 22)], 12.5)], skin, ow)
        c.ellipse(X(0), wy + 20, 13, 12, pal, outline=False)
        line([(-11, 14), (10, 26)], 3, 1); line([(-8, 24), (12, 18)], 3, 1)
    elif shape == "tense":                                            # clenched (annoyed): squarer fist, knuckles, tendons
        _blob(c, [stub, r(-20, 0, 20, 44, 11), e(13, 12, 9, 8), e(15, 26, 9, 8), e(13, 39, 9, 8)], skin, ow)
        for y in (19, 32):
            line([(21, y), (5, y + 1)], 4.5, 1.5)
        line([(-4, -10), (-3, 2)], 3, 1); line([(5, -10), (5, 2)], 3, 1)
        _blob(c, [ln([(-16, 16), (0, 28)], 13.5)], skin, ow * 0.7)
    elif shape == "reach":                                            # receiving / reaching: long open fingers, thumb out
        _blob(c, [stub, r(-19, 0, 19, 36, 14)] + [ln([(x0, 30), (x0 - 3, 52), (x1, y1)], 11.5) for x0, x1, y1 in
                                                ((-12, -18, 66), (-4, -9, 74), (5, 1, 74), (13, 11, 66))]
              + [ln([(-14, 10), (-32, 24), (-36, 34)], 12.5)], skin, ow)
        c.ellipse(X(-1), wy + 20, 11, 11, pal, outline=False)


def _finger_gaps(c, xs, y0, y1, sh):
    for x in xs:
        C.taper(c, [(x, y0), (x, y1)], 4, 1, sh)


def grip_hand(c, side, skin, style, layer):
    """tangan genggam berlapis, menggantung dari pergelangan (wx, wy); ibu jari di sisi dalam (-side).
    layer 'b' = BELAKANG benda (pergelangan, telapak, jari di bawah/balik benda)
    layer 'f' = DEPAN benda (jari melingkar / ibu jari di atas tepi) -> benda terlihat DI DALAM genggaman"""
    sx, sy = SHOULDER[side]
    wx, wy = sx + side * WRIST[0], sy + WRIST[1]
    sh = C.darker(skin, 0.68)
    if layer == "b":
        if not STICK:
            c.limb([(wx, wy - 10), (wx, wy + 8)], 30, skin)                                # pangkal pergelangan
        if style == "pinch":                                                              # telapak + jari lurus ke pusat piring
            c.rrect(wx - 27, wy + 2, wx + 27, wy + 68, 22, skin)
            _finger_gaps(c, (wx - 9, wx + 9), wy + 42, wy + 64, sh)
        elif style == "palm":
            c.rrect(wx - 27, wy + 2, wx + 27, wy + 64, 22, skin)
            _finger_gaps(c, (wx - 9, wx + 9), wy + 40, wy + 60, sh)
        else:                                                                             # telapak kepalan
            c.rrect(wx - 30, wy + 2, wx + 30, wy + 58, 22, skin)
        return
    FO = 8                                                                                # garis tepi jari depan: lebih tipis dari badan
    if style == "power":                                                                  # jari melingkari gagang + ibu jari
        c.rrect(wx - 29, wy + 27, wx + 29, wy + 58, 13, skin, ow=FO)
        _finger_gaps(c, (wx - 14, wx, wx + 14), wy + 31, wy + 46, sh)
        c.ellipse(wx - side * 20, wy + 22, 10, 15, skin, ow=FO)
        C.taper(c, [(wx - side * 20, wy + 13), (wx - side * 18, wy + 30)], 3, 1, sh)
    elif style == "pinch":                                                                # ibu jari di ATAS tepi piring
        c.limb([(wx - side * 18, wy + 14), (wx - side * 9, wy + 40)], 13, skin, ow=FO)
        C.taper(c, [(wx - side * 15, wy + 30), (wx - side * 9, wy + 33)], 3, 1, sh)       # lipatan buku ibu jari
    elif style == "wrap":                                                                 # jari di depan badan gelas
        c.rrect(wx - 29, wy + 38, wx + 29, wy + 64, 11, skin, ow=FO)
        for y in (wy + 47, wy + 56):
            C.taper(c, [(wx - 23, y), (wx + 23, y)], 3, 2, sh)
        c.ellipse(wx - side * 21, wy + 26, 9, 16, skin, ow=FO)
    elif style == "palm":                                                                 # ibu jari menahan sisi benda
        c.limb([(wx - side * 24, wy + 14), (wx - side * 22, wy + 44)], 14, skin, ow=FO)
    elif style == "hook":                                                                 # jari menekuk mengait tali/tepi
        c.rrect(wx - 29, wy + 34, wx + 29, wy + 60, 12, skin, ow=FO)
        _finger_gaps(c, (wx - 14, wx, wx + 14), wy + 38, wy + 52, sh)


def _arm(c, side, sleeve, skin, finger=False):
    sx, sy = SHOULDER[side]
    hx, hy = sx + side * HAND[0], sy + HAND[1]
    if STICK:                                                         # back view: stroke + mitten seen from behind
        _stroke(c, [(sx, sy), (sx + side * 10, sy + ELBOW[1]), (hx, hy - 22)], STICK_ARM, edge=False)
        _blob(c, [("e", hx, hy - 8, 18, 20)], skin, 0.45 * C.OL)
        return
    c.limb([(sx, sy), (sx + side * 18, sy + ELBOW[1] + 4), (hx, hy - 5)], 44 * ARM_W, sleeve)
    c.line([(sx + side * 4, sy + 110), (sx + side * 30, sy + 126)], 5, C.darker(sleeve, 0.75))   # lipatan siku
    c.line([(hx - 24, hy - 34), (hx + 24, hy - 34)], 9, C.darker(sleeve, 0.7))                  # manset
    if finger:
        c.limb([(hx, hy), (hx + side * 4, hy + 72)], 18, skin)
    C.hand(c, hx, hy, side, skin)


def _legs(c, kind, pants, shoes):
    """kaki_<kind>. Duduk (dingklik pendek): kaki_sit = betis + sepatu (di belakang badan),
    lutut_sit = paha memendek + lutut (di depan badan, mengarah ke kamera), lutut_sit_q = kaki tampak 3/4."""
    if PROF:
        _legs_slim(c, kind, pants, shoes)
        return
    if kind not in ("sit", "lutut_sit", "lutut_sit_q"):
        C.legs(c, kind, pants, shoes)
        return
    col = pants if pants else C.INK
    ol = bool(pants)
    G = SIT_FLOOR
    if kind == "sit":
        for s in (-1, 1):
            c.limb([(500 + s * 98, 1060), (500 + s * 102, G - 44)], 34, col, outline=ol)
            c.ellipse(500 + s * 106, G - 24, 40, 25, shoes, ow=8)
            c.arc(500 + s * 106, G - 30, 26, 12, 200, 340, 4, C.darker(shoes, 1.6))           # kilap ujung sepatu
    elif kind == "lutut_sit":                                                               # one lap silhouette
        _lap_front(c, lambda x: x, lambda y: y, col, C.OL if ol else 0, 1.0)
    else:                                                                                    # 3/4 menghadap kanan layar
        for dx, dy, k in ((16, -12, 0.78), (0, 0, 1.0)):                                     # kaki jauh lalu kaki dekat
            cc = C.darker(col, k) if k < 1 else col
            hip, knee, ankle = (500 + dx, 1058 + dy), (648 + dx, 1046 + dy), (654 + dx, G - 44 + dy)
            seat = [("e", 452, 1058, 78, 40)] if k == 1.0 else []
            _blob(c, seat + [("l", [hip, (knee[0] - 20, knee[1] - 2), knee, (knee[0] + 4, knee[1] + 24), ankle], 44)],
                  cc, C.OL if ol else 0)
            c.ellipse(ankle[0] + 24, G - 24 + dy, 50, 24, shoes, ow=8)
        C.taper(c, [(560, 1036), (620, 1032)], 5, 2, C.darker(col, 0.7))                    # lipatan paha


# ------------------------------------------------------------------ continuous legs (natural articulation, 2026-11)
# Standing / walking legs: one pant leg from under the hem to the ankle (tapered, one outline, soft knee crease),
# bent by Blender at the knee (deformed mesh); shoes are separate layers on an ankle pivot (kept level on the ground).
# Seated legs stay drawn poses but each leg is ONE silhouette (no separately outlined hip / knee discs).
def _leg_geom(side):
    """canvas hip / knee / ankle of the standing leg on 'side' (-1 = kiri) for the active profile"""
    kw = PROF["leg_w"] if PROF else 1.0
    x = 500 + (500 + side * 60 - 500) * kw
    hip = (x, body_pt(500, 1040)[1])
    ankle = (x, 1294)
    knee = (x, hip[1] + (ankle[1] - hip[1]) * 0.5)
    return hip, knee, ankle


def _leg_w():
    lt = PROF["leg_t"] if PROF else 1.0
    return [32 * lt * k for k in (1.18, 1.12, 0.98, 0.88)]       # top (under the hem), hip, knee, ankle


def _leg(c, side, pants):
    hip, knee, ankle = _leg_geom(side)
    if STICK:                                                         # from under the hem to inside the shoe
        _stroke(c, [(hip[0], hip[1] - 34), (ankle[0], ankle[1] + 12)], STICK_LEG)
        return
    w = _leg_w()
    top = (hip[0], hip[1] - w[0] * 0.9)
    ow = C.OL * ((PROF or {}).get("ol", 1.0))
    col = pants if pants else C.INK
    path = _path([top, hip, knee, ankle], w)
    if pants:
        _fill_poly(c, _tube_poly(path, ow, ext1=ow), C.INK)
    _fill_poly(c, _tube_poly(path, 0), col)
    if pants:
        C.taper(c, [(knee[0] - side * (w[2] / 2 - 5), knee[1] - 6), (knee[0] - side * 2, knee[1] + 6)], 4, 1.2, C.darker(col, 0.72))
        hem = _path([(ankle[0], ankle[1] - 13), ankle], [w[3] + 5, w[3] + 7], n=6)
        _fill_poly(c, _tube_poly(hem, ow, cap0=False, ext1=ow * 0.6), C.INK)
        _fill_poly(c, _tube_poly(hem, 0, cap0=False), C.darker(col, 0.82))
        m = c.im.getchannel("A").point(lambda v: 255 if v > 128 else 0)
        c.shade(mask=m, dx=12, dy=0, k=0.8, blur=5)


def _lap_front(c, X, Y, col, ow, lt):
    """front-view seated thighs (foreshortened toward the camera) as ONE lap silhouette: a band under the hem and two
    thighs whose knees are the rounded thigh ends (never wider than the thigh -> no ball / disc joints); a crease
    separates the legs and a soft arc marks each knee top"""
    w = 56 * lt
    prims = [("r", X(404), Y(1028), X(596), Y(1078), 22)]
    for s in (-1, 1):
        prims += [("l", [(X(500 + s * 44), Y(1062)), (X(500 + s * 96), Y(1046))], w),
                  ("e", X(500 + s * 96), Y(1048), w / 2, w / 2 - 2)]
    _blob(c, prims, col, ow)
    dk = C.darker(col, 0.7)
    C.taper(c, [(500, Y(1034)), (500, Y(1076))], 5, 1.5, dk)
    for s in (-1, 1):
        c.arc(X(500 + s * 96), Y(1048), w / 2 - 9, w / 2 - 12, 200, 340, 4, C.darker(col, 1.25))


def _shoe(c, side, shoes):
    hip, knee, ankle = _leg_geom(side)
    x = ankle[0]
    if STICK:
        _stick_foot(c, x, FOOT_Y, side, shoes)
        return
    c.limb([(x, ankle[1] - 14), (x, ankle[1] + 4)], 22, C.darker(shoes, 0.8), ow=8)          # ankle / sock stub
    c.ellipse(x + side * 12, 1312, 42, 24, shoes, ow=8)
    c.arc(x + side * 12, 1306, 26, 12, 200, 340, 4, C.darker(shoes, 1.6))


LEG_LAYERS = ["sit", "lutut_sit", "lutut_sit_q"]           # drawn seated poses (standing/walking = rigged legs)


def _shade_body(c):
    c.shade(mask=c.im.getchannel("A").point(lambda v: 255 if v > 128 else 0), dx=45, dy=0, k=0.72, blur=10, light=0.12)


def draw_layers(sp):
    """-> {nama_lapisan: Canvas}"""
    L = {}
    yo = 30 if sp["hijab"] else 0
    for kind in LEG_LAYERS:
        c = Canvas(); _legs(c, kind, None if sp["dress"] else sp["celana"], sp["sepatu"]); _shade_body(c)
        L[kind if kind.startswith("lutut") else f"kaki_{kind}"] = c
    for side, nm in ((-1, "kiri"), (1, "kanan")):
        c = Canvas(); _leg(c, side, None if sp["dress"] else sp["celana"]); L[f"kaki_utuh_{nm}"] = c
        c = Canvas(); _shoe(c, side, sp["sepatu"]); L[f"sepatu_{nm}"] = c
    c = Canvas()
    C.torso(c, sp, "front")
    if sp["alat"] == "peluit":
        c.line([(455, 735), (500, 860), (545, 735)], 6, (40, 90, 170, 255))
    if sp["tas"]:
        c.line([(620, 730), (380, 960)], 14, C.darker(sp["tas"], 0.7))
        c.rrect(320, 930, 440, 1030, 18, sp["tas"])
    if sp["handuk"]:
        c.poly([(560, 705), (640, 715), (625, 900), (580, 900)], sp["handuk"])
    _shade_body(c); L["badan"] = c
    sleeve = sp["jaket"] or sp["dress"] or sp["baju"]
    for side, nm in ((-1, "kiri"), (1, "kanan")):
        c = Canvas(); _sleeve(c, side, sleeve); L[f"lengan_utuh_{nm}"] = c
        for shape in HAND_SHAPES:
            c = Canvas(); hand_shape(c, side, sp["kulit"], shape); L[f"tangan_{shape}_{nm}_b"] = c
        for style in GRIP_HAND:
            for layer in ("b", "f"):
                c = Canvas(); grip_hand(c, side, sp["kulit"], style, layer)
                L[f"tangan_{style}_{nm}_{layer}"] = c
    # tampak 3/4 (menghadap ke kanan layar): badan ramping, wajah bergeser, satu telinga
    body = L["badan"].im
    q = Canvas(); w = int(body.width * Q_SQUASH)
    q.im.paste(body.resize((w, body.height), C.Image.LANCZOS), ((body.width - w) // 2 + 12 * C.S, 0)); L["badan_q"] = q
    c = Canvas(); C.hair_and_head(c, sp, "q"); c.shade(mask_fn=lambda d: d.ellipse(C.P(HX - C.HR, C.HY - C.HR, HX + C.HR, C.HY + C.HR), fill=255),
                                                     dx=-60, dy=70, k=0.72, blur=18, light=0.15)
    C.hat(c, sp, turn=1); L["kepala_q"] = c
    c = Canvas(); _face_part(c, blush=False, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, "q")}, turn=1); L["wajah_q"] = c
    for e in EYES:
        c = Canvas(); _face_part(c, eyes=e, yo=yo, turn=1); L[f"mata_{e}_q"] = c
    for b in BROWS:
        c = Canvas(); _face_part(c, brows=b, yo=yo, turn=1); L[f"alis_{b}_q"] = c
    for m in MOUTHS:
        c = Canvas(); _face_part(c, mouth=m, mustache=sp["kumis"], yo=yo, turn=1); L[f"mulut_{m}_q"] = c
    # intermediate directional drawings front -> 3/4 (turn transitions): body narrows and shifts continuously
    # toward the 3/4 body, head / hair / ears / face / hat are drawn at the yaw (chars.view_turn), every expression
    # part exists at every step so a turn never changes eye size or expression at once
    for t in YAW_STEPS:
        k = yaw_sfx(t)
        b_ = Canvas(); w = int(round(body.width * (1 - (1 - Q_SQUASH) * t)))
        b_.im.paste(body.resize((w, body.height), C.Image.LANCZOS), ((body.width - w) // 2 + int(round(12 * t * C.S)), 0))
        L["badan" + k] = b_
        c = Canvas(); C.hair_and_head(c, sp, t)
        if sp["hijab"] and t < 0.5:
            c.shade(mask_fn=lambda d: (d.ellipse(C.P(HX - C.HR - 40, C.HY + 10 - C.HR - 45, HX + C.HR + 40, C.HY + 10 + C.HR + 45), fill=255),
                                       d.polygon([(x * C.S, y * C.S) for x, y in [(230, 600), (770, 600), (800, 900), (200, 900)]], fill=255)),
                    dx=int(round(70 - 130 * t)), dy=60, k=0.74, blur=16, light=0.15)
        else:
            c.shade(mask_fn=lambda d: d.ellipse(C.P(HX - C.HR, C.HY - C.HR, HX + C.HR, C.HY + C.HR), fill=255),
                    dx=int(round(75 - 135 * t)), dy=70, k=0.72, blur=18, light=0.15)
        C.hat(c, sp, turn=t); L["kepala" + k] = c
        c = Canvas(); _face_part(c, blush=False, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, t)}, turn=t); L["wajah" + k] = c
        for e in EYES:
            c = Canvas(); _face_part(c, eyes=e, yo=yo, turn=t); L[f"mata_{e}{k}"] = c
        for b in BROWS:
            c = Canvas(); _face_part(c, brows=b, yo=yo, turn=t); L[f"alis_{b}{k}"] = c
        for m in MOUTHS:
            c = Canvas(); _face_part(c, mouth=m, mustache=sp["kumis"], yo=yo, turn=t); L[f"mulut_{m}{k}"] = c
    # tampak PROFIL (Phase 4.1-B, menghadap kanan layar): badan ramping, kepala & wajah profil; lengan = jalur 3/4
    s_ = Canvas(); w = int(body.width * PROFILE_SQUASH)
    s_.im.paste(body.resize((w, body.height), C.Image.LANCZOS), ((body.width - w) // 2 + 18 * C.S, 0)); L["badan_s"] = s_
    c = Canvas(); C.hair_and_head(c, sp, "s"); c.shade(mask_fn=lambda d: d.ellipse(C.P(HX - C.HR, C.HY - C.HR, HX + C.HR, C.HY + C.HR), fill=255),
                                                     dx=-70, dy=70, k=0.72, blur=18, light=0.15)
    C.hat(c, sp, turn=2); L["kepala_s"] = c
    c = Canvas(); _face_part(c, blush=False, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, "s")}, turn=2); L["wajah_s"] = c
    for e in EYES:
        c = Canvas(); _face_part(c, eyes=e, yo=yo, turn=2); L[f"mata_{e}_s"] = c
    for b in BROWS:
        c = Canvas(); _face_part(c, brows=b, yo=yo, turn=2); L[f"alis_{b}_s"] = c
    for m in MOUTHS:
        c = Canvas(); _face_part(c, mouth=m, mustache=sp["kumis"], yo=yo, turn=2); L[f"mulut_{m}_s"] = c
    c = Canvas()
    C.hair_and_head(c, sp, "front")
    if sp["hijab"]:
        c.shade(mask_fn=lambda d: (d.ellipse(C.P(HX - C.HR - 40, C.HY + 10 - C.HR - 45, HX + C.HR + 40, C.HY + 10 + C.HR + 45), fill=255),
                                   d.polygon([(x * C.S, y * C.S) for x, y in [(230, 600), (770, 600), (800, 900), (200, 900)]], fill=255)),
                dx=70, dy=60, k=0.74, blur=16, light=0.15)
    else:
        c.shade(mask_fn=lambda d: d.ellipse(C.P(HX - C.HR, C.HY - C.HR, HX + C.HR, C.HY + C.HR), fill=255), dx=75, dy=70, k=0.72, blur=18, light=0.15)
    C.hat(c, sp)
    L["kepala"] = c
    c = Canvas(); _face_part(c, blush=False, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, "front")}); L["wajah"] = c
    for e in EYES:
        c = Canvas(); _face_part(c, eyes=e, yo=yo); L[f"mata_{e}"] = c
    for b in BROWS:
        c = Canvas(); _face_part(c, brows=b, yo=yo); L[f"alis_{b}"] = c
    for m in MOUTHS:
        c = Canvas(); _face_part(c, mouth=m, mustache=sp["kumis"], yo=yo)
        if m == "whistle":
            c.rrect(470, 600, 555, 640, 12, (225, 225, 230, 255))
            c.ellipse(553, 620, 22, 26, (225, 225, 230, 255), ow=9)
        L[f"mulut_{m}"] = c
    for k in (0, 1):
        c = Canvas()
        for r in (70, 115, 160):
            c.arc(560, 620, r + 18 * k, r + 18 * k, -35, 35, 12, (255, 235, 90, 255))
        L[f"fx_peluit_{k}"] = c
    back = _back_slim if PROF else (lambda sp_, lg: C.draw_human(sp_, {"view": "back", "legs": lg, "floor": SIT_FLOOR}))
    L["belakang"] = back(sp, "stand")
    L["belakang_sit"] = back(sp, "sitback")
    for l in "ABCD":
        L[f"belakang_walk{l}"] = back(sp, "walk" + l)
    if PROF:
        _reshape(L)
    return L


# ------------------------------------------------------------------ pose lengan
def arm_angle(side, target):
    """sudut putar (derajat, konvensi sumbu Y Blender) agar ujung tangan mengarah ke titik kanvas target"""
    sx, sy = SHOULDER[side]
    v0 = (side * HAND[0], -HAND[1])                       # (x, z) dengan z ke atas
    t = (target[0] - sx, -(target[1] - sy))
    a = math.atan2(t[1], t[0]) - math.atan2(v0[1], v0[0])
    return -math.degrees(math.atan2(math.sin(a), math.cos(a)))


def out(side, deg):
    """lengan diangkat 'deg' derajat ke arah luar badan"""
    return -side * deg


def ik(side, target, shoulder=None, elbow="out"):
    """IK dua ruas di kanvas -> (sudut_bahu, tekuk_siku) dalam konvensi Blender (derajat, + = searah jarum jam).
    elbow 'out': siku ke luar badan (raih/pegang); 'down': siku rendah dekat badan (gestur bicara alami).
    Target di luar jangkauan -> lengan lurus menunjuk target."""
    sx, sy = shoulder or SHOULDER[side]
    e0 = (side * ELBOW[0], -ELBOW[1]); h0 = (side * HAND[0], -HAND[1])                  # (x, z) z ke atas
    f0 = (h0[0] - e0[0], h0[1] - e0[1])
    L1, L2 = math.hypot(*e0), math.hypot(*f0)
    tx, tz = target[0] - sx, -(target[1] - sy)
    d = max(1e-6, min(math.hypot(tx, tz), L1 + L2 - 1e-3))
    base = math.atan2(tz, tx)
    cos_a = max(-1, min(1, (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)))
    best = None
    for sgn in (1, -1):
        a1 = base + sgn * math.acos(cos_a)
        ex, ez = L1 * math.cos(a1), L1 * math.sin(a1)
        score = (side * ex - 0.3 * ez) if elbow == "out" else (-ez + 0.2 * side * ex)   # luar & bawah | rendah
        if best is None or score > best[0]:
            best = (score, a1, ex, ez)
    _, a1, ex, ez = best
    a2 = math.atan2(tz - ez, tx - ex) if math.hypot(tx, tz) > 1e-6 else a1
    r1 = a1 - math.atan2(e0[1], e0[0])
    r2 = (a2 - a1) - (math.atan2(f0[1], f0[0]) - math.atan2(e0[1], e0[0]))
    wrap = lambda a: math.atan2(math.sin(a), math.cos(a))
    return [-math.degrees(wrap(r1)), -math.degrees(wrap(r2))]


def pose_table(sp):
    """pose lengan: [sudut_bahu, tekuk_siku]"""
    yo = 30 if sp["hijab"] else 0
    bd, hd = body_pt, head_pt                                   # identity unless a proportion profile is active
    L = math.hypot(*ELBOW) + math.hypot(HAND[0] - ELBOW[0], HAND[1] - ELBOW[1])

    def rel(side, fx, fy):                                      # hand target in arm lengths from the shoulder
        sx, sy = SHOULDER[side]
        return (sx + side * fx * L, sy + fy * L)
    T = {}
    for side in (-1, 1):
        # relaxed idle: upper arm slightly out, soft elbow (asymmetric left/right) -- never a dead-straight stick
        T[side] = {"down": [out(side, 4 if side < 0 else 6), side * (7 if side < 0 else 10)],
                   "point": [out(side, 95), 0], "angkat": [out(side, 70), 0],
                   "hip": ik(side, bd(500 + side * 120, 975)), "wave": ik(side, hd(500 + side * 250, 470)),
                   "up": ik(side, hd(500 + side * 10, 615 + yo)), "mulut": ik(side, hd(500 + side * 10, 625 + yo)),
                   "pegang": ik(side, bd(500 + side * 55, 905), elbow="down"), "dada": ik(side, bd(500 + side * 20, 830)),
                   "masak": ik(side, bd(500 + side * 170, 800)),
                   # gestur dialog (Phase 4C)
                   # dialogue / emotional gestures (2026-11): hands open AWAY from the body (arm-length relative, so
                   # every proportion profile gets the same gesture), never folded across the torso
                   "terbuka": ik(side, rel(side, 0.58, 0.62), elbow="down"),
                   "angkat_kecil": ik(side, rel(side, 0.42, 0.58), elbow="down"),
                   "tanya": ik(side, rel(side, 0.66, 0.46), elbow="down"),
                   "kepal": ik(side, rel(side, 0.30, 0.30), elbow="down")}
    return {str(k): v for k, v in T.items()}


# pose -> [hand shape, wrist flex (deg, + = toward the body)] for free (non-gripping) hands
POSE_HAND = {"down": ["relaxed", 8], "point": ["point", 0], "angkat": ["open", -12], "hip": ["half", 38],
             "wave": ["open", -8], "up": ["half", 24], "mulut": ["half", 30], "pegang": ["half", 10],
             "dada": ["open", 52], "masak": ["half", 0], "terbuka": ["talk", -25], "angkat_kecil": ["talk", -15],
             "tanya": ["ask", -18], "kepal": ["tense", 10], "eat": ["half", 20], "cook": ["half", 0], "hold": ["half", 10],
             "reach": ["reach", -10]}
WRIST_LIMIT = (-75, 80)              # extension / flexion (deg)


def decode_variants(sp):
    """nama varian lama -> keadaan rig"""
    D = {}
    for v, o in C.human_variants(sp).items():
        if o.get("view") == "back":
            D[v] = {"view": "back", "sprite": "belakang" + ("_" + o["legs"] if o.get("legs") else "")}
            continue
        eyes, brows, mouth = EXPR[o.get("expr", "neutral")]
        D[v] = {"view": "front", "eyes": "open" if eyes == "look" else eyes, "look": 1 if eyes == "look" else 0,
                "brows": brows, "mouth": mouth, "legs": o.get("legs", "stand"),
                "left": o.get("left", "down"), "right": o.get("right", sp["tangan"]),
                "fx": o.get("fx") if v.startswith("whistle") else None}
    return D


RES = C.S                            # simpan lapisan pada resolusi gambar asli (3x kanvas): tajam sampai close-up
SIL = {"kepala": 6, "kepala_q": 6, "kepala_s": 6, "badan": 5, "badan_q": 5, "badan_s": 5, "belakang": 6, "kaki": 4, "lutut": 4}   # tebal tambahan siluet (px kanvas)


def _silhouette(im, px):
    """garis luar siluet lebih tebal dari garis dalam (hierarki ketebalan garis): alfa dilebarkan, diisi tinta, di bawah lapisan"""
    from PIL import ImageFilter
    bb = im.getchannel("A").getbbox()
    if not bb:
        return im
    r = max(1, int(px * C.S))
    pad = r * 3
    box = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(im.width, bb[2] + pad), min(im.height, bb[3] + pad))
    a = im.crop(box).getchannel("A")
    a = a.filter(ImageFilter.GaussianBlur(r * 0.55)).point(lambda v: 255 if v > 6 else v * 40)   # dilasi ~r (blur + ambang)
    a = a.filter(ImageFilter.GaussianBlur(C.S * 0.5))
    ink = C.Image.new("RGBA", im.size, (0, 0, 0, 0))
    blk = C.Image.new("RGBA", a.size, (*C.INK[:3], 255)); blk.putalpha(a)
    ink.paste(blk, box[:2])
    return C.Image.alpha_composite(ink, im)


def write(sp, out_dir):
    """Tiap lapisan disimpan resolusi tinggi (RES x kanvas) dan dipotong sesuai isinya; 'crops' = kotak (kanvas px)."""
    global STICK, CURVE, WRIST, HAND, ELBOW, SHOULDER, SHOULDER_Q, SHOULDER_S
    with proportions(sp.get("proporsi")):
        STICK = bool(PROF) and sp.get("tungkai") in ("stick", "curve")
        CURVE = STICK and sp.get("tungkai") == "curve"
        keep = (WRIST, HAND, ELBOW, SHOULDER, SHOULDER_Q, SHOULDER_S)
        try:
            if STICK:                       # a thin arm hangs clear of the torso outline (otherwise it merges into it)
                WRIST, HAND, ELBOW = ((WRIST[0] + STICK_HANG, WRIST[1]), (HAND[0] + STICK_HANG, HAND[1]),
                                      (ELBOW[0] + STICK_HANG // 2, ELBOW[1]))
                dx, dy = STICK_SHOULDER     # ... and grows out of the torso side, not from its outer corner
                SHOULDER, SHOULDER_Q, SHOULDER_S = ({k: (v[0] - k * dx, v[1] + dy) for k, v in t.items()}
                                                    for t in (SHOULDER, SHOULDER_Q, SHOULDER_S))
            _write(sp, out_dir)
        finally:
            STICK = CURVE = False
            WRIST, HAND, ELBOW, SHOULDER, SHOULDER_Q, SHOULDER_S = keep


TURN_DRAWINGS = ("", *(yaw_sfx(t) for t in YAW_STEPS), "_q", "_s")


def _feature_metrics(im, blobs):
    """drawing-frame metrics of one layer (canvas px, before the silhouette ring): alpha box [x0, y0, x1, y1] and, for
    an eye layer, each eye blob [cx, cy, w, h] left to right (column runs of the alpha)"""
    import numpy as np
    a = np.asarray(im.getchannel("A")) > 128
    if not a.any():
        return None
    S = C.S
    ys, xs = np.nonzero(a)
    out = {"box": [round(float(xs.min()) / S, 1), round(float(ys.min()) / S, 1), round(float(xs.max() + 1) / S, 1),
                   round(float(ys.max() + 1) / S, 1)]}
    if blobs:
        cols = a.any(axis=0)
        runs, x = [], 0
        while x < len(cols):
            if cols[x]:
                x0 = x
                while x < len(cols) and cols[x]:
                    x += 1
                runs.append([x0, x])
            x += 1
        merged = []
        for r in runs:                                             # gaps < 6 canvas px belong to the same eye
            if merged and r[0] - merged[-1][1] < 6 * S:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        eyes = []
        for x0, x1 in merged:
            rows = np.nonzero(a[:, x0:x1].any(axis=1))[0]
            eyes.append([round((x0 + x1) / 2 / S, 1), round(float(rows.min() + rows.max() + 1) / 2 / S, 1),
                         round((x1 - x0) / S, 1), round(float(rows.max() + 1 - rows.min()) / S, 1)])
        out["eyes"] = eyes
    return out


def _write(sp, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    layers = draw_layers(sp)
    crops, tm = {}, {}
    for n, c in layers.items():
        big = c.im if RES == C.S else c.im.resize((C.W * RES, C.H * RES), C.Image.LANCZOS)
        sil = (SIL.get(n) or next((v for k, v in SIL.items() if n.startswith(k + "_")), 0)) * (PROF or {}).get("sil", 1.0)
        if sil and STICK and n.startswith(("kaki", "lutut")):
            sil = 0                     # stick legs: the stroke + its light edge is the silhouette (no dark outer ring)
        if sil:
            big = _silhouette(big, sil)
        bb = big.getchannel("A").getbbox() or (0, 0, 2, 2)
        pad = 4 * RES
        x0, y0 = max(0, bb[0] - pad) // RES * RES, max(0, bb[1] - pad) // RES * RES
        x1, y1 = min(big.width, bb[2] + pad), min(big.height, bb[3] + pad)
        x1, y1 = x0 + -(-(x1 - x0) // RES) * RES, y0 + -(-(y1 - y0) // RES) * RES
        big.crop((x0, y0, x1, y1)).save(out_dir / f"{n}.png", optimize=False, compress_level=3)
        for key in TURN_DRAWINGS:                                  # per-drawing feature metrics (turn QC)
            if n in (f"badan{key}", f"kepala{key}", f"mata_open{key}"):
                tm.setdefault(key.lstrip("_") or "front", {})[n.split("_")[0]] = _feature_metrics(c.im, n.startswith("mata"))
        crops[n] = [x0 / RES, y0 / RES, x1 / RES, y1 / RES]
    meta = {"canvas": [C.W, C.H], "res": RES, "crops": crops, "elbow": ELBOW, "arm2": True, "turn_px": TURN_PX,
            "shoulder_q": {str(k): v for k, v in SHOULDER_Q.items()}, "shoulder_s": {str(k): v for k, v in SHOULDER_S.items()}, "shoulder": {str(k): v for k, v in SHOULDER.items()}, "neck": NECK, "hand": HAND,
            "wrist": WRIST, "grip_hand": {k: list(v) for k, v in GRIP_HAND.items()},
            "arm3": True, "hand_shapes": HAND_SHAPES, "pose_hand": POSE_HAND, "wrist_limit": list(WRIST_LIMIT),
            "arm_width": [round(v * ARM_W, 1) for v in ARM_TAPER],
            "legs": {str(sd): {k: [round(v, 1) for v in pt] for k, pt in zip(("hip", "knee", "ankle"), _leg_geom(sd))}
                     for sd in (-1, 1)}, "leg_width": [round(v, 1) for v in _leg_w()], "leg3": True,
            "yaw_steps": list(YAW_STEPS), "turn_metrics": tm,
            "look_px": LOOK_PX, "profile_px": _hk(C.PROFILE_EYE_X), "profile_mouth_px": _hk(C.PROFILE_MOUTH_X),
            "mouth": list(head_pt(MOUTH[0], MOUTH[1] + (30 if sp["hijab"] else 0))),
            "eye": list(head_pt(EYE[0], EYE[1] + (30 if sp["hijab"] else 0))), "sit_drop": SIT_DROP,
            "proportions": (sp.get("proporsi") or "classic") if PROF else "classic",
            "limbs": ("curve" if CURVE else "stick") if STICK else "sleeve", "limb_bend": STICK_BEND if STICK else None,
            "limb_stroke": {"arm": STICK_ARM, "leg": STICK_LEG, "ink": list((CURVE_INK if CURVE else C.INK)[:3])} if STICK else None,
            "sit_knee_y": round(body_pt(500, 1066)[1]) if STICK else None,
            "head": [*head_pt(C.HX, C.HY), C.HR * (PROF["head"] if PROF else 1.0)],
            "shoulder_y": round(body_pt(500, 760)[1]), "torso_map": [HIP_Y, (PROF or {}).get("lift", 0), (PROF or {}).get("torso", 1.0)], "seat_y": SEAT_Y, "foot_y": FOOT_Y, "poses": pose_table(sp), "variants": decode_variants(sp), "layers": sorted(layers)}
    (out_dir / "rig.json").write_text(json.dumps(meta, indent=1))


# ------------------------------------------------------------------ proportion profiles (visual transformation)
# 'slim' (Style 01 default since 2026-11-28, matches the Slim Hybrid reference; 'chibi' = the legacy look): the same
# drawings (head, face, clothes, hands, shoes) re-proportioned -- head 80 % about the neck, torso 86 % wide and 10 %
# longer, hips 130 canvas px higher (legs ~1.45x, thinner), arms ~1.45x (hands just below the hem), limb outlines 86 %.
# Height fractions head:torso:legs 0.41 : 0.27 : 0.31 (chibi 0.52 : 0.25 : 0.22; reference drawing 0.45 : 0.26 : 0.27).
# 'slender' (optional): a stronger young-adult variant -- head 64 %, torso 25 % longer, hands at the upper thigh
# (0.33 : 0.31 : 0.35).
# Foot line, hand size and face drawing are unchanged, so identity, ground contact and grip styles are preserved; every
# joint/anchor in rig.json (shoulders, elbow, wrist, hand, neck, eye, mouth, seat line, pose IK) is moved with it.
PROFILES = {"slim": {"head": 0.8, "body_w": 0.86, "torso": 1.1, "lift": 130, "arm": 1.55, "arm_w": 0.84, "leg_w": 0.86,
                     "leg_t": 0.85, "ol": 0.86, "sil": 0.75},
            # 'balanced' (Style 01 default since 2026-11-29, curved-character direction): head 29 % of the height,
            # torso 33 %, legs 37 %, hands at the upper thigh; the drawing's top stays where slim's is (same height).
            # Torso width (user correction, same day): the first balanced torso (body_w 1.22, head width ~ torso
            # width) read wide and bulky. Now ~78 % of that width and slightly tapered: body_w is the width at the
            # shoulder line, `taper` the fraction narrower at the hem (classic y 760 -> 1050). The head is NOT matched
            # to the torso width any more.
            "balanced": {"head": 0.613, "body_w": 0.95, "taper": 0.09, "torso": 1.29, "lift": 165, "arm": 2.1,
                         "arm_w": 0.9, "leg_w": 0.86, "leg_t": 0.85, "ol": 0.86, "sil": 0.75},
            "balanced_wide": {"head": 0.613, "body_w": 1.22, "torso": 1.29, "lift": 165, "arm": 2.1, "arm_w": 0.9,
                              "leg_w": 0.86, "leg_t": 0.85, "ol": 0.86, "sil": 0.75},   # first balanced (comparison only)
            "slender": {"head": 0.64, "body_w": 0.84, "torso": 1.25, "lift": 185, "arm": 2.45, "arm_w": 0.82,
                        "leg_w": 0.86, "leg_t": 0.85, "ol": 0.86, "sil": 0.75}}
COMPARISON_ONLY = {"balanced_wide"}  # drawable for evidence sheets, never selectable in a production / look
HIP_Y = 1050                         # classic hip line (torso bottom): the torso is lengthened upward from here
PROF = None
ARM_W = 1.0
_CLASSIC = {"SHOULDER": SHOULDER, "SHOULDER_Q": SHOULDER_Q, "SHOULDER_S": SHOULDER_S, "NECK": NECK, "ELBOW": ELBOW,
            "WRIST": WRIST, "HAND": HAND, "SEAT_Y": SEAT_Y, "TURN_PX": TURN_PX, "LOOK_PX": LOOK_PX}
_ARM_BREAK = 185                     # px below the shoulder: above = sleeve (stretched), below = cuff + hand (moved)


TAPER_Y = (760, HIP_Y)               # classic shoulder line -> hem: the torso narrows by PROF["taper"] between them


def body_kx(y):
    """horizontal torso scale at classic canvas row y (shoulder width body_w, tapering to the hem)"""
    t = min(1.0, max(0.0, (y - TAPER_Y[0]) / (TAPER_Y[1] - TAPER_Y[0])))
    return PROF["body_w"] * (1.0 - PROF.get("taper", 0.0) * t)


def body_pt(x, y):
    """classic canvas point on the torso -> active profile"""
    if not PROF:
        return (x, y)
    return (500 + (x - 500) * body_kx(y), HIP_Y - PROF["lift"] + (y - HIP_Y) * PROF["torso"])


def head_pt(x, y):
    """classic canvas point on the head/face -> active profile (scaled about the classic neck, then lifted)"""
    if not PROF:
        return (x, y)
    k = PROF["head"]
    return (500 + (x - 500) * k, body_pt(500, 720)[1] + (y - 720) * k)


def _hk(v):
    return v if not PROF else round(v * PROF["head"])


@contextmanager
def proportions(name):
    """activate a proportion profile for drawing + rig metadata (None / 'classic' = unchanged)"""
    global PROF, ARM_W, SHOULDER, SHOULDER_Q, SHOULDER_S, NECK, ELBOW, WRIST, HAND, SEAT_Y, TURN_PX, LOOK_PX
    prof = PROFILES.get(name) if name else None
    try:
        if prof:
            PROF, ARM_W = prof, prof["arm_w"]
            SHOULDER = {k: tuple(round(v) for v in body_pt(*p)) for k, p in _CLASSIC["SHOULDER"].items()}
            SHOULDER_Q = {k: tuple(round(v) for v in body_pt(*p)) for k, p in _CLASSIC["SHOULDER_Q"].items()}
            SHOULDER_S = {k: tuple(round(v) for v in body_pt(*p)) for k, p in _CLASSIC["SHOULDER_S"].items()}
            NECK = tuple(round(v) for v in body_pt(*_CLASSIC["NECK"]))
            a = prof["arm"]
            stretch = lambda y: round(y * a if y <= _ARM_BREAK else _ARM_BREAK * a + (y - _ARM_BREAK))  # noqa: E731
            WRIST = (_CLASSIC["WRIST"][0], stretch(_CLASSIC["WRIST"][1]))
            ELBOW = (round(_CLASSIC["ELBOW"][0] * ARM_W), round(WRIST[1] * ELBOW_FRAC))   # upper arm ~ forearm
            HAND = (_CLASSIC["HAND"][0], stretch(_CLASSIC["HAND"][1]))
            SEAT_Y = _CLASSIC["SEAT_Y"] - prof["lift"]
            TURN_PX, LOOK_PX = round(_CLASSIC["TURN_PX"] * prof["head"]), round(_CLASSIC["LOOK_PX"] * prof["head"])
        yield prof
    finally:
        PROF, ARM_W = None, 1.0
        SHOULDER, SHOULDER_Q, SHOULDER_S = _CLASSIC["SHOULDER"], _CLASSIC["SHOULDER_Q"], _CLASSIC["SHOULDER_S"]
        NECK, ELBOW, WRIST, HAND = _CLASSIC["NECK"], _CLASSIC["ELBOW"], _CLASSIC["WRIST"], _CLASSIC["HAND"]
        SEAT_Y, TURN_PX, LOOK_PX = _CLASSIC["SEAT_Y"], _CLASSIC["TURN_PX"], _CLASSIC["LOOK_PX"]


def _xf(c, kind):
    """reshape a drawn layer in place: 'head' = uniform scale about the neck + lift, 'body' = narrower + lift"""
    S = C.S
    if kind == "head":
        k, nx, ny, ty = PROF["head"], 500 * S, 720 * S, body_pt(500, 720)[1] * S
        co = (1 / k, 0, nx - nx / k, 0, 1 / k, ny - ty / k)
    elif PROF.get("taper"):
        _xf_taper(c)
        return
    else:
        k, cx, kt = PROF["body_w"], 500 * S, PROF["torso"]
        hy, hy2 = HIP_Y * S, (HIP_Y - PROF["lift"]) * S
        co = (1 / k, 0, cx - cx / k, 0, 1 / kt, hy - hy2 / kt)
    c.im = c.im.convert("RGBa").transform(c.im.size, C.Image.AFFINE, co, resample=C.Image.BICUBIC).convert("RGBA")
    c.d = ImageDraw.Draw(c.im)


def _xf_taper(c):
    """torso: lengthen + lift (as the affine) and scale each row horizontally by body_kx (bilinear, premultiplied)"""
    import numpy as np
    S, kt, lift = C.S, PROF["torso"], PROF["lift"]
    src = np.asarray(c.im.convert("RGBa"), dtype=np.float32)
    H, W = src.shape[:2]
    Y = np.arange(H, dtype=np.float32)
    yc = HIP_Y + (Y / S - HIP_Y + lift) / kt                   # classic row shown at each output row
    sy = yc * S
    kx = np.array([body_kx(v) for v in yc], np.float32)
    cx = 500 * S
    X = np.arange(W, dtype=np.float32)
    sx = cx + (X[None, :] - cx) / kx[:, None]                  # (H, W)
    syy = np.broadcast_to(sy[:, None], sx.shape)
    x0, y0 = np.floor(sx).astype(int), np.floor(syy).astype(int)
    fx, fy = (sx - x0)[..., None], (syy - y0)[..., None]
    ok = ((x0 >= 0) & (x0 + 1 < W) & (y0 >= 0) & (y0 + 1 < H))[..., None]
    x0c, y0c = np.clip(x0, 0, W - 2), np.clip(y0, 0, H - 2)
    a, b = src[y0c, x0c], src[y0c, x0c + 1]
    cc, d = src[y0c + 1, x0c], src[y0c + 1, x0c + 1]
    out = ((a * (1 - fx) + b * fx) * (1 - fy) + (cc * (1 - fx) + d * fx) * fy) * ok
    c.im = C.Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGBa").convert("RGBA")
    c.d = ImageDraw.Draw(c.im)


def _reshape(L):
    for n, c in L.items():
        if n == "badan" or n.startswith("badan_"):                  # every view / directional drawing
            _xf(c, "body")
        elif n.startswith(("kepala", "wajah", "mata_", "alis_", "mulut_", "fx_peluit")):
            _xf(c, "head")


def _legs_slim(c, kind, pants, shoes):
    """legs drawn natively at the profile's hip height (shoes, floor line and walk cycle unchanged)"""
    kw, lt, ow = PROF["leg_w"], PROF["leg_t"], C.OL * PROF["ol"]
    Y = lambda y: body_pt(500, y)[1]                                                       # noqa: E731
    col, ol = (pants if pants else C.INK), bool(pants)
    X = lambda x: 500 + (x - 500) * kw                                                    # noqa: E731
    G = SIT_FLOOR
    if STICK:
        _legs_stick(c, kind, X, Y, G, col, shoes, kw)
        return
    if kind in C.LEGS:
        (xs, lifts) = C.LEGS[kind]
        for (x0, x1), up in zip(xs, lifts):
            c.limb([(X(x0), Y(1040)), (X(x1), 1300 - up)], 32 * lt, col, outline=ol, ow=ow)
            c.ellipse(X(x1) + (12 if x1 >= 500 else -12), 1312 - up, 42, 24, shoes, ow=8)
    elif kind == "sit":                                                                   # calves: seat line -> floor
        for s in (-1, 1):
            c.limb([(X(500 + s * 98), Y(1060)), (X(500 + s * 102), G - 44)], 34 * lt, col, outline=ol, ow=ow)
            c.ellipse(X(500 + s * 106), G - 24, 40, 25, shoes, ow=8)
            c.arc(X(500 + s * 106), G - 30, 26, 12, 200, 340, 4, C.darker(shoes, 1.6))
    elif kind == "lutut_sit":                                                             # thighs toward the camera
        _lap_front(c, X, Y, col, ow if ol else 0, lt)
    elif kind == "lutut_sit_q":                                                           # 3/4: longer thigh and calf
        th = 148 * 1.4
        for dx, dy, k in ((16, -12, 0.78), (0, 0, 1.0)):                                  # one continuous leg each
            cc = C.darker(col, k) if k < 1 else col
            hip, knee = (500 + dx, Y(1058) + dy), (500 + th + dx, Y(1046) + dy)
            ankle = (knee[0] + 6, G - 44 + dy)
            seat = [("e", 452, Y(1058), 78 * kw, 40)] if k == 1.0 else []
            _blob(c, seat + [("l", [hip, (knee[0] - 22, knee[1] - 2), knee, (knee[0] + 5, knee[1] + 26), ankle], 40 * lt)],
                  cc, ow if ol else 0)
            c.ellipse(ankle[0] + 24, G - 24 + dy, 50, 24, shoes, ow=8)
        C.taper(c, [(560, Y(1036)), (560 + th - 28, Y(1032))], 5, 2, C.darker(col, 0.7))
    elif kind == "sitback":                                                               # back view, seated
        c.rrect(X(362), Y(1024), X(638), Y(1098), 44, col)
        for sx in (-1, 1):
            c.ellipse(500 + sx * 112 * kw, G - 22, 30, 21, shoes, ow=8)


def _legs_stick(c, kind, X, Y, G, col, shoes, kw):
    """stick-limb drawn leg poses. Seated front: thighs = short strokes from under the hem out to the knees
    (lutut_sit, in front of the body), calves = strokes from the knees to the floor (sit, behind the body); the round
    stroke ends meet at the knee, so each leg reads as one bent line."""
    if kind in C.LEGS:                                                                    # back view stand / walk
        (xs, lifts) = C.LEGS[kind]
        for (x0, x1), up in zip(xs, lifts):
            sd = 1 if x1 >= 500 else -1
            _stroke(c, [(X(x0), Y(1040) - 30), (X(x1), FOOT_Y - 26 - up)], STICK_LEG, edge=False)
            _blob(c, [("e", X(x1) + sd * 6, FOOT_Y - 16 - up, 26, 16)], shoes, 0.75 * C.OL)
    elif kind == "sit":                                                                   # calves: knee -> floor
        for s in (-1, 1):
            _stroke(c, [(X(500 + s * 98), Y(1066)), (X(500 + s * 102), G - 24)], STICK_LEG)
            _stick_foot(c, X(500 + s * 102), G, s, shoes)
    elif kind == "lutut_sit":                                                             # thighs toward the camera
        for s in (-1, 1):
            _stroke(c, [(X(500 + s * 44), Y(1072)), (X(500 + s * 72), Y(1074)), (X(500 + s * 98), Y(1066))], STICK_LEG,
                    edge=False)                                                       # over the body: no edge seam
    elif kind == "lutut_sit_q":                                                           # 3/4: thigh forward, calf down
        th = 148 * 1.4
        for dx, dy in ((34, -14), (0, 0)):                                                # far leg, then near leg
            hip, knee = (500 + dx, Y(1058) + dy), (500 + th + dx, Y(1050) + dy)
            ankle = (knee[0] + 6, G - 26 + dy)
            _stroke(c, [(hip[0] - 40, hip[1] - 6), hip, knee, ankle], STICK_LEG, smooth=4)   # starts under the hem
            _blob(c, [("e", ankle[0] + 16, G - 16 + dy, 30, 16)], shoes, 0.75 * C.OL)
    elif kind == "sitback":                                                               # back view, seated
        c.rrect(X(362), Y(1024), X(638), Y(1098), 44, col)
        for sx in (-1, 1):
            c.ellipse(500 + sx * 112 * kw, G - 18, 24, 16, shoes, ow=0.75 * C.OL)


def _back_slim(sp, legs_kind):
    """back view composed per part (legs native, torso/head reshaped, arms native) in chars.draw_human's order"""
    c = Canvas()
    _legs_slim(c, legs_kind, None if sp["dress"] else sp["celana"], sp["sepatu"])
    t = Canvas()
    C.torso(t, sp, "back")
    if sp["tas"]:
        t.line([(380, 730), (620, 960)], 14, C.darker(sp["tas"], 0.7))
        t.rrect(560, 930, 680, 1030, 18, sp["tas"])
    _xf(t, "body")
    c.im.alpha_composite(t.im)
    sleeve = sp["jaket"] or sp["dress"] or sp["baju"]
    for side in (-1, 1):
        a = Canvas()
        _arm(a, side, sleeve, sp["kulit"])
        c.im.alpha_composite(a.im)
    c.d = ImageDraw.Draw(c.im)
    _shade_body(c)
    h = Canvas()
    C.hair_and_head(h, sp, "back")
    h.shade(mask_fn=lambda d: d.ellipse(C.P(HX - C.HR, C.HY - C.HR, HX + C.HR, C.HY + C.HR), fill=255),
            dx=75, dy=70, k=0.72, blur=18, light=0.15)
    if sp["rambut"][0] == "sanggul" and not sp["hijab"]:
        h.ellipse(HX, 225, 85, 70, sp["rambut"][1])
    C.hat(h, sp)
    _xf(h, "head")
    c.im.alpha_composite(h.im)
    c.d = ImageDraw.Draw(c.im)
    return c


def subject_heights(name):
    """(head centre, torso mid) height as a fraction of the character's `tinggi` (canvas height) for a profile --
    plan.py aims cameras at these. Classic values stay those plan.py always used."""
    if name not in PROFILES:
        return (0.645, 0.41)
    with proportions(name):
        hy = head_pt(C.HX, C.HY)[1]
        my = body_pt(500, 762)[1]
    return ((FOOT_Y - hy) / C.H, (FOOT_Y - my) / C.H)
