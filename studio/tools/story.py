"""story.* and timeline.* tools -- compile production.yaml and Level-1 (configuration) QC"""
from __future__ import annotations

import re

import yaml

from engine import locations
from engine.common import CUE_RE, Cues, StoryError, frame, norm_word

from ..core import compile as CC
from ..core.result import Finding
from ..registry import styles as S
from ..registry.tools import tool
from ._common import PROJECT, ToolResult, proj, rel, result

WORDS_PER_SEC = {"en": 2.6, "id": 2.3}


@tool("story.compile", "Compile production.yaml (English, studio.production/1) into the engine story.yaml",
      inputs={"project": PROJECT}, mutates=True, cost="free", artifacts=("projects/<id>/story.yaml",),
      example="python -m studio tools run story.compile --project episode_0001")
def story_compile(project):
    pr = proj(project)
    story, c = CC.compile_project(pr)
    res = result("story.compile", pr, summary=f"compiled {len(story['narasi'])} lines, {len(story['shot'])} shots, "
                                              f"{len(story['aksi'])} actions -> {rel(pr.story_file)}",
                 artifacts=[rel(pr.story_file)], data={"notes": c.notes})
    for u in c.unknown:
        res.add(Finding("unknown_key", "WARN", "MINOR", f"key passed through untranslated: {u}", kind="automatic"))
    return res.finish_qc() if res.findings else res


def _cue_findings(res, cue_val, lines, where):
    if cue_val is None or isinstance(cue_val, (int, float)) or str(cue_val).strip() in ("end", "akhir", "start", "awal"):
        return
    m = CUE_RE.match(str(cue_val).strip())
    if not m:
        res.add(Finding("cue_syntax", "FAIL", "BLOCKER", f"{where}: cue '{cue_val}' is not valid (n2, n2:word, n2:word#2, n2:word.end, n2:word+0.3)"))
        return
    if m["line"] not in lines:
        res.add(Finding("cue_line", "FAIL", "BLOCKER", f"{where}: cue '{cue_val}' refers to missing line '{m['line']}'"))
        return
    if m["word"]:
        words = [norm_word(w) for w in re.split(r"\s+", lines[m["line"]])]
        n = int(m["n"] or 1)
        if words.count(norm_word(m["word"])) < n:
            res.add(Finding("cue_word", "FAIL", "BLOCKER",
                            f"{where}: word '{m['word']}' (#{n}) not in line {m['line']}: \"{lines[m['line']]}\""))


def validate_production(pr, prod, st, res):
    """capability + reference checks on the English production plan (before compiling/TTS)"""
    caps = st.capabilities
    acts, comps = caps.get("actions", {}), caps.get("compositions", {})
    cams, objs, props, locs = caps.get("cameras", {}), caps.get("objects", {}), caps.get("props", {}), caps.get("locations", {})
    legacy_do = set(CC.DO.values())
    legacy_cam = set(CC.CAMERA.values())
    cast = set((prod.get("cast") or {}).keys())
    prop_names = {p.get("name") for p in (prod.get("setting") or {}).get("props", []) or [] if p.get("name")}
    lines = {}
    for i, l in enumerate(prod.get("narration") or []):
        l = {"text": l} if isinstance(l, str) else l
        lid = str(l.get("id", f"n{i + 1}"))
        if lid in lines:
            res.add(Finding("narration_id", "FAIL", "BLOCKER", f"duplicate narration id '{lid}'"))
        lines[lid] = l.get("text", "")
    if not lines:
        res.add(Finding("narration", "FAIL", "BLOCKER", "no narration lines"))
    # location / time / weather / lighting
    s = prod.get("setting") or {}
    loc = s.get("location")
    if loc in locs and locs[loc].get("status") == "unsupported":
        res.add(Finding("location", "FAIL", "BLOCKER", f"location '{loc}' is not available in {st.id}",
                        data={"fallback": locs[loc].get("fallback")}))
    elif loc not in locs and loc not in locations.LOCATIONS:
        res.add(Finding("location", "FAIL", "BLOCKER", f"unknown location '{loc}'. Available: "
                        f"{', '.join(k for k, v in locs.items() if v.get('status') != 'unsupported')}"))
    for key, table, allowed in (("time", CC.TIME, locations.TIMES), ("weather", CC.WEATHER, locations.WEATHERS)):
        v = s.get(key)
        if v is not None and table.get(v, v) not in allowed:
            res.add(Finding(f"setting_{key}", "FAIL", "BLOCKER", f"setting.{key} '{v}' unknown; use {', '.join(table)}"))
    for i, p in enumerate(s.get("props") or []):
        t = p.get("type")
        if t not in props and t not in CC.PROP.values():
            res.add(Finding("prop_type", "FAIL", "BLOCKER", f"setting.props[{i}]: prop type '{t}' unknown. See style.inspect --section props"))
    # cast
    presets = st.character_presets()
    for n, c in (prod.get("cast") or {}).items():
        if (c or {}).get("preset") and c["preset"] not in presets:
            res.add(Finding("cast_preset", "FAIL", "BLOCKER", f"cast {n}: preset '{c['preset']}' unknown"))
        if "position" not in (c or {}):
            res.add(Finding("cast_position", "FAIL", "BLOCKER", f"cast {n}: missing position [x, y]"))
        if "visible" in (c or {}):                       # engine: tampil = [from_cue, until_cue] (plan.py unpacks 2 cues)
            vis = c["visible"]
            if not (isinstance(vis, (list, tuple)) and len(vis) == 2
                    and all(isinstance(v, (str, int, float)) and not isinstance(v, bool) for v in vis)):
                res.add(Finding("cast_visible", "FAIL", "BLOCKER",
                                f"cast {n}: visible must be a cue range [from, until] (e.g. [\"n4:footsteps\", end]); "
                                f"got {vis!r}. Hide a character until a cue with visible: [<cue>, end]."))
            else:
                for k, v in zip(("from", "until"), vis):
                    _cue_findings(res, v, lines, f"cast.{n}.visible.{k}")
    # shots
    for i, sh in enumerate(prod.get("shots") or []):
        cam = sh.get("camera", "medium")
        if cam in cams and cams[cam].get("status") == "unsupported":
            res.add(Finding("camera_type", "FAIL", "MAJOR", f"shots[{i}]: camera '{cam}' unsupported",
                            data={"fallback": cams[cam].get("fallback")}))
        elif cam not in cams and cam not in legacy_cam:
            res.add(Finding("camera_type", "FAIL", "BLOCKER", f"shots[{i}]: camera '{cam}' unknown"))
        for k in ("subject", "toward"):
            v = sh.get(k)
            if v and v.split(".")[0] not in cast | prop_names and v.split(".")[0] not in {p.get("type") for p in s.get("props") or []}:
                res.add(Finding("shot_ref", "FAIL", "BLOCKER", f"shots[{i}].{k}: '{v}' is not a cast member or named prop"))
        _cue_findings(res, sh.get("start"), lines, f"shots[{i}].start")
    # actions
    for i, a in enumerate(prod.get("actions") or []):
        do = a.get("do")
        who = a.get("who")
        if who not in cast:
            res.add(Finding("action_who", "FAIL", "BLOCKER", f"actions[{i}]: '{who}' not in cast"))
        if do in acts:
            meta = acts[do] or {}
            for req in meta.get("requires", []):
                if req not in a:
                    res.add(Finding("action_args", "FAIL", "BLOCKER", f"actions[{i}] {do}: requires '{req}'"))
            if meta.get("status") == "partial":
                res.add(Finding("action_partial", "PASS", "INFO", f"actions[{i}] {do}: partial support -- {meta.get('note', '')}"))
        elif do in comps:
            cmeta = comps[do]
            sev = {"composed": "MAJOR", "fallback": "MAJOR", "unsupported": "BLOCKER"}[cmeta["status"]]
            res.add(Finding("action_unsupported", "FAIL", sev,
                            f"actions[{i}]: '{do}' is not a primitive ({cmeta['status']}). "
                            + (f"Recipe: {cmeta['recipe']}" if cmeta.get("recipe") else f"Fallback: {cmeta.get('fallback')}"),
                            data=cmeta))
        elif do not in legacy_do:
            res.add(Finding("action_unknown", "FAIL", "BLOCKER", f"actions[{i}]: unknown action '{do}'. "
                            f"Supported: {', '.join(sorted(acts))}"))
        obj = a.get("object")
        if obj and obj not in objs and obj not in CC.OBJECT.values():
            res.add(Finding("action_object", "FAIL", "BLOCKER", f"actions[{i}]: object '{obj}' not holdable. "
                            f"Holdable: {', '.join(sorted(objs))}"))
        if do in ("give", "hand_over") and a.get("to") not in cast:
            res.add(Finding("action_ref", "FAIL", "BLOCKER", f"actions[{i}] give: 'to' must be a cast member"))
        if do == "walk" and a.get("until") is None:       # engine plan.py: walk f1 = until or END
            res.add(Finding("walk_until", "WARN", "MAJOR",
                            f"actions[{i}] walk ({who}) has no `until`: the engine stretches the walk to the LAST frame "
                            f"of the episode, so {who} is still walking (slowly) through every later line, shot and "
                            "interaction. Add `until: <cue>` where the character should arrive and stop.",
                            data={"action_index": i}))
        for k in ("from", "until"):
            _cue_findings(res, a.get(k), lines, f"actions[{i}].{k}")
    # sfx cues
    for i, e in enumerate(prod.get("sfx") or []):
        _cue_findings(res, e.get("at"), lines, f"sfx[{i}].at")
    return lines


def validate_sources(pr, prod, res):
    ctype = prod.get("content_type", "fiction")
    if ctype not in ("fiction", "dramatization", "factual"):
        res.add(Finding("content_type", "FAIL", "MAJOR", f"content_type '{ctype}' must be fiction|dramatization|factual"))
        return
    f = pr.dir / "sources.yaml"
    if ctype == "fiction":
        res.add(Finding("factual_sources", "NOT_APPLICABLE", "INFO", "fiction: no source record required"))
        return
    if not f.exists():
        res.add(Finding("factual_sources", "FAIL", "BLOCKER", f"content_type {ctype}: sources.yaml required (claims + sources)"))
        return
    src = yaml.safe_load(f.read_text()) or {}
    claims = {c["id"]: c for c in src.get("claims", [])}
    bad = [cid for cid, c in claims.items() if not c.get("sources")]
    if bad:
        res.add(Finding("factual_sources", "FAIL", "BLOCKER", f"claims without sources: {', '.join(bad)}"))
    for l in prod.get("narration") or []:
        if isinstance(l, dict) and l.get("kind", "fact" if ctype == "factual" else "dramatization") == "fact":
            missing = [c for c in l.get("claims", []) if c not in claims]
            if not l.get("claims"):
                res.add(Finding("factual_line", "FAIL", "MAJOR", f"line {l.get('id')} is a factual line without claims "
                                "(mark kind: dramatization|transition, or reference claim ids)"))
            elif missing:
                res.add(Finding("factual_line", "FAIL", "BLOCKER", f"line {l.get('id')}: unknown claim ids {missing}"))
    if not any(f_.check.startswith("factual") and f_.status == "FAIL" for f_ in res.findings):
        res.add(Finding("factual_sources", "PASS", "INFO", f"{len(claims)} claim(s) with sources; verification is "
                        "recorded in sources.yaml, not re-checked automatically", kind="heuristic"))


@tool("story.validate", "Level-1 configuration QC: schema, style capabilities, references, cues, sources, voice, "
      "duration; plus an engine dry-run plan when the narration timeline exists",
      inputs={"project": PROJECT}, cost="free", example="python -m studio tools run story.validate --project episode_0001")
def story_validate(project):
    pr = proj(project)
    res = result("story.validate", pr)
    st = S.get(pr.style)
    if not st.available:
        res.status = "NOT_SUPPORTED"
        res.add(Finding("style", "FAIL", "BLOCKER", f"style {st.id} is {st.status}: {st.reason.strip()}"))
        return res.finish_qc()
    prod = pr.production()
    lines = {}
    if prod is not None:
        if prod.get("schema") != CC.SCHEMA:
            res.add(Finding("schema", "FAIL", "BLOCKER", f"schema must be {CC.SCHEMA}"))
            return res.finish_qc()
        if prod.get("style", pr.style) != pr.style:
            res.add(Finding("style", "FAIL", "MAJOR", f"production.yaml style {prod.get('style')} != project style {pr.style}"))
        lines = validate_production(pr, prod, st, res)
        validate_sources(pr, prod, res)
        try:
            story, c = CC.compile_project(pr)
            for u in c.unknown:
                res.add(Finding("unknown_key", "WARN", "MINOR", f"untranslated key: {u}"))
        except (StoryError, ValueError) as e:
            res.add(Finding("compile", "FAIL", "BLOCKER", str(e)))
            return res.finish_qc()
    try:
        story = pr.story(compile_if_needed=False)
    except StoryError as e:
        res.add(Finding("story", "FAIL", "BLOCKER", str(e)))
        return res.finish_qc()
    # voice/locale
    loc = pr.meta.get("locale", "en-US")
    voices = {l["voice"] for l in story.lines}
    off = [v for v in voices if not v.startswith(loc.split("-")[0] + "-")]
    res.add(Finding("voice_locale", "WARN" if off else "PASS", "MINOR" if off else "INFO",
                    f"voices {sorted(voices)} vs project locale {loc}" + (f"; mismatched: {off}" if off else "")))
    # character looks parse
    from engine import chars as C
    for n, cd in story.data.get("tokoh", {}).items():
        try:
            C.normalize(cd.get("rupa", {}))
        except (ValueError, KeyError) as e:
            res.add(Finding("character_look", "FAIL", "BLOCKER", f"cast {n}: {e}"))
    # estimated duration
    words = sum(len(l["text"].split()) for l in story.lines)
    est = words / WORDS_PER_SEC.get(pr.meta.get("language", "en"), 2.5) + sum(l["pause"] + 0.15 for l in story.lines)
    lo, hi = pr.meta.get("duration_target_s", [20, 60])
    res.metrics["estimated_duration_s"] = round(est, 1)
    res.add(Finding("duration_estimate", "PASS" if lo * 0.85 <= est <= hi * 1.1 else "WARN", "INFO" if lo <= est <= hi else "MINOR",
                    f"~{est:.0f}s from {words} words (target {lo}-{hi}s); measured after TTS", kind="heuristic"))
    # external assets present
    from studio.registry import assets as A
    for p in story.data.get("latar", {}).get("properti", []) or []:
        if p.get("jenis") == "aset" and not A.external_available(p.get("id")):
            res.add(Finding("asset_missing", "FAIL", "MAJOR", f"external asset '{p.get('id')}' not downloaded"))
    # engine dry run (needs narration timeline from TTS)
    tl = story.build / "audio" / "timeline.json"
    if tl.exists() and _timeline_current(story):
        from engine import plan as planner
        try:
            plan = planner.build_plan(story)
            res.metrics.update({"frames": plan["end"], "duration_s": round(plan["total"], 2), "shots": len(plan["shots"])})
            res.add(Finding("engine_plan", "PASS", "INFO", f"engine plan OK: {len(plan['shots'])} shots, {plan['end']} frames"))
            for w in plan["warnings"] + [j for j in plan.get("jadwal", []) if "PERINGATAN" in j]:
                res.add(Finding("engine_warning", "WARN", "MINOR", w))
            for sh in plan["shots"]:
                if (sh["f1"] - sh["f0"] + 1) / plan["fps"] < 1.0:
                    res.add(Finding("shot_length", "WARN", "MINOR", f"shot {sh['n']} shorter than 1 s",
                                    shot_ids=[f"shot_{sh['n']:03d}"]))
        except StoryError as e:
            res.add(Finding("engine_plan", "FAIL", "BLOCKER", str(e)))
    else:
        res.add(Finding("engine_plan", "NOT_TESTED", "INFO", "narration timeline not generated yet (run voice stage); "
                        "word-level cue timing and engine plan checked after TTS"))
    res.finish_qc()
    blockers = [f for f in res.findings if f.severity == "BLOCKER" and f.status == "FAIL"]
    res.summary = f"Level-1 QC {res.qc_status}: {len(blockers)} blocker(s), {len(res.findings)} finding(s)"
    return res


def _timeline_current(story):
    """timeline.json matches current narration text (tts cache keys) -- otherwise word cues may be stale"""
    import json
    f = story.build / "audio" / "timeline.json"
    tl = json.loads(f.read_text())
    have = {l["id"]: l["text"] for l in tl["lines"]}
    return have == {l["id"]: l["text"] for l in story.lines}


@tool("timeline.inspect", "Narration timeline: line/word timestamps (ms) and frames", inputs={"project": PROJECT},
      cost="free", example="python -m studio tools run timeline.inspect --project episode_0001")
def timeline_inspect(project):
    pr = proj(project)
    story = pr.story()
    tl = story.timeline
    rows = [{"id": l["id"], "start_ms": l["start_ms"], "end_ms": l["end_ms"], "frame": frame(l["start"]),
             "text": l["text"], "words": [[w["w"], w["t0_ms"], w["t1_ms"]] for w in l["words"]]} for l in tl["lines"]]
    return result("timeline.inspect", pr, summary=f"{len(rows)} lines, {tl['total']:.2f}s", data={"lines": rows},
                  metrics={"duration_s": tl["total"], "frames": frame(tl["total"])})


@tool("timeline.resolve_cue", "Resolve a cue (n2, n2:word, n2:word.end+0.2, end) to seconds and frame",
      inputs={"project": PROJECT, "cue": {"type": "str", "required": True, "help": "cue expression"}},
      cost="free", example="python -m studio tools run timeline.resolve_cue --project episode_0001 --cue n2:coffee")
def timeline_resolve(project, cue):
    pr = proj(project)
    c = Cues(pr.story().timeline)
    t = c(cue)
    return result("timeline.resolve_cue", pr, summary=f"{cue} = {t:.3f}s = frame {frame(t)}",
                  data={"cue": cue, "seconds": t, "frame": frame(t)})
