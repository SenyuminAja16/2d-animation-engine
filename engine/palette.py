"""Nama warna yang bisa dipakai di story.yaml (tanpa dependensi, dipakai juga di dalam Blender).
Named colors usable in story.yaml / production.yaml (Indonesian legacy names + English names)."""
COLORS = {"putih": (240, 240, 232), "hitam": (30, 28, 34), "abu": (110, 108, 115), "abu_muda": (190, 190, 195),
          "merah": (200, 40, 40), "merah_tua": (130, 25, 30), "biru": (40, 80, 160), "biru_tua": (30, 45, 95),
          "biru_muda": (120, 180, 230), "hijau": (60, 150, 80), "hijau_tua": (30, 90, 50), "kuning": (240, 200, 40),
          "oranye": (240, 110, 30), "coklat": (130, 85, 55), "coklat_tua": (80, 50, 35), "krem": (230, 210, 170),
          "tosca": (90, 190, 190), "ungu": (120, 70, 160), "pink": (240, 140, 170), "emas": (220, 170, 60),
          "ojol": (0, 160, 80), "navy": (25, 35, 70)}
# English names (studio production vocabulary). Same values where an Indonesian twin exists.
COLORS_EN = {"sage": (140, 160, 132), "terracotta": (192, 104, 74), "navy": (34, 46, 78), "rose": (214, 140, 150),
             "dusty_rose": (196, 150, 150), "white": COLORS["putih"], "black": COLORS["hitam"], "grey": COLORS["abu"], "gray": COLORS["abu"],
             "light_grey": COLORS["abu_muda"], "light_gray": COLORS["abu_muda"], "red": COLORS["merah"],
             "dark_red": COLORS["merah_tua"], "blue": COLORS["biru"], "dark_blue": COLORS["biru_tua"],
             "light_blue": COLORS["biru_muda"], "green": COLORS["hijau"], "dark_green": COLORS["hijau_tua"],
             "yellow": COLORS["kuning"], "orange": COLORS["oranye"], "brown": COLORS["coklat"],
             "dark_brown": COLORS["coklat_tua"], "cream": COLORS["krem"], "teal": COLORS["tosca"],
             "purple": COLORS["ungu"], "gold": COLORS["emas"],
             "beige": (214, 196, 162), "olive": (110, 112, 58), "mustard": (214, 160, 40), "burgundy": (110, 28, 44),
             "charcoal": (54, 56, 62), "denim": (58, 84, 124), "khaki": (176, 158, 110), "lavender": (176, 156, 214),
             "mint": (152, 214, 186), "coral": (240, 120, 100), "sky_blue": (130, 190, 235), "rust": (170, 80, 40),
             "forest": (40, 84, 56), "sand": (220, 198, 150), "slate": (92, 104, 120), "off_white": (236, 232, 220),
             # hair colors
             "chestnut": (110, 62, 34), "auburn": (140, 58, 36), "ginger": (196, 96, 42), "blonde": (228, 190, 112),
             "platinum": (232, 226, 206), "silver": (196, 198, 204)}
SKINS = {"terang": (236, 184, 130), "langsat": (232, 176, 120), "sawo": (222, 150, 88), "gelap": (170, 105, 60)}
# English skin-tone scale (light -> deep). Picked for readable flat shading under the character shader.
SKINS_EN = {"porcelain": (248, 218, 196), "fair": (242, 204, 172), "light": (236, 190, 150),
            "light_medium": (226, 172, 128), "medium": (210, 150, 104), "olive": (196, 148, 96),
            "tan": (190, 128, 82), "brown": (156, 98, 62), "dark_brown": (122, 74, 46), "deep": (96, 58, 38),
            "ebony": (72, 44, 30)}


def to_rgb(v, default=None, kind=None):
    """'merah' | 'red' | '#rrggbb' | [r, g, b] -> (r, g, b) 0-255, atau None.
    kind='skin' resolves skin-tone names first (so 'olive' means the skin tone, not the olive color)."""
    if v is None or v is False:
        v = default
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return tuple(int(x) for x in v[:3])
    v = str(v).strip()
    if v.startswith("#"):
        return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    table = {**COLORS_EN, **COLORS, **SKINS} if kind != "skin" else {**COLORS_EN, **COLORS, **SKINS, **SKINS_EN}
    if kind != "skin":
        table = {**SKINS_EN, **table}           # skin names usable as colors too, but color names win
    if v not in table:
        raise ValueError(f"warna/color '{v}' tidak dikenal. Pilihan: {', '.join(sorted(table))}, atau #rrggbb")
    return table[v]
