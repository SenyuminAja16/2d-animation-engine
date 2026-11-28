"""render.event_sheet -- event-based visual evidence (Studio v1.1).

The contact sheet shows ONE mid frame per shot; the pilot's failed handover (f390-402) sat between two samples.
The event sheet samples around what happens instead, derived from the compiled timeline and the engine's semantic
records: interaction windows (before / contact / transfer / after), camera cuts (last frame / first frame), walks,
sit/stand, and expression changes. Critical interaction windows are sampled first and densest.

Frames come from already rendered frames of the SAME build when they exist (free, provenance-checked); otherwise
they are rendered as low-resolution local stills (gpu_local budget). Nothing renders on a remote GPU.
The sheet is archived under studio/evidence/<build>/event_sheet/ and its windows can be cited by qc.review --window.
"""
from __future__ import annotations

import json
import time

from PIL import Image, ImageDraw, ImageFont

from engine.common import ROOT

from ..core import evidence as EV
from ..core.budget import BudgetExceeded, Ledger
from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, build_id, plan_of, proj, rel, result

FONT = ROOT / "assets/fonts/Poppins-Bold.ttf"
EMOTIONS = ("surprised", "kaget", "sad", "sedih", "angry", "marah", "shock", "takut", "scared", "cry")


def plan_events(plan, inter=None, production=None, max_frames=24, window=None):
    """-> list of rows {id, kind, label, frames, critical, shots}; pure (tested without Blender)"""
    rows = []
    end = plan["end"]
    clamp = lambda fs: sorted({min(end, max(1, int(f))) for f in fs})
    if inter is not None:
        from .qc_interaction import evaluate
        _f, wins = evaluate(inter, plan, production)
        for w in wins:
            a, b = w["frames"]
            if w["kind"] == "give":
                fx = w["transfer"]
                fr = [a, fx - 6, fx - 2, fx, fx + 3, fx + 8, b]
                lab = f"GIVE {w['action_id']} {w['prop']} (transfer f{fx})"
            else:
                fr = [a, (a + b) // 2, b]
                lab = f"{w['kind'].upper()} {w['action_id']} {w['prop']}"
            rows.append({"id": w["id"], "kind": w["kind"], "label": lab, "frames": clamp(fr), "critical": w["critical"],
                         "shots": w["shots"], "priority": 0 if w["critical"] else 1})
    shots = plan.get("shots", [])
    for s0, s1 in zip(shots, shots[1:]):
        rows.append({"id": f"cut:{s0['n']}-{s1['n']}", "kind": "cut", "label": f"CUT shot {s0['n']} -> {s1['n']}",
                     "frames": clamp([s0["f1"], s1["f0"]]), "critical": False,
                     "shots": [f"shot_{s0['n']:03d}", f"shot_{s1['n']:03d}"], "priority": 2})
    for c in plan.get("characters", []):
        for a, b in c.get("walking") or []:
            rows.append({"id": f"walk:{c['name']}@{a}", "kind": "walk", "label": f"WALK {c['name']}",
                         "frames": clamp([a, (a + b) // 2, b]), "critical": False, "shots": [], "priority": 3})
        for ra in c.get("rig_acts") or []:
            if ra.get("type") in ("sit", "stand") and ra["f0"] > 1:
                rows.append({"id": f"{ra['type']}:{c['name']}@{ra['f0']}", "kind": ra["type"],
                             "label": f"{ra['type'].upper()} {c['name']}", "frames": clamp([ra["f0"] - 4, ra["f0"] + 8]),
                             "critical": False, "shots": [], "priority": 3})
        seen = None
        for f, v in sorted(c.get("events") or [], key=lambda e: e[0]):
            if any(e in str(v) for e in EMOTIONS) and v != seen:
                rows.append({"id": f"expr:{c['name']}@{f}", "kind": "expression", "label": f"EXPRESSION {c['name']} {v}",
                             "frames": clamp([f + 3]), "critical": False, "shots": [], "priority": 4})
            seen = v
    if window:
        rows = [r for r in rows if r["id"] == window]
    rows.sort(key=lambda r: (r["priority"], r["frames"][0]))
    out, n = [], 0
    for r in rows:
        if n + len(r["frames"]) > max_frames and not (r["critical"] and n == 0):
            if r["critical"]:                       # critical windows are never silently dropped
                r = {**r, "frames": r["frames"][: max(2, max_frames - n)], "truncated": True}
            else:
                continue
        out.append(r)
        n += len(r["frames"])
    for r in out:
        r["shots"] = r["shots"] or [f"shot_{s['n']:03d}" for s in shots if any(s["f0"] <= f <= s["f1"] for f in r["frames"])]
    return out


def _frame_source(pr, bid, frames):
    """rendered frames of the same build (provenance index) -> {frame: path}"""
    fr = pr.dir / "build" / "frames_penuh"
    if not fr.exists():
        return {}
    try:
        from engine import provenance as PV
        idx = PV.read_index(fr)
    except Exception:                                    # noqa: BLE001
        idx = {}
    out = {}
    for f in frames:
        p = fr / f"f_{f:04d}.png"
        if p.exists() and (idx.get(str(f)) or {}).get("build_id") == bid:
            out[f] = p
    return out


def compose(rows, images, out, title):
    tw, th = 216, 384
    font = ImageFont.truetype(str(FONT), 15)
    font_s = ImageFont.truetype(str(FONT), 12)
    cols = max(len(r["frames"]) for r in rows)
    W = tw * cols
    H = 34 + sum(th + 26 for _ in rows)
    sheet = Image.new("RGB", (W, H), (22, 22, 26))
    d = ImageDraw.Draw(sheet)
    d.text((6, 6), title[:140], font=font, fill=(240, 240, 240))
    y = 34
    for r in rows:
        col = (255, 120, 90) if r["critical"] else (255, 212, 0)
        d.text((6, y + 3), (r["label"] + ("  [CRITICAL]" if r["critical"] else "") + f"  {','.join(r['shots'][:3])}")[:150],
               font=font_s, fill=col)
        y += 22
        for i, f in enumerate(r["frames"]):
            im = images.get(f)
            x = i * tw
            if im is not None:
                sheet.paste(im.convert("RGB").resize((tw, th)), (x, y))
            else:
                d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(90, 90, 90))
                d.text((x + 8, y + th // 2), "not available", font=font_s, fill=(150, 150, 150))
            d.rectangle([x, y, x + 64, y + 18], fill=(0, 0, 0))
            d.text((x + 3, y + 2), f"f{f}", font=font_s, fill=(255, 255, 255))
        y += th + 4
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=86)
    return out


@tool("render.event_sheet", "Event-based review sheet: frames before/at/after interactions (give/pick/drink...), camera "
      "cuts, walks, sit/stand and expression changes, derived from the compiled timeline + engine records. Uses "
      "rendered frames of the same build when present, else low-res local stills.",
      inputs={"project": PROJECT, "max_frames": {"type": "int", "default": 28},
              "window": {"type": "str", "help": "only this window id (e.g. win:actions[4]:kopi_sam_0)"},
              "pct": {"type": "int", "default": 35, "help": "still resolution percent when rendering"},
              "samples": {"type": "int", "default": 8}},
      mutates=True, cost="gpu_local", artifacts=("studio/evidence/<build>/event_sheet/<sha>_<id>_events.jpg",),
      example="python -m studio tools run render.event_sheet --project ep1")
def event_sheet(project, max_frames, window, pct, samples):
    pr = proj(project)
    plan = plan_of(pr)
    bid = build_id(pr)
    fi = pr.dir / "build" / "interaksi.json"
    inter = json.loads(fi.read_text()) if fi.exists() else None
    if inter is not None and inter.get("build_id") not in (None, bid):
        return result("render.event_sheet", pr, status="ERROR", qc_status="NOT_TESTED",
                      summary=f"interaksi.json is from build {inter.get('build_id')}, manifest says {bid}: rebuild")
    rows = plan_events(plan, inter, pr.production() if pr.production_file.exists() else None, max_frames, window)
    if not rows:
        return result("render.event_sheet", pr, status="SKIPPED", qc_status="NOT_TESTED", summary="no events found")
    frames = sorted({f for r in rows for f in r["frames"]})
    src = _frame_source(pr, bid, frames)
    todo = [f for f in frames if f not in src]
    t0 = time.time()
    rendered = []
    if todo:
        from ..backends import legacy as L
        from .render import _sec_per_still
        led = Ledger(pr)
        try:
            led.check("gpu_local", len(todo) * _sec_per_still(pct, samples) / 60, "render.event_sheet")
        except BudgetExceeded as e:
            return result("render.event_sheet", pr, status="BLOCKED_BUDGET", qc_status="NOT_TESTED", summary=str(e))
        outs = L.stills(pr.story(), todo, pct, samples)
        led.record("render.event_sheet", "gpu_local", time.time() - t0, frames=len(todo), pct=pct, samples=samples)
        for f, o in zip(todo, outs):
            if o.exists():
                src[f] = o
                rendered.append(f)
    images = {f: Image.open(p) for f, p in src.items()}
    tmp = pr.dir / "output" / f"{pr.id}_events.jpg"
    compose(rows, images, tmp, f"{pr.id}  build {bid}  event sheet  ({len(frames)} frames: "
                                f"{len(frames) - len(rendered)} from rendered frames, {len(rendered)} new stills)")
    ev = EV.archive(pr, tmp, bid, "event_sheet")
    (pr.state / "evidence" / str(bid) / "event_sheet" / (ev["path"].rsplit("/", 1)[-1] + ".json")).write_text(
        json.dumps({"rows": rows, "sources": {str(f): rel(p) for f, p in src.items()}, "build_id": bid}, indent=1))
    res = result("render.event_sheet", pr, summary=f"{len(rows)} event window(s), {len(frames)} frames "
                 f"({len(rendered)} rendered now) -> {ev['path']}", artifacts=[ev["path"]],
                 data={"windows": [{"id": r["id"], "kind": r["kind"], "frames": r["frames"], "critical": r["critical"],
                                    "shots": r["shots"]} for r in rows], "evidence": ev,
                       "next": "look at the sheet, then qc.review --window <id> --evidence " + ev["path"]},
                 resource_usage={"wall_seconds": round(time.time() - t0, 1), "frames_extracted": len(frames) - len(rendered),
                                 "stills_rendered": len(rendered)})
    res.add(Finding("event_review", "NOT_TESTED", "INFO", "perceptual review pending for "
                    f"{sum(1 for r in rows if r['critical'])} critical window(s)", artifacts=[ev["path"]], kind="perceptual"))
    return res
