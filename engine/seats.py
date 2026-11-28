"""Jangkar tempat duduk dunia (Phase 4B-B5). Murni Python: dipakai plan.py (posisi tokoh) DAN kit.py (jangkar di
Blender), sehingga geometri dudukan hanya didefinisikan sekali.

Tiap jenis properti tempat duduk: daftar slot (x, y lokal properti), tinggi permukaan dudukan (m), arah hadap
orang yang duduk (vektor lokal; None = bebas/ikut 'hadap' tokoh), dan setengah lebar dudukan (m; untuk presentasi).
Nama jangkar: '<nama_properti>.duduk' (slot pertama) atau '<nama_properti>.duduk<k>'."""
import math

SEATS = {
    "dingklik": {"slots": [(0.0, 0.0)], "h": lambda p: float(p.get("tinggi", 0.26)), "maju": None, "lebar": 0.17},
    "bangku":   {"slots": [(0.0, -0.45), (0.0, 0.0), (0.0, 0.45)], "h": lambda p: 0.475, "maju": None, "lebar": 0.2,
                 "kotak": (0.2, 0.75)},
    "kursi":    {"slots": [(0.0, 0.0)], "h": lambda p: 0.475, "maju": (-1.0, 0.0), "lebar": 0.23},
    "sofa":     {"slots": [(-0.05, -0.55), (-0.05, 0.0), (-0.05, 0.55)], "h": lambda p: 0.5, "maju": (-1.0, 0.0), "lebar": 0.42},
    "motor":    {"slots": [(0.0, -0.25)], "h": lambda p: 0.89, "maju": (0.0, 1.0), "lebar": 0.15},
    "modern_sofa": {"slots": [(-0.06, -0.62), (-0.06, 0.0), (-0.06, 0.62)], "h": lambda p: 0.475, "maju": (-1.0, 0.0),
                    "lebar": 0.42},
}


def anchors_for(p, floor_z=0.0):
    """properti story (dict: jenis, posisi, arah, nama) -> [{name, pos(x,y,z), maju(xy dunia)|None, lebar, tipe}]"""
    kind = p.get("jenis")
    spec = SEATS.get(kind)
    if not spec:
        return []
    x, y = p["posisi"][:2]
    rot = math.radians(p.get("arah", 0))
    c, s = math.cos(rot), math.sin(rot)
    nm = p.get("nama", kind)
    h = spec["h"](p)
    out = []
    for k, (lx, ly) in enumerate(spec["slots"]):
        wx, wy = x + lx * c - ly * s, y + lx * s + ly * c
        fw = None
        if spec["maju"]:
            fx, fy = spec["maju"]
            fw = (fx * c - fy * s, fx * s + fy * c)
        rec = {"name": f"{nm}.duduk" + (str(k) if k else ""), "pos": (wx, wy, floor_z + h), "maju": fw,
               "lebar": spec["lebar"], "tipe": kind, "tinggi": h}
        if spec.get("kotak"):                       # Phase 4.2-D: setengah ukuran jejak dudukan (lokal x, y) relatif SLOT
            hx, hy = spec["kotak"]
            rec["setengah"] = (hx + abs(lx), hy + abs(ly))      # slot di ujung bangku: jejak terjauh = setengah + offset
            rec["arah"] = float(p.get("arah", 0))
        out.append(rec)
    return out


def find(props, name, floor_fn=None):
    for p in props:
        for a in anchors_for(p, floor_fn(p["posisi"][0]) if floor_fn else 0.0):
            if a["name"] == name:
                return a
    return None
