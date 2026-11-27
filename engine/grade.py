"""Grading per shot (Phase 4D-D3): look sinematik global + koreksi per shot.

Urutan penggabungan (belakang menang):  warna (story, global)  <  koreksi otomatis shot  <  shot.warna (story, manual)

Koreksi otomatis memakai metrik luminans yang SAMA di semua tempat (still, video, laporan):
  hitam  = porsi piksel dengan luma Rec.709 < 0.03   (black crush)
  gelap  = porsi luma < 0.08
  terbakar = porsi luma > 0.97                        (highlight clipping)
Aturan: grading boleh menambah 'hitam' paling banyak MAX_CRUSH_ADD dibanding RAW (suasana malam tetap gelap,
tetapi grading tidak boleh menelan detail yang sudah ada di RAW). Bila lebih, vinyet & kontras dikurangi dan titik
hitam diangkat bertahap (maks 4 iterasi). Metrik subjek dihitung juga pada kotak subjek (bila diberikan)."""
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

MAX_CRUSH_ADD = 0.02
LUMA = np.array([0.2126, 0.7152, 0.0722])


def metrics(img, box=None):
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255
    if box:
        x0, y0, x1, y1 = (int(v) for v in box)
        a = a[max(0, y0):y1, max(0, x0):x1]
    y = a @ LUMA
    if y.size == 0:
        return None
    return {"hitam": round(float((y < 0.03).mean()), 4), "gelap": round(float((y < 0.08).mean()), 4),
            "terbakar": round(float((y > 0.97).mean()), 5), "median": round(float(np.median(y)), 4),
            "p95": round(float(np.percentile(y, 95)), 4)}


def apply(src, filters):
    """grading ffmpeg satu gambar -> PIL.Image"""
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "g.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", ",".join(filters), "-frames:v", "1",
                        "-update", "1", str(out)], check=True)
        return Image.open(out).copy()


def auto_correct(src, filters_fn, base_override=None, box=None):
    """-> (override, laporan). filters_fn(override) -> daftar filter ffmpeg"""
    raw = metrics(Image.open(src))
    ov = dict(base_override or {})
    steps = []
    for it in range(5):
        g = metrics(apply(src, filters_fn(ov)))
        steps.append({"override": dict(ov), "graded": g})
        if g["hitam"] - raw["hitam"] <= MAX_CRUSH_ADD or it == 4:
            break
        # kurangi penyebab crush: vinyet (sudut) -> kontras -> angkat titik hitam
        ov["vinyet"] = round(float(ov.get("vinyet", 0.3)) * 0.6, 3)
        ov["kontras"] = round(max(1.0, float(ov.get("kontras", 1.05)) - 0.02), 3)
        ov["angkat_hitam"] = round(float(ov.get("angkat_hitam", 0.025)) + 0.012, 3)
    rep = {"raw": raw, "langkah": steps, "akhir": steps[-1]["graded"], "override": ov,
           "lolos": steps[-1]["graded"]["hitam"] - raw["hitam"] <= MAX_CRUSH_ADD}
    if box:
        rep["subjek_raw"] = metrics(Image.open(src), box)
    return ov, rep


class ShotGrades:
    """cache koreksi per shot di build/grade_auto.json (kunci: build ID + nomor shot)"""

    def __init__(self, story, build_id):
        self.f = story.build / "grade_auto.json"
        self.bid = build_id
        d = json.loads(self.f.read_text()) if self.f.exists() else {}
        self.d = d if d.get("build_id") == build_id else {"build_id": build_id, "shots": {}}

    def get(self, n):
        return (self.d["shots"].get(str(n)) or {}).get("override")

    def put(self, n, ov, rep, src):
        self.d["shots"][str(n)] = {"override": ov, "laporan": rep, "sumber": str(src)}
        self.f.write_text(json.dumps(self.d, indent=1))
