"""Generator tokoh 2D kartun (PNG transparan) dari spesifikasi di story.yaml.

Contoh spesifikasi tokoh manusia (semua kunci opsional):
    kulit: sawo                 # terang | langsat | sawo | gelap | #rrggbb
    rambut: [cepak, abu]        # cepak | poni | panjang | sanggul | botak  (+ warna)
    hijab: tosca                # warna hijab (menggantikan rambut)
    topi: [topi, biru]          # topi | peci | helm | caping | kupluk  (+ warna)
    baju: putih                 # warna baju / lengan
    celana: biru_tua
    rompi: oranye               # rompi parkir (strip reflektif otomatis)
    jaket: hijau                # jaket (mis. ojol), menutupi baju & lengan
    celemek: coklat
    dress: tosca                # gaun/seragam terusan (menggantikan baju+celana)
    sepatu: hitam
    handuk: hijau               # handuk di bahu
    tas: coklat                 # tas selempang
    kumis: true
    kacamata: true
    tangan: pinggang            # pose tangan kanan saat diam: turun | pinggang
    alat: peluit                # menambah varian 'whistle'

Setiap tokoh otomatis punya banyak varian (ekspresi, pose, jalan, tampak belakang).
"""
import json

import math
from PIL import Image, ImageChops, ImageDraw, ImageFilter
import numpy as np

from .common import digest
from .palette import to_rgb

W, H, S = 1000, 1400, 3
INK = (38, 30, 32, 255)
OL = 14
HX, HY, HR = 500, 430, 290
VERSION = 26  # v26: intermediate directional drawings (yaw 0.25 / 0.5 / 0.75 between front and 3/4) for turn transitions; v25: slimmer tapered 'balanced' torso + warm-charcoal curve limbs; v24: curve limbs (Bezier strokes from the joints, no light edge) + 'balanced' proportions; v23: stick limbs (look tungkai: stick) + no cheek blush on rigged faces; v22: continuous deformable sleeve + wrist-pivoted hand library (natural articulation); v21 (studio): rambut bob belah samping; v20 (Phase 4.2-B): blush dipotong mask kulit per tampak; v19: topi & rambut panjang profil; v18: ekspresi ngantuk-bicara; v17: bahu profil; v16 (Phase 4.1): mata 'bawah' fokus (terbuka) vs 'ngantuk'/'sedih', alis 'fokus', tampak profil (_s); v15: garis tepi jari depan lebih tipis; v14 (Phase 4C): mata 'bawah'; v13 (Phase 4B): lengan bawah tanpa tangan + tangan genggam berlapis. naikkan bila gaya gambar diubah, supaya PNG dibuat ulang

LIP = (120, 40, 45, 255)


def _draw_src():
    """hash of the drawing + rig source (chars.py, rig2d.py): any change to drawings, poses or rig metadata
    regenerates profiled characters (no stale rig.json when only VERSION was forgotten)"""
    import hashlib
    from pathlib import Path
    h = hashlib.sha256()
    for n in ("chars.py", "rig2d.py"):
        h.update((Path(__file__).parent / n).read_bytes())
    return h.hexdigest()[:12]


def rgba(v, default=None, kind=None):
    c = to_rgb(v, default, kind)
    return None if c is None else c + (255,)


def darker(c, k=0.75):
    return tuple(int(x * k) for x in c[:3]) + (255,)


def style_color(v, default_style, default_color):
    """'cepak' | ['cepak', 'abu'] | {gaya: cepak, warna: abu} -> (gaya, rgba)"""
    if v is None:
        return default_style, rgba(default_color)
    if isinstance(v, str):
        return v, rgba(default_color)
    if isinstance(v, (list, tuple)):
        return v[0], rgba(v[1] if len(v) > 1 else default_color)
    return v.get("gaya", default_style), rgba(v.get("warna", default_color))


def P(*v):
    return [int(x * S) for x in v]


class Canvas:
    def __init__(self):
        self.im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def ellipse(self, cx, cy, rx, ry, fill, outline=True, ow=OL):
        self.d.ellipse(P(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill,
                       outline=INK if outline else None, width=int(ow * S) if outline else 0)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=True, ow=OL):
        self.d.rounded_rectangle(P(x0, y0, x1, y1), radius=r * S, fill=fill,
                                 outline=INK if outline else None, width=int(ow * S) if outline else 0)

    def poly(self, pts, fill, outline=True):
        pts = [(x * S, y * S) for x, y in pts]
        self.d.polygon(pts, fill=fill)
        if outline:
            self.d.line(pts + [pts[0]], fill=INK, width=OL * S, joint="curve")

    def limb(self, pts, w, fill, outline=True, ow=OL):
        for col, ww, on in ((INK, w + 2 * ow, outline), (fill, w, True)):
            if not on:
                continue
            self.d.line([(x * S, y * S) for x, y in pts], fill=col, width=int(ww * S), joint="curve")
            for x, y in (pts[0], pts[-1]):
                self.d.ellipse(P(x - ww / 2, y - ww / 2, x + ww / 2, y + ww / 2), fill=col)

    def line(self, pts, w, col=INK):
        self.d.line([(x * S, y * S) for x, y in pts], fill=col, width=int(w * S), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse(P(x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)

    def arc(self, cx, cy, rx, ry, a0, a1, w, col=INK):
        self.d.arc(P(cx - rx, cy - ry, cx + rx, cy + ry), a0, a1, fill=col, width=int(w * S))

    def clipped(self, draw_fn, mask_fn):
        """gambar sesuatu, tapi hanya di dalam bentuk mask (mis. rambut di dalam kepala)"""
        layer = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(layer))
        mask = Image.new("L", self.im.size, 0)
        mask_fn(ImageDraw.Draw(mask))
        a = Image.composite(layer, Image.new("RGBA", self.im.size), mask)
        self.im.alpha_composite(a)
        self.d = ImageDraw.Draw(self.im)

    def shade(self, mask=None, mask_fn=None, dx=60, dy=40, k=0.74, blur=14, light=None):
        """bayangan sabit lembut di sisi kanan-bawah bentuk (cahaya dari kiri-atas).
        mask: gambar L (mis. alpha seluruh badan) atau mask_fn yang menggambar bentuknya.
        light: (k_terang) -> sorotan tipis di sisi kiri-atas."""
        if mask is None:
            mask = Image.new("L", self.im.size, 0); mask_fn(ImageDraw.Draw(mask))
        shifted = ImageChops.offset(mask, -dx * S, -dy * S)
        cres = ImageChops.subtract(mask, shifted).filter(ImageFilter.GaussianBlur(blur * S))
        cres = ImageChops.multiply(cres, mask)
        a = np.asarray(self.im).astype(np.float32)
        m = np.asarray(cres).astype(np.float32)[..., None] / 255.0
        a[..., :3] *= 1 - (1 - k) * m
        if light:
            hi = ImageChops.subtract(mask, ImageChops.offset(mask, dx * S // 2, dy * S // 2)).filter(ImageFilter.GaussianBlur(blur * S))
            h = np.asarray(ImageChops.multiply(hi, mask)).astype(np.float32)[..., None] / 255.0
            a[..., :3] += (255 - a[..., :3]) * (light * h)
        self.im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
        self.d = ImageDraw.Draw(self.im)

    def save(self, path):
        self.im.resize((W, H), Image.LANCZOS).save(path)


def taper(c, pts, w0, w1, col=INK):
    """goresan meruncing (alis, kerutan, kumis): lebar w0 di awal -> w1 di akhir"""
    import math
    n = len(pts)
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        ax, ay = pts[max(0, i - 1)]; bx, by = pts[min(n - 1, i + 1)]
        dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        w = (w0 + (w1 - w0) * i / max(1, n - 1)) / 2
        left.append(((x + nx * w) * S, (y + ny * w) * S)); right.append(((x - nx * w) * S, (y - ny * w) * S))
    c.d.polygon(left + right[::-1], fill=col)
    for (x, y), w in ((pts[0], w0), (pts[-1], w1)):
        c.d.ellipse(P(x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)


def curve(p0, p1, p2, n=9):
    """kurva kuadratik p0 -> p2 dengan titik kendali p1"""
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in [k / (n - 1) for k in range(n)]]


def head_mask(dr, inset=OL / 2):
    dr.ellipse(P(HX - HR + inset, HY - HR + inset, HX + HR - inset, HY + HR - inset), fill=255)


# ------------------------------------------------------------------ wajah
EXPR = {  # nama: (mata, alis, mulut)
    "neutral": ("open", "calm", "flat"), "blink": ("closed", "calm", "flat"), "talk": ("open", "calm", "open"),
    "smile": ("happy", "soft", "smile"), "smiletalk": ("happy", "soft", "opensmile"),
    "sad": ("sedih", "sad", "frown"), "sadtalk": ("sedih", "sad", "open"),
    "sleepy": ("ngantuk", "calm", "flat"), "sleepytalk": ("ngantuk", "calm", "open"),
    "angry": ("open", "angry", "frown"), "angrytalk": ("open", "angry", "open"),
    "surprised": ("wide", "raised", "flat"), "surprisedtalk": ("wide", "raised", "open"),
    "look": ("look", "soft", "flat"), "whistle": ("squint", "soft", "whistle"),
}


WHITE = (255, 255, 255, 255)


def face_detail(c, skin, tua=False, yo=0, tx=0):
    """hidung, kerutan halus (tokoh tua) -- digambar di lapisan 'wajah'"""
    line = darker(skin, 0.68)
    if tx:                                                                           # 3/4: hidung menonjol ke arah hadap
        taper(c, curve((500 + tx + 18, 470 + yo), (500 + tx + 42, 512 + yo), (500 + tx + 14, 524 + yo)), 5, 8, line)
    else:
        taper(c, curve((482, 512 + yo), (500, 530 + yo), (520, 510 + yo)), 5, 8, line)   # hidung: lengkung bawah
    if tua:
        soft = darker(skin, 0.74)
        for k, (w, dy) in enumerate(((70, 0), (52, 26))):                           # dahi
            taper(c, curve((500 + tx - w, 300 + dy + yo), (500 + tx, 288 + dy + yo), (500 + tx + w, 300 + dy + yo)), 3, 6, soft)
        for sx in ((1,) if tx else (-1, 1)):
            x0 = 500 + tx + sx * 150                                                 # kerut ujung mata
            taper(c, [(x0, 438 + yo), (x0 + sx * 22, 430 + yo)], 5, 2, soft)
            taper(c, [(x0, 452 + yo), (x0 + sx * 22, 458 + yo)], 5, 2, soft)
            taper(c, curve((500 + tx + sx * 58, 540 + yo), (500 + tx + sx * 80, 575 + yo), (500 + tx + sx * 70, 610 + yo)), 6, 2, soft)  # garis senyum


def eye_shape(c, x, y, eyes, sq=1.0, sx=1):
    """satu mata. Phase 4.1: keadaan mata dibedakan dengan jelas:
      open/look  : bulat penuh, kilau atas            closed : garis (kedip)
      happy      : lengkung (senyum mata tertutup)    squint : chevron
      bawah      : FOKUS ke bawah - mata tetap terbuka (~80% tinggi), kelopak atas lurus tipis memotong puncak,
                   kilau di BAWAH (pupil menatap turun). Bukan mengantuk.
      ngantuk    : kelopak berat menutup setengah, garis kelopak melengkung turun, tanpa kilau
      sedih      : terbuka, kelopak atas miring turun ke sisi luar (sx = sisi luar), kilau kecil di bawah"""
    if eyes in ("open", "look"):
        c.ellipse(x, y, 30 * sq, 40, INK, outline=False)
        c.ellipse(x + 10 * sq, y - 15, 11 * sq, 12, WHITE, outline=False); c.ellipse(x - 11 * sq, y + 16, 5, 5, WHITE, outline=False)
    elif eyes == "wide":
        c.ellipse(x, y, 38 * sq, 48, INK, outline=False)
        c.ellipse(x + 12 * sq, y - 18, 14 * sq, 15, WHITE, outline=False); c.ellipse(x - 14 * sq, y + 20, 6, 6, WHITE, outline=False)
    elif eyes == "closed":
        c.line([(x - 30 * sq, y + 5), (x + 30 * sq, y + 5)], 10)
    elif eyes == "happy":
        c.arc(x, y + 23, 34 * sq, 34, 200, 340, 11)
    elif eyes == "squint":
        c.line([(x - 30 * sq, y - 10), (x + 28 * sq, y + 7), (x - 30 * sq, y + 23)], 10)
    elif eyes == "bawah":
        _lid_eye(c, x, y + 6, 30 * sq, 40, (x - 31 * sq, y - 22), (x + 31 * sq, y - 22))   # ~85% terbuka, puncak terpotong
        c.line([(x - 32 * sq, y - 22), (x + 32 * sq, y - 22)], 6)                         # kelopak atas tipis, lurus
        c.ellipse(x + 7 * sq, y + 28, 9 * sq, 7, WHITE, outline=False)                    # kilau BAWAH = menatap turun
    elif eyes == "ngantuk":
        _lid_eye(c, x, y + 4, 30 * sq, 40, (x - 31 * sq, y + 6), (x + 31 * sq, y + 6))      # setengah tertutup
        c.line(curve((x - 34 * sq, y + 2), (x, y + 12), (x + 34 * sq, y + 2)), 11)         # kelopak berat melengkung
    elif eyes == "sedih":
        _lid_eye(c, x, y + 4, 28 * sq, 38, (x - sx * 32 * sq, y - 28), (x + sx * 32 * sq, y - 4))
        c.line([(x - sx * 33 * sq, y - 29), (x + sx * 33 * sq, y - 5)], 7)                # kelopak miring turun ke luar
        c.ellipse(x - 4 * sq, y + 22, 6, 6, WHITE, outline=False)


def _lid_eye(c, x, y, rx, ry, l0, l1, n=40):
    """elips (mata) yang bagian atasnya dipotong garis kelopak l0-l1 (kanvas y ke bawah)"""
    (ax, ay), (bx, by) = l0, l1
    pts = []
    for k in range(n):
        t = 2 * math.pi * k / n
        px_, py_ = x + rx * math.cos(t), y + ry * math.sin(t)
        ly = ay + (by - ay) * ((px_ - ax) / (bx - ax) if bx != ax else 0.0)
        pts.append((px_, max(py_, ly)))
    c.poly(pts, INK, outline=False)


PROFILE_TURN = 2                                                                    # face(turn=2) = tampak profil


def view_turn(view):
    """drawing yaw of a view: 'front' 0, 'q' (3/4, facing screen right) 1, 's' (profile) 2, 'back' None. A number
    0 < t < 1 is an INTERMEDIATE directional drawing between front and 3/4 (directional turn transitions,
    2026-11-29): head, hair, ears, face and hat are drawn at that yaw, so a turn passes through real drawings
    instead of squashing a flat card. t = 0 / 1 reproduce the front / 3/4 drawings exactly."""
    if isinstance(view, (int, float)):
        return float(view)
    return {"front": 0.0, "q": 1.0, "s": 2.0}.get(view)


def _mid(view):
    """True for an intermediate front <-> 3/4 drawing (0 < t < 1)"""
    return isinstance(view, (int, float)) and 0.0 < view < 1.0


def _lerp_spec(a, b, t):
    """interpolate nested tuples of numbers (view tables) at t"""
    if isinstance(a, (tuple, list)):
        return type(a)(_lerp_spec(x, y, t) for x, y in zip(a, b))
    return a + (b - a) * t


def skin_mask(sp, view):
    """Phase 4.2-B: mask KULIT wajah per tampak ('front' | 'q' | 's'): piksel berwarna kulit pada kepala tampak yang
    sama SETELAH rambut/hijab/topi/helm digambar, diciutkan setengah garis tepi. Lapisan khusus kulit (blush) dipotong
    mask ini sehingga tidak bisa melewati batas kulit (mis. hijab, helm). -> PIL 'L' (ukuran kanvas)"""
    from PIL import ImageFilter
    import numpy as np
    c0 = Canvas()
    hair_and_head(c0, sp, view)
    hat(c0, sp, turn=view_turn(view))
    a = np.asarray(c0.im)
    sk = np.array(sp["kulit"][:3], dtype=np.int16)
    m = (np.abs(a[..., :3].astype(np.int16) - sk).max(axis=2) <= 6) & (a[..., 3] >= 250)
    im = Image.fromarray((m * 255).astype("uint8"), "L")
    # erosi ~setengah garis tepi: blur lalu ambang tinggi (cepat; MinFilter besar terlalu lambat di kanvas 3x)
    return im.filter(ImageFilter.GaussianBlur(OL * S / 2)).point(lambda v: 255 if v >= 250 else 0)


def _skin_only(c, detail, draw):
    """gambar 'draw' (lapisan khusus kulit) lalu potong dengan mask kulit tampak (detail['skin_mask']) bila ada"""
    m = (detail or {}).get("skin_mask")
    if m is None:
        draw(c)
        return
    t = Canvas()
    draw(t)
    from PIL import ImageChops
    al = ImageChops.multiply(t.im.getchannel("A"), m)
    t.im.putalpha(al)
    c.im.alpha_composite(t.im)


def face(c, expr, mustache=False, glasses=False, blush=True, yo=0, detail=None, turn=0):
    """turn: 0 = depan, 1 = tampak 3/4 menghadap kanan layar (fitur bergeser, mata jauh menyempit)"""
    eyes, brows, mouth = EXPR[expr]
    if turn >= PROFILE_TURN:
        return face_profile(c, eyes, brows, mouth, mustache, glasses, blush, yo, detail)
    look = 35 if eyes == "look" else 0
    tx = int(70 * turn)
    ex = (400 + look + tx + int(25 * turn), 600 + look + tx)
    if blush:
        _skin_only(c, detail, lambda cc: [cc.ellipse(x, 545 + yo, 52 * k, 30, (236, 120, 110, 150), outline=False)
                                          for x, k in ((330 + tx + int(35 * turn), 1 - 0.35 * turn),
                                                       (670 + int(tx * 0.45), 1 - 0.2 * turn))])
    if detail:
        face_detail(c, detail["kulit"], detail.get("tua"), yo, tx)
    for i, x in enumerate(ex):
        y = 455 + yo
        sq = 1 - 0.18 * turn if i == 0 else 1.0                                       # mata jauh sedikit menyempit
        eye_shape(c, x, y, eyes, sq, sx=-1 if i == 0 else 1)
    by = 380 + yo
    # alis meruncing: pangkal (dekat hidung) tebal -> ujung tipis; bentuk per ekspresi
    for sx, x in ((-1, ex[0]), (1, ex[1])):
        inner, outer = x - sx * 34, x + sx * 36
        if brows == "calm":
            pts = curve((inner, by + 2), (x, by - 8), (outer, by + 2))
        elif brows == "raised":
            pts = curve((inner, by - 4), (x, by - 34), (outer, by - 8))
        elif brows == "soft":
            pts = curve((inner, by - 8), (x, by - 10), (outer, by + 4))
        elif brows == "sad":
            pts = curve((inner, by - 16), (x - sx * 4, by - 10), (outer, by + 8))
        elif brows == "angry":
            pts = curve((inner, by + 14), (x, by + 2), (outer, by - 12))
        elif brows == "fokus":                                                     # konsentrasi: rendah & rata, pangkal sedikit turun
            pts = curve((inner, by + 10), (x, by + 2), (outer, by + 6))
        else:
            continue
        taper(c, pts, 17, 8)
    if glasses:
        for x in ex:
            c.ellipse(x, 455 + yo, 62, 55, None, ow=9)
        c.line([(ex[0] + 62, 450 + yo), (ex[1] - 62, 450 + yo)], 9)
    if mustache:                                          # kumis dua sisi, sedikit melengkung turun di ujung
        for sx in (-1, 1):
            taper(c, curve((502 + tx + sx * 2, 570 + yo), (500 + tx + sx * 36, 560 + yo), (500 + tx + sx * 66, 578 + yo)), 22, 8)
    my = (612 if mustache else 595) + yo
    mx = 500 + tx
    if mouth == "flat":
        c.line([(mx - 30, my), (mx + 30, my + 2)], 10)
    elif mouth == "smile":
        c.arc(mx, my - 25, 50, 32, 25, 155, 11)
    elif mouth == "frown":
        c.arc(mx, my + 22, 42, 26, 205, 335, 11)
    elif mouth == "open":
        c.ellipse(mx, my + 5, 26, 30, LIP, ow=9)
    elif mouth == "opensmile":
        c.d.pieslice(P(mx - 45, my - 22, mx + 45, my + 48), 0, 180, fill=LIP, outline=INK, width=9 * S)
        c.d.pieslice(P(mx - 22, my + 18, mx + 22, my + 44), 0, 180, fill=(230, 110, 110, 255))
    elif mouth == "whistle":
        c.ellipse(mx, my, 16, 16, LIP, ow=8)
    elif mouth in ("chew", "chew2"):                      # mengunyah: bibir terkatup bergelombang + pipi menggembung bergantian
        sx = 1 if mouth == "chew" else -1
        ox = sx * 6
        c.line(curve((mx - 28 + ox, my + 2), (mx + ox, my - 7 * sx), (mx + 28 + ox, my + 2)), 10)
        c.arc(mx + sx * 92, my - 22, 30, 34, (-70 if sx > 0 else 110), (70 if sx > 0 else 250), 7)


def brow_pts(brows, inner, x, outer, by, sx):
    if brows == "calm":
        return curve((inner, by + 2), (x, by - 8), (outer, by + 2))
    if brows == "raised":
        return curve((inner, by - 4), (x, by - 34), (outer, by - 8))
    if brows == "soft":
        return curve((inner, by - 8), (x, by - 10), (outer, by + 4))
    if brows == "sad":
        return curve((inner, by - 16), (x - sx * 4, by - 10), (outer, by + 8))
    if brows == "angry":
        return curve((inner, by + 14), (x, by + 2), (outer, by - 12))
    if brows == "fokus":
        return curve((inner, by + 10), (x, by + 2), (outer, by + 6))
    return None


PROFILE_EYE_X = 175                     # tampak profil (menghadap kanan layar): mata/mulut maju sekian px dari pusat kepala
PROFILE_MOUTH_X = 168


def face_profile(c, eyes, brows, mouth, mustache=False, glasses=False, blush=True, yo=0, detail=None):
    """Phase 4.1-B: wajah tampak PROFIL (90 derajat, menghadap kanan layar; kiri = cermin oleh rig).
    Satu mata, satu alis, mulut pendek di sisi depan, hidung menonjol keluar garis kepala (lapisan 'wajah')."""
    ex, y = HX + PROFILE_EYE_X, 455 + yo
    if blush:
        _skin_only(c, detail, lambda cc: cc.ellipse(HX + 112, 548 + yo, 40, 28, (236, 120, 110, 150), outline=False))
    if detail:
        skin = detail["kulit"]
        nx = HX + (252 if yo else 282)                                               # tepi depan wajah (hijab: oval wajah)
        c.ellipse(nx + 4, 505 + yo, 30, 34, skin)                                    # hidung menonjol
        c.ellipse(nx - 18, 505 + yo, 28, 44, skin, outline=False)                    # tutup garis kepala di pangkal hidung
        if detail.get("tua"):
            soft = darker(skin, 0.74)
            taper(c, [(ex + 40, 438 + yo), (ex + 62, 430 + yo)], 5, 2, soft)
    eye_shape(c, ex, y, eyes, 0.78, sx=-1)
    pts = brow_pts(brows, ex + 30, ex, ex - 34, 380 + yo, -1)
    if pts:
        taper(c, pts, 17, 8)
    if glasses:
        c.ellipse(ex, 455 + yo, 50, 55, None, ow=9)
        c.line([(ex - 50, 450 + yo), (HX - 30, 445 + yo)], 9)
    if mustache:
        taper(c, curve((HX + 214, 568 + yo), (HX + 180, 562 + yo), (HX + 150, 580 + yo)), 22, 8)
    my = (612 if mustache else 595) + yo
    mx = HX + PROFILE_MOUTH_X
    if mouth == "flat":
        c.line([(mx - 8, my), (mx + 30, my + 1)], 10)
    elif mouth == "smile":
        c.arc(mx + 6, my - 18, 30, 24, 25, 120, 11)
    elif mouth == "frown":
        c.arc(mx + 6, my + 18, 28, 20, 240, 330, 11)
    elif mouth == "open":
        c.ellipse(mx + 14, my + 5, 16, 26, LIP, ow=9)
    elif mouth == "opensmile":
        c.d.pieslice(P(mx - 16, my - 18, mx + 40, my + 40), 0, 180, fill=LIP, outline=INK, width=9 * S)
    elif mouth == "whistle":
        c.ellipse(mx + 30, my, 13, 15, LIP, ow=8)
    elif mouth in ("chew", "chew2"):
        k = 1 if mouth == "chew" else -1
        c.line(curve((mx - 6, my + 2), (mx + 12, my - 6 * k), (mx + 30, my + 2)), 10)
        if k > 0:
            c.arc(mx - 60, my - 22, 26, 30, -70, 70, 7)


# ------------------------------------------------------------------ badan
LEGS = {"stand": (((440, 440), (560, 560)), (0, 0)), "walkA": (((470, 410), (530, 590)), (0, 0)),
        "walkB": (((470, 470), (530, 530)), (30, 0)), "walkC": (((470, 590), (530, 410)), (0, 0)),
        "walkD": (((470, 470), (530, 530)), (0, 30))}


def legs(c, kind, pants, shoes, floor=1216):
    if kind == "sitback":                                              # duduk, tampak belakang: pinggul melebar di dudukan
        c.rrect(362, 1024, 638, 1098, 44, pants if pants else INK)
        for sx in (-1, 1):                                             # tumit sepatu mengintip di kiri-kanan
            c.ellipse(500 + sx * 112, floor - 22, 30, 21, shoes, ow=8)
        return
    (xs, lift) = LEGS[kind]
    for (x0, x1), up in zip(xs, lift):
        c.limb([(x0, 1040), (x1, 1300 - up)], 32, pants if pants else INK, outline=bool(pants))
        c.ellipse(x1 + (12 if x1 >= 500 else -12), 1312 - up, 42, 24, shoes, ow=8)


def hand(c, hx, hy, side, skin, grip=False):
    """tangan kartun. Terbuka: telapak + empat jari rapat + ibu jari terpisah di sisi dalam.
    grip: kepalan (punggung jari dengan sela ruas) + ibu jari melingkar di depan -> benda terlihat digenggam."""
    sh = darker(skin, 0.68)
    if grip:
        c.rrect(hx - 30, hy - 26, hx + 30, hy + 28, 22, skin)
        for k in (-12, 1, 14):                                                    # sela jari
            taper(c, [(hx + side * 26, hy + k), (hx + side * 2, hy + k + 2)], 5, 2, sh)
        c.ellipse(hx - side * 14, hy - 8, 14, 20, skin, ow=8)                     # ibu jari di depan genggaman
        taper(c, [(hx - side * 14, hy - 22), (hx - side * 12, hy + 2)], 4, 1, sh)
        return
    c.ellipse(hx - side * 22, hy - 8, 12, 19, skin, ow=8)                         # ibu jari
    c.rrect(hx - 27, hy - 28, hx + 27, hy + 30, 22, skin)                         # telapak + jari rapat
    for k in (-9, 4):                                                             # sela jari
        taper(c, [(hx + side * k, hy + 6), (hx + side * k, hy + 26)], 4, 1, sh)


def arm(c, side, pose, sleeve, skin):
    sx = HX + side * 140
    pts = {"down": [(sx, 760), (sx + side * 40, 900), (sx + side * 30, 990)],
           "point": [(sx, 760), (sx + side * 150, 700), (sx + side * 300, 620)],
           "hip": [(sx, 760), (sx + side * 95, 860), (sx + side * 30, 950)],
           "up": [(sx, 760), (sx + side * 70, 760), (sx - side * 70, 640)],
           "wave": [(sx, 760), (sx + side * 150, 700), (sx + side * 170, 520)]}[pose]
    c.limb(pts, 44, sleeve)
    hx, hy = pts[-1]
    if pose == "point":
        c.limb([(hx, hy), (hx + side * 70, hy - 35)], 18, skin)
    hand(c, hx, hy, side, skin)


def stitch(c, pts, col, w=4, dash=16):
    """garis jahitan putus-putus"""
    import math
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0); n = max(1, int(L // dash))
        for k in range(0, n, 2):
            a, b = k / n, min(1, (k + 1) / n)
            c.line([(x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)], w, col)


def torso(c, sp, view):
    if sp["dress"]:
        c.poly([(355, 730), (645, 730), (690, 1120), (310, 1120)], sp["dress"])
        return
    c.rrect(370, 1000, 630, 1080, 30, sp["celana"])
    top = sp["jaket"] or sp["baju"]
    st = sp.get("atasan")
    if st == "hoodie" and view == "front":                         # tudung terlipat di belakang leher (di bawah dagu)
        c.rrect(388, 684, 612, 752, 32, darker(top, 0.84))
    c.rrect(345, 700, 655, 1050, 70, top)
    fold = darker(top, 0.8)
    for sx in (-1, 1):                                            # jahitan bahu + lipatan pinggang
        c.line([(500 + sx * 120, 712), (500 + sx * 150, 760)], 5, fold)
        taper(c, curve((500 + sx * 130, 1000), (500 + sx * 100, 985), (500 + sx * 70, 1000)), 6, 2, fold)
    if st:
        _modern_top(c, sp, view, st, top)
    elif sp["jaket"] and view == "front":
        j = sp["jaket"]
        c.rrect(420, 684, 580, 728, 18, darker(j, 0.88))                              # kerah berdiri
        c.line([(500, 700), (500, 1040)], 10, darker(j, 0.55))                         # ritsleting
        for y in range(712, 1036, 14):
            c.line([(494, y), (506, y)], 3, (150, 150, 155, 255))
        c.rrect(484, 730, 516, 770, 6, (175, 175, 180, 255))                          # kepala ritsleting
        for sx in (-1, 1):                                                              # saku miring + panel
            c.line([(500 + sx * 70, 900), (500 + sx * 115, 975)], 9, darker(j, 0.6))
            c.line([(500 + sx * 128, 735), (500 + sx * 128, 860)], 5, darker(j, 0.78))
            taper(c, curve((500 + sx * 40, 820), (500 + sx * 70, 840), (500 + sx * 95, 830)), 6, 2, darker(j, 0.75))
        c.rrect(350, 1012, 650, 1050, 16, darker(j, 0.85))                            # rib pinggang
    elif not sp["jaket"] and view == "front":                                          # kemeja: kerah + kancing + saku
        b = sp["baju"]
        for sx in (-1, 1):
            c.poly([(500, 735), (500 + sx * 78, 700), (500 + sx * 92, 742), (500 + sx * 26, 772)], b)
        for y in (800, 860, 920, 980):
            c.ellipse(500, y, 7, 7, darker(b, 0.7), outline=False)
        c.rrect(538, 800, 608, 860, 8, b); c.line([(540, 812), (606, 812)], 4, darker(b, 0.75))
    if sp.get("dasi") and view == "front" and st not in ("blazer", "hoodie") and not sp["jaket"]:
        _tie(c, sp["dasi"], 742, 985)
    if sp["rompi"]:
        if view == "front":
            c.poly([(352, 720), (450, 720), (500, 830), (550, 720), (648, 720), (652, 1040), (348, 1040)], sp["rompi"])
        else:
            c.poly([(352, 720), (648, 720), (652, 1040), (348, 1040)], sp["rompi"])
        for y in (880, 960):
            c.d.rectangle(P(352, y, 648, y + 26), fill=(205, 212, 220, 255))
    if sp["celemek"] and view == "back":                                               # tali celemek di punggung: leher + simpul pinggang
        a = darker(sp["celemek"], 0.85)
        for sx in (-1, 1):
            c.line([(500 + sx * 62, 712), (500 + sx * 40, 760)], 11, a)
        c.line([(352, 912), (648, 905)], 12, a)
        for sx in (-1, 1):                                                              # simpul pita
            c.poly([(500, 908), (500 + sx * 48, 885), (500 + sx * 52, 932)], sp["celemek"])
            c.line([(500 + sx * 6, 914), (500 + sx * 22, 975)], 10, a)
        c.ellipse(500, 908, 13, 12, a)
    if sp["celemek"] and view == "front":
        a = sp["celemek"]
        for sx in (-1, 1):                                                              # tali leher
            c.line([(500 + sx * 92, 806), (500 + sx * 60, 712)], 12, darker(a, 0.8))
        c.poly([(400, 800), (600, 800), (630, 1060), (370, 1060)], a)
        stitch(c, [(412, 815), (588, 815), (614, 1046), (386, 1046), (412, 815)], darker(a, 0.62))
        c.rrect(445, 925, 555, 990, 10, darker(a, 0.9))                                # saku celemek
        c.line([(500, 928), (500, 988)], 5, darker(a, 0.62))
        for sx in (-1, 1):                                                              # tali pinggang
            c.line([(500 + sx * 108, 905), (500 + sx * 150, 912)], 11, darker(a, 0.8))


def _tie(c, col, y0, y1):
    """dasi: simpul + bilah meruncing (y0 = bawah simpul)"""
    c.poly([(484, y0 - 30), (516, y0 - 30), (511, y0), (489, y0)], col)
    c.poly([(489, y0), (511, y0), (524, y1 - 34), (500, y1), (476, y1 - 34)], col)
    c.line([(492, y0 + 40), (508, y0 + 25)], 4, darker(col, 0.72))


def _modern_top(c, sp, view, st, top):
    """Studio: gaya atasan internasional -- kaos | sweater | hoodie | blazer | scrubs (tampak depan & belakang).
    Tampak 3/4 & profil rig memakai badan depan yang dipipihkan (rig2d), jadi detail ikut terlihat."""
    rib = darker(top, 0.8)
    if view == "back":
        if st == "hoodie":                                                       # tudung di punggung atas
            c.rrect(384, 690, 616, 872, 92, darker(top, 0.86))
            c.arc(500, 760, 70, 60, 20, 160, 6, darker(top, 0.62))
        elif st == "blazer":
            c.line([(500, 955), (500, 1048)], 5, darker(top, 0.6))                # belahan belakang jas
        if st in ("sweater", "hoodie", "kaos"):
            c.rrect(350, 1012, 650, 1050, 16, darker(top, 0.86))
        return
    if view != "front":
        return
    if st == "kaos":                                                             # kaos: leher bulat bergaris rib
        taper(c, curve((432, 704), (500, 752), (568, 704)), 13, 13, rib)
        c.line([(352, 1036), (648, 1036)], 5, darker(top, 0.84))
    elif st == "sweater":                                                        # sweater: rib leher tebal + rib bawah + rajut
        taper(c, curve((428, 702), (500, 758), (572, 702)), 22, 22, rib)
        c.rrect(350, 1006, 650, 1050, 16, darker(top, 0.86))
        for x in range(372, 640, 26):
            c.line([(x, 1012), (x, 1044)], 3, darker(top, 0.7))
        for x in (440, 500, 560):                                               # pola rajut kabel halus
            for y in range(800, 990, 46):
                c.arc(x, y, 14, 18, 200, 340, 4, darker(top, 0.86))
    elif st == "hoodie":
        for sx in (-1, 1):                                                       # tali tudung + ujung
            c.line([(500 + sx * 32, 742), (500 + sx * 38, 850)], 7, (238, 236, 230, 255))
            c.rrect(500 + sx * 38 - 7, 846, 500 + sx * 38 + 7, 872, 4, (190, 190, 186, 255))
        c.poly([(392, 905), (608, 905), (630, 1004), (370, 1004)], darker(top, 0.92))   # saku kanguru
        for sx in (-1, 1):
            c.line([(500 + sx * 108, 908), (500 + sx * 128, 1000)], 6, darker(top, 0.62))
        c.rrect(350, 1012, 650, 1050, 16, darker(top, 0.86))
    elif st == "blazer":
        shirt = sp["baju"]
        c.poly([(436, 702), (564, 702), (500, 892)], shirt)                     # kemeja di belahan V
        if sp.get("dasi"):
            _tie(c, sp["dasi"], 742, 880)
        else:
            for y in (790, 845):
                c.ellipse(500, y, 6, 6, darker(shirt, 0.7), outline=False)
        lap = darker(top, 0.86)
        for sx in (-1, 1):                                                       # kerah jas (lapel) berlekuk
            c.poly([(500 + sx * 64, 700), (500 + sx * 100, 712), (500 + sx * 84, 772), (500 + sx * 96, 790),
                    (500 + sx * 10, 892)], lap)
        for y in (928, 984):                                                     # kancing
            c.ellipse(500, y, 10, 10, darker(top, 0.55), outline=False)
        for sx in (-1, 1):
            c.line([(500 + sx * 66, 965), (500 + sx * 138, 960)], 6, darker(top, 0.6))   # saku bawah
        c.line([(560, 830), (612, 826)], 5, darker(top, 0.6))                    # saku dada
    elif st == "scrubs":                                                         # seragam medis: leher V + saku dada
        c.poly([(446, 702), (554, 702), (500, 794)], sp["kulit"])
        c.line([(446, 704), (500, 794), (554, 704)], 9, rib)
        c.rrect(390, 802, 452, 866, 6, darker(top, 0.94))
        c.line([(392, 816), (450, 816)], 4, rib)


def _blob_cloud(c, pts, col, ink=True):
    """gabungan lingkaran (x, y, r) dengan satu garis tepi luar (lapis tinta lalu isi)"""
    if ink:
        for x, y, r in pts:
            c.ellipse(x, y, r + OL * 0.55, r + OL * 0.55, INK, outline=False)
    for x, y, r in pts:
        c.ellipse(x, y, r, r, col, outline=False)


def _curl_pts(view):
    """lingkaran-lingkaran awan rambut keriting di sekeliling kepala per tampak"""
    T = {"front": (HX, 155, 385, 252, 88), "q": (HX - 34, 150, 350, 250, 88),
         "s": (HX - 70, 115, 330, 248, 90), "back": (HX, 140, 400, 250, 92)}
    cx, a0, a1, R, r = _lerp_spec(T["front"], T["q"], view) if _mid(view) else T[view]
    pts = []
    n = int((a1 - a0) / 17) + 1
    for k in range(n):
        a = math.radians(a0 + (a1 - a0) * k / (n - 1))
        rr = r * (0.92 + 0.16 * ((k * 7) % 3) / 2)
        pts.append((cx + math.cos(a) * R, HY - 30 + math.sin(a) * R, rr))
    return pts


def _ponytail(c, view, hc):
    """kuncir kuda: (akar, kontrol, ujung, lebar) per tampak; ikat rambut di akar"""
    spec = {"front": ((HX + 236, HY - 70), (HX + 330, HY + 60), (HX + 296, HY + 230), 74),
            "q": ((HX - 236, HY - 110), (HX - 380, HY + 30), (HX - 300, HY + 250), 96),
            "s": ((HX - 262, HY - 120), (HX - 430, HY + 20), (HX - 330, HY + 270), 104),
            "back": ((HX, HY - 30), (HX + 64, HY + 170), (HX + 18, HY + 340), 118)}
    spec = _lerp_spec(spec["front"], spec["q"], view) if _mid(view) else spec[view]
    (x0, y0), (cx, cy), (x1, y1), w = spec
    sp = curve((x0, y0), (cx, cy), (x1, y1), n=14)
    left, right = [], []
    for i, (x, y) in enumerate(sp):
        ax, ay = sp[max(0, i - 1)]; bx, by = sp[min(len(sp) - 1, i + 1)]
        dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy) or 1
        t = i / (len(sp) - 1)
        hw = w / 2 * (0.55 + 0.75 * math.sin(math.pi * min(1.0, t * 1.15)) ** 0.8) * (1 - 0.65 * t ** 3)
        left.append((x - dy / L * hw, y + dx / L * hw)); right.append((x + dy / L * hw, y - dx / L * hw))
    c.poly(left + right[::-1], hc)
    tex = darker(hc, 0.72)[:3] + (150,)
    for k in (-0.25, 0.25):
        taper(c, curve((x0 + k * 20, y0 + 24), (cx + k * w * 0.4, cy), (x1 + k * 10, y1 - 30)), 5, 2, tex)
    c.ellipse(x0, y0, 30, 22, (120, 40, 90, 255) if sum(hc[:3]) > 300 else (190, 60, 80, 255))


def _beard(c, col, view):
    """janggut pendek di rahang (lapisan kepala, di bawah mulut lapisan wajah), dipotong kepala"""
    if view == "back":
        return
    tx = 60 * view if _mid(view) else {"front": 0, "q": 60, "s": 0}[view]
    if view == "s":                                                     # profil: rahang dari bawah telinga ke dagu,
        def shape(d):                                                   # terbuka di depan mulut
            d.ellipse(P(HX - 70, HY + 40, HX + 330, HY + 340), fill=col)
        hole = lambda d: d.ellipse(P(HX + 105, HY + 118, HX + 360, HY + 228), fill=0)
    else:
        top = HY - 40 + 70 * view if _mid(view) else (HY - 40 if view == "front" else HY + 30)
        def shape(d):
            d.ellipse(P(HX - 310 + tx, top, HX + 310 + tx, HY + 330), fill=col)
        hole = lambda d: d.ellipse(P(HX - 212 + tx, HY - 150, HX + 212 + tx * 2, HY + 236), fill=0)
    def mask(d):
        head_mask(d)
        hole(d)
    c.clipped(shape, mask)
    tex = darker(col, 0.74)[:3] + (140,)
    for k in range(-3, 4):
        x = (HX + 190 if view == "s" else HX + tx + k * 52)
        y = (HY + 250 + k * 12 if view == "s" else HY + 262 - abs(k) * 18)
        taper(c, [(x, y), (x + 4, y + 22)], 4, 2, tex)


def hair_and_head(c, sp, view):
    """view: 'front' | 'q' | 's' | 'back' | a yaw 0 < t < 1 between front and 3/4 (view_turn)"""
    if isinstance(view, (int, float)) and not _mid(view):                         # 0 / 1 / 2 -> the named drawings
        view = {0: "front", 1: "q", 2: "s"}[int(round(view))]
    skin = sp["kulit"]
    mid = _mid(view)
    t = view_turn(view)
    fv = mid or view in ("front", "q", "s")                                       # a face side is visible
    style, hc = sp["rambut"]
    if sp["hijab"]:
        hj = sp["hijab"]
        c.poly([(230, 600), (770, 600), (800, 900), (200, 900)], hj)              # kain menjuntai ke dada
        c.ellipse(HX, HY + 10, HR + 40, HR + 45, hj)
        if view == "back":
            return
        if view == "s":                                                             # profil: oval wajah di sisi depan
            fx_, fw = HX + 92, 160
        else:
            fx_, fw = HX, 240
        c.ellipse(fx_, HY + 40, fw, 255, skin)                                     # wajah oval
        c.clipped(lambda d: d.rectangle(P(0, 0, W, 300), fill=hj),
                  lambda d: d.ellipse(P(fx_ - fw + 7, HY + 40 - 255 + 7, fx_ + fw - 7, HY + 40 + 255 - 7), fill=255))
        c.ellipse(fx_, HY + 40, fw, 255, None)
        return
    if style == "panjang":                                                         # rambut panjang di belakang kepala
        if view == "s":                                                            # profil: tergerai di BELAKANG (sisi kiri)
            c.rrect(HX - 330, HY - 150, HX + 60, HY + 430, 120, hc)
        else:
            c.rrect(HX - 320, HY - 150, HX + 320, (HY + 330 + 90 * t) if mid else (HY + 330 if view == "front" else HY + 420), 120, hc)
    if style == "sanggul":
        c.ellipse(HX, HY - 300, 95, 80, hc)
    if style == "keriting":                                                        # awan rambut keriting (siluet)
        _blob_cloud(c, _curl_pts(view), hc)
    if style == "kuncir" and view != "back":                                       # kuncir kuda di belakang kepala
        _ponytail(c, view, hc)
    if style == "bob":                                                             # bob sebatas dagu
        if view == "s":
            c.rrect(HX - 320, HY - 150, HX + 40, HY + 200, 110, hc)
        else:
            c.rrect(HX - 318, HY - 150, HX + 318, HY + 190, 110, hc)
    if view == "s":                                                                # profil: telinga di tengah-belakang kepala
        pass                                                                       # digambar SETELAH kepala (di atas kulit)
    elif view == "q":                                                              # 3/4: hanya telinga dekat (kiri layar)
        c.ellipse(HX - 262, 462, 46, 55, skin)
        c.ellipse(HX - 258, 465, 21, 30, darker(skin, 0.82), outline=False)
        c.arc(HX - 262, 462, 22, 26, 200, 340, 7)
    elif mid:                                                                      # turning front -> 3/4: the near ear
        for sx in (-1, 1):                                                         # moves in, the far ear slides behind
            x = HX + sx * 280 + (18 * t if sx < 0 else -80 * t)                    # the head (drawn first: occluded)
            y = 455 + 7 * t if sx < 0 else 455
            c.ellipse(x, y, 48 - 2 * t, 55, skin)
            c.ellipse(x + sx * 4, y + 3, 22 - t, 30, darker(skin, 0.82), outline=False)
            c.arc(x, y, 22, 26, 200 if sx < 0 else -20, 340 if sx < 0 else 160, 7)
    elif view == "front":
        for sx in (-1, 1):                                                         # telinga + daun telinga dalam
            c.ellipse(HX + sx * 280, 455, 48, 55, skin)
            c.ellipse(HX + sx * 284, 458, 22, 30, darker(skin, 0.82), outline=False)
            c.arc(HX + sx * 280, 455, 22, 26, 200 if sx < 0 else -20, 340 if sx < 0 else 160, 7)
    else:
        for sx in (-1, 1):
            c.ellipse(HX + sx * 280, 455, 48, 55, skin)
    if style in ("cepak", "poni") and fv:                                        # siluet: jumput rambut di ubun-ubun (bukan lingkaran sempurna)
        q = 40 * t if mid else {"q": 40, "s": 80}.get(view, 0)
        tufts = []
        for k, a in enumerate(range(-50, 51, 10)):                                 # cepak: tepi atas bergerigi lembut (satu siluet)
            h = 12 + (k % 3) * 4
            ang = math.radians(a - 90 + q * 0.25)
            tufts.append((ang, h))
        for pad, colr in ((OL * 0.55, INK), (0, hc)):                               # lapis tinta lalu isi -> garis luar menyatu
            for ang, h in tufts:
                pts = [(HX + math.cos(ang + t_) * (r_ + pad), HY + math.sin(ang + t_) * (r_ + pad))
                       for t_, r_ in ((-0.1, HR - 12), (-0.045, HR + h * 0.75), (0.0, HR + h), (0.045, HR + h * 0.75), (0.1, HR - 12))]
                c.poly(pts, colr, outline=False)
    c.ellipse(HX, HY, HR, HR, skin)
    if style != "botak":
        if view == "back":
            low = {"panjang": HY + 230, "sanggul": HY + 230, "bob": HY + 200, "keriting": HY + 205}.get(style, HY + 175)
            if sum(hc[:3]) / 3 < 70:                                           # rambut hitam dari belakang: cokelat-arang agar terbaca di malam hari
                hc = tuple(int(v * 0.4 + w * 0.6) for v, w in zip(hc[:3], (96, 82, 78))) + (255,)
            def shape(d):
                d.ellipse(P(HX - 330, HY - 360, HX + 330, low), fill=hc)
                if low < HY + 200:                                                 # garis rambut tengkuk meruncing (bukan potongan lurus)
                    d.polygon([(x * S, y * S) for x, y in [(HX - 250, low - 120), (HX - 150, low + 15), (HX - 60, low + 38),
                                                           (HX + 60, low + 38), (HX + 150, low + 15), (HX + 250, low - 120)]], fill=hc)
        elif style == "cepak":
            q = 45 * t if mid else {"q": 45, "s": 120}.get(view, 0)                # 3/4 / profil: garis rambut bergeser
            def shape(d):                                                          # garis rambut 'M' lembut + cambang
                d.ellipse(P(HX - 330, HY - 420, HX + 330, HY - 95), fill=hc)
                pts = [(HX - 300, HY - 60), (HX - 250 + q, HY - 120), (HX - 120 + q, HY - 150), (HX + q, HY - 132), (HX + 120 + q, HY - 150),
                       (HX + 250, HY - 120), (HX + 300, HY - 60), (HX + 300, HY - 300), (HX - 300, HY - 300)]
                if q:
                    pts[0] = (HX - 300, HY - 60 + 70 * t if mid else HY + 10)       # sisi belakang kepala lebih banyak rambut
                if view == "s":                                                    # profil: rambut menutup belakang kepala s/d tengkuk
                    d.polygon([(x * S, y * S) for x, y in [(HX - 310, HY - 300), (HX + 30, HY - 300), (HX + 10, HY - 60),
                                                           (HX - 60, HY + 40), (HX - 150, HY + 170), (HX - 310, HY + 200)]], fill=hc)
                d.polygon([(x * S, y * S) for x, y in pts], fill=hc)
                for sx in ((-1,) if (q and not mid) else (-1, 1)):                 # turning: the far sideburn slides
                    o = 30 * t if (mid and sx > 0) else 0                          # out past the head edge (clipped)
                    d.polygon([((x + o) * S, y * S) for x, y in [(HX + sx * 300, HY - 90), (HX + sx * 256, HY - 105),
                                                                 (HX + sx * 266, HY - 25), (HX + sx * 300, HY - 25)]], fill=hc)
        elif style == "keriting":
            q = 40 * t if mid else {"q": 40, "s": 110}.get(view, 0)
            def shape(d):                                                          # topi rambut bertepi bergelombang
                d.ellipse(P(HX - 340, HY - 430, HX + 340, HY - 105), fill=hc)
                for k in range(-4, 5):
                    x = HX + q + k * 62
                    d.ellipse(P(x - 44, HY - 160, x + 44, HY - 72 + (k % 2) * 14), fill=hc)
                for sx in ((-1,) if (q and not mid) else (-1, 1)):                 # sisi (di atas telinga)
                    o = 40 * t if (mid and sx > 0) else 0                          # turning: far side slides behind
                    d.ellipse(P(HX + sx * 300 - 60 + o, HY - 220, HX + sx * 300 + 60 + o, HY + 40), fill=hc)
                if view == "s":
                    d.polygon([(x * S, y * S) for x, y in [(HX - 320, HY - 300), (HX + 30, HY - 300), (HX + 10, HY - 40),
                                                           (HX - 80, HY + 60), (HX - 320, HY + 200)]], fill=hc)
        elif style == "poni":                                                      # bob: belah samping (poni penuh + bob = helm)
            def shape(d):
                d.ellipse(P(HX - 330, HY - 430, HX + 330, HY - 40), fill=hc)
                d.polygon([(x * S, y * S) for x, y in [(240, 330), (330, 300), (300, 380), (420, 320), (400, 400), (520, 320), (540, 390),
                                                       (640, 310), (650, 380), (760, 330), (780, 250), (230, 250)]], fill=hc)
                if view == "s":
                    d.polygon([(x * S, y * S) for x, y in [(HX - 310, HY - 200), (HX + 20, HY - 200), (HX - 40, HY + 60),
                                                           (HX - 150, HY + 190), (HX - 310, HY + 220)]], fill=hc)
        else:  # panjang / sanggul: belah samping
            def shape(d):
                d.ellipse(P(HX - 330, HY - 430, HX + 330, HY - 60), fill=hc)
                d.polygon([(x * S, y * S) for x, y in [(210, 300), (420, 290), (300, 470), (210, 520)]], fill=hc)
                if view == "s":
                    d.polygon([(x * S, y * S) for x, y in [(HX - 320, HY - 250), (HX + 40, HY - 250), (HX - 30, HY + 80),
                                                           (HX - 120, HY + 260), (HX - 320, HY + 260)]], fill=hc)
        c.clipped(shape, head_mask)
        if view == "back" and style != "botak":                                      # rambut belakang: helai & kilap -> terbaca sbg rambut, bukan lubang hitam
            lum = sum(hc[:3]) / 3
            tex = (tuple(min(255, int(v * 1.6 + 50)) for v in hc[:3]) if lum < 110 else darker(hc, 0.72)[:3]) + (170,)
            for k, x in enumerate(range(HX - 230, HX + 240, 38)):                    # helai lebih rapat & jelas
                bend = (x - HX) * 0.18
                taper(c, curve((x - bend * 0.3, HY - 130 + (k % 3) * 14), (x + bend * 0.2, HY + 10), (x + bend * 0.6, HY + 150 - abs(x - HX) * 0.35)), 6, 1.5, tex)
            sheen = tuple(min(255, int(v * 1.6 + 70)) for v in hc[:3])
            dark_h = lum < 110
            if sp["topi"][0] and sp["topi"][0] != "tidak":               # bertopi/helm: kilap di pita rambut yang terlihat (bawah pinggiran)
                c.arc(HX, HY + 110, 210, 85, 218, 322, 26, sheen + ((80,) if dark_h else (45,)))
            else:
                c.arc(HX - 40, HY - 10, 230, 120, 205, 255, 14, sheen + ((120,) if dark_h else (55,)))
        if style in ("cepak", "poni") and fv:                                    # tekstur & kilap rambut
            tex = darker(hc, 0.72)
            tex = tex[:3] + (150,)
            for k, x in enumerate(range(HX - 170, HX + 190, 85)):
                taper(c, curve((x, HY - 250 + (k % 2) * 14), (x + 14, HY - 225), (x + 6, HY - 200 + (k % 2) * 14)), 5, 2, tex)
            c.arc(HX - 60, HY - 160, 170, 95, 205, 245, 10, tuple(min(255, int(v * 1.2 + 25)) for v in hc[:3]) + (140,))
        c.ellipse(HX, HY, HR, HR, None)
        if style in ("cepak", "poni") and fv:                                    # rambut menyatu dgn jumput: hapus garis kepala di ubun-ubun
            qa = 10 * t if mid else {"q": 10, "s": 20}.get(view, 0)                # sama dengan geser sudut jumput (q * 0.25)
            c.arc(HX, HY, HR, HR, 226 + qa, 314 + qa, OL + 3, hc)
    if style == "keriting":                                                        # tekstur ikal (busur kecil)
        tex = (tuple(min(255, int(v * 1.5 + 40)) for v in hc[:3]) if sum(hc[:3]) / 3 < 90 else darker(hc, 0.7)[:3]) + (150,)
        for k, (x, y, r) in enumerate(_curl_pts(view)):
            c.arc(x, y, r * 0.45, r * 0.38, 200 + (k % 3) * 25, 330 + (k % 3) * 25, 5, tex)
    if style == "kuncir" and view == "back":
        _ponytail(c, view, hc)
    if sp.get("janggut") is not None:
        _beard(c, sp["janggut"], view)
    if view == "s":                                                                # telinga profil (di atas rambut/kulit)
        c.ellipse(HX - 40, 470, 44, 54, skin)
        c.ellipse(HX - 36, 473, 20, 28, darker(skin, 0.82), outline=False)
        c.arc(HX - 40, 470, 21, 25, 200, 340, 7)


def hat(c, sp, turn=0):
    """turn 1: tampak 3/4 (garis tengah & ventilasi bergeser ke arah hadap, tali dagu hanya sisi dekat); 0 < turn < 1:
    intermediate directional drawing (continuous shift)"""
    kind, col = sp["topi"]
    t = int(60 * turn)
    if not kind or kind == "tidak":
        return
    if kind == "topi":
        if turn >= 2:                                                              # profil: mahkota + pet menjorok ke DEPAN
            c.poly([(220, 300), (290, 170), (470, 135), (640, 175), (720, 300)], col)
            c.poly([(620, 285), (900, 300), (905, 325), (610, 322)], darker(col))
        else:
            c.poly([(250 + t, 300), (330 + t, 175), (500 + t, 140), (670 + t, 175), (750 + t, 300)], col)
            c.rrect(210 + t, 280, 790 + t, 320, 18, darker(col))
    elif kind == "peci":
        c.poly([(320, 300), (345, 150), (655, 150), (680, 300)], col)
    elif kind == "helm":                                                       # helm setengah muka
        for sx in ((-1,) if turn > 0.5 else (-1, 1)):                              # tali dagu (far strap until mid-turn)
            c.line([(HX + sx * 268, HY - 30), (HX + sx * 215, HY + 205), (HX + sx * 90 + t, HY + 268)], 9, (40, 40, 44, 255))
        c.d.pieslice(P(HX - 320, HY - 345, HX + 320, HY + 250), 180, 360, fill=col, outline=INK, width=OL * S)
        lite = tuple(min(255, int(v * 1.1 + 14)) for v in col[:3]) + (255,)
        c.clipped(lambda d: d.ellipse(P(HX - 250, HY - 330, HX + 160, HY - 160), fill=lite),
                  lambda d: d.pieslice(P(HX - 300, HY - 325, HX + 300, HY + 230), 180, 360, fill=255))   # kilap cangkang
        c.d.polygon([(x * S, y * S) for x, y in [(HX - 30 + t, HY - 344), (HX + 30 + t, HY - 344), (HX + 24 + t, HY - 62), (HX - 24 + t, HY - 62)]],
                    fill=darker(col, 0.72))                                         # garis tengah
        c.line([(HX - 3 + t, HY - 330), (HX - 3 + t, HY - 70)], 5, (235, 235, 235, 255))
        for sx in (-1, 1):                                                         # ventilasi (celah memanjang)
            for k in range(2):
                vx = HX + t + sx * (70 + k * 40) * (1 - 0.3 * turn * (sx < 0))
                c.rrect(vx - 7, HY - 305 + k * 10, vx + 7, HY - 240 + k * 10, 6, darker(col, 0.55), outline=False)
        c.rrect(170, HY - 66, 830, HY - 16, 18, darker(col, 0.7))                  # bibir helm
        c.line([(205, HY - 41), (795, HY - 41)], 4, darker(col, 0.45))
    elif kind == "caping":
        c.poly([(110, 330), (500, 80), (890, 330)], col)
        for x in (300, 500, 700):
            c.line([(500, 95), (x, 320)], 5, darker(col, 0.8))
    elif kind == "kupluk":
        c.d.pieslice(P(HX - 300, HY - 320, HX + 300, HY + 200), 180, 360, fill=col, outline=INK, width=OL * S)
        c.rrect(200, HY - 90, 800, HY - 30, 20, darker(col))
        c.ellipse(HX, HY - 330, 45, 45, darker(col))


def draw_human(sp, v):
    """v: dict(view, expr, left, right, legs, fx)"""
    c = Canvas()
    view = v.get("view", "front")
    legs(c, v.get("legs", "stand"), None if sp["dress"] else sp["celana"], sp["sepatu"], v.get("floor", 1216))
    torso(c, sp, view)
    sleeve = sp["jaket"] or sp["dress"] or sp["baju"]
    if sp["alat"] == "peluit" and view == "front":
        c.line([(455, 735), (500, 860), (545, 735)], 6, (40, 90, 170, 255))
        if v.get("expr") != "whistle":
            c.rrect(478, 850, 528, 880, 10, (225, 225, 230, 255))
    if sp["tas"]:
        c.line([(380, 730), (620, 960)] if view == "back" else [(620, 730), (380, 960)], 14, darker(sp["tas"], 0.7))
    arm(c, -1, v.get("left", "down"), sleeve, sp["kulit"])
    right = v.get("right", sp["tangan"])
    if right != "wave":
        arm(c, 1, right, sleeve, sp["kulit"])
    if sp["tas"]:
        c.rrect(560, 930, 680, 1030, 18, sp["tas"]) if view == "back" else c.rrect(320, 930, 440, 1030, 18, sp["tas"])
    if sp["handuk"] and view == "front":
        c.poly([(560, 705), (640, 715), (625, 900), (580, 900)], sp["handuk"])
    c.shade(mask=c.im.getchannel("A").point(lambda v: 255 if v > 128 else 0), dx=45, dy=0, k=0.72, blur=10, light=0.12)
    hair_and_head(c, sp, view)
    if sp["hijab"]:
        c.shade(mask_fn=lambda d: (d.ellipse(P(HX - HR - 40, HY + 10 - HR - 45, HX + HR + 40, HY + 10 + HR + 45), fill=255),
                                   d.polygon([(x * S, y * S) for x, y in [(230, 600), (770, 600), (800, 900), (200, 900)]], fill=255)),
                dx=70, dy=60, k=0.74, blur=16, light=0.15)
    else:
        c.shade(mask_fn=lambda d: d.ellipse(P(HX - HR, HY - HR, HX + HR, HY + HR), fill=255), dx=75, dy=70, k=0.72, blur=18, light=0.15)
    if view == "front":
        yo = 30 if sp["hijab"] else 0
        face(c, v.get("expr", "neutral"), sp["kumis"], sp["kacamata"], yo=yo, detail={"kulit": sp["kulit"], "tua": sp["tua"]})
        if v.get("expr") == "whistle":
            c.rrect(470, 600, 555, 640, 12, (225, 225, 230, 255))
            c.ellipse(553, 620, 22, 26, (225, 225, 230, 255), ow=9)
            k = 0 if v.get("fx", 0) == 0 else 18
            for r in (70, 115, 160):
                c.arc(560, 620, r + k, r + k, -35, 35, 12, (255, 235, 90, 255))
    elif sp["rambut"][0] == "sanggul" and not sp["hijab"]:
        c.ellipse(HX, 225, 85, 70, sp["rambut"][1])
    hat(c, sp)
    if right == "wave":                                   # tangan melambai di depan rambut
        arm(c, 1, "wave", sleeve, sp["kulit"])
    return c


def normalize(spec):
    g = lambda k, d=None: spec.get(k, d)
    tangan = {"pinggang": "hip", "turun": "down", None: "down"}.get(g("tangan"), "down")
    return {
        "kulit": rgba(g("kulit"), "langsat", "skin"),
        "rambut": style_color(g("rambut"), "cepak", "hitam"),
        "hijab": rgba(g("hijab")),
        "topi": style_color(g("topi"), None, "biru") if g("topi") else (None, None),
        "baju": rgba(g("baju"), "putih"),
        "celana": rgba(g("celana"), (60, 62, 78)),
        "rompi": rgba(g("rompi")), "jaket": rgba(g("jaket")), "celemek": rgba(g("celemek")),
        "dress": rgba(g("dress")), "sepatu": rgba(g("sepatu"), (38, 30, 32)),
        "handuk": rgba(g("handuk")), "tas": rgba(g("tas")),
        "kumis": bool(g("kumis")), "kacamata": bool(g("kacamata")),
        "tangan": tangan, "alat": g("alat"),
        # studio (international presets): atasan = gaya baju atas, dasi = warna dasi, janggut = warna/true
        "atasan": _top_style(g("atasan")), "dasi": rgba(g("dasi")),
        "janggut": (rgba(g("janggut")) if isinstance(g("janggut"), (str, list, tuple)) else
                    (style_color(g("rambut"), "cepak", "hitam")[1] if g("janggut") else None)),
        # tokoh tua (kerutan halus): umur: tua, atau otomatis bila rambut abu/putih
        "tua": g("umur") == "tua" or (g("umur") is None and _is_grey(style_color(g("rambut"), "cepak", "hitam")[1])),
        "proporsi": g("proporsi") if g("proporsi") in ("slim", "slender", "balanced") else None,   # rig2d.PROFILES; chibi = classic
        # limb construction (rig2d.STICK): curve = one continuous Bezier ink stroke per limb built in Blender from the
        # joints (Style 01 default since 2026-11-29); stick = the drawn stroke skinned to two bones; sleeve = legacy.
        # Stick/curve limbs need a proportion profile (chibi keeps its own drawings).
        "tungkai": g("tungkai") if (g("tungkai") in ("stick", "curve") and g("proporsi") in ("slim", "slender", "balanced"))
        else "sleeve",
    }


TOPS = ("kemeja", "kaos", "hoodie", "blazer", "sweater", "scrubs")


def _top_style(v):
    if v in (None, "kemeja"):
        return None                                   # None = legacy default (shirt with collar, or jacket)
    if v not in TOPS:
        raise ValueError(f"atasan/top '{v}' tidak dikenal. Pilihan: {', '.join(TOPS)}")
    return v


def _is_grey(c):
    return c is not None and max(c[:3]) - min(c[:3]) < 25 and max(c[:3]) > 90


def human_variants(sp):
    V = {e: {"expr": e} for e in EXPR if e != "whistle"}
    V.update({"point": {"expr": "look", "right": "point"}, "pointtalk": {"expr": "talk", "right": "point"},
              "wave": {"expr": "smile", "right": "wave"}, "wavetalk": {"expr": "smiletalk", "right": "wave"},
              "back": {"view": "back"}})
    for l in "ABCD":
        V["walk" + l] = {"expr": "neutral", "legs": "walk" + l}
        V["back_walk" + l] = {"view": "back", "legs": "walk" + l}
    if sp["alat"] == "peluit":
        V["whistle"] = {"expr": "whistle", "left": "up", "fx": 0}
        V["whistle2"] = {"expr": "whistle", "left": "up", "fx": 1}
    return V


def draw_cat(color, variant):
    c = Canvas()
    fur = rgba(color, "oranye"); dark = darker(fur, 0.8)
    lg = {"walkA": [(330, 290), (420, 450), (600, 560), (680, 720)],
          "walkB": [(330, 360), (420, 400), (600, 640), (680, 650)]}[variant]
    for x0, x1 in lg:
        c.limb([(x0, 1150), (x1, 1300)], 34, fur)
    c.limb([(300, 1080), (220, 980), (200, 860), (240, 800)], 34, fur)
    c.ellipse(500, 1100, 230, 110, fur)
    for x in (420, 500, 580):
        c.line([(x, 1000), (x - 15, 1060)], 16, dark)
    c.poly([(640, 860), (665, 760), (720, 840)], fur)
    c.poly([(780, 840), (840, 760), (860, 870)], fur)
    c.ellipse(750, 940, 130, 115, fur)
    c.ellipse(800, 925, 16, 22, INK, outline=False)
    c.ellipse(690, 925, 16, 22, INK, outline=False)
    c.ellipse(745, 975, 12, 8, (230, 110, 120, 255), outline=False)
    for dy in (-12, 12):
        c.line([(790, 985 + dy), (900, 975 + dy * 2)], 5)
    return c


def variant_names(cdef):
    if cdef.get("jenis") == "kucing":
        return ["walkA", "walkB"]
    return list(human_variants(normalize(cdef.get("rupa", {}))))


def uses_rig(cdef):
    return cdef.get("jenis", "manusia") != "kucing" and cdef.get("rig", True)


def run(story, only=None, log=print):
    """Buat gambar tokoh: lapisan rig (bawaan) atau PNG semua varian (rig: false / kucing)."""
    out = story.path("chars", "x").parent
    cache_f = out / "cache.json"
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    for name, cdef in story.data.get("tokoh", {}).items():
        prop = (cdef.get("rupa") or {}).get("proporsi")
        if prop:                                   # proportion profile values are part of the drawing (classic: key unchanged)
            from .rig2d import PROFILES
            key = digest([VERSION, cdef, PROFILES.get(prop), _draw_src()])
        else:
            key = digest([VERSION, cdef])
        rig = uses_rig(cdef)
        done = (out / name / "rig.json").exists() if rig else all((out / f"{name}_{v}.png").exists() for v in variant_names(cdef))
        if cache.get(name) == key and done:
            continue
        log(f"  gambar tokoh: {name}" + (" (rig berlapis)" if rig else ""))
        if cdef.get("jenis") == "kucing":
            for v in ("walkA", "walkB"):
                draw_cat(cdef.get("warna", "oranye"), v).save(out / f"{name}_{v}.png")
        elif rig:
            from . import rig2d
            rig2d.write(normalize(cdef.get("rupa", {})), out / name)
        else:
            sp = normalize(cdef.get("rupa", {}))
            for v, opts in human_variants(sp).items():
                draw_human(sp, opts).save(out / f"{name}_{v}.png")
        cache[name] = key
    cache_f.write_text(json.dumps(cache, indent=1))
