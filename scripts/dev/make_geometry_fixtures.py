"""Cut compact regression fixtures (tests/fixtures/geometry/*.json.gz) from full preflight runs that kept their
samples (PREFLIGHT_KEEP_SAMPLES=1). Each fixture = the frame windows around KNOWN historical defects (or a known-good
window) with the run's ctx, so tests replay engine.qa_rules.geometry_findings without Blender.
Usage: .venv/bin/python scripts/dev/make_geometry_fixtures.py [regression_dir]"""
import gzip
import json
import sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "output/curved/regression")
OUT = Path("tests/fixtures/geometry")
CUTS = {   # fixture: (source run, {character: (f_a, f_b)}, note)
    "stick_slim_jointflip": ("stick_9e429a4_slim_check.json", {"sam": (150, 170), "priya": (484, 500)},
                             "9e429a4 stick: grip-IK elbow branch flip Sam f161, Priya hyperflex f490-497, slim proportions"),
    "old_engine_sitstand": ("old_engine_motion_check.json", {"omar": (200, 265), "sam": (1, 40)},
                            "pre-curve engine: drawing->rig swap pop f214, walk sprite pops, step clear, seat contact"),
    "curve_knee_pop": ("curve_motion_check.json", {"omar": (222, 240)},
                       "first curve build: knee unwinds ~27 deg in one frame at f232 (fixed by SIT_UNLOCK)"),
    "curve_good_idle": ("curve_motion_check_fix2.json", {"sam": (90, 140)},
                        "known-good: curve limbs, standing/gesturing Sam, no geometric defect"),
}
OUT.mkdir(parents=True, exist_ok=True)
for name, (src, wins, note) in CUTS.items():
    d = json.loads((SRC / src).read_text())
    samples = {c: [r for r in d["samples"][c] if a <= r["f"] <= b] for c, (a, b) in wins.items()}
    ctx = dict(d["ctx"])
    ctx["characters"] = {c: v for c, v in ctx["characters"].items() if c in wins}
    fx = {"source": src, "windows": wins, "note": note, "ctx": ctx, "samples": samples}
    p = OUT / f"{name}.json.gz"
    with gzip.open(p, "wt") as fh:
        json.dump(fx, fh, separators=(",", ":"))
    print(name, p.stat().st_size // 1024, "KiB")
