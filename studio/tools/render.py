"""render.*, audio.*, subtitle.*, video.* tools (budget-aware wrappers over make.py)"""
from __future__ import annotations

import json
import shutil
import subprocess
import time

from engine.common import ROOT

from ..backends import legacy as L
from ..core.budget import BudgetExceeded, Ledger, record_throughput, throughput
from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, SHOT, ToolResult, plan_of, proj, rel, result, shot_by_n, shot_label


def _blocked(tool_id, pr, e):
    return result(tool_id, pr, status="BLOCKED_BUDGET", qc_status="NOT_TESTED", summary=str(e), errors=[str(e)])


def _need_scene(pr):
    if not (pr.dir / "build" / "scene.blend").exists():
        raise FileNotFoundError(f"{pr.id}: no scene.blend -- run `python -m studio preview {pr.id}` (or pipeline.run "
                                f"--stages scene) first")


def _sec_per_still(pct, samples):
    return throughput().get(f"local_still_{pct}pct_{samples}s") or (40.0 if pct >= 100 else 12.0)


@tool("render.estimate", "Estimate render time/cost for frames or the whole episode from measured throughput",
      inputs={"project": PROJECT, "frames": {"type": "int", "help": "frame count (default: whole plan)"},
              "location": {"type": "str", "default": "colab_G4", "help": "colab_G4|colab_A100|colab_L4|colab_T4|local"}},
      cost="free", example="python -m studio tools run render.estimate --project ep1")
def render_estimate(project, frames, location):
    pr = proj(project)
    n = frames or plan_of(pr)["end"]
    tp = throughput()
    rows = {k: {"sec_per_frame": v, "minutes": round(n * v / 60, 1)} for k, v in tp.items() if v}
    sel = rows.get(location)
    return result("render.estimate", pr, summary=f"{n} frames on {location}: ~{sel['minutes'] if sel else '?'} min"
                  + ("" if sel else " (no measurement for this location)"),
                  data={"frames": n, "by_location": rows,
                        "note": "Colab compute units per hour depend on GPU type; see `colab usage`. Measurements are "
                                "updated after every render (cache/throughput.json)."})


@tool("render.still", "Render graded full-res stills of specific frames locally (Eevee) -> output/still/",
      inputs={"project": PROJECT, "frames": {"type": "list", "required": True, "help": "comma list"},
              "pct": {"type": "int", "help": "resolution percent (default from mode)"},
              "samples": {"type": "int", "help": "Eevee samples (default from mode)"}},
      mutates=True, cost="gpu_local", artifacts=("output/still/f_XXXX.png",),
      example="python -m studio tools run render.still --project ep1 --frames 120,300")
def render_still(project, frames, pct, samples):
    pr = proj(project)
    _need_scene(pr)
    ms = pr.mode_settings()
    pct, samples = pct or ms["still_pct"], samples or ms["still_samples"]
    frames = [int(f) for f in frames]
    led = Ledger(pr)
    est = len(frames) * _sec_per_still(pct, samples) / 60
    try:
        led.check("gpu_local", est, "render.still")
    except BudgetExceeded as e:
        return _blocked("render.still", pr, e)
    t0 = time.time()
    outs = L.stills(pr.story(), frames, pct, samples)
    dt = time.time() - t0
    led.record("render.still", "gpu_local", dt, frames=frames, pct=pct, samples=samples)
    record_throughput(f"local_still_{pct}pct_{samples}s", dt / len(frames))
    plan = plan_of(pr)
    from ..core import evidence as EV
    from ._common import build_id
    ev = [EV.archive(pr, o, build_id(pr), "still") for o in outs if o.exists()]
    return result("render.still", pr, summary=f"{len(frames)} still(s) in {dt:.0f}s",
                  artifacts=[e["path"] for e in ev] + [rel(o) for o in outs],
                  shot_ids=sorted({shot_label(s) for s in plan["shots"] for f in frames if s["f0"] <= f <= s["f1"]}),
                  resource_usage={"wall_seconds": round(dt, 1), "location": "local"})


@tool("render.solid_preview", "Cheap SOLID-VIEW motion preview (Blender Workbench, local, no Eevee lighting/GI/noise): "
      "character cards in their drawn colours with alpha clip, environment as neutral grey volumes, so motion, contacts "
      "and intersections are reviewed before any material render. Frames + an mp4 (no audio) in output/solid/; the mp4 "
      "is archived as pre-render gate evidence",
      inputs={"project": PROJECT, "start": {"type": "int", "help": "first frame (default 1)"},
              "end": {"type": "int", "help": "last frame (default: episode end)"},
              "pct": {"type": "int", "default": 50}, "step": {"type": "int", "default": 1}},
      mutates=True, cost="gpu_local", artifacts=("output/solid/f_XXXX.png", "output/solid/<id>_solid_a-b.mp4"),
      example="python -m studio tools run render.solid_preview --project ep1 --start 200 --end 260")
def render_solid(project, start, end, pct, step):
    pr = proj(project)
    _need_scene(pr)
    import make as M
    plan = plan_of(pr)
    a, b = start or 1, end or plan["end"]
    out = pr.dir / "output" / "solid"
    if out.exists():
        for old in out.glob("f_*.png"):
            old.unlink()
    led = Ledger(pr)
    est = (b - a + 1) / max(1, step) * 1.2 / 60                    # ~1 s per frame at 50 % (measured 2026-11-29)
    try:
        led.check("gpu_local", est, "render.solid_preview")
    except BudgetExceeded as e:
        return _blocked("render.solid_preview", pr, e)
    t0 = time.time()
    r = subprocess.run([M.blender(), "-b", str(pr.dir / "build" / "scene.blend"), "-P", str(ROOT / "studio/backends/bl_solid.py"),
                        "--", str(out), str(a), str(b), str(pct), str(step)], capture_output=True, text=True, env=M.GPU_ENV,
                       timeout=3600)
    if "BL_SOLID_OK" not in r.stdout:
        raise RuntimeError("bl_solid failed:\n" + "\n".join((r.stdout + r.stderr).splitlines()[-12:]))
    mp4 = out / f"{pr.id}_solid_{a}-{b}.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(round(plan.get("fps", 30) / max(1, step))),
                    "-start_number", str(a), "-i", str(out / "f_%04d.png"), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", str(mp4)], check=True)
    dt = time.time() - t0
    led.record("render.solid_preview", "gpu_local", dt, frames=[a, b], pct=pct)
    from ..core import evidence as EV
    from ._common import build_id
    ev = EV.archive(pr, mp4, build_id(pr), "solid_preview")
    return result("render.solid_preview", pr, summary=f"solid preview f{a}-{b} ({(b - a) // max(1, step) + 1} frames) in {dt:.0f}s",
                  artifacts=[ev["path"], rel(mp4)], resource_usage={"wall_seconds": round(dt, 1), "location": "local",
                                                                   "engine": "workbench"})


@tool("render.contact_sheet", "One graded still per shot (mid frame) + labelled sheet; cheapest visual preview",
      inputs={"project": PROJECT, "pct": {"type": "int"}, "samples": {"type": "int"}},
      mutates=True, cost="gpu_local", artifacts=("output/<id>_cek.png", "build/cek/graded_NN.png"),
      example="python -m studio tools run render.contact_sheet --project ep1")
def render_contact(project, pct, samples):
    pr = proj(project)
    _need_scene(pr)
    ms = pr.mode_settings()
    pct, samples = pct or ms["contact_pct"], samples or ms["contact_samples"]
    plan = plan_of(pr)
    led = Ledger(pr)
    est = len(plan["shots"]) * _sec_per_still(pct, samples) / 60
    try:
        led.check("gpu_local", est, "render.contact_sheet")
    except BudgetExceeded as e:
        return _blocked("render.contact_sheet", pr, e)
    t0 = time.time()
    sheet, graded = L.contact_sheet(pr.story(), pct, samples)
    dt = time.time() - t0
    led.record("render.contact_sheet", "gpu_local", dt, shots=len(plan["shots"]), pct=pct, samples=samples)
    record_throughput(f"local_still_{pct}pct_{samples}s", dt / max(1, len(plan["shots"])))
    from ..core import evidence as EV
    from ._common import build_id
    bid = build_id(pr)
    ev = EV.archive(pr, sheet, bid, "contact_sheet")
    for g in graded:
        if g.exists():
            EV.archive(pr, g, bid, "contact_sheet_shots")
    res = result("render.contact_sheet", pr, summary=f"{len(graded)} shots in {dt:.0f}s -> {ev['path']} (archived, "
                 f"sha {ev['sha256'][:12]})", artifacts=[ev["path"], rel(sheet)] + [rel(g) for g in graded],
                 resource_usage={"wall_seconds": round(dt, 1)})
    res.add(Finding("visual_review", "NOT_TESTED", "INFO", "Level-3 perceptual review pending: inspect the archived "
                    "sheet (composition, faces visible, action readable, lighting) and record qc.review with "
                    f"--evidence {ev['path']}. One mid-frame per shot does not cover interaction windows: use "
                    "render.event_sheet for those.", artifacts=[ev["path"]], kind="perceptual"))
    res.data = {"evidence": ev, "next": "render.event_sheet"}
    return res


def _video_location(pr, colab):
    b = pr.meta.get("budget", {})
    loc = "colab" if colab else b.get("render_video_location", "colab")
    return loc


FINAL_TOOLS = ("render.final", "render.resume", "repair.rerender_affected")
DIAGNOSTIC_TOOLS = ("render.shot", "render.clip")


def _render_frames(tool_id, pr, frames, colab, force=False):
    """the single path to video-frame rendering. Final renders must pass the final_render gate; diagnostic renders
    are capped per build until preflight is accepted. Both are checked BEFORE any GPU work."""
    from ..core import gate as G
    from ._common import build_id
    diag = None
    if tool_id in FINAL_TOOLS:
        try:
            G.require(pr, "final_render")
        except G.GateBlocked as e:
            return _blocked(tool_id, pr, e)
    elif tool_id in DIAGNOSTIC_TOOLS:
        diag = G.diagnostic_allowance(pr, frames)
        if not diag["ok"]:
            return _blocked(tool_id, pr, "diagnostic render policy: " + diag["msg"] + ". Run preflight.run and get it "
                                         "ACCEPTED, or render a shorter range.")
    else:
        return _blocked(tool_id, pr, f"{tool_id} is not a registered render entry point")
    loc = _video_location(pr, colab)
    led = Ledger(pr)
    tp = throughput()
    if loc == "colab":
        est = len(frames) * (tp.get("colab_L4") or 5.0) / 60 + 6          # + VM setup
        cost = "gpu_remote"
    else:
        if not pr.meta.get("budget", {}).get("allow_local_video", False):
            return _blocked(tool_id, pr, "project policy renders video frames on Colab (budget.render_video_location: "
                                         "colab). Set budget.allow_local_video: true to render video frames locally.")
        est = len(frames) * _sec_per_still(100, pr.mode_settings()["final_samples"]) / 60
        cost = "gpu_local"
    try:
        led.check(cost, est, tool_id)
    except BudgetExceeded as e:
        return _blocked(tool_id, pr, e)
    from .cache import fingerprints
    fingerprints(pr)                    # this build's frame fingerprints must exist before its frames do (future reuse)
    t0 = time.time()
    lock = pr.state_path("render_lock.json")
    lock.write_text(json.dumps({"tool": tool_id, "since": time.strftime("%Y-%m-%dT%H:%M:%S"), "frames": len(frames),
                                "build_id": build_id(pr)}))
    try:
        L.render_frames(pr.story(), frames, colab=(loc == "colab"), force=force,
                        samples=pr.mode_settings()["final_samples"])
    finally:
        lock.unlink(missing_ok=True)
    dt = time.time() - t0
    led.record(tool_id, cost, dt, frames=[frames[0], frames[-1]], n=len(frames), location=loc,
               build_id=build_id(pr), diagnostic=tool_id in DIAGNOSTIC_TOOLS)
    warn = []
    if loc == "colab":
        warn.append("Colab VM may still be running: run `python -m studio tools run render.cancel` when the render "
                    "queue is finished (idle VMs burn compute units)")
    return dt, loc, warn


@tool("render.shot", "Render (or force re-render) all frames of one or more shots",
      inputs={"project": PROJECT, "shots": {"type": "list", "required": True}, "colab": {"type": "bool", "default": False},
              "force": {"type": "bool", "default": True}},
      mutates=True, cost="gpu_remote", artifacts=("build/frames_penuh/f_XXXX.png",),
      example="python -m studio tools run render.shot --project ep1 --shots 4 --colab true")
def render_shot(project, shots, colab, force):
    pr = proj(project)
    _need_scene(pr)
    plan = plan_of(pr)
    sel = [shot_by_n(plan, n) for n in shots]
    frames = sorted({f for s in sel for f in range(s["f0"], s["f1"] + 1)})
    r = _render_frames("render.shot", pr, frames, colab, force)
    if isinstance(r, ToolResult):
        return r
    dt, loc, warn = r
    return result("render.shot", pr, shot_ids=[shot_label(s) for s in sel], summary=f"{len(frames)} frames ({loc}) {dt:.0f}s",
                  warnings=warn, resource_usage={"wall_seconds": round(dt, 1), "location": loc})


@tool("render.clip", "Render a frame range and assemble a graded clip with audio+subtitles (motion/timing check)",
      inputs={"project": PROJECT, "start": {"type": "int", "required": True}, "end": {"type": "int", "required": True},
              "colab": {"type": "bool", "default": False}},
      mutates=True, cost="gpu_remote", artifacts=("output/<id>_klip_A_B.mp4",),
      example="python -m studio tools run render.clip --project ep1 --start 100 --end 220 --colab true")
def render_clip(project, start, end, colab):
    pr = proj(project)
    _need_scene(pr)
    story = pr.story()
    if not (story.build / "audio" / "mix.wav").exists():
        raise FileNotFoundError("audio mix missing: run audio.mix first")
    r = _render_frames("render.clip", pr, list(range(start, end + 1)), colab)
    if isinstance(r, ToolResult):
        return r
    dt, loc, warn = r
    out = L.assemble_clip(story, start, end)
    plan = plan_of(pr)
    return result("render.clip", pr, summary=f"clip {start}-{end} -> {rel(out)}", artifacts=[rel(out)], warnings=warn,
                  shot_ids=sorted({shot_label(s) for s in plan["shots"] if s["f0"] <= end and s["f1"] >= start}),
                  resource_usage={"wall_seconds": round(dt, 1), "location": loc})


@tool("render.final", "Render all missing/stale frames of the episode (resumable; cached frames of the same build "
      "are kept). Counts against max_full_renders.",
      inputs={"project": PROJECT, "colab": {"type": "bool", "default": True}},
      mutates=True, cost="gpu_remote", artifacts=("build/frames_penuh/",),
      example="python -m studio render ep1 --colab")
def render_final(project, colab):
    pr = proj(project)
    _need_scene(pr)
    plan = plan_of(pr)
    r = _render_frames("render.final", pr, list(range(1, plan["end"] + 1)), colab)
    if isinstance(r, ToolResult):
        return r
    dt, loc, warn = r
    n = len(list((pr.dir / "build" / "frames_penuh").glob("f_*.png")))
    if loc == "colab" and n:
        record_throughput("colab_last", dt / max(1, plan["end"]))
    return result("render.final", pr, summary=f"{n}/{plan['end']} frames present ({loc}, {dt / 60:.1f} min)",
                  warnings=warn, resource_usage={"wall_seconds": round(dt, 1), "location": loc})


@tool("render.resume", "Resume an interrupted render: renders only frames missing for the current build id",
      inputs={"project": PROJECT, "colab": {"type": "bool", "default": True}}, mutates=True, cost="gpu_remote")
def render_resume(project, colab):
    pr = proj(project)
    from engine import provenance as PV
    plan = plan_of(pr)
    fr = pr.dir / "build" / "frames_penuh"
    idx = PV.read_index(fr) if fr.exists() else {}
    from ._common import build_id
    bid = build_id(pr)
    missing = [f for f in range(1, plan["end"] + 1)
               if not (fr / f"f_{f:04d}.png").exists() or (idx.get(str(f)) or {}).get("build_id") != bid]
    if not missing:
        return result("render.resume", pr, summary="nothing to resume: all frames present for current build")
    r = _render_frames("render.resume", pr, missing, colab)
    if isinstance(r, ToolResult):
        return r
    dt, loc, warn = r
    return result("render.resume", pr, summary=f"rendered {len(missing)} missing frame(s) ({loc})", warnings=warn,
                  resource_usage={"wall_seconds": round(dt, 1), "location": loc})


@tool("render.cancel", "Stop the Colab VM(s) used for rendering (prevents idle compute-unit burn)",
      inputs={"session": {"type": "str", "help": "COLAB_SESSION name (default: main session)"}}, mutates=True,
      cost="free", example="python -m studio tools run render.cancel")
def render_cancel(session):
    import os
    log = L.Log()
    if session:
        os.environ["COLAB_SESSION"] = session
    L.colab_stop(log)
    return ToolResult(tool_id="render.cancel", summary="; ".join(log.lines[-3:]) or "stop requested",
                      warnings=["also check for orphan VMs: scripts/dev/colab_yatim.py (report-only)"])


@tool("render.animatic", "Low-res whole-episode preview video (540x960, 12 samples) for motion & timing",
      inputs={"project": PROJECT, "colab": {"type": "bool", "default": True}},
      mutates=True, cost="gpu_remote", artifacts=("output/<id>_pratinjau.mp4",),
      limits="renders every frame at 50% -- still a full-length render job; prefer render.clip on the risky span")
def render_animatic(project, colab):
    pr = proj(project)
    _need_scene(pr)
    plan = plan_of(pr)
    loc = _video_location(pr, colab)
    led = Ledger(pr)
    cost = "gpu_remote" if loc == "colab" else "gpu_local"
    if loc != "colab" and not pr.meta.get("budget", {}).get("allow_local_video", False):
        return _blocked("render.animatic", pr, "video frames render on Colab by project policy (allow_local_video: false)")
    from ..core import gate as G
    st = G.state(pr)["state"]
    if st in ("CREATED", "PLANNED"):
        return _blocked("render.animatic", pr, f"diagnostic animatic needs a current scene build (state {st})")
    try:
        led.check(cost, plan["end"] * 1.5 / 60 + 6, "render.animatic")
    except BudgetExceeded as e:
        return _blocked("render.animatic", pr, e)
    story = pr.story()
    t0 = time.time()
    L.M.USE_COLAB = loc == "colab"
    L.M.render(story, plan, "pratinjau")
    out = L.assemble(story, "pratinjau")
    dt = time.time() - t0
    led.record("render.animatic", cost, dt, frames=plan["end"], location=loc)
    return result("render.animatic", pr, summary=f"animatic {rel(out)}", artifacts=[rel(out)],
                  resource_usage={"wall_seconds": round(dt, 1), "location": loc})


# ------------------------------------------------------------------ audio / subtitles / video
@tool("audio.generate", "Generate narration/dialogue TTS + word timestamps (edge-tts; cached per line)",
      inputs={"project": PROJECT}, mutates=True, cost="network", artifacts=("build/audio/<line>.mp3", "build/audio/timeline.json"),
      limits="edge-tts uses Microsoft Edge's online read-aloud service (unofficial client): needs internet, sends "
             "narration text to Microsoft, and commercial-use terms are NOT granted -- see docs/studio/VOICE.md")
def audio_generate(project):
    pr = proj(project)
    story = pr.story()
    log = L.Log()
    _, dt = L.run_stage("voice", story, log)
    tl = story.timeline
    return result("audio.generate", pr, summary=f"{len(tl['lines'])} lines, {tl['total']:.2f}s",
                  artifacts=[rel(story.build / "audio" / "timeline.json")], metrics={"duration_s": tl["total"]},
                  resource_usage={"wall_seconds": round(dt, 1)}, data={"log": log.lines})


@tool("audio.mix", "Mix narration + synthesized music + ambience + sfx -> build/audio/mix.wav",
      inputs={"project": PROJECT}, mutates=True, cost="cpu_light", artifacts=("build/audio/mix.wav",))
def audio_mix(project):
    pr = proj(project)
    story = pr.story()
    log = L.Log()
    _, dt = L.run_stage("audio", story, log)
    return result("audio.mix", pr, summary="mix.wav written", artifacts=[rel(story.build / "audio" / "mix.wav")],
                  resource_usage={"wall_seconds": round(dt, 1)})


def ffprobe(p, entries="format=duration"):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", str(p)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


@tool("audio.inspect", "Durations of narration timeline vs mix vs plan; integrated loudness of the mix",
      inputs={"project": PROJECT}, cost="cpu_light")
def audio_inspect(project):
    pr = proj(project)
    story = pr.story()
    mix = story.build / "audio" / "mix.wav"
    res = result("audio.inspect", pr)
    tl = story.timeline
    res.metrics["timeline_s"] = tl["total"]
    if mix.exists():
        res.metrics["mix_s"] = float(ffprobe(mix)["format"]["duration"])
        r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(mix), "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True)
        tail = [l for l in r.stderr.splitlines() if l.strip().startswith("I:")]
        if tail:
            res.metrics["integrated_lufs"] = float(tail[-1].split()[1])
        d = abs(res.metrics["mix_s"] - tl["total"])
        res.add(Finding("audio_duration", "PASS" if d < 0.5 else "WARN", "INFO" if d < 0.5 else "MINOR",
                        f"mix {res.metrics['mix_s']:.2f}s vs narration timeline {tl['total']:.2f}s"))
    else:
        res.add(Finding("audio_duration", "NOT_TESTED", "INFO", "mix.wav not generated"))
    return res.finish_qc()


@tool("subtitle.generate", "Word-highlight subtitles (ASS) from the narration timeline", inputs={"project": PROJECT},
      mutates=True, cost="free", artifacts=("build/captions.ass",))
def subtitle_generate(project):
    pr = proj(project)
    story = pr.story()
    L.run_stage("subtitles", story, L.Log())
    return result("subtitle.generate", pr, summary="captions.ass written", artifacts=[rel(story.build / "captions.ass")])


@tool("video.assemble", "Assemble graded frames + audio + subtitles into the final MP4 (provenance-checked)",
      inputs={"project": PROJECT}, mutates=True, cost="cpu_heavy", artifacts=("output/<id>.mp4",))
def video_assemble(project):
    pr = proj(project)
    t0 = time.time()
    out = L.assemble(pr.story())
    Ledger(pr).record("video.assemble", "cpu_heavy", time.time() - t0)
    from ..core.evidence import sha256_file
    from ._common import build_id
    side = out.with_suffix(".status.json")
    side.write_text(json.dumps({"video": rel(out), "sha256": sha256_file(out), "build_id": build_id(pr),
                                "assembled": time.strftime("%Y-%m-%dT%H:%M:%S"), "delivery_approved": False,
                                "note": "assembled, NOT delivery-approved: run qc.report --levels 4,5, then delivery.check"
                                        " / video.export"}, indent=1))
    return result("video.assemble", pr, summary=f"{rel(out)} (assembled; NOT delivery-approved)",
                  artifacts=[rel(out), rel(side)], data={"next": "qc.report --levels 4,5 then delivery.check"})


@tool("video.export", "Copy the delivered MP4 + checksum + provenance summary into projects/<id>/deliveries/",
      inputs={"project": PROJECT}, mutates=True, cost="free", artifacts=("deliveries/<id>_<build>.mp4",),
      limits="refuses unless the delivery gate is ACCEPTED (delivery.check): delivery QC ran on this video, no BLOCKER, "
             "MAJOR fixed or accepted, inputs current, usage rights for the declared use")
def video_export(project):
    pr = proj(project)
    from engine import provenance as PV
    from ..core import gate as G
    from ._common import build_id
    src = pr.dir / "output" / f"{pr.id}.mp4"
    if not src.exists():
        raise FileNotFoundError("final video not assembled")
    try:
        gate = G.require(pr, "delivery")
    except G.GateBlocked as e:
        return _blocked("video.export", pr, e)
    bid = build_id(pr)
    d = pr.dir / "deliveries"
    d.mkdir(exist_ok=True)
    dst = d / f"{pr.id}_{bid}.mp4"
    shutil.copy2(src, dst)
    rec = PV.record_video(pr.dir / "build", dst, "distribusi", sumber=src, catatan="studio video.export (copy)")
    (d / f"{pr.id}_{bid}.json").write_text(json.dumps({"build_id": bid, "sha256": rec["sha256"],
                                                       "source": rel(src), "exported": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                                       "delivery_accepted": True, "use": gate.get("use"),
                                                       "gate": [{"id": i["id"], "msg": i["msg"]} for i in gate["items"]]},
                                                      indent=1))
    return result("video.export", pr, summary=rel(dst), artifacts=[rel(dst)])
