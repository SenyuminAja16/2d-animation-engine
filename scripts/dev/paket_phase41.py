"""Rakit paket review Phase 4.1 (output/phase41/) dari SATU build: semua file dicek build_id-nya lewat manifest.
  .venv/bin/python scripts/dev/paket_phase41.py stories/benchmark_warung
Membuat 10_source_code.txt dan 11_configuration.txt; menyalin manifest. Still/video dibuat terpisah (make.py)."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from engine import manifest  # noqa: E402
from engine.common import Story  # noqa: E402

story = Story(sys.argv[1])
out = ROOT / "output" / "phase41"
out.mkdir(parents=True, exist_ok=True)
man = json.loads((story.build / "manifest.json").read_text())
bid = man["build_id"]

files = sorted(set(ROOT.glob("engine/*.py")) | set(ROOT.glob("engine/sets/*.py")) | set(ROOT.glob("engine/colab/*.py"))
               | {ROOT / "make.py"} | set(ROOT.glob("scripts/dev/*.py")) | set(ROOT.glob("tests/*.py")))
with open(out / "10_source_code.txt", "w") as f:
    f.write(f"# Source code Phase 4.1 — build {bid}\n# source_hash manifest: {man['inputs'].get('source_hash')}\n")
    f.write("# Daftar file (sha256[:12], baris):\n")
    for p in files:
        t = p.read_text()
        f.write(f"#   {p.relative_to(ROOT)}  {hashlib.sha256(t.encode()).hexdigest()[:12]}  {t.count(chr(10))}\n")
    for p in files:
        f.write(f"\n\n{'=' * 100}\n# FILE: {p.relative_to(ROOT)}\n{'=' * 100}\n")
        f.write(p.read_text())

with open(out / "11_configuration.txt", "w") as f:
    f.write(f"# Konfigurasi build {bid}\n\n## story.yaml ({story.dir.relative_to(ROOT)})\n")
    f.write((story.dir / "story.yaml").read_text())
    f.write("\n\n## manifest.inputs\n" + json.dumps(man["inputs"], indent=1))
    f.write("\n\n## render (dari manifest outputs)\n")
    seen = set()
    for o in man.get("outputs", []):
        key = json.dumps(o.get("settings"), sort_keys=True)
        if key not in seen:
            seen.add(key)
            f.write(f"- {o['kind']}: {key}\n")
(out / "00_BUILD_MANIFEST.json").write_text(json.dumps(man, indent=1))
print("paket:", out, "build", bid)
