"""creative.* -- creative profiles (HOW a story is told), independent of the visual style pack (Studio v1.1).

creative_profiles/<id>/profile.yaml   structure beats, pacing, camera intent per beat, lighting/sound rules, checks
project.yaml: creative_profile: <id>  (default cinematic_narrative)
"""
from __future__ import annotations

import json

import yaml

from engine.common import ROOT

from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, ToolResult, proj, rel, result

PROFILES = ROOT / "creative_profiles"
TTS_WPS = 2.75                                   # estimate before TTS exists (en-US neural voices at +0 %)


def load(pid):
    f = PROFILES / pid / "profile.yaml"
    if not f.exists():
        return None
    d = yaml.safe_load(f.read_text())
    d["dir"] = str((PROFILES / pid).relative_to(ROOT))
    return d


def available():
    return sorted(p.name for p in PROFILES.iterdir() if (p / "profile.yaml").exists()) if PROFILES.exists() else []


def _lines(pr):
    """[(id, text, start_s, dur_s, measured)] from the TTS timeline, else estimated from word count"""
    tf = pr.dir / "build" / "audio" / "timeline.json"
    if tf.exists():
        tl = json.loads(tf.read_text())
        return [(l["id"], l["text"], l["start"], l["dur"], True) for l in tl["lines"]], tl["total"]
    prod = pr.production() or {}
    out, t = [], 0.0
    for i, l in enumerate(prod.get("narration") or []):
        l = {"text": l} if isinstance(l, str) else l
        d = len(l.get("text", "").split()) / TTS_WPS
        out.append((l.get("id", f"n{i + 1}"), l.get("text", ""), t, d, False))
        t += d + 0.45
    return out, t


def evaluate(pr, prof):
    """pure checks of production.yaml (+ timeline/plan when present) against the profile -> [Finding]"""
    fs = []
    prod = pr.production() or {}
    lines, total = _lines(pr)
    measured = bool(lines and lines[0][4])
    tag = "measured (TTS timeline)" if measured else f"ESTIMATED at {TTS_WPS} w/s (run plan for TTS timing)"
    hook = next((b for b in prof.get("structure", []) if b["id"] == "hook"), None)
    if lines and hook:
        d = lines[0][3]
        st = "PASS" if d <= hook["max_s"] else "WARN"
        fs.append(Finding("creative:hook_length", st, "INFO" if st == "PASS" else "MAJOR",
                          f"hook line {lines[0][0]} lasts {d:.1f}s ({tag}); profile max {hook['max_s']}s. "
                          f"Rule: {hook['rule']}", data={"line": lines[0][0], "seconds": round(d, 2)}))
    pace = prof.get("pacing", {})
    if lines:
        words = sum(len(t.split()) for _i, t, *_ in lines)
        speech = sum(l[3] for l in lines) or 1
        wps = words / speech
        lo, hi = pace.get("narration_words_per_s", [2.6, 4.0])
        st = "PASS" if lo <= wps <= hi else "WARN"
        fs.append(Finding("creative:narration_pace", st if measured else "NOT_TESTED", "INFO" if st == "PASS" else "MINOR",
                          f"{wps:.2f} words/s while speaking ({tag}); profile {lo}-{hi}"))
        dlo, dhi = pace.get("target_duration_s", [25, 60])
        st = "PASS" if dlo <= total <= dhi else "WARN"
        fs.append(Finding("creative:duration", st, "INFO" if st == "PASS" else "MAJOR",
                          f"{total:.1f}s ({tag}); profile {dlo}-{dhi}s"))
    beats = prod.get("beats") or {}
    order = [b["id"] for b in prof.get("structure", [])]
    if not beats:
        fs.append(Finding("creative:beat_order", "NOT_TESTED", "MINOR", "production.yaml has no `beats:` map "
                          "(beat id -> line ids); structure not verifiable: " + " -> ".join(order)))
    else:
        ids = [l[0] for l in lines]
        pos = {b: min((ids.index(x) for x in v if x in ids), default=None) for b, v in beats.items()}
        missing = [b["id"] for b in prof["structure"] if not b.get("optional") and pos.get(b["id"]) is None]
        seq = [b for b in order if pos.get(b) is not None]
        ok_order = [pos[b] for b in seq] == sorted(pos[b] for b in seq)
        st = "PASS" if not missing and ok_order else "WARN"
        fs.append(Finding("creative:beat_order", st, "INFO" if st == "PASS" else "MAJOR",
                          ("beats in profile order" if ok_order else "beats out of order: " + ", ".join(seq))
                          + (f"; missing {missing}" if missing else "")))
    pf = pr.dir / "build" / "plan.json"
    if pf.exists():
        plan = json.loads(pf.read_text())
        fps = plan.get("fps", 30)
        lo, hi = pace.get("visual_change_every_s", [1.5, 4.0])
        mx = pace.get("max_static_shot_s", 5.0)
        moving = {i for i, s in enumerate(prod.get("shots") or []) if s.get("move")}
        long = [(s["n"], (s["f1"] - s["f0"] + 1) / fps) for i, s in enumerate(plan["shots"])
                if (s["f1"] - s["f0"] + 1) / fps > mx and i not in moving]
        mean = plan["end"] / fps / max(1, len(plan["shots"]))
        st = "PASS" if not long and mean <= hi * 1.5 else "WARN"
        fs.append(Finding("creative:visual_change_cadence", st, "INFO" if st == "PASS" else "MINOR",
                          f"{len(plan['shots'])} shots, mean {mean:.1f}s per shot; static shots > {mx}s without a "
                          f"camera move: {[f'shot {n} ({d:.1f}s)' for n, d in long] or 'none'}. Profile: a visual "
                          f"change every {lo}-{hi}s (cut, move, insert).",
                          shot_ids=[f"shot_{n:03d}" for n, _ in long]))
        bad, unresolved, checked = [], [], 0
        for i, a in enumerate(prod.get("actions") or []):
            if a.get("do") not in ("give", "pick", "put", "drink", "eat"):
                continue
            s = _shot_at(plan, _cue_frame(pr, a.get("from")))    # the shot that is on screen when the action starts
            if s is None:
                unresolved.append(f"actions[{i}] {a['do']} (from: {a.get('from')!r})")
                continue
            checked += 1
            if s["kamera"] in ("establishing", "wide", "ending"):
                bad.append(f"actions[{i}] {a['do']} in shot {s['n']} ({s['kamera']})")
        if bad:
            fs.append(Finding("creative:interaction_visibility", "WARN", "MAJOR",
                              "interactions in wide framings (hands/object too small): " + "; ".join(bad) +
                              ". Profile: both hands and the object in frame, receiver not in back view."))
        elif unresolved:
            fs.append(Finding("creative:interaction_visibility", "NOT_TESTED", "MINOR",
                              "action start not resolvable to a shot (needs the TTS timeline and a valid `from` cue): "
                              + "; ".join(unresolved)))
        else:
            fs.append(Finding("creative:interaction_visibility", "PASS", "INFO",
                              f"{checked} interaction(s) start in a non-wide framing (shot type only; visibility of hands "
                              "and object needs the event sheet + a reviewer)", kind="heuristic"))
    else:
        fs.append(Finding("creative:visual_change_cadence", "NOT_TESTED", "INFO", "needs build/plan.json (plan)"))
    if prod.get("content_type") == "factual":
        src = pr.dir / "sources.yaml"
        fs.append(Finding("creative:factual_sources", "PASS" if src.exists() else "FAIL",
                          "INFO" if src.exists() else "BLOCKER",
                          "sources.yaml present" if src.exists() else "factual content without sources.yaml"))
    return fs


def _cue_frame(pr, cue):
    """frame of a production cue ('n3', 'n3:word', 'n3:word+0.2', seconds) from the TTS timeline; None if unknown"""
    if cue is None:
        return 1
    tf = pr.dir / "build" / "audio" / "timeline.json"
    if not tf.exists():
        return None
    from engine.common import Cues, StoryError, frame
    try:
        t = Cues(json.loads(tf.read_text()))(cue)
    except (StoryError, KeyError, ValueError):
        return None
    return None if t is None else frame(t)              # same rounding as the engine planner


def _shot_at(plan, f):
    if f is None:
        return None
    return next((s for s in plan["shots"] if s["f0"] <= f <= s["f1"]), None)


@tool("creative.profiles", "List creative profiles (storytelling/pacing/camera intent; style-independent)", cost="free")
def creative_profiles():
    ps = [load(p) for p in available()]
    return ToolResult(tool_id="creative.profiles", summary=", ".join(f"{p['id']} ({p['status']}): {p['summary'][:80]}"
                      for p in ps) or "none", data={"profiles": [{k: p[k] for k in ("id", "status", "summary", "dir",
                                                                                     "compatible_styles")} for p in ps]})


@tool("creative.check", "Check production.yaml (+ TTS timeline / plan when present) against the project's creative "
      "profile: hook length, narration pace, duration, beat order, visual change cadence, interaction visibility, "
      "factual sources. Cheap: no Blender, no rendering.", inputs={"project": PROJECT}, cost="free",
      example="python -m studio tools run creative.check --project ep1")
def creative_check(project):
    pr = proj(project)
    pid = pr.meta.get("creative_profile", "cinematic_narrative")
    prof = load(pid)
    if prof is None:
        return result("creative.check", pr, status="NOT_SUPPORTED", qc_status="NOT_TESTED",
                      summary=f"creative profile '{pid}' not found; available: {available()}")
    styles = prof.get("compatible_styles", ["*"])
    if "*" not in styles and pr.style not in styles:
        return result("creative.check", pr, status="NOT_SUPPORTED", qc_status="NOT_TESTED",
                      summary=f"profile {pid} does not support style {pr.style} (supports {styles})")
    res = result("creative.check", pr)
    for f in evaluate(pr, prof):
        res.add(f)
    res.finish_qc()
    bad = [f for f in res.findings if f.status in ("WARN", "FAIL")]
    res.summary = f"profile {pid}: {len(res.findings) - len(bad)}/{len(res.findings)} ok" + (
        "; " + "; ".join(f.check.split(':')[1] for f in bad) if bad else "") + \
        " (advisory heuristic: not artistic acceptance -- judge stills/event sheet with a reviewer)"
    res.artifacts = [f"{prof['dir']}/profile.yaml"]
    res.data = {"profile": pid, "camera_objectives": prof.get("camera", {})}
    return res
