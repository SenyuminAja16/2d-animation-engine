"""Ringkasan genggam per benda per shot dari interaksi.json (orientasi, residual, skala).
  python3 scripts/dev/ringkas_genggam.py stories/<cerita>"""
import json
import sys
from collections import defaultdict
from pathlib import Path

b = Path(sys.argv[1]) / "build"
d = json.loads((b / "interaksi.json").read_text())
plan = json.loads((b / "plan.json").read_text())


def shot(f):
    for s in plan["shots"]:
        if s["f0"] <= f < s["f1"]:
            return s["n"]


for nm, rows in d["per_frame"].items():
    agg = defaultdict(list)
    for r in rows:
        if r[4] in ("hand", "carry", "place"):
            agg[shot(r[0])].append(r)
    pr = d["props"][nm]
    print(nm, "tol", pr.get("toleransi_orientasi_derajat"), "skala", pr["skala_presentasi_min_max"],
          "geser", pr.get("geser_blocking_presentasi_maks_m"), "res_px_maks", pr["residual_genggam_px_maks"])
    for k, v in sorted(agg.items(), key=lambda x: x[0] or 0):
        o = sorted(x[5] for x in v)
        print(f"   shot {k}: n={len(v)} ori med {o[len(o)//2]:.1f} p95 {o[int(.95*(len(o)-1))]:.1f} maks {o[-1]:.1f}"
              f" | res_px maks {max(x[2] for x in v):.1f} | k min {min(x[3] for x in v):.3f}")
print("ik_miss", len(d["ik_miss"]), "serah", d.get("serah_terima"))
