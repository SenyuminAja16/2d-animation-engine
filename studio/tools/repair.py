"""repair.* tools: scoped, reversible, budget-limited corrections (episode config only -- never engine code)"""
from __future__ import annotations

import json
import shutil

from ..core.budget import BudgetExceeded, Ledger
from ..core.edit import ProductionEdit, shot_entry
from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, SHOT, ToolResult, plan_of, proj, rel, result, shot_by_n, shot_label

# finding check prefix -> ordered repair recipes (production-level edits); text for the operator/AI
RECIPES = {
    "camera_clipping": ["repair.camera: distance +0.2 or angle +/-15 (move the camera out of the wall/prop)",
                        "camera.compose: change camera type to a tighter lens shot (medium_closeup)"],
    "occlusion": ["repair.camera: angle +/-20 so the face clears the occluder", "scene.move: shift the occluding prop",
                  "use an over_shoulder from the other side"],
    "contact_sheet": ["face cut at the side edge: repair.camera distance +0.25 (smaller head, lead room fits) or "
                      "camera.compose a wider type"],
    "framing": ["camera.reframe: adjust subject_height / head_y bands", "repair.camera: distance -/+0.15"],
    "continuity:180_line": ["repair.camera: flip the sign of 'angle' on the second shot so both stay on one side",
                            "insert a neutral shot (closeup/insert) between the two"],
    "continuity:prop_jump_at_cut": ["accept (known limitation) or cut to an insert shot of the object"],
    "flicker": ["repair.lighting: reduce fill/bloom; check z_fighting near the flicker frame",
                "qc.z_fighting then scene.move/remove the coplanar prop"],
    "z_fighting": ["scene.move / scene.remove one of the coplanar props (only if visible in a shot)"],
    "grip": ["repair.interaction: use the other hand (hand: left/right)", "reposition the receiver closer (repair.blocking)",
             "cover the interaction with an insert/two-shot where it reads clearly"],
    "collision": ["repair.blocking: move characters 0.1-0.2 m apart / away from the table edge"],
    "body_intersection": ["repair.blocking: move the character or prop 0.15 m"],
    "seating": ["start the character on the seat anchor; do not walk-then-sit (unsupported)"],
    "foot_sliding": ["add a walk action covering the translation, or remove the position change"],
    "black_crush": ["grade.apply: lift_blacks 0.03 for the shot"], "highlights": ["grade.apply: brightness -0.03"],
    "action_unsupported": ["rewrite the beat with the composition recipe or fallback given in the finding"],
}


@tool("repair.suggest", "List open defects (stable ids) from the latest QC report with recipes, attempts used and the "
      "limit (does not change anything)", inputs={"project": PROJECT}, cost="free",
      example="python -m studio tools run repair.suggest --project ep1")
def suggest(project):
    from ..core import policy, qcstore
    pr = proj(project)
    rep = qcstore.latest_report(pr)
    if not rep:
        return result("repair.suggest", pr, status="SKIPPED", qc_status="NOT_TESTED", summary="no qc report: run qc.report first")
    opn = policy.open_defects(pr)
    out = []
    for did, d in sorted(opn.items(), key=lambda kv: (kv[1]["severity"] != "BLOCKER", kv[0])):
        key = next((k for k in RECIPES if d["check"].startswith(k) or k in d["check"]), None)
        f = next((x for x in rep["findings"] if policy.defect_id(x) == did), {})
        recipes = list((f.get("data") or {}).get("recovery") or []) + RECIPES.get(key, ["manual review"])
        n, lim = policy.attempts(pr, did), policy.repair_limit(pr, did)
        out.append({"defect": did, "severity": d["severity"], "shots": d["shots"], "message": d["message"],
                    "recipes": recipes, "attempts_used": n, "limit": lim,
                    "state": "LIMIT_REACHED: report with evidence; further attempts need the user's explicit approval"
                    if n >= lim else f"{lim - n} attempt(s) left"})
    minors = sum(1 for f in rep["findings"] if f["status"] in ("FAIL", "WARN") and f["severity"] == "MINOR")
    return result("repair.suggest", pr, summary=f"{len(out)} open BLOCKER/MAJOR defect(s) (report {rep.get('build_id')}); "
                  f"{minors} MINOR left as acceptable", suggested_repairs=out,
                  data={"note": "attempts are counted by what an edit changes (any tool or hand edit), not by tool name"})


_DEFECT = {"type": "str", "help": "defect id from repair.suggest (optional: edits are attributed to overlapping open "
                                 "defects automatically)"}
_CHECK = {"type": "str", "help": "deprecated free-text label (v1.0); recorded as the reason, never used for counting"}


def _attempt_note(res):
    m = (res or {}).get("mutation") or {}
    ds = m.get("defects") or []
    return ", ".join(f"{d['id']} attempt {d['attempt']}/{d['limit']}" for d in ds) or "no open defect in scope"


@tool("repair.camera", "Nudge one shot's camera (angle/distance/height/lens deltas) -- counts as a repair attempt",
      inputs={"project": PROJECT, "shot": {**SHOT, "required": True}, "check": _CHECK, "defect": _DEFECT,
              "angle": {"type": "float", "default": 0.0}, "distance": {"type": "float", "default": 0.0},
              "height": {"type": "float", "default": 0.0}, "lens": {"type": "float"}},
      mutates=True, cost="free")
def repair_camera(project, shot, check, defect, angle, distance, height, lens):
    pr = proj(project)
    ed = ProductionEdit(pr, f"repair_shot{shot}", intent="repair", defect=defect, reason=check)
    with ed as doc:
        e = shot_entry(doc, shot)
        if angle:
            e["angle"] = round(float(e.get("angle", 0) or 0) + angle, 2)
        if distance:
            e["distance"] = round(float(e.get("distance", 1.0) or 1.0) + distance, 3)
        if height:
            e["height"] = round(float(e.get("height", 0) or 0) + height, 3)
        if lens:
            e["lens"] = lens
        new = dict(e)
    return result("repair.camera", pr, shot_ids=[f"shot_{int(shot):03d}"], summary=f"{_attempt_note(ed.result)}: shot {shot} -> {new}",
                  artifacts=[rel(pr.production_file)],
                  suggested_repairs=["repair.preview to check the still, then repair.rerender_affected"])


@tool("repair.blocking", "Move a cast member's start position by a delta (counts as a repair attempt)", mutates=True,
      cost="free", inputs={"project": PROJECT, "name": {"type": "str", "required": True}, "dx": {"type": "float", "default": 0.0},
                           "dy": {"type": "float", "default": 0.0}, "check": _CHECK, "defect": _DEFECT})
def repair_blocking(project, name, dx, dy, check, defect):
    pr = proj(project)
    ed = ProductionEdit(pr, f"repair_{name}", intent="repair", defect=defect, reason=check)
    with ed as doc:
        c = (doc.get("cast") or {}).get(name)
        if c is None:
            raise ValueError(f"no cast member {name}")
        c["position"] = [round(c["position"][0] + dx, 3), round(c["position"][1] + dy, 3)]
        new = c["position"]
    return result("repair.blocking", pr, summary=f"{_attempt_note(ed.result)}: {name} -> {new}", artifacts=[rel(pr.production_file)],
                  warnings=["position change affects every shot with this character: whole-scene rebuild"])


@tool("repair.lighting", "Switch the lighting preset or scale the camera fill light (counts as a repair attempt)",
      mutates=True, cost="free", inputs={"project": PROJECT, "preset": {"type": "str"}, "fill_light": {"type": "float"},
                                         "check": _CHECK, "defect": _DEFECT})
def repair_lighting(project, preset, fill_light, check, defect):
    from ..core import compile as CC
    pr = proj(project)
    if preset and preset not in CC.LIGHTING:
        raise ValueError(f"preset must be one of {', '.join(CC.LIGHTING)}")
    ed = ProductionEdit(pr, "repair_lighting", intent="repair", defect=defect, reason=check)
    with ed as doc:
        s = doc.setdefault("setting", {})
        if preset:
            s["lighting"] = preset
        if fill_light is not None:
            s["fill_light"] = fill_light
    return result("repair.lighting", pr, summary=f"{_attempt_note(ed.result)}: lighting {preset or ''} fill {fill_light}",
                  artifacts=[rel(pr.production_file)])


@tool("repair.interaction", "Change the hand used by an action or its target anchor (counts as a repair attempt)",
      mutates=True, cost="free", inputs={"project": PROJECT, "action": {"type": "int", "required": True, "help": "index in actions (0-based)"},
                                         "hand": {"type": "str", "choices": ("left", "right")}, "at": {"type": "str"},
                                         "check": _CHECK, "defect": _DEFECT})
def repair_interaction(project, action, hand, at, check, defect):
    pr = proj(project)
    ed = ProductionEdit(pr, f"repair_action{action}", intent="repair", defect=defect, reason=check)
    with ed as doc:
        a = (doc.get("actions") or [])[int(action)]
        if hand:
            a["hand"] = hand
        if at:
            a["at"] = at
        new = dict(a)
    return result("repair.interaction", pr, summary=f"{_attempt_note(ed.result)}: action {action} -> {new}", artifacts=[rel(pr.production_file)])


@tool("repair.preview", "Rebuild plan+scene after a repair and render a still of each affected shot (local)",
      inputs={"project": PROJECT, "shots": {"type": "list", "required": True}}, mutates=True, cost="gpu_local")
def repair_preview(project, shots):
    from ..registry.tools import run
    r = run("pipeline.run", project=project, stages=["voice", "characters", "plan", "scene"])
    if r.status != "OK":
        return r
    pr = proj(project)
    plan = plan_of(pr)
    frames = [(shot_by_n(plan, n)["f0"] + shot_by_n(plan, n)["f1"]) // 2 for n in shots]
    s = run("render.still", project=project, frames=frames)
    s.tool_id = "repair.preview"
    return s


@tool("repair.rollback", "Restore production/story/project files from a snapshot (default: the latest)",
      inputs={"project": PROJECT, "snapshot": {"type": "str", "help": "snapshot folder name"}}, mutates=True, cost="free")
def rollback(project, snapshot):
    pr = proj(project)
    snaps = pr.snapshots()
    if not snaps:
        raise ValueError("no snapshots")
    src = next((s for s in snaps if s.name == snapshot), None) if snapshot else snaps[-1]
    if src is None:
        raise ValueError(f"snapshot {snapshot} not found; have {[s.name for s in snaps][-10:]}")
    from ..core import policy
    policy.sync_out_of_band(pr)
    before = pr.production_file.read_text() if pr.production_file.exists() else ""
    pr.snapshot("before_rollback")
    restored = []
    for f in ("project.yaml", "production.yaml", "story.yaml"):
        if (src / f).exists():
            shutil.copy2(src / f, pr.dir / f)
            restored.append(f)
    after = pr.production_file.read_text() if pr.production_file.exists() else ""
    pr.meta = proj(project).meta
    rec = policy.record_rollback(pr, src.name, before, after)
    return result("repair.rollback", pr, summary=f"restored {restored} from {src.name} ({rec['mutation_id']}; attempt "
                  f"history kept)", artifacts=restored)


@tool("repair.rerender_affected", "Rebuild the scene, reuse every cached frame whose per-frame scene fingerprint is "
      "unchanged, and render only the frames that changed", inputs={"project": PROJECT, "colab": {"type": "bool", "default": False}},
      mutates=True, cost="gpu_remote")
def rerender_affected(project, colab):
    from ..registry.tools import run
    pr = proj(project)
    r = run("pipeline.run", project=project, stages=["voice", "characters", "plan", "scene"])
    if r.status != "OK":
        return r
    from ..core import gate as G
    try:                                                  # same final-render gate as render.final, before any reuse
        G.require(pr, "final_render")
    except G.GateBlocked as e:
        return result("repair.rerender_affected", pr, status="BLOCKED_BUDGET", qc_status="NOT_TESTED", summary=str(e),
                      errors=[str(e)])
    reuse = run("cache.reuse_frames", project=project)
    if reuse.status != "OK":
        return reuse
    missing = reuse.data.get("to_render", [])
    if not missing:
        reuse.tool_id = "repair.rerender_affected"
        reuse.summary = "all frames reused (fingerprints match): nothing to render"
        return reuse
    plan = plan_of(pr)
    from .render import _render_frames
    rr = _render_frames("repair.rerender_affected", pr, missing, colab)
    if isinstance(rr, ToolResult):
        return rr
    dt, loc, warn = rr
    return result("repair.rerender_affected", pr, summary=f"reused {reuse.metrics.get('reused', 0)} frame(s), rendered "
                  f"{len(missing)} ({loc})", shot_ids=sorted({shot_label(s) for s in plan["shots"]
                                                              if any(s["f0"] <= f <= s["f1"] for f in missing)}),
                  warnings=warn, resource_usage={"wall_seconds": round(dt, 1), "location": loc})
