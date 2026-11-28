"""Build-scoped QC storage (Studio v1.1).

projects/<id>/studio/qc/<build>/
    runs/<timestamp>_<tool-set>.json   immutable record of one QC run (never overwritten)
    report.json / report.md            aggregate for the build: latest result PER TOOL across all runs, so a partial
                                       run (e.g. --levels 4) never erases level-2 evidence of the same build
    reviews.json                       perceptual reviews of this build (append-only, evidence checksummed)
    preflight.json / delivery.json     last gate evaluations
Legacy v1.0 files (qc/report_<build>.json, qc/review_<build>.json) are still read.
"""
from __future__ import annotations

import json
import time
from pathlib import Path


def qc_dir(pr, build):
    d = pr.state / "qc" / str(build)
    (d / "runs").mkdir(parents=True, exist_ok=True)
    return d


def write_run(pr, build, run):
    d = qc_dir(pr, build)
    ts = time.strftime("%Y%m%dT%H%M%S") + f"_{int(time.time() * 1000) % 1000:03d}"
    f = d / "runs" / f"{ts}.json"
    f.write_text(json.dumps(run, indent=1, ensure_ascii=False, default=str))
    return f


def runs(pr, build):
    d = pr.state / "qc" / str(build) / "runs"
    return [json.loads(p.read_text()) for p in sorted(d.glob("*.json"))] if d.exists() else []


def aggregate(pr, build):
    """latest result per tool across all runs of this build"""
    per_tool = {}
    for r in runs(pr, build):
        for t in r.get("tools", []):
            per_tool[t["tool"]] = {**t, "run_at": r.get("at")}
    return per_tool


def report_path(pr, build):
    return pr.state / "qc" / str(build) / "report.json"


def load_report(pr, build):
    f = report_path(pr, build)
    if f.exists():
        return json.loads(f.read_text())
    legacy = pr.state / "qc" / f"report_{build}.json"
    if legacy.exists():
        d = json.loads(legacy.read_text())
        d.setdefault("legacy_v1", True)
        return d
    return None


def latest_report(pr):
    """newest report of any build (v1.1 layout preferred, legacy files as fallback)"""
    qd = pr.state / "qc"
    if not qd.exists():
        return None
    cands = [p for p in qd.glob("*/report.json")] + [p for p in qd.glob("report_*.json")]
    if not cands:
        return None
    f = max(cands, key=lambda p: p.stat().st_mtime)
    d = json.loads(f.read_text())
    if "build_id" not in d or not d.get("build_id"):
        d["build_id"] = f.parent.name if f.name == "report.json" else f.stem.replace("report_", "")
    return d


def reviews(pr, build):
    out = []
    f = pr.state / "qc" / str(build) / "reviews.json"
    if f.exists():
        out += json.loads(f.read_text())
    legacy = pr.state / "qc" / f"review_{build}.json"
    if legacy.exists():
        for r in json.loads(legacy.read_text()):
            out.append({**r, "legacy_v1": True, "independent": False, "reviewer": r.get("reviewer", "developer-agent (self)")})
    return out


def add_review(pr, build, rec):
    f = qc_dir(pr, build) / "reviews.json"
    d = json.loads(f.read_text()) if f.exists() else []
    d.append(rec)
    f.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    return f


def write_gate(pr, build, kind, rec):
    f = qc_dir(pr, build) / f"{kind}.json"
    f.write_text(json.dumps(rec, indent=1, ensure_ascii=False, default=str))
    hist = qc_dir(pr, build) / f"{kind}_history.jsonl"
    with open(hist, "a") as h:
        h.write(json.dumps({"at": rec.get("at"), "verdict": rec.get("verdict"), "state": rec.get("state")}) + "\n")
    return f
