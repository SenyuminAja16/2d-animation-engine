"""Phase 4.2-C: QA kedip cahaya temporal dari video (mp4) atau folder frame (f_XXXX.png).
pakai: python scripts/dev/qa_kedip.py <video.mp4|folder_frames> <plan.json> <out.json> [a b]"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import qa_rules as Q  # noqa: E402


def lumas_video(p, w=270, h=480):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w)
    return {i + 1: float(x.mean()) for i, x in enumerate(a)}


def lumas_dir(d):
    from PIL import Image
    return {int(p.stem[2:6]): float(np.asarray(Image.open(p).convert("L").resize((270, 480))).mean())
            for p in sorted(Path(d).glob("f_*.png"))}


def main():
    src, plan, out = Path(sys.argv[1]), json.load(open(sys.argv[2])), Path(sys.argv[3])
    m = lumas_video(src) if src.suffix == ".mp4" else lumas_dir(src)
    fade = None
    if src.suffix == ".mp4" and m:                       # make.py: fade-in 0,5 s & fade-out 0,9 s (30 fps) -> bukan kedip
        last = max(m)
        fade = [(1, 16), (last - 28, last)]
        m = {k: v for k, v in m.items() if 16 < k < last - 28}
    if len(sys.argv) > 5:
        a, b = int(sys.argv[4]), int(sys.argv[5]); m = {k: v for k, v in m.items() if a <= k <= b}
    cuts = [s["f0"] for s in plan["shots"]]
    per_shot = {}
    for s in plan["shots"]:
        sub = {k: v for k, v in m.items() if s["f0"] <= k <= s["f1"]}
        if len(sub) >= 3:
            per_shot[str(s["n"])] = dict(Q.temporal_flicker(sub, cuts), kamera=s["kamera"], rentang=[s["f0"], s["f1"]])
    tot = Q.temporal_flicker(m, cuts)
    rep = {"sumber": str(src), "status": tot["status"], "total": tot, "per_shot": per_shot,
           "dikecualikan_fade": fade}
    out.write_text(json.dumps(rep, indent=1))
    print(json.dumps({"status": tot["status"], "maks": tot.get("maks"), "frame_maks": tot.get("frame_maks"),
                      "shot_bermasalah": {k: (v["status"], v.get("maks")) for k, v in per_shot.items() if v["status"] not in ("PASS", "NOT_TESTED")}}))


if __name__ == "__main__":
    main()
