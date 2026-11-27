"""A/B grading global vs per-shot (Phase 4D-D3) + grain/unsharp on/off untuk satu still RAW.
  .venv/bin/python scripts/dev/ab_grading.py <story> <frame> <keluaran_dir>
Tulis: global.png, pershot.png, pershot_tanpa_grain_tajam.png + metrik.json"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import make  # noqa: E402
from engine import grade as G  # noqa: E402
from engine import plan as planner  # noqa: E402
from engine.common import Story  # noqa: E402

story = Story(sys.argv[1]); f = int(sys.argv[2]); out = Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
plan = json.loads((story.build / "plan.json").read_text())
src = story.build / "still_raw" / f"f_{f:04d}.png"
from PIL import Image  # noqa: E402
raw = Image.open(src)
res = {"frame": f, "raw": G.metrics(raw)}
glob_f = make.grade_filters(story)
shot_f = make.grade_filters(story, frame=f, plan=plan, src=src)
plain = [x for x in shot_f if not x.startswith(("noise", "unsharp"))]
for name, flt in (("global", glob_f), ("pershot", shot_f), ("pershot_tanpa_grain_tajam", plain)):
    im = G.apply(src, flt)
    im.save(out / f"{name}_f{f:04d}.png")
    res[name] = G.metrics(im)
    res[name + "_filter"] = flt
(out / f"metrik_f{f:04d}.json").write_text(json.dumps(res, indent=1))
print(json.dumps({k: v for k, v in res.items() if not k.endswith("_filter")}, indent=1))
