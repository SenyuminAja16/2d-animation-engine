"""Gambar tokoh 2D (PNG transparan) gaya kartun kepala bulat.
Setiap tokoh punya beberapa varian ekspresi/pose -> build/chars/<nama>_<varian>.png
Digambar 3x lebih besar lalu diperkecil supaya garisnya halus (anti-alias).
"""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "chars"
W, H, S = 1000, 1400, 3          # kanvas dasar & faktor supersampling
INK = (38, 30, 32, 255)          # warna garis
OL = 14                          # tebal garis luar

def P(*v):                       # skala koordinat
    return [int(x * S) for x in v]

class Canvas:
    def __init__(self):
        self.im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def ellipse(self, cx, cy, rx, ry, fill, outline=True, ow=OL):
        self.d.ellipse(P(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill,
                       outline=INK if outline else None, width=int(ow * S) if outline else 0)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=True):
        self.d.rounded_rectangle(P(x0, y0, x1, y1), radius=r * S, fill=fill,
                                 outline=INK if outline else None, width=OL * S if outline else 0)

    def poly(self, pts, fill, outline=True):
        pts = [(x * S, y * S) for x, y in pts]
        self.d.polygon(pts, fill=fill)
        if outline:
            self.d.line(pts + [pts[0]], fill=INK, width=OL * S, joint="curve")

    def limb(self, pts, w, fill, outline=True):
        """garis tebal bersambung dengan ujung bulat (lengan/kaki)"""
        for pass_, col, ww in ((0, INK, w + 2 * OL), (1, fill, w)):
            if pass_ == 0 and not outline:
                continue
            self.d.line([(x * S, y * S) for x, y in pts], fill=col, width=int(ww * S), joint="curve")
            for x, y in (pts[0], pts[-1]):
                r = ww / 2
                self.d.ellipse(P(x - r, y - r, x + r, y + r), fill=col)

    def line(self, pts, w, col=INK):
        self.d.line([(x * S, y * S) for x, y in pts], fill=col, width=int(w * S), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse(P(x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=col)

    def arc(self, cx, cy, rx, ry, a0, a1, w, col=INK):
        self.d.arc(P(cx - rx, cy - ry, cx + rx, cy + ry), a0, a1, fill=col, width=int(w * S))

    def save(self, path):
        self.im.resize((W, H), Image.LANCZOS).save(path)


# ---------------------------------------------------------------- bagian tubuh
HX, HY, HR = 500, 430, 290       # pusat & jari-jari kepala

def head_layer(c, skin, hair, hair_col, front=True):
    # telinga
    for sx in (-1, 1):
        c.ellipse(HX + sx * 280, 455, 48, 55, skin)
        if front:
            c.arc(HX + sx * 280, 455, 22, 26, 200 if sx < 0 else -20, 340 if sx < 0 else 160, 7)
    c.ellipse(HX, HY, HR, HR, skin)
    # rambut: digambar di layer terpisah lalu dipotong oleh bentuk kepala
    hl = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    if hair == "buzz":            # cepak (bapak-bapak)
        hd.ellipse(P(HX - 330, HY - 420, HX + 330, HY - 85), fill=hair_col)
    elif hair == "fringe":        # anak muda, poni
        hd.ellipse(P(HX - 330, HY - 430, HX + 330, HY - 40), fill=hair_col)
        hd.polygon([(x * S, y * S) for x, y in [(240, 330), (330, 300), (300, 380), (420, 320), (400, 400), (520, 320), (540, 390), (640, 310), (650, 380), (760, 330), (780, 250), (230, 250)]], fill=hair_col)
    elif hair == "back":          # dilihat dari belakang: hampir seluruh kepala rambut
        hd.ellipse(P(HX - 330, HY - 360, HX + 330, HY + 230), fill=hair_col)
    mask = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(mask).ellipse(P(HX - HR + OL / 2, HY - HR + OL / 2, HX + HR - OL / 2, HY + HR - OL / 2), fill=255)
    clipped = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
    clipped.paste(hl, (0, 0), Image.composite(hl, Image.new("RGBA", c.im.size), mask).split()[3])
    c.im.alpha_composite(clipped)
    c.d = ImageDraw.Draw(c.im)
    c.ellipse(HX, HY, HR, HR, None)  # garis kepala di atas rambut


def face(c, eyes="open", mouth="flat", brows="calm", mustache=False, blush=True, look=0):
    ex = (400 + look, 600 + look)
    if blush:
        for x in (330, 670):
            c.ellipse(x, 545, 52, 30, (236, 120, 110, 150), outline=False)
    for x in ex:
        if eyes == "open":
            c.ellipse(x, 455, 30, 40, INK, outline=False)
            c.ellipse(x + 10, 440, 10, 11, (255, 255, 255, 255), outline=False)
        elif eyes == "closed":       # kedip / tidur
            c.line([(x - 30, 460), (x + 30, 460)], 10)
        elif eyes == "happy":        # mata senyum ^ ^
            c.arc(x, 478, 34, 34, 200, 340, 11)
        elif eyes == "squint":       # meniup kuat
            c.line([(x - 30, 445), (x + 28, 462), (x - 30, 478)], 10)
    if brows == "calm":
        for x in ex:
            c.line([(x - 32, 380), (x + 32, 376)], 13)
    elif brows == "raised":
        for x in ex:
            c.arc(x, 385, 36, 22, 200, 340, 13)
    elif brows == "soft":
        c.line([(ex[0] - 34, 384), (ex[0] + 30, 374)], 13)
        c.line([(ex[1] - 30, 374), (ex[1] + 34, 384)], 13)
    if mustache:
        c.poly([(445, 575), (500, 562), (555, 575), (545, 592), (500, 584), (455, 592)], INK, outline=False)
    my = 612 if mustache else 595
    if mouth == "flat":
        c.line([(470, my), (530, my + 2)], 10)
    elif mouth == "smile":
        c.arc(500, my - 25, 50, 32, 25, 155, 11)
    elif mouth == "open":
        c.ellipse(500, my + 5, 26, 30, (120, 40, 45, 255), ow=9)
    elif mouth == "whistle":
        c.ellipse(500, my, 16, 16, (120, 40, 45, 255), ow=8)
    elif mouth == "opensmile":       # senyum sambil bicara
        c.d.pieslice(P(455, my - 22, 545, my + 48), 0, 180, fill=(120, 40, 45, 255), outline=INK, width=9 * S)
        c.d.pieslice(P(478, my + 18, 522, my + 44), 0, 180, fill=(230, 110, 110, 255))


def body(c, shirt, legs="stand", pants=(60, 62, 78, 255), shoes=INK, dress=None):
    lx = {"stand": ((440, 440), (560, 560)), "walkA": ((470, 410), (530, 590)), "walkB": ((470, 470), (530, 530)),
          "walkC": ((470, 590), (530, 410)), "walkD": ((470, 470), (530, 530))}[legs]
    lift = {"stand": (0, 0), "walkA": (0, 0), "walkB": (30, 0), "walkC": (0, 0), "walkD": (0, 30)}[legs]
    for (x0, x1), up in zip(lx, lift):
        c.limb([(x0, 1040), (x1, 1300 - up)], 30, INK, outline=False)
        c.ellipse(x1 + (12 if x1 >= 500 else -12), 1312 - up, 42, 24, shoes, ow=8)
    if dress:
        c.poly([(355, 730), (645, 730), (690, 1120), (310, 1120)], dress)
    else:
        c.rrect(370, 1000, 630, 1080, 30, pants)
        c.rrect(345, 700, 655, 1050, 70, shirt)


def arm(c, side, pose, sleeve, skin):
    """side -1 = kiri layar, 1 = kanan layar"""
    sx = HX + side * 140
    if pose == "down":
        pts = [(sx, 760), (sx + side * 40, 900), (sx + side * 30, 990)]
    elif pose == "point":          # menunjuk jauh ke kanan-atas
        pts = [(sx, 760), (sx + side * 150, 700), (sx + side * 300, 620)]
    elif pose == "hip":
        pts = [(sx, 760), (sx + side * 95, 860), (sx + side * 30, 950)]
    elif pose == "up":             # tangan memegang peluit di mulut
        pts = [(sx, 760), (sx + side * 70, 760), (sx - side * 70, 640)]
    c.limb(pts, 44, sleeve)
    hx, hy = pts[-1]
    if pose == "point":
        c.limb([(hx, hy), (hx + side * 70, hy - 35)], 18, skin)
    c.ellipse(hx, hy, 30, 30, skin, ow=10)


# ---------------------------------------------------------------- tokoh
SKIN = (222, 150, 88, 255)
SKIN2 = (232, 176, 120, 255)

def udin(variant):
    """Pak Udin, tukang parkir: rompi oranye, peluit."""
    c = Canvas()
    expr = {
        "neutral": dict(eyes="open", mouth="flat", brows="calm"),
        "blink":   dict(eyes="closed", mouth="flat", brows="calm"),
        "whistle": dict(eyes="squint", mouth="whistle", brows="soft"),
        "point":   dict(eyes="open", mouth="flat", brows="calm", look=25),
        "smile":   dict(eyes="happy", mouth="smile", brows="soft"),
        "talk":    dict(eyes="happy", mouth="opensmile", brows="soft"),
        "whistle2": dict(eyes="squint", mouth="whistle", brows="soft"),
        "look":    dict(eyes="open", mouth="flat", brows="soft", look=35),
    }[variant]
    left = "up" if variant.startswith("whistle") else "down"
    right = "point" if variant == "point" else "down"
    shirt = (236, 236, 228, 255)
    body(c, shirt)
    # rompi oranye + strip reflektif
    c.poly([(352, 720), (450, 720), (500, 830), (550, 720), (648, 720), (652, 1040), (348, 1040)], (240, 110, 30, 255))
    for y in (880, 960):
        c.d.rectangle(P(352, y, 648, y + 26), fill=(205, 212, 220, 255))
    c.d.rectangle(P(352, 880, 360, 986), fill=INK)
    # tali peluit
    c.line([(455, 735), (500, 860), (545, 735)], 6, (40, 90, 170, 255))
    if not variant.startswith("whistle"):
        c.rrect(478, 850, 528, 880, 10, (225, 225, 230, 255))
    arm(c, -1, left, shirt, SKIN)
    arm(c, 1, right, shirt, SKIN)
    head_layer(c, SKIN, "buzz", (95, 92, 98, 255))
    face(c, mustache=True, **expr)
    if variant.startswith("whistle"):
        c.rrect(470, 600, 555, 640, 12, (225, 225, 230, 255))
        c.ellipse(553, 620, 22, 26, (225, 225, 230, 255), ow=9)
        # garis bunyi ala komik, bergetar antara 2 varian
        k = 0 if variant == "whistle" else 18
        for i, (r, a) in enumerate(((70, 0), (115, 0), (160, 0))):
            c.arc(560, 620, r + k, r + k, -35, 35, 12, (255, 235, 90, 255))
    # topi biru
    c.poly([(250, 300), (330, 175), (500, 140), (670, 175), (750, 300)], (40, 80, 150, 255))
    c.rrect(210, 280, 790, 320, 18, (30, 62, 120, 255))
    return c


def kopi(variant):
    """Mas penjual kopi: kaos putih, celemek cokelat, handuk di bahu."""
    c = Canvas()
    expr = {"neutral": dict(eyes="open", mouth="flat", brows="calm"),
            "blink": dict(eyes="closed", mouth="flat", brows="calm"),
            "ask": dict(eyes="open", mouth="open", brows="raised"),
            "askc": dict(eyes="open", mouth="flat", brows="raised")}[variant]
    shirt = (250, 250, 245, 255)
    body(c, shirt, pants=(40, 45, 55, 255))
    c.poly([(400, 800), (600, 800), (630, 1060), (370, 1060)], (130, 85, 55, 255))
    arm(c, -1, "down", shirt, SKIN2)
    arm(c, 1, "hip", shirt, SKIN2)
    c.poly([(560, 705), (640, 715), (625, 900), (580, 900)], (70, 150, 100, 255))  # handuk
    head_layer(c, SKIN2, "fringe", (30, 28, 34, 255))
    face(c, **expr)
    return c


def perawat(variant):
    """Perawat dilihat dari belakang, berjalan menjauh (walkA / walkB)."""
    c = Canvas()
    body(c, None, legs=variant, dress=(150, 205, 210, 255), shoes=(240, 240, 240, 255))
    arm(c, -1, "down", (150, 205, 210, 255), SKIN2)
    arm(c, 1, "down", (150, 205, 210, 255), SKIN2)
    # tas selempang
    c.line([(380, 730), (620, 960)], 14, (90, 60, 50, 255))
    c.rrect(560, 930, 680, 1030, 18, (110, 75, 60, 255))
    head_layer(c, SKIN2, "back", (30, 26, 30, 255), front=False)
    c.ellipse(500, 225, 85, 70, (30, 26, 30, 255))           # sanggul
    return c


def kucing(variant):
    """Kucing oren dilihat dari samping, berjalan ke kanan (walkA / walkB)."""
    c = Canvas()
    fur, dark = (240, 150, 50, 255), (200, 105, 30, 255)
    legs = {"walkA": [(330, 290), (420, 450), (600, 560), (680, 720)],
            "walkB": [(330, 360), (420, 400), (600, 640), (680, 650)]}[variant]
    for x0, x1 in legs:
        c.limb([(x0, 1150), (x1, 1300)], 34, fur)
    c.limb([(300, 1080), (220, 980), (200, 860), (240, 800)], 34, fur)          # ekor
    c.ellipse(500, 1100, 230, 110, fur)                                        # badan
    for x in (420, 500, 580):
        c.line([(x, 1000), (x - 15, 1060)], 16, dark)
    c.poly([(640, 860), (665, 760), (720, 840)], fur)                          # telinga
    c.poly([(780, 840), (840, 760), (860, 870)], fur)
    c.ellipse(750, 940, 130, 115, fur)                                         # kepala
    c.ellipse(800, 925, 16, 22, INK, outline=False)
    c.ellipse(690, 925, 16, 22, INK, outline=False)
    c.ellipse(745, 975, 12, 8, (230, 110, 120, 255), outline=False)
    for dy in (-12, 12):
        c.line([(790, 985 + dy), (900, 975 + dy * 2)], 5)
    return c


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = {udin: ["neutral", "blink", "whistle", "whistle2", "point", "smile", "talk", "look"],
            kopi: ["neutral", "blink", "ask", "askc"],
            perawat: ["walkA", "walkB", "walkC", "walkD"],
            kucing: ["walkA", "walkB"]}
    for fn, variants in jobs.items():
        for v in variants:
            fn(v).save(OUT / f"{fn.__name__}_{v}.png")
            print("ok", fn.__name__, v)
