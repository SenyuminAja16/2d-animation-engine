"""camera.* tools: suggestion, shot edits, inspection, candidate comparison (exact rebuild per candidate)"""
from __future__ import annotations

import copy
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFont

from engine.common import ROOT

from ..core import compile as CC
from ..core.budget import BudgetExceeded, Ledger
from ..core.edit import ProductionEdit, shot_entry
from ..core.result import Finding
from ..registry import styles as S
from ..registry.tools import tool
from ._common import PROJECT, SHOT, ToolResult, plan_of, proj, rel, result, shot_by_n, shot_label

FONT = ROOT / "assets/fonts/Poppins-Bold.ttf"


def _edit_shot(project, shot, fields, tool_id):
    pr = proj(project)
    st = S.get(pr.style)
    cams = st.capabilities.get("cameras", {})
    if "camera" in fields and (fields["camera"] not in cams or cams[fields["camera"]].get("status") == "unsupported"):
        raise ValueError(f"camera '{fields['camera']}' not supported by {st.id}")
    with ProductionEdit(pr, f"shot{shot}_{tool_id.split('.')[1]}") as doc:
        e = shot_entry(doc, shot)
        for k, v in fields.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        new = dict(e)
    return result(tool_id, pr, shot_ids=[f"shot_{int(shot):03d}"], summary=f"shot {shot}: {new}",
                  artifacts=[rel(pr.production_file)],
                  warnings=["camera edits change the scene build; preview the shot with camera.preview before final render"])


_SHOT_IN = {"project": PROJECT, "shot": {**SHOT, "required": True}}


@tool("camera.compose", "Edit a shot's framing: camera type, subject, toward (two-shot/OTS), angle, distance, height, "
      "lens, move", inputs={**_SHOT_IN, "camera": {"type": "str"}, "subject": {"type": "str"}, "toward": {"type": "str"},
                            "angle": {"type": "float"}, "distance": {"type": "float"}, "height": {"type": "float"},
                            "lens": {"type": "float"}, "move": {"type": "list"},
                            "shoulder": {"type": "str", "choices": ("left", "right"), "help": "over_shoulder side"}},
      mutates=True, cost="free", example="python -m studio tools run camera.compose --project ep1 --shot 4 --camera medium_closeup --angle 20")
def compose(project, shot, camera, subject, toward, angle, distance, height, lens, move, shoulder):
    f = {k: v for k, v in dict(camera=camera, subject=subject, toward=toward, angle=angle, distance=distance, height=height,
                                lens=lens, move=move, shoulder=shoulder).items() if v is not None}
    if not f:
        raise ValueError("nothing to change")
    return _edit_shot(project, shot, f, "camera.compose")


@tool("camera.set_lens", "Set focal length (mm) of a shot, or a start->end zoom", mutates=True, cost="free",
      inputs={**_SHOT_IN, "lens": {"type": "float", "required": True}, "lens_end": {"type": "float"}})
def set_lens(project, shot, lens, lens_end):
    return _edit_shot(project, shot, {"lens": [lens, lens_end] if lens_end else lens}, "camera.set_lens")


@tool("camera.set_focus", "Set aperture (f-stop) for depth of field (focus distance follows the subject automatically)",
      mutates=True, cost="free", inputs={**_SHOT_IN, "fstop": {"type": "float", "required": True}})
def set_focus(project, shot, fstop):
    return _edit_shot(project, shot, {"fstop": fstop}, "camera.set_focus")


@tool("camera.dolly", "Lateral dolly while aiming at the subject", mutates=True, cost="free",
      inputs={**_SHOT_IN, "direction": {"type": "str", "default": "right", "choices": ("left", "right")}})
def dolly(project, shot, direction):
    return _edit_shot(project, shot, {"camera": "dolly", "direction": direction}, "camera.dolly")


@tool("camera.track", "Side tracking shot following a walking subject", mutates=True, cost="free", inputs=_SHOT_IN)
def track(project, shot):
    return _edit_shot(project, shot, {"camera": "tracking"}, "camera.track")


@tool("camera.crane", "Crane up or down over the shot", mutates=True, cost="free",
      inputs={**_SHOT_IN, "direction": {"type": "str", "default": "up", "choices": ("up", "down")}})
def crane(project, shot, direction):
    return _edit_shot(project, shot, {"move": [f"crane_{direction}"]}, "camera.crane")


@tool("camera.pan_tilt", "Pan left/right, rise, push/pull or static move for the shot", mutates=True, cost="free",
      inputs={**_SHOT_IN, "move": {"type": "str", "required": True,
                                   "choices": ("pan_left", "pan_right", "rise", "push", "pull", "static", "zoom", "shake")}})
def pan_tilt(project, shot, move):
    return _edit_shot(project, shot, {"move": [move]}, "camera.pan_tilt")


@tool("camera.reframe", "Override composition bands for a shot (subject height fraction, centre/head/eye screen y)",
      mutates=True, cost="free", inputs={**_SHOT_IN, "subject_height": {"type": "list"}, "center_y": {"type": "list"},
                                         "head_y": {"type": "list"}, "eye_y": {"type": "list"},
                                         "off": {"type": "bool", "default": False}})
def reframe(project, shot, subject_height, center_y, head_y, eye_y, off):
    if off:
        comp = False
    else:
        comp = {k: [float(x) for x in v] for k, v in (("tinggi", subject_height), ("pusat_y", center_y),
                                                      ("kepala_y", head_y), ("mata_y", eye_y)) if v}
        if not comp:
            raise ValueError("give at least one band, or --off true")
    return _edit_shot(project, shot, {"composition": comp}, "camera.reframe")


@tool("camera.inspect", "Shot list with frames, camera type, subjects, and the Blender solver/composition report",
      inputs={"project": PROJECT, "shot": SHOT}, cost="free")
def inspect(project, shot):
    pr = proj(project)
    plan = plan_of(pr)
    kf = pr.dir / "build" / "kamera.json"
    kam = json.loads(kf.read_text()) if kf.exists() else {}
    rows = []
    for s in plan["shots"]:
        if shot and s["n"] != int(shot):
            continue
        rows.append({**s, "seconds": round((s["f1"] - s["f0"] + 1) / plan["fps"], 2),
                     "solver": next((r for r in kam.get("shots", []) if r.get("shot") == s["n"]), None),
                     "composition": [r for r in kam.get("komposisi", []) if r.get("shot") == s["n"]][:4]})
    return result("camera.inspect", pr, summary=f"{len(rows)} shot(s)", data={"shots": rows},
                  shot_ids=[shot_label(r) for r in rows])


@tool("camera.check_occlusion", "Face/subject occlusion per shot (wraps qc.occlusion)", inputs={"project": PROJECT},
      cost="cpu_heavy")
def check_occlusion(project):
    from ..registry.tools import run
    r = run("qc.occlusion", project=project, step=2)
    r.tool_id = "camera.check_occlusion"
    return r


@tool("camera.check_continuity", "180-degree rule / screen direction across cuts (wraps qc.continuity)",
      inputs={"project": PROJECT}, cost="free")
def check_continuity(project):
    from ..registry.tools import run
    r = run("qc.continuity", project=project)
    r.tool_id = "camera.check_continuity"
    return r


@tool("camera.preview", "Render the mid frame (or given frame) of one shot as a graded still (local)",
      inputs={**_SHOT_IN, "frame": {"type": "int"}}, mutates=True, cost="gpu_local")
def preview(project, shot, frame):
    from ..registry.tools import run
    pr = proj(project)
    s = shot_by_n(plan_of(pr), shot)
    r = run("render.still", project=project, frames=[frame or (s["f0"] + s["f1"]) // 2])
    r.tool_id = "camera.preview"
    r.shot_ids = [shot_label(s)]
    return r


INTERACT = ("give", "pick", "put", "drink", "eat")


def _beat_of(prod, lid, i):
    for b, ids in (prod.get("beats") or {}).items():
        if lid in (ids if isinstance(ids, list) else [ids]):
            return b
    return "hook" if i == 0 else None


@tool("camera.suggest", "Suggest an objective-driven shot list: each shot gets an `objective` from the creative "
      "profile beat (hook/setup/escalation/explanation/payoff) or the interaction it must show; interaction shots "
      "favour hand+object visibility (side two-shot, never a foreground-head OTS); neighbouring shots never repeat "
      "the same camera+subject. Does not apply unless --apply true.",
      inputs={"project": PROJECT, "apply": {"type": "bool", "default": False}}, cost="free", mutates=False)
def suggest(project, apply):
    from .creative import load as load_profile
    pr = proj(project)
    prod = pr.production()
    if prod is None:
        raise ValueError("camera.suggest works on production.yaml projects")
    prof = load_profile(pr.meta.get("creative_profile", "cinematic_narrative")) or {}
    cam_obj = prof.get("camera", {})
    cast = list((prod.get("cast") or {}).keys())
    acts = prod.get("actions") or []
    shots = []
    lines = [l if isinstance(l, dict) else {"text": l} for l in prod.get("narration") or []]

    def add(sh):
        prev = shots[-1] if shots else None
        if prev and prev.get("camera") == sh.get("camera") and prev.get("subject") == sh.get("subject") \
                and "hand" in sh.get("objective", ""):           # interaction: keep the readable framing, vary angle
            sh = {**sh, "angle": float(prev.get("angle", 0) or 0) + 25,
                  "objective": sh["objective"] + " (angle varied from the neighbour)"}
        elif prev and prev.get("camera") == sh.get("camera") and prev.get("subject") == sh.get("subject"):
            alt = {"medium": "medium_closeup", "medium_closeup": "medium", "full": "wide", "closeup": "medium",
                   "over_shoulder": "medium"}.get(sh["camera"], "medium")
            if "feet" in sh.get("objective", "") and alt not in ("full", "wide"):
                alt = "wide"
            sh = {**sh, "camera": alt, "objective": sh.get("objective", "") + " (varied: neighbour had the same framing)"}
        shots.append(sh)

    for i, l in enumerate(lines):
        lid = l.get("id", f"n{i + 1}")
        spk = l.get("speaker")
        beat = next((a for a in acts if str(a.get("from", "")).split(":")[0] == lid
                     and a.get("do") in INTERACT + ("walk", "sit")), None)
        bname = _beat_of(prod, lid, i)
        bo = cam_obj.get(bname or "", {})
        subj = (beat or {}).get("who") or spk or (cast[i % len(cast)] if cast else None)
        if beat and beat["do"] == "give":
            add({"start": lid, "camera": "medium", "subject": beat["who"], "toward": beat.get("to"), "angle": 30,
                 "objective": f"show the {beat.get('object', 'object')} pass hand to hand: both hands + object in "
                              f"frame, receiver not in back view"})
        elif beat and beat["do"] in INTERACT:
            add({"start": lid, "camera": "medium", "subject": beat["who"],
                 "objective": f"{beat['do']} readable: hand, object and surface/mouth in frame"})
        elif beat and beat["do"] == "walk":
            add({"start": lid, "camera": "full", "subject": beat["who"], "objective": "travel readable (feet in frame)"})
        elif i == 0:
            cam = (bo.get("prefer") or ["establishing"])[0]
            add({"start": lid, "camera": cam, "subject": subj,
                 "objective": bo.get("objective", "establish place and character")})
        elif spk:
            other = next((c for c in cast if c != spk), None)
            if other and i % 2:
                add({"start": lid, "camera": "over_shoulder", "subject": other, "toward": spk,
                     "objective": f"{spk} speaks; listener reaction framed"})
            else:
                add({"start": lid, "camera": "medium_closeup", "subject": spk, "objective": f"{spk} speaks"})
        else:
            cam = (bo.get("prefer") or ["medium" if len(cast) < 2 else "full"])[0]
            sh = {"start": lid, "camera": cam, "subject": subj, "objective": bo.get("objective", "story beat readable")}
            if len(cast) >= 2 and cam in ("full", "medium"):
                sh["toward"] = cast[(i + 1) % len(cast)]
            add(sh)
    if len(lines) > 1:
        last = lines[-1]
        w = last["text"].split()
        add({"start": f"{last.get('id', f'n{len(lines)}')}:{w[max(0, len(w) // 2)].strip(',.!?')}",
             "camera": "ending", "subject": shots[-1].get("subject"), "hold": 0.6,
             "objective": cam_obj.get("payoff", {}).get("objective", "final image")})
    shots = [{k: v for k, v in s.items() if v is not None} for s in shots]
    res = result("camera.suggest", pr, summary=f"{len(shots)} suggested shots (objective-driven, profile "
                 f"{prof.get('id', 'none')})", data={"shots": shots, "yaml": yaml.safe_dump({"shots": shots}, sort_keys=False)},
                 warnings=["heuristic suggestion: review word cues (mid-line cuts) and staging before use; "
                           "`objective` is studio metadata (not compiled) used by reviews"])
    if apply:
        with ProductionEdit(pr, "camera_suggest") as doc:
            doc["shots"] = shots
        res.artifacts.append(rel(pr.production_file))
    return res


def _candidates_default(entry):
    a = float(entry.get("angle", 0) or 0)
    c = [{}, {"angle": a + 25}, {"angle": a - 25}]
    if entry.get("camera") in ("medium", "full") and entry.get("toward"):
        c.append({"camera": "over_shoulder", "subject": entry["toward"], "toward": entry.get("subject")})
    elif entry.get("camera") in ("medium", "full", "wide"):
        c.append({"camera": "medium_closeup"})
    return c


@tool("camera.compare", "Compare camera candidates for ONE shot without re-rendering the episode: each candidate is "
      "planned + built in a temp workspace (exact: solver, composition, sprite views) and its mid frame rendered",
      inputs={**_SHOT_IN, "candidates": {"type": "str", "help": "JSON list of shot overrides (production vocabulary); "
                                                                  "default: current, angle +/-25, alt framing"},
              "pct": {"type": "int", "default": 40}, "samples": {"type": "int", "default": 12},
              "apply": {"type": "int", "help": "candidate index to write into production.yaml (after viewing)"}},
      mutates=False, cost="gpu_local", artifacts=("output/camera_compare_shotNNN.png",),
      example="python -m studio tools run camera.compare --project ep1 --shot 5")
def compare(project, shot, candidates, pct, samples, apply):
    import make as M
    from engine import plan as planner
    pr = proj(project)
    prod = pr.production()
    if prod is None:
        raise ValueError("camera.compare works on production.yaml projects")
    base_entry = shot_entry(prod, shot)
    cands = json.loads(candidates) if candidates else _candidates_default(base_entry)
    if apply is not None:
        ov = cands[int(apply)]
        return _edit_shot(project, shot, ov, "camera.compare")
    led = Ledger(pr)
    try:
        led.check("gpu_local", len(cands) * 1.0, "camera.compare")
    except BudgetExceeded as e:
        return result("camera.compare", pr, status="BLOCKED_BUDGET", qc_status="NOT_TESTED", summary=str(e))
    st = S.get(pr.style)
    story = pr.story()
    plan0 = plan_of(pr)
    s0 = shot_by_n(plan0, shot)
    tmp = Path(tempfile.mkdtemp(prefix=f"camcmp_{pr.id}_", dir=str(ROOT / "cache")))
    t0 = time.time()
    tiles = []
    try:
        for i, ov in enumerate(cands):
            p2 = copy.deepcopy(prod)
            shot_entry(p2, shot).update(ov)
            data = CC.Compiler(st).compile(p2, st.character_presets())
            story.data = data
            plan = planner.build_plan(story)
            s = shot_by_n(plan, shot)
            mid = (s["f0"] + s["f1"]) // 2
            d = tmp / f"c{i}"
            d.mkdir()
            (d / "plan.json").write_text(json.dumps(plan))
            r = subprocess.run([M.blender(), "-b", "-P", str(ROOT / "engine/blender_build.py"), "--", str(d / "plan.json"),
                                str(d / "scene.blend"), f"compare{i}"], capture_output=True, text=True, env=M.GPU_ENV)
            if "SCENE_OK" not in r.stdout:
                tiles.append((ov, None, "build failed: " + (r.stdout + r.stderr)[-300:]))
                continue
            subprocess.run([M.blender(), "-b", str(d / "scene.blend"), "--python", str(ROOT / "engine/bl_render_opts.py"),
                            "-P", str(ROOT / "studio/backends/bl_checks.py"), "--", "stills", str(d), str(pct), str(samples),
                            f"still.png:{mid}"], capture_output=True, text=True, env=M.GPU_ENV)
            raw = d / "still.png"
            if raw.exists():
                g = d / "graded.png"
                M.grade_still(story, raw, g)
                tiles.append((ov, g, f"f{mid}"))
            else:
                tiles.append((ov, None, "render failed"))
        dt = time.time() - t0
        led.record("camera.compare", "gpu_local", dt, shot=shot, candidates=len(cands))
        ims = [Image.open(g).convert("RGB") for _, g, _ in tiles if g]
        if not ims:
            raise RuntimeError("no candidate rendered: " + "; ".join(n for _, _, n in tiles))
        w, h = ims[0].size
        font = ImageFont.truetype(str(FONT), max(14, w // 22))
        sheet = Image.new("RGB", (w * len(tiles), h + 70), (24, 24, 28))
        k = 0
        for i, (ov, g, note) in enumerate(tiles):
            if g:
                sheet.paste(ims[k], (i * w, 70)); k += 1
            lab = f"[{i}] " + (json.dumps(ov) if ov else "current")
            ImageDraw.Draw(sheet).text((i * w + 6, 4), lab[:60], font=font, fill=(255, 212, 0))
            ImageDraw.Draw(sheet).text((i * w + 6, 36), note[:60], font=font, fill=(230, 230, 230))
        out = pr.dir / "output" / f"camera_compare_shot{int(shot):03d}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    from ..core import evidence as EV, policy
    from ._common import build_id
    ev = EV.archive(pr, out, build_id(pr), "camera_compare")
    policy.record_experiment(pr, "camera.compare", {"shot": shot, "candidates": cands, "sheet": ev["path"]})
    res = result("camera.compare", pr, shot_ids=[shot_label(s0)], summary=f"{len(tiles)} candidate(s) in {dt:.0f}s -> {ev['path']}",
                 artifacts=[ev["path"], rel(out)], data={"candidates": cands},
                 resource_usage={"wall_seconds": round(dt, 1), "location": "local"})
    res.add(Finding("camera_choice", "NOT_TESTED", "INFO", "pick a candidate by looking at the sheet, then apply it with "
                    f"--apply <index>", artifacts=[rel(out)], kind="perceptual"))
    return res
