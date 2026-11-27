"""Jalankan semua regresi (tanpa Blender) dan tulis hasil JSON.
  .venv/bin/python tests/run_regression.py <keluaran.json> [plan_phase3_lama.json]
Isi: hasil tiap test (PASS/FAIL/ERROR/SKIP), tabel dialog benchmark (sesudah) dan perbandingan dengan plan Phase 3."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class _R(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rows = []

    def addSuccess(self, t):
        super().addSuccess(t); self.rows.append((t.id(), "PASS", ""))

    def addFailure(self, t, err):
        super().addFailure(t, err); self.rows.append((t.id(), "FAIL", self._exc_info_to_string(err, t)[-800:]))

    def addError(self, t, err):
        super().addError(t, err); self.rows.append((t.id(), "ERROR", self._exc_info_to_string(err, t)[-800:]))

    def addSkip(self, t, why):
        super().addSkip(t, why); self.rows.append((t.id(), "NOT_TESTED", why))


def talk_cover(plan):
    """per dialog: jumlah event mulut terbuka di plan (untuk plan lama dihitung dari events)"""
    out = []
    names = {"smiletalk", "talk", "surprisedtalk", "sadtalk", "angrytalk", "pointtalk", "wavetalk"}
    for c in plan["characters"]:
        ev = c["events"]
        out.append({"tokoh": c["name"], "event_bicara": [[f, v] for f, v in ev if v in names]})
    return out


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "regresi.json"
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    t0 = time.time()
    res = unittest.TextTestRunner(resultclass=_R, verbosity=0).run(suite)
    from engine import plan as planner
    from engine.common import Story
    bench = ROOT / "stories" / "benchmark_warung"
    p = planner.build_plan(Story(bench))
    doc = {"dibuat": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "durasi_dtk": round(time.time() - t0, 2),
           "ringkas": {"total": res.testsRun, "pass": sum(1 for r in res.rows if r[1] == "PASS"),
                       "fail": len(res.failures), "error": len(res.errors), "not_tested": len(res.skipped)},
           "tests": [{"id": i, "status": s, "detail": d} for i, s, d in res.rows],
           "dialog_benchmark_sesudah": [{k: v for k, v in d.items() if k != "kata"} | {"kata": d["kata"]} for d in p["dialogue"]]}
    if len(sys.argv) > 2 and Path(sys.argv[2]).exists():
        old = json.loads(Path(sys.argv[2]).read_text())
        cov_old = {c["tokoh"]: c["event_bicara"] for c in talk_cover(old)}
        cmp = []
        for d in p["dialogue"]:
            n_old = sum(1 for f, v in cov_old.get(d["tokoh"], []) if d["f0"] <= f <= d["f1"] and v == d["buka"])
            cmp.append({"tokoh": d["tokoh"], "baris": d["baris"], "rentang_frame": [d["f0"], d["f1"]], "varian_buka": d["buka"],
                        "event_buka_phase3": n_old, "event_buka_phase4": d["n_event_buka"],
                        "status": "PASS" if d["n_event_buka"] > 0 else "FAIL"})
        doc["perbandingan_phase3_vs_phase4"] = cmp
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    print(json.dumps(doc["ringkas"]), "->", out)
    for r in doc.get("perbandingan_phase3_vs_phase4", []):
        print(" ", r)
    sys.exit(0 if res.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
