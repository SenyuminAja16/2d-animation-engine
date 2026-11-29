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


def _prop_entities(n, plan):
    """entities of a held-prop instance '<type>_<holder>_<k>' (engine naming): the prop + its holder, so edits of the
    holder's actions keep attributing to the defect after the interaction moves to another shot"""
    ents = {f"prop:{n}"}
    for c in (plan or {}).get("characters", []):
        if n.endswith(f"_{c['name']}_" + n.rsplit("_", 1)[-1]) and n.rsplit("_", 1)[-1].isdigit():
            ents.add(f"char:{c['name']}")
    return sorted(ents)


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
        # defect identity = the physical prop instance, not the shot it happens in: restaging the same interaction
        # into another shot must not mint a new defect id (and a fresh repair counter)
        res.add(Finding("collision:held_prop_world", "FAIL" if bad else "PASS", "MAJOR" if bad else "INFO",
                        f"{n}: {len(bad)} frame(s) inside world geometry" if bad else f"{n}: no penetration of world proxies",
                        shot_ids=shots_for_frames(plan, bad), frames=bad[:30],
                        data={"defect_scope": f"prop:{n}", "entities": _prop_entities(n, plan)}))
    seen = {}
    for h in d.get("serah_terima", []):
        st = h.get("status_tabrakan")
        k = seen[h["benda"]] = seen.get(h["benda"], -1) + 1          # k-th handover of this prop (order, not frame)
        res.add(Finding("collision:handover", {"ok": "PASS", "mepet": "WARN"}.get(st, "FAIL"),
                        {"ok": "INFO", "mepet": "MINOR"}.get(st, "MAJOR"),
                        f"handover {h['benda']} f{h['frame']}: {st} (clearance {h.get('jarak_bebas_lintasan_m')} m)",
                        shot_ids=shots_for_frames(plan, [h["frame"]]), frames=[h["frame"]],
                        data={"defect_scope": f"handover:{h['benda']}:{k}", "entities": _prop_entities(h["benda"], plan)}))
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


def _geometry(pr, refresh=False):
    """scripts/dev/preflight_geom.py (Blender, no render, every frame) -> build/studio_preflight.json (per build id)"""
    out = pr.dir / "build" / "studio_preflight.json"
    from ._common import build_id
    bid = build_id(pr)
    if out.exists() and not refresh:
        d = json.loads(out.read_text())
        if d.get("build_id") == bid:
            return d, 0.0
    dt = _blender_script(pr, ROOT / "scripts/dev/preflight_geom.py", [out])
    d = json.loads(out.read_text())
    d["build_id"] = bid
    out.write_text(json.dumps(d, indent=1))
    return d, dt


@tool("qc.geometry", "Zero-render geometric + action-aware motion preflight on EVERY frame (Blender, nothing rendered): "
      "proportions, curved-limb length/hyperflex/hinge ('cable') shape, elbow/knee branch flips, joint speed/accel, leg "
      "silhouette pops and drawing<->rig swaps, one-frame front<->3/4 turns, ground contact, camera-compensated foot sliding, physical body proxy vs "
      "environment BVH (+ swept tunnelling), character overlap, seat contact, stand-up phases (lean lead, support, knee "
      "extension, pelvis pops, step clear), walk (swing clearance, arm swing, thigh scissor). Each finding: character, "
      "object, action, frame range, value vs limit, measured/heuristic, root cause",
      inputs={"project": PROJECT, "refresh": {"type": "bool", "default": False}},
      cost="cpu_heavy", artifacts=("build/studio_preflight.json",),
      example="python -m studio tools run qc.geometry --project ep1")
def qc_geometry(project, refresh):
    pr = proj(project)
    plan = plan_of(pr)
    d, dt = _geometry(pr, refresh)
    res = result("qc.geometry", pr, artifacts=[rel(pr.dir / "build" / "studio_preflight.json")],
                 resource_usage={"wall_seconds": round(dt, 1), "location": "local", "rendered_frames": 0})
    res.metrics = {"summary": d.get("summary"), "per_character": d.get("metrics")}
    for f in d.get("findings", []):
        fr = f.get("frames") or []
        rng = list(range(fr[0], fr[1] + 1)) if fr else []
        res.add(Finding(f"geometry:{f['check']}", f["status"], f["severity"],
                        f"{f['character']} {f['object']} ({f['action']}) f{fr[0]}-{fr[1] if fr else ''}: {f['check']} "
                        f"{f['value']} (limit {f['limit']}) -- {f['root_cause']}" if fr else
                        f"{f['character']} {f['object']}: {f['check']} {f['value']} (limit {f['limit']}) -- {f['root_cause']}",
                        frames=fr, shot_ids=shots_for_frames(plan, rng[:: max(1, len(rng) // 8)] or []), kind=f.get("kind", "measured"),
                        data={k: f.get(k) for k in ("character", "object", "action", "value", "limit", "root_cause")}))
    for c, st in (d.get("summary") or {}).items():
        if c != "status" and st == "PASS":
            res.add(Finding(f"geometry:{c}", "PASS", "INFO", f"{c}: PASS on frames {d.get('frames')}", kind="measured"))
    for nt in d.get("not_tested", []):
        res.add(Finding(f"geometry:{nt['check']}", "NOT_TESTED", "INFO", nt["reason"], kind="measured"))
    res.summary = f"geometric preflight {d.get('summary', {}).get('status')} on frames {d.get('frames')} (0 frames rendered)"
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
    # measured (2026-11-29): planted soles on EVERY frame, camera-compensated screen px (qc.geometry samples); the plan
    # check above only sees translation without a walk cycle and missed feet sliding inside walk cycles and turns
    try:
        d, _dt = _geometry(pr)
    except (FileNotFoundError, RuntimeError) as e:
        res.add(Finding("foot_sliding_measured", "NOT_TESTED", "INFO", f"per-frame foot slide not measured: {e}"[:200]))
        return res.finish_qc()
    fs = [f for f in d.get("findings", []) if f["check"] in ("foot_sliding", "foot_sliding_screen", "floating", "sinking")]
    for f in fs:
        fr = f["frames"]
        res.add(Finding(f"foot_sliding_measured:{f['check']}", f["status"], f["severity"],
                        f"{f['character']} {f['object']} ({f['action']}) f{fr[0]}-{fr[1]}: {f['value']} (limit {f['limit']}) -- "
                        f"{f['root_cause']}", frames=fr, shot_ids=shots_for_frames(plan, list(range(fr[0], fr[1] + 1))),
                        kind="measured"))
    if not fs:
        res.add(Finding("foot_sliding_measured", "PASS", "INFO", "planted feet: no slide / float / sink on any frame", kind="measured"))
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


@tool("qc.flicker", "Temporal flicker inside shots: GLOBAL (2nd derivative of mean luma per frame, rendered frames or "
      "the final video) + LOCAL shimmer/crawl (--window a-b: per-tile sparkle on full-res consecutive graded stills from "
      "render.still; the neighbours are reprojected into the middle frame through a Workbench depth pass so camera motion "
      "and multi-depth parallax never count as flicker (tile-shift fallback when no depth); moving characters excluded "
      "via the preflight screen boxes)",
      inputs={"project": PROJECT, "source": {"type": "str", "default": "auto", "choices": ("auto", "frames", "video")},
              "start": {"type": "int"}, "end": {"type": "int"},
              "window": {"type": "str", "help": "a-b: local temporal check on output/still/f_a..f_b (>= 3 consecutive, 100 %)"},
              "reproject": {"type": "bool", "default": True,
                            "help": "depth-aware reprojection (Workbench depth pass, ~1 s/frame local); false = tile-shift alignment"}},
      cost="cpu_light", artifacts=("build/studio_flicker.json", "build/studio_flicker_local.json"),
      example="python -m studio tools run render.still --project ep1 --frames 120,121,122,123,124,125 --pct 100 --samples 32"
              " && python -m studio tools run qc.flicker --project ep1 --window 120-125")
def qc_flicker(project, source, start, end, window=None, reproject=True):
    pr = proj(project)
    plan = plan_of(pr)
    res = result("qc.flicker", pr)
    if window:
        _flicker_local(pr, plan, window, res, reproject=reproject)
    vid = pr.dir / "output" / f"{pr.id}.mp4"
    fr = pr.dir / "build" / "frames_penuh"
    src = vid if (source == "video" or (source == "auto" and vid.exists())) else fr
    if src == fr and not (fr.exists() and any(fr.glob("f_*.png"))):
        if not window:
            return result("qc.flicker", pr, status="SKIPPED", qc_status="NOT_TESTED",
                          summary="no rendered frames or video yet; for local shimmer render a consecutive still window "
                                  "and pass --window a-b")
        res.add(Finding("flicker", "NOT_TESTED", "INFO", "global flicker: no rendered frames or video yet", kind="heuristic"))
        return res.finish_qc()
    out = pr.dir / "build" / "studio_flicker.json"
    args = [PY, str(ROOT / "scripts/dev/qa_kedip.py"), str(src), str(pr.dir / "build" / "plan.json"), str(out)]
    if start and end:
        args += [str(start), str(end)]
    r = subprocess.run(args, capture_output=True, text=True)
    if not out.exists():
        raise RuntimeError("qa_kedip failed: " + (r.stdout + r.stderr)[-800:])
    d = json.loads(out.read_text())
    res.artifacts.append(rel(out))
    tot = d.get("total", {})
    res.metrics = {**(res.metrics or {}), "max": tot.get("maks"), "frame_max": tot.get("frame_maks")}
    n0 = len(res.findings)
    for n, v in sorted(d.get("per_shot", {}).items(), key=lambda kv: int(kv[0])):
        st = v.get("status", "NOT_TESTED")
        if st in ("PASS", "NOT_TESTED", "NOT_APPLICABLE"):
            continue
        f = v.get("frame_maks")
        res.add(Finding("flicker", st, SEV.get(st, "INFO"), f"shot {n} ({v.get('kamera')}): flicker {st}, max {v.get('maks')} at f{f}",
                        frames=[f] if isinstance(f, int) else [], shot_ids=[f"shot_{int(n):03d}"], kind="heuristic"))
    if len(res.findings) == n0:
        res.add(Finding("flicker", tot.get("status", "NOT_TESTED"), "INFO",
                        f"global temporal flicker ({'video' if src == vid else 'frames'}): {tot.get('status')} (max {tot.get('maks')})",
                        kind="heuristic"))
    return res.finish_qc()


def _window_depth(pr, a, b):
    """build/temporal_depth_<a>-<b>.npz (studio/backends/bl_depth.py, cached per build id) -> {frame: (z, M, ext)}"""
    import numpy as np
    from ._common import build_id
    out = pr.dir / "build" / f"temporal_depth_{a}-{b}.npz"
    bid = build_id(pr)
    if not (out.exists() and str(np.load(out).get("build_id", "")) == bid):
        _blender_script(pr, ROOT / "studio/backends/bl_depth.py", [out, a, b], timeout=600)
        d = dict(np.load(out))
        np.savez_compressed(out, build_id=np.array(bid), **d)
    d = np.load(out)
    return {int(f): (d["depth"][i], d["mats"][i], d["ext"][i]) for i, f in enumerate(d["frames"])}


def _flicker_local(pr, plan, window, res, reproject=True):
    """local shimmer/crawl on consecutive graded full-res stills (engine.qa_rules.local_temporal_noise)"""
    import numpy as np
    from PIL import Image
    from engine import qa_rules as Q
    a, b = (int(x) for x in str(window).split("-"))
    still = pr.dir / "output" / "still"
    have = {f: still / f"f_{f:04d}.png" for f in range(a, b + 1) if (still / f"f_{f:04d}.png").exists()}
    sh = [s for s in plan["shots"] if s["f0"] <= a <= s["f1"]]
    lab = [f"shot_{sh[0]['n']:03d}"] if sh else []
    if len(have) < 3:
        res.add(Finding("temporal_local", "NOT_TESTED", "INFO", f"local temporal check f{a}-{b}: {len(have)} still(s); render "
                        f">= 3 consecutive full-res stills first (render.still --pct 100)", frames=[a, b], shot_ids=lab, kind="heuristic"))
        return
    F = {f: np.asarray(Image.open(p).convert("L"), np.float32) for f, p in have.items()}
    if next(iter(F.values())).shape != (1920, 1080):
        res.add(Finding("temporal_local", "NOT_TESTED", "INFO", f"local temporal check f{a}-{b}: stills are not 1080x1920; the "
                        "limits are calibrated at full resolution (render.still --pct 100)", frames=[a, b], shot_ids=lab, kind="heuristic"))
        return
    pf = pr.dir / "build" / "studio_preflight.json"
    boxes, note = {}, "no preflight screen boxes: moving characters are NOT excluded (run preflight.geometry first)"
    if pf.exists():
        sb = (json.loads(pf.read_text()).get("screen_boxes") or {})
        for _c, per in sb.items():
            for f, bx in per.items():
                if bx:
                    boxes.setdefault(int(f), []).append(bx)
        note = f"characters excluded with preflight screen boxes ({len(sb)} character(s))"
    depth = None
    if reproject:
        try:
            depth = _window_depth(pr, a, b)
            note += "; neighbours reprojected through the scene depth (camera motion / parallax cancelled, occlusions masked)"
        except Exception as e:                                    # no Blender / no scene: calibrated tile-shift fallback
            note += f"; tile-shift alignment (depth reprojection unavailable: {str(e).splitlines()[0][:80]})"
    r = Q.local_temporal_noise(F, cuts=[s["f0"] for s in plan["shots"]], exclude=boxes, depth=depth)
    out = pr.dir / "build" / "studio_flicker_local.json"
    old = json.loads(out.read_text()) if out.exists() else {}
    from ._common import build_id
    old[f"{a}-{b}"] = {**r, "note": note, "build_id": build_id(pr)}
    out.write_text(json.dumps(old, indent=1))
    res.artifacts.append(rel(out))
    res.metrics = {**(res.metrics or {}), "local": {k: r.get(k) for k in ("share_sparkling_pct", "worst_tile_pct", "mean_level")}}
    st = r["status"]
    w = (r.get("worst") or [{}])[0]
    res.add(Finding("temporal_local", st, SEV.get(st, "INFO") if st != "PASS" else "INFO",
                    f"local shimmer f{a}-{b}: {st} -- {r.get('share_sparkling_pct')} % of tiles sparkle (warn > "
                    f"{Q.TN_LIMITS['share_warn']}), worst tile {r.get('worst_tile_pct')} % at px {w.get('tile_px')}; {note}",
                    frames=[a, b], shot_ids=lab, kind="heuristic"))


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


# ------------------------------------------------------------------ aggregate (Studio v1.1)
def load_profile(style):
    """the style's QC profile is the single source of required check coverage"""
    import yaml
    from ..registry import styles as S
    st = S.get(style)
    f = st.dir / "qc" / "profile.yaml"
    d = yaml.safe_load(f.read_text()) if f.exists() else {}
    levels = {}
    for k, v in (d.get("levels") or {}).items():
        levels[int(str(k).split("_")[0])] = list(v or [])
    d["levels_by_number"] = levels
    return d


def _inputs(pr):
    b = pr.dir / "build"
    fr = b / "frames_penuh"
    return {"plan": (b / "plan.json").exists(), "scene": (b / "scene.blend").exists(),
            "interaksi": (b / "interaksi.json").exists(),
            "frames": fr.exists() and any(fr.glob("f_*.png")),
            "video": (pr.dir / "output" / f"{pr.id}.mp4").exists()}


LEVEL_NEEDS = {1: ("plan", None), 2: ("scene", "scene build (preview)"), 4: ("frames|video", "rendered frames or video"),
               5: ("video", "assembled video")}
TOOL_NEEDS = {"qc.interaction": "interaksi", "qc.collision": "interaksi", "qc.flicker": "frames|video",
              "story.validate": None, "qc.assets": None, "voice.check": None}
STEP_TOOLS = ("qc.grip", "qc.seating", "qc.body_intersection", "qc.contact", "qc.occlusion", "qc.blink")


def _has(have, need):
    return need is None or any(have.get(n) for n in need.split("|"))


def _fd(f):
    from dataclasses import asdict
    return asdict(f) if not isinstance(f, dict) else dict(f)


def _video_sha(pr):
    v = pr.dir / "output" / f"{pr.id}.mp4"
    if not v.exists():
        return None
    from ..core.evidence import sha256_file
    return sha256_file(v)


def _coverage_of(t, r, step):
    m = r.metrics or {}
    if "coverage" in m:
        return m["coverage"]
    if t in STEP_TOOLS:
        return {"frame_step": step, "note": "Blender validator sampled every %d frame(s)" % step}
    if t == "qc.camera_clipping":
        return {"frames": "f0/mid/f1 of every shot"}
    if t == "qc.interaction":
        return {"frames": "every frame (engine per-frame record)"}
    return None


def run_levels(pr, project, levels, step, profile):
    from ..core.policy import sync_out_of_band
    from ..registry.tools import REGISTRY, run, sanitize
    sync_out_of_band(pr)
    have = _inputs(pr)
    req = profile["levels_by_number"]
    tools_out, skipped = [], []
    vsha = _video_sha(pr) if have["video"] else None
    for lv in sorted(int(x) for x in levels):
        if lv == 3:
            skipped.append({"level": 3, "reason": "perceptual: reviewer verdicts recorded with qc.review (evidence "
                                                  "archived); coverage is listed in the report"})
            continue
        if lv not in req:
            skipped.append({"level": lv, "reason": "level not in the style QC profile"})
            continue
        lneed, ltxt = LEVEL_NEEDS.get(lv, (None, None))
        for t in req[lv]:
            need = TOOL_NEEDS.get(t, lneed)
            entry = {"tool": t, "level": lv}
            if t not in REGISTRY or REGISTRY[t].fn is None:
                entry.update(exec="NOT_SUPPORTED", qc="NOT_TESTED", reason="required by the profile but not implemented",
                             findings=[_fd(Finding(f"coverage:{t}", "NOT_TESTED", "MAJOR", f"required check {t} is not "
                                                   f"implemented", data={"level": lv, "tool": t}))])
                tools_out.append(entry)
                continue
            if not _has(have, need):
                entry.update(exec="SKIPPED", qc="NOT_TESTED", reason=f"inputs not produced yet ({ltxt or need})", findings=[])
                tools_out.append(entry)
                continue
            kw = {"project": project}
            if t in STEP_TOOLS:
                kw["step"] = step
            r = run(t, **kw)
            fs = []
            for f in r.findings:
                d = _fd(f)
                d.setdefault("data", {})
                d["data"] = {**d["data"], "level": lv, "tool": t}
                fs.append(d)
            entry.update(exec=r.status, qc=r.qc_status if r.status == "OK" else "NOT_TESTED", summary=r.summary,
                         coverage=_coverage_of(t, r, step), findings=fs, artifacts=r.artifacts[:10],
                         wall_s=(r.resource_usage or {}).get("wall_seconds"))
            if lv >= 4:
                entry["video_sha256"] = vsha
            if r.status not in ("OK",):
                err = sanitize("; ".join(r.errors) or r.summary, 400)
                entry["reason"] = f"{r.status}: {err}"
                entry["findings"] = fs + [_fd(Finding(f"qc_error:{t}", "NOT_TESTED", "MAJOR",
                                                      f"required check {t} did not run ({r.status}): {err[:200]} -- "
                                                      f"an execution error is never an acceptance",
                                                      data={"level": lv, "tool": t}))]
            tools_out.append(entry)
    return tools_out, skipped, vsha


def build_report(pr, bid, profile):
    """aggregate of all runs of this build (latest per tool) + reviews + coverage of EVERY required check"""
    from ..core import evidence as EV, qcstore
    agg = qcstore.aggregate(pr, bid)
    req = profile["levels_by_number"]
    findings, coverage = [], []
    for lv in sorted(req):
        if lv == 3:
            continue
        for t in req[lv]:
            e = agg.get(t)
            if e is None:
                coverage.append({"tool": t, "level": lv, "state": "NOT_RUN", "qc": "NOT_TESTED",
                                 "reason": "never run on this build"})
                continue
            coverage.append({"tool": t, "level": lv, "state": e.get("exec"), "qc": e.get("qc"), "reason": e.get("reason"),
                             "coverage": e.get("coverage"), "run_at": e.get("run_at"),
                             "video_sha256": e.get("video_sha256")})
            findings += e.get("findings", [])
    revs = qcstore.reviews(pr, bid)
    rv_cov = []
    for rv in revs:
        ev = rv.get("evidence") or []
        ok = bool(ev) and all(EV.verify(x)[0] for x in ev if isinstance(x, dict))
        legacy = rv.get("legacy_v1") or not all(isinstance(x, dict) for x in ev)
        st = rv["status"]
        note = rv["note"]
        if not ok:
            note = f"[evidence {'not archived (v1.0 review)' if legacy else 'missing/changed'}] " + note
        findings.append(_fd(Finding(f"review:{rv['scope']}", st, rv["severity"], note, shot_ids=rv.get("shot_ids", []),
                                    frames=rv.get("frames") or [], kind="perceptual",
                                    data={"level": 3, "tool": "qc.review", "reviewer": rv.get("reviewer"),
                                          "independent": rv.get("independent", False), "evidence_ok": ok,
                                          "window": rv.get("window"), "review_id": rv.get("review_id")})))
        rv_cov.append({"scope": rv["scope"], "window": rv.get("window"), "status": st, "reviewer": rv.get("reviewer"),
                       "independent": rv.get("independent", False), "evidence_ok": ok})
    return findings, coverage, rv_cov


@tool("qc.report", "Run the QC levels whose inputs exist (checks listed by the style QC profile) and write the "
      "build-scoped report: every required check appears with its coverage, errors are NOT_TESTED, and a partial "
      "run never erases evidence of other checks of the same build",
      inputs={"project": PROJECT, "levels": {"type": "list", "default": "1,2,4,5"},
              "step": {"type": "int", "default": 1, "help": "frame step for Blender validators (1 = every frame; a sparser step can miss one-frame defects and is reported as partial coverage)"}},
      cost="cpu_heavy", artifacts=("studio/qc/<build>/report.json", "studio/qc/<build>/report.md",
                                   "studio/qc/<build>/runs/<ts>.json"),
      example="python -m studio qc ep1")
def qc_report(project, levels, step):
    from ..core import qcstore
    from ..core.project import status as _status
    pr = proj(project)
    from ._common import build_id
    bid = build_id(pr) or "nobuild"
    profile = load_profile(pr.style)
    tools_out, skipped, vsha = run_levels(pr, project, levels, step, profile)
    runf = qcstore.write_run(pr, bid, {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "build_id": bid, "levels": list(levels),
                                       "step": step, "tools": tools_out, "skipped": skipped})
    findings, coverage, rv_cov = build_report(pr, bid, profile)
    res = result("qc.report", pr)
    res.build_id = bid
    for f in findings:
        res.findings.append(Finding(**{k: f[k] for k in ("check", "status", "severity", "message", "shot_ids", "frames",
                                                          "artifacts", "kind", "data") if k in f}))
    res.finish_qc()
    from ..core import policy
    counts, new_ids = {}, []
    for f in findings:
        if f["status"] in ("FAIL", "WARN"):
            counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    missing = [c for c in coverage if c["qc"] == "NOT_TESTED"]
    res.metrics = {"counts": counts, "tools_run_now": [t["tool"] for t in tools_out if t.get("exec") == "OK"],
                   "required_checks": len(coverage), "not_tested_required": len(missing),
                   "reviews": len(rv_cov), "skipped_levels": skipped}
    try:
        cur = _status(pr).get("scene_current")
    except Exception:                                      # noqa: BLE001
        cur = None
    doc = {"build_id": bid, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "qc_status": res.qc_status, "counts": counts,
           "inputs_current": cur, "video_sha256": vsha, "coverage": coverage, "reviews": rv_cov,
           "findings": findings, "runs": [p.name for p in sorted((pr.state / "qc" / bid / "runs").glob("*.json"))],
           "production_sha": policy.sha(pr.production_file.read_text())[:16] if pr.production_file.exists() else None}
    jf = qcstore.report_path(pr, bid)
    jf.write_text(json.dumps(doc, indent=1, ensure_ascii=False, default=str))
    md = [f"# QC report -- {pr.id} -- build {bid}", "", f"Overall: **{res.qc_status}**  counts: {counts}  "
          f"inputs current: {cur}", "", "## Required check coverage (style QC profile)", "",
          "| Level | Check | Exec | QC | Coverage / reason |", "|---|---|---|---|---|"]
    for c in coverage:
        cv = c.get("reason") or (json.dumps(c["coverage"]) if c.get("coverage") else "")
        md.append(f"| {c['level']} | {c['tool']} | {c['state']} | {c['qc']} | {str(cv)[:120]} |")
    md += ["", "## Perceptual reviews (level 3)", ""]
    md += [f"- {r['scope']}: {r['status']} by {r['reviewer']} ({'independent' if r['independent'] else 'self-review'}; "
           f"evidence {'ok' if r['evidence_ok'] else 'NOT verifiable'})" for r in rv_cov] or ["- none recorded for this build"]
    by_shot = {}
    for f in findings:
        if f["status"] in ("FAIL", "WARN") or (f["status"] == "NOT_TESTED" and f["severity"] in ("BLOCKER", "MAJOR")):
            for sh in f.get("shot_ids") or ["(episode)"]:
                by_shot.setdefault(sh, []).append(f"[{f['severity']}/{f['status']}] {f['check']}: {f['message'][:240]}")
    md += ["", "## Findings by shot", ""]
    for sh in sorted(by_shot):
        md.append(f"### {sh}")
        md += [f"- {x}" for x in by_shot[sh]]
    md += ["", "Automatic checks are measurements; heuristic checks are indicators; perceptual quality needs a reviewer.",
           "NOT_TESTED is never PASS. BLOCKER blocks render/delivery; MAJOR must be fixed or explicitly accepted."]
    mf = jf.with_suffix(".md")
    mf.write_text("\n".join(md))
    res.artifacts = [rel(jf), rel(mf), rel(runf)]
    res.summary = (f"QC {res.qc_status}: {counts or 'no WARN/FAIL'}; {len(tools_out)} check(s) this run; "
                   f"{len(missing)}/{len(coverage)} required check(s) NOT_TESTED")
    res.data = {"coverage": coverage, "next": "repair.suggest" if counts.get("BLOCKER") or counts.get("MAJOR") else "preflight.run"}
    return res


@tool("qc.review", "Record a perceptual review verdict with archived evidence (immutable copy + SHA-256), reviewer "
      "identity and independence, scope frames and limitations",
      inputs={"project": PROJECT, "scope": {"type": "str", "required": True, "help": "e.g. contact_sheet, shot_004, "
                                                                                    "win:actions[4]:kopi_sam_0"},
              "status": {"type": "str", "required": True, "choices": ("PASS", "WARN", "FAIL")},
              "severity": {"type": "str", "default": "INFO", "choices": ("BLOCKER", "MAJOR", "MINOR", "INFO")},
              "note": {"type": "str", "required": True}, "shots": {"type": "list", "default": ""},
              "evidence": {"type": "list", "required": True, "help": "artifact path(s) that were inspected (comma list)"},
              "frames": {"type": "list", "default": "", "help": "frame numbers covered by the evidence"},
              "reviewer": {"type": "str", "default": "self:operator", "help": "who looked: self:<agent>, "
                                                                              "agent:qc-reviewer, human:<role>"},
              "independent": {"type": "bool", "default": False, "help": "true only if the reviewer did not build it"},
              "window": {"type": "str", "help": "interaction window id this review covers (qc.interaction windows)"},
              "limitations": {"type": "str", "help": "what could not be judged from this evidence"}},
      mutates=True, cost="free")
def qc_review(project, scope, status, severity, note, shots, evidence, frames, reviewer, independent, window, limitations):
    from ..core import evidence as EV, qcstore
    from ..core.policy import sha
    pr = proj(project)
    from ._common import build_id
    bid = build_id(pr)
    if not evidence:
        raise ValueError("a perceptual review needs --evidence: the archived path(s) actually inspected")
    recs = []
    for e in evidence:
        p = EV.resolve(pr, e)
        if p is None:
            raise FileNotFoundError(f"evidence not found: {e}")
        if EV.is_archived(pr, p):
            b = p.relative_to((pr.state / "evidence").resolve()).parts[0]
            if b != str(bid):
                raise ValueError(f"evidence {e} belongs to build {b}, the current build is {bid}: review the current "
                                 f"build's evidence (render.contact_sheet / render.event_sheet)")
            recs.append({"path": rel(p), "sha256": EV.sha256_file(p), "build_id": b})
        else:
            recs.append(EV.archive(pr, p, bid, "review_input"))
    rec = {"scope": scope, "status": status, "severity": severity, "note": note,
           "shot_ids": [f"shot_{int(s):03d}" if str(s).isdigit() else s for s in shots], "evidence": recs,
           "frames": [int(x) for x in frames if str(x).isdigit()], "reviewer": reviewer, "independent": bool(independent),
           "window": window, "limitations": limitations, "build_id": bid, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    rec["review_id"] = "R-" + sha(json.dumps(rec, sort_keys=True))[:10]
    f = qcstore.add_review(pr, bid, rec)
    return result("qc.review", pr, summary=f"recorded {status}/{severity} for {scope} by {reviewer} "
                  f"({'independent' if independent else 'self-review'}; {len(recs)} evidence file(s) archived)",
                  artifacts=[rel(f)] + [r["path"] for r in recs], data={"review": rec})


@tool("qc.diff", "Compare QC findings between two builds: new, resolved, changed and persistent defects (compact)",
      inputs={"project": PROJECT, "base": {"type": "str", "help": "older build id (default: previous report)"},
              "head": {"type": "str", "help": "newer build id (default: latest report)"},
              "all": {"type": "bool", "default": False, "help": "include MINOR/INFO and PASS changes"}},
      cost="free", example="python -m studio tools run qc.diff --project ep1")
def qc_diff(project, base, head, all):
    from ..core import policy, qcstore
    pr = proj(project)
    qd = pr.state / "qc"
    reps = sorted([p for p in qd.glob("*/report.json")] + [p for p in qd.glob("report_*.json")],
                  key=lambda p: p.stat().st_mtime) if qd.exists() else []
    def bid_of(p):
        return p.parent.name if p.name == "report.json" else p.stem.replace("report_", "")
    by = {bid_of(p): p for p in reps}
    if len(by) < 2 and not (base and head):
        return result("qc.diff", pr, status="SKIPPED", qc_status="NOT_TESTED", summary="need two QC reports to compare")
    order = [bid_of(p) for p in reps]
    head = head or order[-1]
    base = base or next(b for b in reversed(order) if b != head)
    A, B = qcstore.load_report(pr, base), qcstore.load_report(pr, head)
    def keyed(rep):
        out = {}
        for f in rep.get("findings", []):
            if not all and (f["status"] not in ("FAIL", "WARN", "NOT_TESTED") or f["severity"] not in ("BLOCKER", "MAJOR")):
                continue
            out[policy.defect_id(f)] = f
        return out
    a, b = keyed(A), keyed(B)
    new = sorted(set(b) - set(a))
    resolved = sorted(set(a) - set(b))
    changed = sorted(k for k in set(a) & set(b) if (a[k]["status"], a[k]["severity"]) != (b[k]["status"], b[k]["severity"]))
    persistent = sorted(k for k in set(a) & set(b) if k not in changed)
    rows = {"new": [{"defect": k, "status": b[k]["status"], "severity": b[k]["severity"], "message": b[k]["message"][:160]} for k in new],
            "resolved": [{"defect": k, "was": f"{a[k]['status']}/{a[k]['severity']}"} for k in resolved],
            "changed": [{"defect": k, "from": f"{a[k]['status']}/{a[k]['severity']}", "to": f"{b[k]['status']}/{b[k]['severity']}"} for k in changed],
            "persistent": [{"defect": k, "status": b[k]["status"], "severity": b[k]["severity"]} for k in persistent]}
    res = result("qc.diff", pr, summary=f"{base} -> {head}: {len(new)} new, {len(resolved)} resolved, {len(changed)} changed, "
                 f"{len(persistent)} persistent", data=rows,
                 metrics={"new": len(new), "resolved": len(resolved), "changed": len(changed), "persistent": len(persistent)})
    for r in rows["new"]:
        res.add(Finding(f"new:{r['defect']}", "FAIL" if r["status"] == "FAIL" else ("WARN" if r["status"] == "WARN" else "NOT_TESTED"),
                        r["severity"] if r["status"] in ("FAIL", "WARN") else "INFO", r["message"]))
    return res.finish_qc() if res.findings else res
