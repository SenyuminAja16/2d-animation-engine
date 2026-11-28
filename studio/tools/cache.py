"""cache.* tools: dependency-proven frame reuse.

A rendered frame is reused for a NEW build only when its scene fingerprint (studio/backends/bl_fingerprint.py: static
scene hash + evaluated per-frame state) is identical to the fingerprint of a frame of the new build, its PNG still
matches the checksum in its provenance chunk, and it was rendered with the same render settings the new build uses.
Frames may move (timing shifts): matching is by fingerprint, not by frame number. Every reused frame gets a new chunk
record (peristiwa: reuse_fingerprint) naming the source build/frame/chunk, so qc.provenance stays truthful.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time

from engine.common import ROOT

from ..core.budget import Ledger
from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, build_id, plan_of, proj, rel, result

KEYS = ("engine", "resolution", "samples", "alpha_tokoh", "glare")


def fp_dir(pr):
    d = pr.dir / "build" / "fingerprints"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fingerprints(pr, bid=None, compute=True):
    bid = bid or build_id(pr)
    f = fp_dir(pr) / f"{bid}.json"
    if f.exists():
        return json.loads(f.read_text())
    if not compute:
        return None
    import make as M
    plan = plan_of(pr)
    blend = pr.dir / "build" / "scene.blend"
    t0 = time.time()
    r = subprocess.run([M.blender(), "-b", str(blend), "-P", str(ROOT / "studio/backends/bl_fingerprint.py"), "--",
                        str(f), "1", str(plan["end"])], capture_output=True, text=True, env=M.GPU_ENV, timeout=3600)
    if "FINGERPRINT_OK" not in r.stdout:
        raise RuntimeError("fingerprint failed:\n" + "\n".join((r.stdout + r.stderr).splitlines()[-12:]))
    d = json.loads(f.read_text())
    if d.get("build_id") != bid:
        f.unlink()
        raise RuntimeError(f"scene.blend carries build {d.get('build_id')}, manifest says {bid}: rebuild the scene")
    Ledger(pr).record("cache.fingerprint", "cpu_light", time.time() - t0, frames=plan["end"])
    return d


@tool("cache.fingerprint", "Compute per-frame scene fingerprints of the current build (enables safe frame reuse "
      "after later edits)", inputs={"project": PROJECT}, mutates=True, cost="cpu_light",
      artifacts=("build/fingerprints/<build>.json",))
def cache_fingerprint(project):
    pr = proj(project)
    if not (pr.dir / "build" / "scene.blend").exists():
        return result("cache.fingerprint", pr, status="SKIPPED", summary="no scene build")
    t0 = time.time()
    d = fingerprints(pr)
    bid = build_id(pr)
    return result("cache.fingerprint", pr, summary=f"{len(d['frames'])} frame fingerprints for {bid}",
                  artifacts=[rel(fp_dir(pr) / f"{bid}.json")], metrics={"frames": len(d["frames"]),
                  "distinct": len(set(d["frames"].values()))}, resource_usage={"wall_seconds": round(time.time() - t0, 1)})


def target_settings(pr):
    fm = pr.meta.get("format", {})
    return {"engine": "EEVEE", "resolution": [fm.get("width", 1080), fm.get("height", 1920)],
            "samples": int(pr.mode_settings()["final_samples"])}


@tool("cache.reuse_frames", "Carry rendered frames of earlier builds over to the current build where the scene "
      "fingerprint proves they are identical; report the frames that still need rendering",
      inputs={"project": PROJECT, "dry_run": {"type": "bool", "default": False}}, mutates=True, cost="cpu_light")
def reuse_frames(project, dry_run):
    from engine import provenance as PV
    pr = proj(project)
    plan = plan_of(pr)
    bid = build_id(pr)
    frames_dir = pr.dir / "build" / "frames_penuh"
    res = result("cache.reuse_frames", pr)
    new = fingerprints(pr, bid)["frames"]
    want = list(range(1, plan["end"] + 1))
    if not frames_dir.exists():
        res.data = {"to_render": want}
        res.metrics = {"reused": 0, "to_render": len(want), "already_current": 0}
        res.summary = "no rendered frames yet"
        return res
    tgt = target_settings(pr)
    chunks = PV.load_chunks(frames_dir)
    idx = PV.read_index(frames_dir)
    current = {f for f in want if (idx.get(str(f)) or {}).get("build_id") == bid
               and (idx.get(str(f)) or {}).get("status") == "terverifikasi_chunk"}
    archives, pool, rejected = {}, {}, {"no_fingerprint_archive": 0, "checksum_mismatch": 0, "settings_differ": 0}
    for png in sorted(frames_dir.glob("f_*.png")):
        f = int(png.stem[2:])
        c = chunks.get(f)
        if not c:
            continue
        name, rec = c
        if rec.get("build_id") == bid:
            continue
        ob = rec.get("build_id")
        if ob not in archives:
            archives[ob] = fingerprints(pr, ob, compute=False)
        if not archives[ob] or str(f) not in archives[ob]["frames"]:
            rejected["no_fingerprint_archive"] += 1
            continue
        s = rec.get("setelan_render", {})
        if any(s.get(k) != tgt[k] for k in ("engine", "resolution", "samples")):
            rejected["settings_differ"] += 1
            continue
        if rec["keluaran_sha256"].get(str(f)) != PV.sha256_file(png):
            rejected["checksum_mismatch"] += 1
            continue
        pool.setdefault(archives[ob]["frames"][str(f)], (f, png, name, rec))
    plan_reuse = {}
    for f in want:
        if f in current:
            continue
        hit = pool.get(new[str(f)])
        if hit:
            plan_reuse[f] = hit
    to_render = [f for f in want if f not in current and f not in plan_reuse]
    res.metrics = {"already_current": len(current), "reused": len(plan_reuse), "to_render": len(to_render),
                   "moved": sum(1 for f, h in plan_reuse.items() if h[0] != f), "rejected": rejected}
    res.data = {"to_render": to_render}
    if dry_run or not plan_reuse:
        res.summary = (f"{'would reuse' if dry_run else 'reused'} {len(plan_reuse)} frame(s); {len(current)} already "
                       f"current; {len(to_render)} to render")
        return res
    tmp = __import__("pathlib").Path(tempfile.mkdtemp(dir=str(pr.dir / "build")))
    try:
        for f, (sf, png, *_r) in plan_reuse.items():                      # stage first: sources may be overwritten
            shutil.copy2(png, tmp / f"f_{f:04d}.png")
        groups = {}
        for f, (sf, png, name, rec) in plan_reuse.items():
            shutil.move(str(tmp / f"f_{f:04d}.png"), frames_dir / f"f_{f:04d}.png")
            key = (json.dumps(rec.get("setelan_render", {}), sort_keys=True), rec.get("lokasi"), rec.get("build_id"))
            groups.setdefault(key, []).append((f, sf, name))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    blend = pr.dir / "build" / "scene.blend"
    for (settings, lokasi, ob), rows in groups.items():
        PV.record_chunk(frames_dir, blend, [(f, f"f_{f:04d}.png") for f, _, _ in rows], json.loads(settings),
                        f"reuse:{lokasi}", extra={"peristiwa": "reuse_fingerprint", "sumber_build_id": ob,
                                                  "sumber": {str(f): {"frame": sf, "chunk": n} for f, sf, n in rows},
                                                  "catatan": "frame identical by scene fingerprint "
                                                             "(studio/backends/bl_fingerprint.py); not re-rendered"})
    PV.write_index(frames_dir, want, bid)
    res.add(Finding("cache_reuse", "PASS", "INFO", f"{len(plan_reuse)} frame(s) proven identical and re-recorded "
                    f"under {bid}", kind="automatic"))
    res.finish_qc()
    res.summary = f"reused {len(plan_reuse)} frame(s) ({res.metrics['moved']} moved); {len(to_render)} to render"
    return res
