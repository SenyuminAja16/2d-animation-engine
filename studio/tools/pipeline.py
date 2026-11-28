"""pipeline.run / pipeline.resume -- the production workflow as resumable stages.

Stage        what                                         cost        cached by
validate     Level-1 QC (story.validate)                  free        -
voice        TTS + word timestamps                        network     per-line text/voice hash (tts cache)
characters   character art + rigs                         cpu_light   per-look hash (chars cache)
plan         plan.json (frames, cameras, actions)         free        -
scene        Blender scene build (+ frame fingerprints)   cpu_heavy   build id (all inputs hashed)
contact      contact sheet (1 still per shot, archived)    gpu_local   -
preflight    pre-render acceptance gate (no rendering)    free        -  (render stops here unless ACCEPTED)
audio        music/ambience/sfx mix                       cpu_light   -
subtitles    ASS captions                                 free        -
render       all frames (Colab by default)                gpu_remote  per-frame build id / fingerprint reuse
video        assemble MP4 (provenance-checked)            cpu_heavy   -
qc           aggregated QC report                         cpu_heavy   validator cache per build id
"""
from __future__ import annotations

import json
import time

from ..backends import legacy as L
from ..core.budget import Ledger
from ..core.result import Finding
from ..registry.tools import run, tool
from ._common import PROJECT, ToolResult, plan_of, proj, rel, result

ORDER = ["validate", "voice", "characters", "plan", "scene", "contact", "preflight", "audio", "subtitles", "render",
         "video", "qc"]
PRESETS = {
    "plan": ["validate", "voice", "characters", "plan", "validate"],
    "preview": ["validate", "voice", "characters", "plan", "validate", "scene", "contact", "audio", "subtitles"],
    "render": ["voice", "characters", "plan", "scene", "preflight", "audio", "subtitles", "render", "video", "qc"],
}


def _state(pr):
    f = pr.state_path("pipeline.json")
    return f, (json.loads(f.read_text()) if f.exists() else {"runs": []})


def _blocking(r):
    return [f for f in r.findings if (f.status if not isinstance(f, dict) else f["status"]) == "FAIL"
            and (f.severity if not isinstance(f, dict) else f["severity"]) == "BLOCKER"]


@tool("pipeline.run", "Run production stages in order (validate, voice, characters, plan, scene, contact, audio, "
      "subtitles, render, video, qc). Stops at the first error, BLOCKER finding or budget block.",
      inputs={"project": PROJECT, "stages": {"type": "list", "help": "comma list or preset: plan | preview | render"},
              "colab": {"type": "bool", "default": True, "help": "render stage on Colab (project policy)"},
              "fingerprint": {"type": "bool", "default": True, "help": "compute per-frame fingerprints after scene build"}},
      mutates=True, cost="cpu_heavy", example="python -m studio preview ep1")
def pipeline_run(project, stages, colab, fingerprint):
    pr = proj(project)
    if not stages:
        stages = PRESETS["preview"]
    elif len(stages) == 1 and stages[0] in PRESETS:
        stages = PRESETS[stages[0]]
    bad = [s for s in stages if s not in ORDER]
    if bad:
        raise ValueError(f"unknown stage(s) {bad}; stages: {', '.join(ORDER)}; presets: {', '.join(PRESETS)}")
    res = result("pipeline.run", pr)
    f, st = _state(pr)
    rec = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "stages": []}
    log = L.Log()
    for s in stages:
        t0 = time.time()
        sub = None
        try:
            if s == "validate":
                sub = run("story.validate", project=project)
            elif s == "voice" and pr.meta.get("voice", {}).get("provider", "edge_tts") == "user_narration":
                from ..core import voice as V
                story = pr.story()
                V.prepare_user_narration(pr, story, log)
                L.run_stage("voice", story, log)               # engine/tts.py now reuses the user audio (cache)
            elif s == "preflight":
                sub = run("preflight.run", project=project)
                if sub.data.get("verdict") != "ACCEPTED":
                    rec["stages"].append({"stage": s, "status": "BLOCKED", "seconds": round(time.time() - t0, 1),
                                          "summary": sub.summary})
                    res.status = "BLOCKED_BUDGET"
                    res.errors.append(f"stage preflight: {sub.data.get('verdict')} -- {sub.data.get('next')}")
                    for x in sub.findings:
                        if (x.status if not isinstance(x, dict) else x["status"]) == "FAIL":
                            res.add(x)
                    break
            elif s in ("voice", "characters", "plan", "audio", "subtitles"):
                story = pr.story()
                L.run_stage(s, story, log)
                if s == "plan":
                    p = plan_of(pr)
                    res.metrics.update({"frames": p["end"], "duration_s": round(p["total"], 2), "shots": len(p["shots"])})
            elif s == "scene":
                story = pr.story()
                L.run_stage("scene", story, log)
                Ledger(pr).record("pipeline.scene", "cpu_heavy", time.time() - t0)
                fr = pr.dir / "build" / "frames_penuh"
                if fingerprint and fr.exists() and any(fr.glob("f_*.png")):
                    sub = run("cache.fingerprint", project=project)      # only when rendered frames may be reused
                elif fingerprint:
                    log("  fingerprints deferred: no rendered frames to reuse (computed before the first render)")
            elif s == "contact":
                sub = run("render.contact_sheet", project=project)
            elif s == "render":
                sub = run("render.final", project=project, colab=colab)
            elif s == "video":
                sub = run("video.assemble", project=project)
            elif s == "qc":
                sub = run("qc.report", project=project)
        except Exception as e:                                   # noqa: BLE001
            rec["stages"].append({"stage": s, "status": "ERROR", "seconds": round(time.time() - t0, 1), "error": str(e)[:500]})
            res.status = "ERROR"
            res.errors.append(f"stage {s}: {e}")
            break
        entry = {"stage": s, "status": sub.status if sub else "OK", "seconds": round(time.time() - t0, 1)}
        if sub:
            entry["qc"] = sub.qc_status
            entry["summary"] = sub.summary
            res.artifacts += sub.artifacts
            res.warnings += sub.warnings
        rec["stages"].append(entry)
        if sub and sub.status != "OK":
            res.status = sub.status if sub.status in ("ERROR", "BLOCKED_BUDGET", "NOT_SUPPORTED") else res.status
            res.errors += sub.errors or [f"stage {s}: {sub.status} {sub.summary}"]
            break
        if sub and _blocking(sub):
            for b in _blocking(sub):
                res.add(b)
            res.status = "ERROR"
            res.errors.append(f"stage {s}: {len(_blocking(sub))} BLOCKER finding(s) -- fix production.yaml first")
            break
    rec["ended"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    st["runs"].append(rec)
    f.write_text(json.dumps(st, indent=1))
    from ._common import build_id
    res.build_id = build_id(pr)                                  # the build this run produced, not the one it started on
    res.data = {"stages": rec["stages"], "log_tail": log.lines[-25:]}
    done = [x["stage"] for x in rec["stages"] if x["status"] == "OK"]
    res.summary = f"stages OK: {', '.join(done) or '(none)'}" + (f"; stopped: {res.errors[-1][:200]}" if res.errors else "")
    res.finish_qc()
    return res


@tool("pipeline.resume", "Continue from the first missing artifact (uses caches; renders only missing frames)",
      inputs={"project": PROJECT, "until": {"type": "str", "default": "contact", "choices": tuple(ORDER)},
              "colab": {"type": "bool", "default": True}}, mutates=True, cost="cpu_heavy",
      example="python -m studio resume ep1 --until video")
def pipeline_resume(project, until, colab):
    from ..core import project as P
    pr = proj(project)
    st = P.status(pr)
    have = {"voice": st["timeline"], "characters": st["characters"], "plan": st["plan"], "scene": st["scene"],
            "contact": st["contact_sheet"], "audio": st["audio_mix"], "subtitles": (pr.dir / "build" / "captions.ass").exists(),
            "render": bool(st["frames_total"]) and st["frames_rendered"] >= st["frames_total"], "video": st["final_video"],
            "qc": False}
    stages = ORDER[1:ORDER.index(until) + 1]
    first = next((s for s in stages if not have.get(s)), None)
    if first is None:
        return result("pipeline.resume", pr, summary=f"nothing to do up to '{until}'")
    # cheap cached stages are always re-run so stale inputs are caught (they no-op when unchanged)
    todo = [s for s in stages if s in ("voice", "characters", "plan") or stages.index(s) >= stages.index(first)]
    r = run("pipeline.run", project=project, stages=todo, colab=colab)
    r.tool_id = "pipeline.resume"
    return r
