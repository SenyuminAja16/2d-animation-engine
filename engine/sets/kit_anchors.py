"""Titik interaksi (anchor) dunia yang didaftarkan aset, dipakai rig untuk menargetkan tangan/benda.

Jenis: wajan (pusat permukaan masakan, r = jari-jari area aduk), meja (permukaan), kursi (dudukan),
serah (titik serah-terima di atas meja/etalase), piring (titik taruh piring)."""
import math

ANCHORS = []


def add(kind, name, pos, **extra):
    ANCHORS.append({"kind": kind, "name": name, "pos": tuple(pos), **extra})


def nearest(kind, xy, max_d=4.0):
    best, bd = None, max_d
    for a in ANCHORS:
        if a["kind"] != kind:
            continue
        d = math.hypot(a["pos"][0] - xy[0], a["pos"][1] - xy[1])
        if d < bd:
            best, bd = a, d
    return best


def get(name):
    return next((a for a in ANCHORS if a["name"] == name), None)
