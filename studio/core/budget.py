"""Production budget + usage ledger + repair attempt counter.

projects/<id>/studio/ledger.json  records every costed operation (tool, cost class, wall seconds, frames, location).
cache/throughput.json             measured seconds/frame per render location, shared by all projects (estimates).

Policy (project.yaml budget):
  gpu_remote_minutes  paid remote GPU minutes allowed for this project (default 0: never auto-start Colab)
  gpu_local_minutes   local Blender render minutes allowed
  max_repair_attempts automatic repair attempts per defect key (default 2)
  max_full_renders    full-episode final renders allowed
When a limit would be exceeded the tool returns BLOCKED_BUDGET and does nothing.
"""
from __future__ import annotations

import json
import time

from engine.common import ROOT

THROUGHPUT = ROOT / "cache" / "throughput.json"
# seeded from measured Phase 4.x renders (1080x1920 Eevee, 32 samples); replaced by new measurements as they come
SEED_THROUGHPUT = {"colab_G4": 0.8, "colab_A100": 2.3, "colab_L4": 5.0, "colab_T4": 37.0,
                   "local_still_100pct_32s": None, "local_still_50pct_16s": None}


class BudgetExceeded(Exception):
    pass


class Ledger:
    def __init__(self, project):
        self.pr = project
        self.f = project.state_path("ledger.json")
        self.d = json.loads(self.f.read_text()) if self.f.exists() else {"entries": [], "repairs": {}}

    def save(self):
        self.f.write_text(json.dumps(self.d, indent=1))

    def used(self, cost):
        return sum(e["seconds"] for e in self.d["entries"] if e["cost"] == cost) / 60.0

    def count(self, tool_id):
        return sum(1 for e in self.d["entries"] if e["tool"] == tool_id)

    def record(self, tool_id, cost, seconds, **extra):
        self.d["entries"].append({"tool": tool_id, "cost": cost, "seconds": round(seconds, 1),
                                  "at": time.strftime("%Y-%m-%dT%H:%M:%S"), **extra})
        self.save()

    def summary(self):
        b = self.pr.meta.get("budget", {})
        return {"gpu_local_minutes": {"used": round(self.used("gpu_local"), 2), "limit": b.get("gpu_local_minutes")},
                "gpu_remote_minutes": {"used": round(self.used("gpu_remote"), 2), "limit": b.get("gpu_remote_minutes")},
                "cpu_heavy_minutes": {"used": round(self.used("cpu_heavy"), 2), "limit": None},
                "full_renders": {"used": self.count("render.final"), "limit": b.get("max_full_renders")},
                "repair_attempts": self.d.get("repairs", {})}

    # ------------------------------------------------------------------ checks
    def check(self, cost, est_minutes=0.0, tool_id=None):
        b = self.pr.meta.get("budget", {})
        if cost in ("gpu_local", "gpu_remote"):
            lim = float(b.get(f"{cost}_minutes", 0) or 0)
            if self.used(cost) + est_minutes > lim:
                raise BudgetExceeded(f"{cost} budget: used {self.used(cost):.1f} + estimated {est_minutes:.1f} min > "
                                     f"limit {lim:.1f} min (project.yaml budget.{cost}_minutes)")
        if tool_id == "render.final" and self.count("render.final") >= int(b.get("max_full_renders", 1)):
            raise BudgetExceeded(f"max_full_renders={b.get('max_full_renders', 1)} reached")

    def repair_attempt(self, key):
        lim = int(self.pr.meta.get("budget", {}).get("max_repair_attempts", 2))
        n = self.d.setdefault("repairs", {}).get(key, 0)
        if n >= lim:
            raise BudgetExceeded(f"repair '{key}' already attempted {n}x (max_repair_attempts={lim}); "
                                 f"stop and report, or raise the limit explicitly")
        self.d["repairs"][key] = n + 1
        self.save()
        return n + 1


def throughput():
    d = dict(SEED_THROUGHPUT)
    if THROUGHPUT.exists():
        d.update(json.loads(THROUGHPUT.read_text()))
    return d


def record_throughput(key, sec_per_frame):
    d = json.loads(THROUGHPUT.read_text()) if THROUGHPUT.exists() else {}
    old = d.get(key)
    d[key] = round(sec_per_frame if old is None else 0.5 * old + 0.5 * sec_per_frame, 2)
    THROUGHPUT.parent.mkdir(parents=True, exist_ok=True)
    THROUGHPUT.write_text(json.dumps(d, indent=1))
