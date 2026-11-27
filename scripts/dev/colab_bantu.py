"""Sesi Colab tambahan untuk mempercepat render video: merender frame dari BELAKANG (mundur) ke folder frame
yang sama, sementara `make.py --colab` maju dari depan. Tiap potongan melewati frame yang sudah ada.

    COLAB_SESSION=anim2d_b .venv/bin/python scripts/dev/colab_bantu.py stories/benchmark_warung
Sesi tambahan otomatis dihentikan setelah selesai."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.argv = sys.argv[:2]
import make  # noqa: E402
from engine.colab import remote  # noqa: E402

story = ROOT / sys.argv[1]
plan = json.loads((story / "build" / "plan.json").read_text())
frames = story / "build" / "frames_penuh"
want = list(range(plan["end"], 0, -1))                       # mundur dari frame terakhir
try:
    remote.render(story / "build" / "scene.blend", frames, want, 100, 32, make.blender(), make.GPU_ENV,
                  prefix="f_", log=lambda m: print(m, flush=True))
finally:
    remote.stop(lambda m: print(m, flush=True))
print("@@BANTU_SELESAI@@", flush=True)
