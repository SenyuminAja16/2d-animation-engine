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
# directional / camera-aware turn fixtures (2026-11-29): real defective frames of intermediate engine builds while the
# directional system was developed (output/turn_fix/regression), plus the accepted build as the known-good reference
DIR_CUTS = {
    "dir_sprite_pop_sam": ("dir_P4-06e3e4f2b2_pf2.json", {"sam": (70, 90)},
                           "hysteresis let the drawing skip y75 (q -> y50, Sam f78) + eye-size jump"),
    "dir_flip_off_front_omar": ("dir_P4-06e3e4f2b2_pf2.json", {"omar": (138, 152)},
                                "mirror sign flipped between front and y25 (asymmetric drawing): turn pop + hands jump f146"),
    "dir_seated_mode_omar": ("dir_P4-e53d91534e_pf3.json", {"omar": (138, 152)},
                             "seated legs switched front <-> side solve at yaw 0.5: knee branch flip / leg pop f146"),
    "dir_channel_dedupe_omar": ("dir_P4-667bc9928a_pf4.json", {"omar": (76, 88)},
                                "arm key on a mirror-flip frame deduplicated: channel stepped to a gesture 70 frames "
                                "early, hand jumps 0.30 m (Omar f82)"),
    "dir_walk_flip_omar": ("dir_P4-9017a77194_pf7.json", {"omar": (234, 246)},
                           "walk phase per canvas leg: mirror flip mid-walk trades arm swing between the arms (f240)"),
    "dir_good": ("dir_P4-e05f8c2463_pf8.json", {"sam": (66, 96), "omar": (76, 88)},
                 "accepted directional build: turn q -> front through y75/y50/y25, settle step, flips on the front drawing"),
    "dir_good_omar_turns": ("dir_P4-e05f8c2463_pf8.json", {"omar": (136, 154)},
                            "accepted directional build: seated front -> 3/4 turn through the directional drawings"),
}
OUT.mkdir(parents=True, exist_ok=True)
DIR_SRC = Path("output/turn_fix/regression")
for name, (src, wins, note) in DIR_CUTS.items():
    if not (DIR_SRC / src).exists():
        continue
    d = json.loads((DIR_SRC / src).read_text())
    samples = {c: [r for r in d["samples"][c] if a <= r["f"] <= b] for c, (a, b) in wins.items()}
    ctx = dict(d["ctx"])
    ctx["characters"] = {c: v for c, v in ctx["characters"].items() if c in wins}
    with gzip.open(OUT / f"{name}.json.gz", "wt") as fh:
        json.dump({"source": src, "windows": wins, "note": note, "ctx": ctx, "samples": samples}, fh, separators=(",", ":"))
    print(name, (OUT / f"{name}.json.gz").stat().st_size // 1024, "KiB")
for name, (src, wins, note) in CUTS.items():
    if not (SRC / src).exists():
        continue
    d = json.loads((SRC / src).read_text())
    samples = {c: [r for r in d["samples"][c] if a <= r["f"] <= b] for c, (a, b) in wins.items()}
    ctx = dict(d["ctx"])
    ctx["characters"] = {c: v for c, v in ctx["characters"].items() if c in wins}
    fx = {"source": src, "windows": wins, "note": note, "ctx": ctx, "samples": samples}
    p = OUT / f"{name}.json.gz"
    with gzip.open(p, "wt") as fh:
        json.dump(fx, fh, separators=(",", ":"))
    print(name, p.stat().st_size // 1024, "KiB")
