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
    S, OL, INK = C.S, C.OL, C.INK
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


def _upper_arm(c, side, sleeve):
    sx, sy = SHOULDER[side]
    ex, ey = sx + side * ELBOW[0], sy + ELBOW[1]
    _segment(c, (sx, sy), (ex, ey), 46, sleeve, cap_a="outer", cap_b="round", side=side)
    C.taper(c, [(sx + side * 4, sy + 92), (ex + side * 16, ey + 2)], 5, 2, C.darker(sleeve, 0.72))     # lipatan siku
    C.taper(c, [(sx - side * 10, sy + 30), (sx - side * 14, sy + 80)], 4, 1, C.darker(sleeve, 0.8))   # lipatan lengan dalam


def _fore_arm(c, side, sleeve, skin, hand_kind="open"):
    """lengan bawah dari siku ke tangan; hand_kind: open | point | grip.
    Ujung siku tanpa garis tepi (menumpuk di atas lengan atas) -> sendi mulus saat ditekuk."""
    sx, sy = SHOULDER[side]
    ex, ey = sx + side * ELBOW[0], sy + ELBOW[1]
    hx, hy = sx + side * HAND[0], sy + HAND[1]
    _segment(c, (ex, ey), (hx, hy - 8), 42, sleeve, cap_a="none", cap_b="round", side=side)
    c.line([(hx - 23, hy - 34), (hx + 23, hy - 34)], 9, C.darker(sleeve, 0.7))                # manset
    if hand_kind == "point":
        c.limb([(hx, hy), (hx + side * 4, hy + 72)], 18, skin)
    C.hand(c, hx, hy, side, skin, grip=hand_kind == "grip")


def _fore_arm_bare(c, side, sleeve):
    """lengan bawah sampai pergelangan, tanpa tangan (tangan = lapisan terpisah yang berputar di pergelangan)"""
    sx, sy = SHOULDER[side]
    ex, ey = sx + side * ELBOW[0], sy + ELBOW[1]
    wx, wy = sx + side * WRIST[0], sy + WRIST[1]
    _segment(c, (ex, ey), (wx, wy - 6), 42, sleeve, cap_a="none", cap_b="round", side=side)
    c.line([(wx - 23, wy - 6), (wx + 23, wy - 6)], 9, C.darker(sleeve, 0.7))                # manset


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
        c.limb([(wx, wy - 10), (wx, wy + 8)], 30, skin)                                    # pangkal pergelangan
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
    c.limb([(sx, sy), (sx + side * 18, sy + 120), (hx, hy - 5)], 44, sleeve)
    c.line([(sx + side * 4, sy + 110), (sx + side * 30, sy + 126)], 5, C.darker(sleeve, 0.75))   # lipatan siku
    c.line([(hx - 24, hy - 34), (hx + 24, hy - 34)], 9, C.darker(sleeve, 0.7))                  # manset
    if finger:
        c.limb([(hx, hy), (hx + side * 4, hy + 72)], 18, skin)
    C.hand(c, hx, hy, side, skin)


def _legs(c, kind, pants, shoes):
    """kaki_<kind>. Duduk (dingklik pendek): kaki_sit = betis + sepatu (di belakang badan),
    lutut_sit = paha memendek + lutut (di depan badan, mengarah ke kamera), lutut_sit_q = kaki tampak 3/4."""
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
    elif kind == "lutut_sit":
        for s in (-1, 1):
            knee = (500 + s * 96, 1040)
            c.limb([(500 + s * 46, 1066), knee], 58, col, outline=ol)                       # paha (memendek)
            c.ellipse(knee[0], knee[1], 39, 35, col, outline=ol)
            C.taper(c, [(knee[0] - s * 22, knee[1] + 14), (knee[0] + s * 8, knee[1] + 26)], 5, 2, C.darker(col, 0.7))
    else:                                                                                    # 3/4 menghadap kanan layar
        c.ellipse(452, 1058, 78, 40, col, outline=ol)                                        # pinggul di dudukan
        for dx, dy, k in ((16, -12, 0.78), (0, 0, 1.0)):                                     # kaki jauh lalu kaki dekat
            cc = C.darker(col, k) if k < 1 else col
            hip, knee, ankle = (500 + dx, 1058 + dy), (648 + dx, 1046 + dy), (654 + dx, G - 44 + dy)
            c.limb([hip, knee], 50, cc, outline=ol)
            c.limb([knee, ankle], 34, cc, outline=ol)
            c.ellipse(knee[0], knee[1], 30, 29, cc, outline=ol)
            c.ellipse(ankle[0] + 24, G - 24 + dy, 50, 24, shoes, ow=8)
        C.taper(c, [(560, 1036), (620, 1032)], 5, 2, C.darker(col, 0.7))                    # lipatan paha


def _shade_body(c):
    c.shade(mask=c.im.getchannel("A").point(lambda v: 255 if v > 128 else 0), dx=45, dy=0, k=0.72, blur=10, light=0.12)


def draw_layers(sp):
    """-> {nama_lapisan: Canvas}"""
    L = {}
    yo = 30 if sp["hijab"] else 0
    for kind in LEGS + ["lutut_sit", "lutut_sit_q"]:
        c = Canvas(); _legs(c, kind, None if sp["dress"] else sp["celana"], sp["sepatu"]); _shade_body(c)
        L[kind if kind.startswith("lutut") else f"kaki_{kind}"] = c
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
        c = Canvas(); _upper_arm(c, side, sleeve); _shade_body(c); L[f"lengan_atas_{nm}"] = c
        for kind, sfx in (("open", ""), ("point", "_tunjuk"), ("grip", "_genggam")):
            c = Canvas(); _fore_arm(c, side, sleeve, sp["kulit"], kind); _shade_body(c)
            L[f"lengan_bawah_{nm}{sfx}"] = c
        c = Canvas(); _fore_arm_bare(c, side, sleeve); _shade_body(c); L[f"lengan_bawah_{nm}_lepas"] = c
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
    c = Canvas(); _face_part(c, blush=True, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, "q")}, turn=1); L["wajah_q"] = c
    for e in EYES:
        c = Canvas(); _face_part(c, eyes=e, yo=yo, turn=1); L[f"mata_{e}_q"] = c
    for b in BROWS:
        c = Canvas(); _face_part(c, brows=b, yo=yo, turn=1); L[f"alis_{b}_q"] = c
    for m in MOUTHS:
        c = Canvas(); _face_part(c, mouth=m, mustache=sp["kumis"], yo=yo, turn=1); L[f"mulut_{m}_q"] = c
    # tampak PROFIL (Phase 4.1-B, menghadap kanan layar): badan ramping, kepala & wajah profil; lengan = jalur 3/4
    s_ = Canvas(); w = int(body.width * PROFILE_SQUASH)
    s_.im.paste(body.resize((w, body.height), C.Image.LANCZOS), ((body.width - w) // 2 + 18 * C.S, 0)); L["badan_s"] = s_
    c = Canvas(); C.hair_and_head(c, sp, "s"); c.shade(mask_fn=lambda d: d.ellipse(C.P(HX - C.HR, C.HY - C.HR, HX + C.HR, C.HY + C.HR), fill=255),
                                                     dx=-70, dy=70, k=0.72, blur=18, light=0.15)
    C.hat(c, sp, turn=2); L["kepala_s"] = c
    c = Canvas(); _face_part(c, blush=True, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, "s")}, turn=2); L["wajah_s"] = c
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
    c = Canvas(); _face_part(c, blush=True, glasses=sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"], "skin_mask": C.skin_mask(sp, "front")}); L["wajah"] = c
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
    L["belakang"] = C.draw_human(sp, {"view": "back"})
    L["belakang_sit"] = C.draw_human(sp, {"view": "back", "legs": "sitback", "floor": SIT_FLOOR})
    for l in "ABCD":
        L[f"belakang_walk{l}"] = C.draw_human(sp, {"view": "back", "legs": "walk" + l})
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


def ik(side, target, shoulder=None):
    """IK dua ruas di kanvas -> (sudut_bahu, tekuk_siku) dalam konvensi Blender (derajat, + = searah jarum jam).
    Siku dipilih yang mengarah ke luar badan. Target di luar jangkauan -> lengan lurus menunjuk target."""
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
        score = side * ex - 0.3 * ez                                                     # ke luar & ke bawah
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
    mouth = (500, 600 + yo)
    T = {}
    for side in (-1, 1):
        T[side] = {"down": [out(side, 3), 0], "point": [out(side, 95), 0], "angkat": [out(side, 70), 0],
                   "hip": ik(side, (500 + side * 120, 975)), "wave": ik(side, (500 + side * 250, 470)),
                   "up": ik(side, (500 + side * 10, 615 + yo)), "mulut": ik(side, (500 + side * 10, 625 + yo)),
                   "pegang": ik(side, (500 + side * 55, 905)), "dada": ik(side, (500 + side * 20, 830)),
                   "masak": ik(side, (500 + side * 170, 800)),
                   # gestur dialog (Phase 4C)
                   "terbuka": ik(side, (500 + side * 175, 900)), "angkat_kecil": ik(side, (500 + side * 120, 815))}
    return {str(k): v for k, v in T.items()}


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
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.png"):
        old.unlink()
    layers = draw_layers(sp)
    crops = {}
    for n, c in layers.items():
        big = c.im if RES == C.S else c.im.resize((C.W * RES, C.H * RES), C.Image.LANCZOS)
        sil = SIL.get(n) or next((v for k, v in SIL.items() if n.startswith(k + "_")), 0)
        if sil:
            big = _silhouette(big, sil)
        bb = big.getchannel("A").getbbox() or (0, 0, 2, 2)
        pad = 4 * RES
        x0, y0 = max(0, bb[0] - pad) // RES * RES, max(0, bb[1] - pad) // RES * RES
        x1, y1 = min(big.width, bb[2] + pad), min(big.height, bb[3] + pad)
        x1, y1 = x0 + -(-(x1 - x0) // RES) * RES, y0 + -(-(y1 - y0) // RES) * RES
        big.crop((x0, y0, x1, y1)).save(out_dir / f"{n}.png", optimize=False, compress_level=3)
        crops[n] = [x0 / RES, y0 / RES, x1 / RES, y1 / RES]
    meta = {"canvas": [C.W, C.H], "res": RES, "crops": crops, "elbow": ELBOW, "arm2": True, "turn_px": TURN_PX,
            "shoulder_q": {str(k): v for k, v in SHOULDER_Q.items()}, "shoulder_s": {str(k): v for k, v in SHOULDER_S.items()}, "shoulder": {str(k): v for k, v in SHOULDER.items()}, "neck": NECK, "hand": HAND,
            "wrist": WRIST, "grip_hand": {k: list(v) for k, v in GRIP_HAND.items()},
            "look_px": LOOK_PX, "profile_px": C.PROFILE_EYE_X, "profile_mouth_px": C.PROFILE_MOUTH_X, "mouth": [MOUTH[0], MOUTH[1] + (30 if sp["hijab"] else 0)],
            "eye": [EYE[0], EYE[1] + (30 if sp["hijab"] else 0)], "sit_drop": SIT_DROP, "seat_y": SEAT_Y, "foot_y": FOOT_Y, "poses": pose_table(sp), "variants": decode_variants(sp), "layers": sorted(layers)}
    (out_dir / "rig.json").write_text(json.dumps(meta, indent=1))
