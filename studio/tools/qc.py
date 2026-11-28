"""qc.* tools. Wrap the existing validators (scripts/dev/*, engine/qa_rules.py, engine/provenance.py) and map their
results to studio findings with shot ids and severities. Nothing is re-implemented when a validator exists.

Levels: 1 config (story.validate) | 2 scene (Blender-evaluated: interaction, z-fighting, camera clipping)
        3 preview (stills/contact sheet: perceptual -> NOT_TESTED unless a reviewer records a verdict)
        4 temporal (frames: flicker, frames, foot sliding, continuity) | 5 delivery (video/audio/provenance)
"""
from __future__ import annotations

import json
import math
import subprocess
import time
from pathlib import Path

from engine.common import ROOT

from ..core.budget import Ledger
from ..core.result import Finding, worst_qc
from ..registry.tools import tool
from ._common import PROJECT, ToolResult, plan_of, proj, rel, result, shots_for_frames

PY = str(ROOT / ".venv" / "bin" / "python")
SEV = {"FAIL": "MAJOR", "WARN": "MINOR", "PASS": "INFO", "NOT_TESTED": "INFO", "NOT_APPLICABLE": "INFO"}


def _blender_script(pr, script, args, timeout=3600):
    import make as M
    blend = pr.dir / "build" / "scene.blend"
    if not blend.exists():
        raise FileNotFoundError("no scene.blend -- build the scene first (preview)")
    t0 = time.time()
    r = subprocess.run([M.blender(), "-b", str(blend), "-P", str(script), "--", *map(str, args)],
                       capture_output=True, text=True, env=M.GPU_ENV, timeout=timeout)
    Ledger(pr).record(f"qc:{Path(script).name}", "cpu_heavy", time.time() - t0)
    if r.returncode != 0:
        raise RuntimeError(f"{Path(script).name} failed:\n" + "\n".join((r.stdout + r.stderr).splitlines()[-15:]))
    return time.time() - t0


def _validator_interaction(pr, step=1, refresh=False):
    """scripts/dev/validasi_interaksi.py (Blender) -> build/studio_validasi.json (cached per build id)"""
    b = pr.dir / "build"
    out = b / "studio_validasi.json"
    from ._common import build_id
    bid = build_id(pr)
    if out.exists() and not refresh:
        d = json.loads(out.read_text())
        if d.get("build_id") == bid and d.get("frame", [0, 0, 99])[2] <= step:
            return d, 0.0
    plan = plan_of(pr)
    dt = _blender_script(pr, ROOT / "scripts/dev/validasi_interaksi.py", [b / "interaksi.json", out, 1, plan["end"], step])
    d = json.loads(out.read_text())
    d.setdefault("build_id", bid)
    out.write_text(json.dumps(d, indent=1))
    return d, dt


def _frames_of_violation(v):
    return [x[0] for x in v if isinstance(x, (list, tuple)) and x and isinstance(x[0], int)]


def _from_validator(res, d, plan, keys, check_name):
    """add findings for validator checks whose key group (before ':') is in keys"""
    hit = False
    for k, v in (d.get("status") or {}).items():
        group = k.split(":")[0]
        if group not in keys:
            continue
        hit = True
        st = v.get("status", "NOT_TESTED")
        names = k.split(":")[1].split("+") if ":" in k else [k]
        frames = sorted({f for n in names for f in _frames_of_violation(d.get("pelanggaran", {}).get(n, []))})
        res.add(Finding(f"{check_name}:{k}", st, SEV.get(st, "INFO"),
                        f"{k}: {st}" + (f" ({v.get('pelanggaran')} violation(s) / {v.get('sampel')} samples)" if "pelanggaran" in v else "")
                        + (f" -- {v.get('alasan')}" if v.get("alasan") else ""),
                        shot_ids=shots_for_frames(plan, frames), frames=frames[:30],
                        kind="heuristic" if v.get("kategori") in ("layar", "performa") else "automatic"))
    if not hit:
        res.add(Finding(check_name, "NOT_APPLICABLE", "INFO", f"no {check_name} samples in this episode"))


def _interaction_tool(tool_id, keys, project, step, refresh):
    pr = proj(project)
    plan = plan_of(pr)
    d, dt = _validator_interaction(pr, step, refresh)
    res = result(tool_id, pr, resource_usage={"wall_seconds": round(dt, 1), "cached": dt == 0.0},
                 artifacts=[rel(pr.dir / "build" / "studio_validasi.json")])
    _from_validator(res, d, plan, keys, tool_id.split(".")[1])
    res.finish_qc()
    res.summary = f"{tool_id}: {res.qc_status} ({len(res.findings)} check(s))"
    return res


_VAL = {"project": PROJECT, "step": {"type": "int", "default": 1, "help": "frame step (1 = all frames; temporal checks need 1)"},
        "refresh": {"type": "bool", "default": False}}
_META = dict(cost="cpu_heavy", artifacts=("build/studio_validasi.json",))


@tool("qc.grip", "Held-object grip checks: floating, grip point in hand, hidden arm, orientation, handovers, utensil in wok",
      inputs=_VAL, **_META, example="python -m studio tools run qc.grip --project ep1")
def qc_grip(project, step, refresh):
    return _interaction_tool("qc.grip", {"melayang", "genggam", "lapisan", "sutil", "orientasi_genggam", "serah_terima",
                                         "serah_terima_tabrakan", "transisi_kepemilikan", "cabang_siku"}, project, step, refresh)


@tool("qc.seating", "Seated characters: hips on the world seat surface (screen-measured), stool not cutting the sprite",
      inputs=_VAL, **_META)
def qc_seating(project, step, refresh):
    return _interaction_tool("qc.seating", {"dudukan"}, project, step, refresh)


@tool("qc.body_intersection", "3D objects penetrating a character's sprite silhouette (candidate clipping)", inputs=_VAL, **_META)
def qc_body(project, step, refresh):
    return _interaction_tool("qc.body_intersection", {"tembus"}, project, step, refresh)


@tool("qc.contact", "Contacts: cup/spoon to mouth, gaze at target while eating/cooking, surface contact on pick/put",
      inputs=_VAL, **_META)
def qc_contact(project, step, refresh):
    return _interaction_tool("qc.contact", {"pandang", "kontak_mulut", "kontak", "rencana_mulut"}, project, step, refresh)


@tool("qc.blink", "Plan-level performance: mouth events per dialogue line, blinks during long open-eye emotions",
      inputs=_VAL, **_META)
def qc_blink(project, step, refresh):
    return _interaction_tool("qc.blink", {"kedip", "rencana_mulut"}, project, step, refresh)


@tool("qc.occlusion", "Subject faces hidden by objects/characters/effects (ray cast + sprite alpha) and face-away checks",
      inputs=_VAL, **_META)
def qc_occlusion(project, step, refresh):
    r = _interaction_tool("qc.occlusion", {"wajah", "efek_wajah"}, project, step, refresh)
    pr = proj(project)
    k = _camera_validator(pr)
    if k:
        st = k["cek"].get("wajah_subjek", {})
        r.add(Finding("occlusion:wajah_subjek", st.get("status", "NOT_TESTED"), SEV.get(st.get("status"), "INFO"),
                      f"face-shot subject facing/visibility: {st.get('status')}", data={"issues": st.get("masalah")}))
    return r.finish_qc()


def _interaction_collision(project, tool_id):
    pr = proj(project)
    f = pr.dir / "build" / "interaksi.json"
    if not f.exists():
        return result(tool_id, pr, status="SKIPPED", qc_status="NOT_TESTED", summary="no scene build")
    plan = plan_of(pr)
    d = json.loads(f.read_text())
    res = result(tool_id, pr, artifacts=[rel(f)])
    for n, p in d.get("props", {}).items():
        coll = p.get("tabrakan_dunia_per_frame") or {}
        bad = sorted(int(k) for k, v in coll.items() if (v[0] if isinstance(v, list) else v) < 0)
        res.add(Finding("collision:held_prop_world", "FAIL" if bad else "PASS", "MAJOR" if bad else "INFO",
                        f"{n}: {len(bad)} frame(s) inside world geometry" if bad else f"{n}: no penetration of world proxies",
                        shot_ids=shots_for_frames(plan, bad), frames=bad[:30]))
    for h in d.get("serah_terima", []):
        st = h.get("status_tabrakan")
        res.add(Finding("collision:handover", {"ok": "PASS", "mepet": "WARN"}.get(st, "FAIL"),
                        {"ok": "INFO", "mepet": "MINOR"}.get(st, "MAJOR"),
                        f"handover {h['benda']} f{h['frame']}: {st} (clearance {h.get('jarak_bebas_lintasan_m')} m)",
                        shot_ids=shots_for_frames(plan, [h["frame"]]), frames=[h["frame"]]))
    blk = d.get("blocking_tabrakan") or {}
    if blk:
        res.add(Finding("collision:blocking_resolved", "PASS", "INFO",
                        f"engine resolved prop placement against world proxies: {blk}", kind="automatic"))
    if not res.findings:
        res.add(Finding("collision", "NOT_APPLICABLE", "INFO", "no held props or handovers"))
    res.finish_qc()
    res.summary = f"{tool_id}: {res.qc_status}"
    return res


@tool("qc.collision", "Held props vs world collision proxies + handover path clearance (from the scene build report)",
      inputs={"project": PROJECT}, cost="free")
def qc_collision(project):
    return _interaction_collision(project, "qc.collision")


@tool("qc.z_fighting", "Coplanar overlapping faces of different visible meshes (z-fighting candidates) -- Blender scan",
      inputs={"project": PROJECT, "min_area": {"type": "float", "default": 0.004, "help": "m^2 reported as MAJOR above this"}},
      cost="cpu_heavy", artifacts=("build/sebidang.json",))
def qc_z(project, min_area):
    pr = proj(project)
    out = pr.dir / "build" / "sebidang.json"
    dt = _blender_script(pr, ROOT / "scripts/dev/cek_sebidang.py", [out])
    d = json.loads(out.read_text())
    res = result("qc.z_fighting", pr, artifacts=[rel(out)], resource_usage={"wall_seconds": round(dt, 1)})
    pairs = d.get("pasangan", [])
    big = [p for p in pairs if p["luas_m2"] >= min_area and not all(o.startswith("bayangan_") for o in p["objek"])]
    res.add(Finding("z_fighting", "WARN" if big else "PASS", "MINOR" if big else "INFO",
                    f"{len(big)} coplanar pair(s) >= {min_area} m2 (of {len(pairs)}); visible only if in frame -- "
                    f"confirm with qc.flicker / stills", data={"largest": big[:10]}, kind="heuristic"))
    return res.finish_qc()


def _camera_validator(pr):
    b = pr.dir / "build"
    if not (b / "kamera.json").exists() or not (b / "interaksi.json").exists():
        return None
    out = b / "validasi_kamera.json"
    subprocess.run([PY, str(ROOT / "scripts/dev/validasi_kamera.py"), str(pr.dir), str(out)], capture_output=True, text=True)
    return json.loads(out.read_text()) if out.exists() else None


@tool("qc.framing", "Composition bands per shot type (occupancy, headroom, eye line) + action visibility in framing shots",
      inputs={"project": PROJECT}, cost="free", artifacts=("build/validasi_kamera.json",))
def qc_framing(project):
    pr = proj(project)
    k = _camera_validator(pr)
    res = result("qc.framing", pr)
    if not k:
        res.add(Finding("framing", "NOT_TESTED", "INFO", "needs a scene build (kamera.json + interaksi.json)"))
        return res.finish_qc()
    res.artifacts.append(rel(pr.dir / "build" / "validasi_kamera.json"))
    for name, v in k["cek"].items():
        st = v.get("status", "NOT_TESTED")
        sh = sorted({f"shot_{x['shot']:03d}" for x in v.get("di_luar_pita", []) + v.get("masalah", []) if isinstance(x, dict) and "shot" in x})
        res.add(Finding(f"framing:{name}", st, SEV.get(st, "INFO"), f"{name}: {st}", shot_ids=sh,
                        data={k_: v_ for k_, v_ in v.items() if k_ != "status"}, kind="heuristic"))
    return res.finish_qc()


@tool("qc.camera_clipping", "Camera inside geometry / geometry closer than the near clip at sampled frames of every shot",
      inputs={"project": PROJECT}, cost="cpu_heavy", artifacts=("build/studio_camera_clip.json",))
def qc_camclip(project):
    pr = proj(project)
    plan = plan_of(pr)
    out = pr.dir / "build" / "studio_camera_clip.json"
    frames = sorted({f for s in plan["shots"] for f in (s["f0"], (s["f0"] + s["f1"]) // 2, s["f1"])})
    dt = _blender_script(pr, ROOT / "studio/backends/bl_checks.py", ["camclip", out, ",".join(map(str, frames))])
    d = json.loads(out.read_text())
    res = result("qc.camera_clipping", pr, artifacts=[rel(out)], resource_usage={"wall_seconds": round(dt, 1)})
    bad = [r for r in d["frames"] if r["inside"] or r["near"]]
    for r in bad:
        res.add(Finding("camera_clipping", "FAIL" if r["inside"] else "WARN", "MAJOR" if r["inside"] else "MINOR",
                        f"f{r['frame']}: camera " + (f"inside {r['inside']}" if r["inside"] else f"{r['near']} closer than {d['clip_start']} m"),
                        shot_ids=shots_for_frames(plan, [r["frame"]]), frames=[r["frame"]]))
    if not bad:
        res.add(Finding("camera_clipping", "PASS", "INFO", f"{len(frames)} sampled frames clear"))
    return res.finish_qc()


@tool("qc.foot_sliding", "Characters translating while not in a walk cycle (sliding) or walking in place -- from plan.json",
      inputs={"project": PROJECT, "threshold_m": {"type": "float", "default": 0.05}}, cost="free")
def qc_foot(project, threshold_m):
    pr = proj(project)
    plan = plan_of(pr)
    res = result("qc.foot_sliding", pr)
    for c in plan["characters"]:
        keys = c.get("loc") or []
        ev = sorted(c.get("events") or [], key=lambda e: e[0])
        def variant_at(f):
            v = ev[0][1] if ev else "neutral"
            for fe, ve in ev:
                if fe <= f:
                    v = ve
                else:
                    break
            return v
        slides = []
        for (f0, x0, y0, *_), (f1, x1, y1, *_) in zip(keys, keys[1:]):
            dist = math.hypot(x1 - x0, y1 - y0)
            if dist < threshold_m or f1 <= f0:
                continue
            fm = (f0 + f1) // 2
            walking = any("walk" in str(variant_at(f)) for f in range(f0, f1 + 1, max(1, (f1 - f0) // 6)))
            if not walking:
                slides.append([f0, f1, round(dist, 3)])
        res.add(Finding("foot_sliding", "WARN" if slides else "PASS", "MAJOR" if slides else "INFO",
                        f"{c['name']}: {len(slides)} translation span(s) without walk cycle" if slides else f"{c['name']}: ok",
                        shot_ids=shots_for_frames(plan, [f for s in slides for f in s[:2]]),
                        frames=[s[0] for s in slides][:20], data={"spans": slides[:20]}, kind="heuristic"))
    return res.finish_qc()


@tool("qc.continuity", "Cut continuity: 180-degree line between the two subjects across consecutive shots, and held-prop "
      "jumps at camera cuts (presentation shift)", inputs={"project": PROJECT}, cost="free")
def qc_continuity(project):
    pr = proj(project)
    plan = plan_of(pr)
    res = result("qc.continuity", pr)
    chars = {c["name"]: c for c in plan["characters"]}

    def pos(name, f):
        keys = chars[name]["loc"]
        k = [x for x in keys if x[0] <= f] or keys[:1]
        return k[-1][1], k[-1][2]

    cam = sorted(plan["camera"], key=lambda k: k[0])
    def cam_at(f):
        k = [x for x in cam if x[0] <= f] or cam[:1]
        return k[-1][1]
    prev = None
    for s in plan["shots"]:
        pair = tuple(sorted(x for x in (s.get("subjek"), s.get("ke_arah")) if x in chars))
        if len(pair) == 2:
            f = (s["f0"] + s["f1"]) // 2
            (ax, ay), (bx, by) = pos(pair[0], f), pos(pair[1], f)
            cx, cy, _ = cam_at(f)
            side = math.copysign(1, (bx - ax) * (cy - ay) - (by - ay) * (cx - ax))
            if prev and prev[0] == pair and prev[1] != side:
                res.add(Finding("continuity:180_line", "WARN", "MAJOR",
                                f"shot {prev[2]} -> {s['n']}: camera crosses the {pair[0]}-{pair[1]} line (screen direction flips)",
                                shot_ids=[f"shot_{prev[2]:03d}", f"shot_{s['n']:03d}"], kind="heuristic"))
            prev = (pair, side, s["n"])
    f = pr.dir / "build" / "interaksi.json"
    if f.exists():
        d = json.loads(f.read_text())
        for n, rows in (d.get("lompatan_di_potongan_kamera_m") or {}).items():
            big = [r for r in rows if r[1] > 0.25]
            if big:
                res.add(Finding("continuity:prop_jump_at_cut", "WARN", "MINOR",
                                f"{n}: held prop presentation shifts > 25 cm at {len(big)} cut(s) (known limitation: "
                                f"camera-dependent sprite presentation)", frames=[r[0] for r in big],
                                shot_ids=shots_for_frames(plan, [r[0] for r in big]), kind="automatic"))
    if not res.findings:
        res.add(Finding("continuity", "PASS", "INFO", "no line crossings or large prop jumps detected", kind="heuristic"))
    return res.finish_qc()


def _qa_render(pr, frames=None, video=None):
    out = pr.dir / "build" / "studio_qa_render.json"
    args = [PY, str(ROOT / "scripts/dev/qa_render.py"), str(pr.dir), "--keluar", str(out)]
    if frames:
        args += ["--frames", frames]
    if video:
        args += ["--video", str(video)]
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, text=True, timeout=3600)
    if not out.exists():
        raise RuntimeError("qa_render failed:\n" + (r.stdout + r.stderr)[-1500:])
    return json.loads(out.read_text()), time.time() - t0, out


QA_MAP = {"qc.frames": ["frame_lengkap", "frame_kembar"], "qc.black_crush": ["black_crush"],
          "qc.highlights": ["highlight_clipping"], "qc.alpha_outline": ["artefak_alpha_outline"],
          "qc.lip_sync": ["sinkron_dialog_timestamp", "lip_sync_perseptual"], "qc.audio": ["durasi_av"]}


def _qa_tool(tool_id, project, frames):
    pr = proj(project)
    plan = plan_of(pr)
    vid = pr.dir / "output" / f"{pr.id}.mp4"
    d, dt, out = _qa_render(pr, frames, vid if vid.exists() else None)
    res = result(tool_id, pr, artifacts=[rel(out)], resource_usage={"wall_seconds": round(dt, 1)})
    for k in QA_MAP[tool_id]:
        v = d.get("cek", {}).get(k, {"status": "NOT_TESTED"})
        st = v.get("status", "NOT_TESTED")
        fr = [x for x in (v.get("frame_terburuk"), v.get("frame_terburuk_grading")) if isinstance(x, int)] + \
             [x for x in v.get("hilang", []) if isinstance(x, int)][:20]
        res.add(Finding(f"{tool_id.split('.')[1]}:{k}", st, "BLOCKER" if (st == "FAIL" and k == "frame_lengkap") else SEV.get(st, "INFO"),
                        f"{k}: {st}" + (f" -- {v.get('alasan')}" if v.get("alasan") else ""), frames=fr,
                        shot_ids=shots_for_frames(plan, fr), data={a: b for a, b in v.items() if a != "status"},
                        kind="perceptual" if k == "lip_sync_perseptual" else ("heuristic" if v.get("heuristik") else "automatic")))
    return res.finish_qc()


_QA_IN = {"project": PROJECT, "frames": {"type": "str", "help": "frame range a-b of build/frames_penuh (default all)"}}


@tool("qc.frames", "Rendered frame completeness/readability/size + duplicated consecutive frames", inputs=_QA_IN, cost="cpu_light")
def qc_frames(project, frames):
    return _qa_tool("qc.frames", project, frames)


@tool("qc.black_crush", "Shadow detail lost by grading (raw vs graded)", inputs=_QA_IN, cost="cpu_light")
def qc_crush(project, frames):
    return _qa_tool("qc.black_crush", project, frames)


@tool("qc.highlights", "Highlight clipping fraction", inputs=_QA_IN, cost="cpu_light")
def qc_hl(project, frames):
    return _qa_tool("qc.highlights", project, frames)


@tool("qc.alpha_outline", "Heuristic speckle/dither artifacts on ink outlines; missing-texture magenta", inputs=_QA_IN, cost="cpu_light")
def qc_alpha(project, frames):
    return _qa_tool("qc.alpha_outline", project, frames)


@tool("qc.lip_sync", "Dialogue timing: animation word events vs TTS timestamps and audio onsets. Perceptual lip-sync "
      "stays NOT_TESTED (needs a human/visual review)", inputs=_QA_IN, cost="cpu_light")
def qc_lip(project, frames):
    return _qa_tool("qc.lip_sync", project, frames)


@tool("qc.audio", "Video vs audio vs plan duration (+ mix loudness via audio.inspect)", inputs=_QA_IN, cost="cpu_light")
def qc_audio(project, frames):
    return _qa_tool("qc.audio", project, frames)


@tool("qc.flicker", "Temporal light flicker inside shots (2nd derivative of luma, global + tiles), from rendered frames "
      "or the final video", inputs={"project": PROJECT, "source": {"type": "str", "default": "auto", "choices": ("auto", "frames", "video")},
                                    "start": {"type": "int"}, "end": {"type": "int"}},
      cost="cpu_light", artifacts=("build/studio_flicker.json",))
def qc_flicker(project, source, start, end):
    pr = proj(project)
    plan = plan_of(pr)
    vid = pr.dir / "output" / f"{pr.id}.mp4"
    fr = pr.dir / "build" / "frames_penuh"
    src = vid if (source == "video" or (source == "auto" and vid.exists())) else fr
    if src == fr and not (fr.exists() and any(fr.glob("f_*.png"))):
        return result("qc.flicker", pr, status="SKIPPED", qc_status="NOT_TESTED", summary="no rendered frames or video yet")
    out = pr.dir / "build" / "studio_flicker.json"
    args = [PY, str(ROOT / "scripts/dev/qa_kedip.py"), str(src), str(pr.dir / "build" / "plan.json"), str(out)]
    if start and end:
        args += [str(start), str(end)]
    r = subprocess.run(args, capture_output=True, text=True)
    if not out.exists():
        raise RuntimeError("qa_kedip failed: " + (r.stdout + r.stderr)[-800:])
    d = json.loads(out.read_text())
    res = result("qc.flicker", pr, artifacts=[rel(out)])
    tot = d.get("total", {})
    res.metrics = {"max": tot.get("maks"), "frame_max": tot.get("frame_maks")}
    for n, v in sorted(d.get("per_shot", {}).items(), key=lambda kv: int(kv[0])):
        st = v.get("status", "NOT_TESTED")
        if st in ("PASS", "NOT_TESTED", "NOT_APPLICABLE"):
            continue
        f = v.get("frame_maks")
        res.add(Finding("flicker", st, SEV.get(st, "INFO"), f"shot {n} ({v.get('kamera')}): flicker {st}, max {v.get('maks')} at f{f}",
                        frames=[f] if isinstance(f, int) else [], shot_ids=[f"shot_{int(n):03d}"], kind="heuristic"))
    if not res.findings:
        res.add(Finding("flicker", tot.get("status", "NOT_TESTED"), "INFO",
                        f"temporal flicker ({'video' if src == vid else 'frames'}): {tot.get('status')} (max {tot.get('maks')})",
                        kind="heuristic"))
    return res.finish_qc()


@tool("qc.provenance", "Frame provenance: every frame from the current build, chunk metadata + checksums intact",
      inputs={"project": PROJECT}, cost="cpu_light")
def qc_prov(project):
    pr = proj(project)
    from engine import provenance as PV
    from ._common import build_id
    plan = plan_of(pr)
    fr = pr.dir / "build" / "frames_penuh"
    res = result("qc.provenance", pr)
    if not fr.exists():
        res.add(Finding("provenance", "NOT_TESTED", "INFO", "no rendered frames"))
        return res.finish_qc()
    rep = PV.validate(fr, 1, plan["end"], build_id(pr))
    from ..core.project import status as _st
    cur = _st(pr).get("scene_current")
    res.add(Finding("provenance:inputs_current", {True: "PASS", False: "WARN", None: "NOT_TESTED"}[cur],
                    "INFO" if cur else "MAJOR",
                    {True: "current inputs (story, timeline, plan, engine source, assets) still hash to the rendered build",
                     False: "inputs changed after the scene build: the frames are consistent with their build but not "
                            "with the current project -- rebuild (cache.reuse_frames keeps unchanged frames)",
                     None: "could not recompute the build id"}[cur]))
    for k, v in rep["cek"].items():
        st = v["status"]
        res.add(Finding(f"provenance:{k}", st, "BLOCKER" if st == "FAIL" else "INFO", f"{k}: {st}",
                        frames=v.get("contoh", []), shot_ids=shots_for_frames(plan, v.get("contoh", []))))
    res.artifacts.append(rel(pr.dir / "build" / f"provenance_1_{plan['end']}.json"))
    return res.finish_qc()


@tool("qc.assets", "Assets used by the project exist and carry source + license records", inputs={"project": PROJECT}, cost="free")
def qc_assets(project):
    from ..registry import assets as A
    pr = proj(project)
    story = pr.story()
    res = result("qc.assets", pr)
    ext = json.loads((ROOT / "assets/external/aset.json").read_text())
    for a in ext:
        ok = A.external_available(a["id"]) and a.get("lisensi") and a.get("sumber")
        if not ok:
            res.add(Finding("assets:external", "FAIL", "MAJOR", f"{a['id']}: missing files or license/source record"))
    for p in story.data.get("latar", {}).get("properti", []) or []:
        if p.get("jenis") == "aset" and not A.external_available(p.get("id")):
            res.add(Finding("assets:missing", "FAIL", "BLOCKER", f"prop uses missing external asset {p.get('id')}"))
    font = ROOT / "assets/fonts/Poppins-Bold.ttf"
    res.add(Finding("assets:font", "PASS" if font.exists() else "FAIL", "INFO", "subtitle font Poppins (OFL)"))
    if len(res.findings) == 1:
        res.add(Finding("assets", "PASS", "INFO", f"{len(ext)} external assets with license records; procedural assets are project-original"))
    return res.finish_qc()


# ------------------------------------------------------------------ aggregate
LEVEL_TOOLS = {
    1: ["story.validate"],
    2: ["qc.collision", "qc.grip", "qc.seating", "qc.body_intersection", "qc.contact", "qc.occlusion", "qc.framing",
        "qc.continuity", "qc.foot_sliding", "qc.blink"],
    4: ["qc.frames", "qc.flicker", "qc.black_crush", "qc.highlights", "qc.alpha_outline"],
    5: ["qc.provenance", "qc.audio", "qc.lip_sync", "qc.assets"],
}


@tool("qc.report", "Run the QC levels whose inputs exist and write an aggregated report (JSON + Markdown) with "
      "findings per shot", inputs={"project": PROJECT, "levels": {"type": "list", "default": "1,2,4,5"},
                                    "step": {"type": "int", "default": 2, "help": "frame step for Blender validators"}},
      cost="cpu_heavy", artifacts=("studio/qc/report_<build>.json", "studio/qc/report_<build>.md"),
      example="python -m studio qc ep1")
def qc_report(project, levels, step):
    from ..registry.tools import run
    pr = proj(project)
    from ._common import build_id
    bid = build_id(pr)
    b = pr.dir / "build"
    have = {"plan": (b / "plan.json").exists(), "scene": (b / "scene.blend").exists(),
            "frames": any((b / "frames_penuh").glob("f_*.png")) if (b / "frames_penuh").exists() else False,
            "video": (pr.dir / "output" / f"{pr.id}.mp4").exists()}
    need = {1: True, 2: have["scene"], 4: have["frames"] or have["video"], 5: have["video"]}
    runs, skipped = [], []
    for lv in sorted(int(x) for x in levels):
        if lv == 3:
            skipped.append({"level": 3, "reason": "perceptual preview review: done by a reviewer on the contact sheet/stills "
                                                  "(record verdicts with qc.review)"})
            continue
        if not need.get(lv):
            skipped.append({"level": lv, "reason": "inputs not produced yet"})
            continue
        for t in LEVEL_TOOLS[lv]:
            kw = {"project": project}
            if t in ("qc.grip", "qc.seating", "qc.body_intersection", "qc.contact", "qc.occlusion", "qc.blink"):
                kw["step"] = step
            r = run(t, **kw)
            runs.append((lv, r))
    rev = pr.state / "qc" / f"review_{bid}.json"
    reviews = json.loads(rev.read_text()) if rev.exists() else []
    res = result("qc.report", pr)
    by_shot = {}
    for lv, r in runs:
        for f in r.findings:
            fd = f if isinstance(f, dict) else f.__dict__
            if fd["status"] in ("FAIL", "WARN"):
                for s in fd["shot_ids"] or ["(episode)"]:
                    by_shot.setdefault(s, []).append(f"[{fd['severity']}] {fd['check']}: {fd['message']}")
            res.findings.append(f)
        if r.status != "OK":
            res.warnings.append(f"{r.tool_id}: {r.status} {r.summary}")
    for rv in reviews:
        res.add(Finding(f"review:{rv['scope']}", rv["status"], rv["severity"], rv["note"], shot_ids=rv.get("shot_ids", []),
                        kind="perceptual"))
    res.finish_qc()
    counts = {}
    for f in res.findings:
        fd = f if isinstance(f, dict) else f.__dict__
        if fd["status"] in ("FAIL", "WARN"):
            counts[fd["severity"]] = counts.get(fd["severity"], 0) + 1
    res.metrics = {"counts": counts, "tools_run": [r.tool_id for _, r in runs], "skipped_levels": skipped}
    qd = pr.state / "qc"
    qd.mkdir(parents=True, exist_ok=True)
    jf, mf = qd / f"report_{bid}.json", qd / f"report_{bid}.md"
    jf.write_text(res.to_json())
    md = [f"# QC report — {pr.id} — build {bid}", "", f"Overall: **{res.qc_status}**  counts: {counts}", "",
          "| Level | Tool | Exec | QC |", "|---|---|---|---|"]
    md += [f"| {lv} | {r.tool_id} | {r.status} | {r.qc_status} |" for lv, r in runs]
    md += ["", "Skipped: " + "; ".join(f"L{s['level']}: {s['reason']}" for s in skipped), "", "## Findings by shot", ""]
    for s in sorted(by_shot):
        md.append(f"### {s}")
        md += [f"- {x}" for x in by_shot[s]]
    md += ["", "Automatic checks are measurements; heuristic checks are indicators; perceptual quality needs a reviewer.",
           "BLOCKER/MAJOR should be fixed (max 2 repair attempts per defect); MINOR is acceptable."]
    mf.write_text("\n".join(md))
    res.artifacts = [rel(jf), rel(mf)]
    res.summary = f"QC {res.qc_status}: {counts or 'no WARN/FAIL'}; {len(runs)} tool(s) run"
    return res


@tool("qc.review", "Record a perceptual review verdict (from looking at stills/clips) so it enters qc.report",
      inputs={"project": PROJECT, "scope": {"type": "str", "required": True, "help": "e.g. contact_sheet, shot_004, clip_100_220"},
              "status": {"type": "str", "required": True, "choices": ("PASS", "WARN", "FAIL")},
              "severity": {"type": "str", "default": "INFO", "choices": ("BLOCKER", "MAJOR", "MINOR", "INFO")},
              "note": {"type": "str", "required": True}, "shots": {"type": "list", "default": ""},
              "evidence": {"type": "str", "help": "artifact path that was inspected"}},
      mutates=True, cost="free")
def qc_review(project, scope, status, severity, note, shots, evidence):
    pr = proj(project)
    from ._common import build_id
    bid = build_id(pr)
    f = pr.state_path("qc", f"review_{bid}.json")
    d = json.loads(f.read_text()) if f.exists() else []
    d.append({"scope": scope, "status": status, "severity": severity, "note": note,
              "shot_ids": [f"shot_{int(s):03d}" if str(s).isdigit() else s for s in shots], "evidence": evidence,
              "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    f.write_text(json.dumps(d, indent=1))
    return result("qc.review", pr, summary=f"recorded {status}/{severity} for {scope}", artifacts=[rel(f)])
