"""Nama warna yang bisa dipakai di story.yaml (tanpa dependensi, dipakai juga di dalam Blender)."""
COLORS = {"putih": (240, 240, 232), "hitam": (30, 28, 34), "abu": (110, 108, 115), "abu_muda": (190, 190, 195),
          "merah": (200, 40, 40), "merah_tua": (130, 25, 30), "biru": (40, 80, 160), "biru_tua": (30, 45, 95),
          "biru_muda": (120, 180, 230), "hijau": (60, 150, 80), "hijau_tua": (30, 90, 50), "kuning": (240, 200, 40),
          "oranye": (240, 110, 30), "coklat": (130, 85, 55), "coklat_tua": (80, 50, 35), "krem": (230, 210, 170),
          "tosca": (90, 190, 190), "ungu": (120, 70, 160), "pink": (240, 140, 170), "emas": (220, 170, 60),
          "ojol": (0, 160, 80), "navy": (25, 35, 70)}
SKINS = {"terang": (236, 184, 130), "langsat": (232, 176, 120), "sawo": (222, 150, 88), "gelap": (170, 105, 60)}


def to_rgb(v, default=None):
    """'merah' | '#rrggbb' | [r, g, b] -> (r, g, b) 0-255, atau None"""
    if v is None or v is False:
        v = default
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return tuple(int(x) for x in v[:3])
    v = str(v).strip()
    if v.startswith("#"):
        return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
    table = {**COLORS, **SKINS}
    if v not in table:
        raise ValueError(f"warna '{v}' tidak dikenal. Pilihan: {', '.join(sorted(table))}, atau #rrggbb")
    return table[v]
