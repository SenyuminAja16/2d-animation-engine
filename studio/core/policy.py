"""Central mutation & repair policy (Studio v1.1).

Every supported edit of a project's production.yaml goes through `commit()` (via core.edit.ProductionEdit). The
policy decides whether an edit is a repair attempt from WHAT it changes, not from what the caller says it is:

  1. The edit is diffed field by field (before/after production.yaml).
  2. Each changed field maps to an edit family (camera, blocking, action_physical, setting_light, ...) and a scope
     (shots, entities such as char:sam / action:4 / prop:kopi).
  3. Open defects (BLOCKER/MAJOR WARN/FAIL findings of the latest QC report, plus FAIL/WARN reviews) whose check
     family is affected by that edit family and whose scope overlaps count the edit as one repair attempt.
  4. A defect may receive at most `budget.max_repair_attempts` (default 2) attempts. A further attempt is refused
     (RepairLimit) unless an explicit approval for THAT defect id is recorded (`policy.approve_repair`).

So camera.compose, camera.compare --apply, scene.move, a direct ProductionEdit from Python or a hand edit of the
file all count the same way. Hand edits cannot be prevented (the file is on disk); they are DETECTED by hash
(`sync_out_of_band`) and recorded as out_of_band mutations, attributed to defects the same way. An out-of-band edit
that exceeds a limit cannot be refused after the fact, so it is recorded as a policy violation, and the render gate
treats that as a BLOCKER.

State (projects/<id>/studio/):
  mutations.jsonl  append-only mutation log (timestamp, tool, intent, reason, defects + attempt numbers,
                   affected shots/entities, before/after hashes, snapshot)
  approvals.jsonl  append-only approvals (repair_extra, major_accept, render_authorization, ...)
  known/           last sanctioned production.yaml / project.yaml (baseline for out-of-band detection)
Operating mode (studio-wide): cache/studio/mode.json  production (default) | development (explicit authorization)
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from pathlib import Path

import yaml

from engine.common import ROOT, StoryError

from .budget import BudgetExceeded

STUDIO_STATE = ROOT / "cache" / "studio"
BLOCKING_SEVERITIES = ("BLOCKER", "MAJOR")
INTENTS = ("edit", "repair", "camera_candidate", "rollback", "out_of_band", "baseline", "shared_asset", "engine")


class RepairLimit(BudgetExceeded):
    pass


class PolicyError(StoryError):
    pass


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def sha(text_or_bytes):
    b = text_or_bytes.encode() if isinstance(text_or_bytes, str) else text_or_bytes
    return hashlib.sha256(b).hexdigest()


def _jsonl_append(path: Path, rec):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")


def _jsonl(path: Path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                out.append({"corrupt_line": line[:200]})
    return out


# ====================================================================== operating mode
def mode_file():
    return STUDIO_STATE / "mode.json"


def mode():
    """studio-wide operating mode: production (default) or development (needs a recorded authorization)"""
    f = mode_file()
    if not f.exists():
        return {"mode": "production", "since": None, "by": None, "reason": "default"}
    return json.loads(f.read_text())


def set_mode(new, by, reason):
    if new not in ("production", "development"):
        raise PolicyError("mode must be production or development")
    if new == "development" and (not by or not reason):
        raise PolicyError("development mode needs --by (who authorized it) and --reason")
    from engine import manifest
    rec = {"mode": new, "since": now(), "by": by, "reason": reason,
           "engine_source_hash": manifest.source_hash(RENDER_SOURCE_GLOBS())[0]}
    STUDIO_STATE.mkdir(parents=True, exist_ok=True)
    prev = mode()
    mode_file().write_text(json.dumps(rec, indent=1))
    _jsonl_append(STUDIO_STATE / "shared_mutations.jsonl",
                  {"at": now(), "intent": "mode_change", "from": prev.get("mode"), "to": new, "by": by, "reason": reason,
                   "engine_source_hash": rec["engine_source_hash"]})
    return rec


def RENDER_SOURCE_GLOBS():
    from engine import manifest
    return getattr(manifest, "RENDER_SOURCE_GLOBS", manifest.SOURCE_GLOBS)


def engine_integrity():
    """production mode: the shared engine source must still hash to the value recorded when production mode was
    (re)entered. A change outside development mode is an unauthorized shared-engine change."""
    from engine import manifest
    cur = manifest.source_hash(RENDER_SOURCE_GLOBS())[0]
    m = mode()
    base = m.get("engine_source_hash")
    if m.get("mode") == "development":
        return {"status": "development", "current": cur, "baseline": base, "ok": True}
    if base is None:
        return {"status": "no_baseline", "current": cur, "baseline": None, "ok": True,
                "note": "no production baseline recorded yet: run `python -m studio mode production --by <who> --reason ...`"}
    return {"status": "ok" if cur == base else "changed", "current": cur, "baseline": base, "ok": cur == base}


def require_development(what):
    if mode().get("mode") != "development":
        raise PolicyError(f"{what} changes shared studio resources and needs development mode. Production mode only "
                          f"edits episode configuration. Ask the user, then: python -m studio mode development --by "
                          f"<user> --reason '<why>'")


def record_shared(intent, tool, detail):
    _jsonl_append(STUDIO_STATE / "shared_mutations.jsonl", {"at": now(), "intent": intent, "tool": tool,
                                                            "mode": mode().get("mode"), **detail})


# ====================================================================== diff -> families + scope
def flatten(doc, prefix=()):
    out = {}
    if isinstance(doc, dict):
        for k, v in doc.items():
            out.update(flatten(v, prefix + (str(k),)))
    elif isinstance(doc, list):
        out[prefix + ("#len",)] = len(doc)
        for i, v in enumerate(doc):
            out.update(flatten(v, prefix + (i,)))
    else:
        out[prefix] = doc
    return out


def diff(before, after):
    a, b = flatten(before or {}), flatten(after or {})
    return sorted({k for k in set(a) | set(b) if a.get(k, "\0missing") != b.get(k, "\0missing")}, key=str)


PHYSICAL = {"pick", "put", "put_down", "place", "give", "hand_over", "receive", "drink", "eat", "walk", "sit", "stand",
            "hold", "cook", "stir", "carry", "release"}
ALL_FAMILIES = "*"
# edit family -> defect check families it can affect ("review" is always included when the scope overlaps)
RELEVANT = {
    "camera": {"framing", "occlusion", "continuity", "camera_clipping", "interaction", "grip", "contact", "flicker",
               "black_crush", "highlights", "body_intersection", "contact_sheet", "lip_sync"},
    "blocking": ALL_FAMILIES,
    "look": {"occlusion", "framing", "alpha_outline", "black_crush", "highlights", "contact_sheet"},
    "action_physical": {"interaction", "grip", "contact", "collision", "body_intersection", "seating", "foot_sliding",
                        "continuity", "occlusion", "framing", "contact_sheet"},
    "action_performance": {"blink", "lip_sync", "occlusion", "framing", "contact_sheet"},
    "setting_light": {"black_crush", "highlights", "flicker", "alpha_outline", "contact_sheet"},
    "setting_props": {"collision", "z_fighting", "occlusion", "camera_clipping", "interaction", "grip",
                      "body_intersection", "framing", "seating", "contact_sheet"},
    "setting_location": ALL_FAMILIES,
    "grade": {"black_crush", "highlights", "contact_sheet"},
    "narration": ALL_FAMILIES,          # timing shifts every cue
    "audio": {"audio", "lip_sync"},
    "meta": set(),
}
LIGHT_KEYS = {"time", "weather", "lighting", "fill_light", "character_light", "bloom", "sky_light", "fog", "moon",
              "stars", "clouds", "sky_color", "horizon_color", "wetness", "rain_density", "effects", "character_alpha"}


class Scope:
    def __init__(self):
        self.families, self.shots, self.entities, self.all_shots, self.paths = set(), set(), set(), False, []

    def to_dict(self):
        return {"families": sorted(self.families), "shots": "ALL" if self.all_shots else sorted(self.shots),
                "entities": sorted(self.entities), "fields": self.paths[:40]}


def _act(doc, i):
    acts = (doc or {}).get("actions") or []
    return acts[i] if isinstance(i, int) and i < len(acts) else {}


def scope_of(paths, before, after):
    sc = Scope()
    for p in paths:
        sc.paths.append(".".join(str(x) for x in p))
        top = p[0] if p else ""
        if top == "shots":
            sc.families.add("camera")
            if len(p) >= 2 and isinstance(p[1], int):
                sc.shots.add(f"shot_{p[1] + 1:03d}")
            else:                                         # list length changed: shot numbering shifts
                sc.all_shots = True
        elif top == "cast":
            name = p[1] if len(p) > 1 else None
            fam = "look" if len(p) > 2 and p[2] in ("preset", "look", "height", "color", "species") else "blocking"
            sc.families.add(fam)
            if name:
                sc.entities.add(f"char:{name}")
            else:
                sc.all_shots = True
        elif top == "actions":
            if len(p) >= 2 and isinstance(p[1], int):
                for d in (_act(before, p[1]), _act(after, p[1])):
                    if not d:
                        continue
                    sc.families.add("action_physical" if str(d.get("do")) in PHYSICAL else "action_performance")
                    sc.entities.add(f"action:{p[1]}")
                    for k in ("who", "to"):
                        if isinstance(d.get(k), str):
                            sc.entities.add(f"char:{d[k]}")
                    if d.get("object"):
                        sc.entities.add(f"prop:{d['object']}")
            else:
                sc.families.add("action_physical")
                sc.all_shots = True
        elif top == "setting":
            key = p[1] if len(p) > 1 else ""
            if key in LIGHT_KEYS:
                sc.families.add("setting_light")
            elif key == "props":
                sc.families.add("setting_props")
            else:
                sc.families.add("setting_location")
            sc.all_shots = True
        elif top == "grade":
            sc.families.add("grade")
            sc.all_shots = True
        elif top in ("narration", "narrator", "voices"):
            sc.families.add("narration" if top == "narration" else "audio")
            sc.all_shots = True
        elif top in ("music", "ambience", "sfx", "auto_sfx", "subtitles"):
            sc.families.add("audio")
            sc.all_shots = True
        elif top in ("camera_solver", "camera_composition"):
            sc.families.add("camera")
            sc.all_shots = True
        else:
            sc.families.add("meta")
    return sc


# ====================================================================== defects
def check_family(check):
    c = check.split(":")[0]
    return c


def defect_id(finding):
    """stable defect identity derived from the finding (check + scope), never from a caller-chosen label"""
    f = finding if isinstance(finding, dict) else finding.__dict__
    data = f.get("data") or {}
    scope = data.get("defect_scope")
    if not scope:
        shots = sorted(f.get("shot_ids") or [])
        scope = "+".join(shots) if shots else "episode"
    return f"{f['check']}@{scope}"


def defect_entities(finding, plan=None):
    f = finding if isinstance(finding, dict) else finding.__dict__
    data = f.get("data") or {}
    ents = set(data.get("entities") or [])
    shots = set(f.get("shot_ids") or [])
    if plan and shots:                                  # subjects of the shots in scope (blocking affects them)
        for s in plan.get("shots", []):
            if f"shot_{s['n']:03d}" in shots:
                for k in ("subjek", "ke_arah"):
                    if s.get(k):
                        ents.add(f"char:{s[k]}")
    return ents


def is_open_defect(finding):
    f = finding if isinstance(finding, dict) else finding.__dict__
    if f.get("status") not in ("FAIL", "WARN") or f.get("severity") not in BLOCKING_SEVERITIES:
        return False
    if (f.get("data") or {}).get("level") == 1:          # config validation errors are fixed by authoring
        return False
    return True


def open_defects(pr):
    """defects from the latest QC report of the project (any build) + its reviews; resolved ones disappear when a
    later report no longer contains them"""
    from . import qcstore
    rep = qcstore.latest_report(pr)
    plan = _plan(pr)
    out = {}
    if rep:
        for f in rep.get("findings", []):
            if is_open_defect(f):
                did = defect_id(f)
                out[did] = {"id": did, "check": f["check"], "family": check_family(f["check"]), "severity": f["severity"],
                            "status": f["status"], "shots": sorted(f.get("shot_ids") or []),
                            "entities": sorted(defect_entities(f, plan)), "message": f.get("message", "")[:300],
                            "build_id": rep.get("build_id")}
    return out


def _plan(pr):
    f = pr.dir / "build" / "plan.json"
    try:
        return json.loads(f.read_text()) if f.exists() else None
    except json.JSONDecodeError:
        return None


def overlaps(defect, sc: Scope):
    fam = defect["family"]
    rel = set()
    for ef in sc.families:
        r = RELEVANT.get(ef, set())
        if r == ALL_FAMILIES:
            rel = ALL_FAMILIES
            break
        rel |= r
    if rel != ALL_FAMILIES and fam not in rel and fam != "review":
        return False
    d_shots, d_ents = set(defect["shots"]), set(defect["entities"])
    if not d_shots and not d_ents:                      # episode-wide defect
        return True
    if sc.all_shots and not sc.entities:                # episode-wide edit (lighting, narration, ...)
        return True
    return bool(d_shots & sc.shots) or bool(d_ents & sc.entities) or (sc.all_shots and bool(d_ents & sc.entities))


# ====================================================================== attempts / approvals
def mutations(pr):
    return _jsonl(pr.state_path("mutations.jsonl"))


def approvals(pr, kind=None):
    rows = _jsonl(pr.state_path("approvals.jsonl"))
    return [a for a in rows if kind is None or a.get("kind") == kind]


def attempts(pr, did):
    n = 0
    for m in mutations(pr):
        if m.get("intent") == "rollback":
            continue
        n += sum(1 for d in m.get("defects", []) if d.get("id") == did)
    return n


def repair_limit(pr, did):
    base = int(pr.meta.get("budget", {}).get("max_repair_attempts", 2))
    extra = sum(int(a.get("extra_attempts", 1)) for a in approvals(pr, "repair_extra") if a.get("defect") == did)
    return base + extra


def approve(pr, kind, by, note, **fields):
    """append an explicit approval. `by` must name who approved (e.g. 'user'); a general instruction to continue is
    not an approval -- callers must quote the user's explicit words in `note`."""
    if not by or not note:
        raise PolicyError("approval needs --by (who) and --note (the explicit approval, quoted)")
    rec = {"at": now(), "kind": kind, "by": by, "note": note, **fields}
    rec["approval_id"] = "A-" + sha(json.dumps(rec, sort_keys=True))[:10]
    _jsonl_append(pr.state_path("approvals.jsonl"), rec)
    return rec


# ====================================================================== known state / out-of-band
def _known(pr, name):
    return pr.state_path("known", name)


def _read(p):
    return p.read_text() if p.exists() else None


def remember(pr):
    """mark the current production.yaml / project.yaml as the sanctioned state"""
    for name in ("production.yaml", "project.yaml"):
        src = pr.dir / name
        k = _known(pr, name)
        if src.exists():
            k.write_text(src.read_text())


def sync_out_of_band(pr):
    """detect edits made outside the studio tools (hash differs from the last sanctioned state) and record them as
    out_of_band mutations, attributed to open defects like any other edit. Returns the recorded entries."""
    if pr.legacy:
        return []
    out = []
    for name in ("production.yaml", "project.yaml"):
        cur_f = pr.dir / name
        if not cur_f.exists():
            continue
        cur = cur_f.read_text()
        known = _read(_known(pr, name))
        if known is None:
            rec = _record(pr, tool="(first sight)", intent="baseline", reason=f"initial {name} (authored outside tools)",
                          before_text="", after_text=cur, file=name, sc=Scope(), defects=[])
            out.append(rec)
            _known(pr, name).write_text(cur)
            continue
        if known == cur:
            continue
        if name == "production.yaml":
            b, a = yaml.safe_load(known) or {}, yaml.safe_load(cur) or {}
            sc = scope_of(diff(b, a), b, a)
        else:
            sc = Scope()
            sc.families.add("meta")
        hits = [d for d in open_defects(pr).values() if overlaps(d, sc)] if name == "production.yaml" else []
        dl = []
        violations = []
        for d in hits:
            n = attempts(pr, d["id"]) + 1
            lim = repair_limit(pr, d["id"])
            dl.append({"id": d["id"], "attempt": n, "limit": lim})
            if n > lim:
                violations.append(d["id"])
        rec = _record(pr, tool="(hand edit)", intent="out_of_band",
                      reason=f"{name} changed outside the studio tools (detected by hash)", before_text=known,
                      after_text=cur, file=name, sc=sc, defects=dl, violations=violations)
        out.append(rec)
        _known(pr, name).write_text(cur)
    return out


def violations(pr):
    """out-of-band edits that exceeded a repair limit without approval (the gate treats them as BLOCKER)"""
    out = []
    for m in mutations(pr):
        for did in m.get("violations", []):
            if not any(a.get("defect") == did and a.get("at", "") >= m["at"] for a in approvals(pr, "violation_waiver")):
                out.append({"defect": did, "mutation": m.get("mutation_id"), "at": m["at"]})
    return out


# ====================================================================== commit (the one entry point for tool edits)
def _record(pr, tool, intent, reason, before_text, after_text, file, sc, defects, snapshot=None, approval=None,
            violations=(), extra=None):
    rec = {"at": now(), "project": pr.id, "tool": tool, "intent": intent, "reason": reason, "file": file,
           "before_sha": sha(before_text or "")[:16], "after_sha": sha(after_text or "")[:16],
           "scope": sc.to_dict(), "defects": defects, "snapshot": snapshot, "approval": approval,
           "violations": list(violations), **(extra or {})}
    rec["mutation_id"] = "M-" + sha(json.dumps(rec, sort_keys=True, default=str))[:10]
    _jsonl_append(pr.state_path("mutations.jsonl"), rec)
    from ..registry import tools as T
    T.note_mutation(rec["mutation_id"])
    return rec


def current_tool():
    from ..registry import tools as T
    return T.current_tool_id() or "direct:ProductionEdit"


def infer_intent(tool):
    if tool.startswith("repair."):
        return "repair"
    if tool == "camera.compare":
        return "camera_candidate"
    return "edit"


def commit(pr, before_doc, after_doc, label, intent=None, defect=None, reason=None):
    """validate a production.yaml edit against the repair policy, then write it (snapshot first). Raises
    RepairLimit before writing when a defect would exceed its attempt limit."""
    sync_out_of_band(pr)
    tool = current_tool()
    intent = intent or infer_intent(tool)
    if intent not in INTENTS:
        raise PolicyError(f"intent must be one of {INTENTS}")
    paths = diff(before_doc, after_doc)
    if not paths:
        return {"changed": False}
    sc = scope_of(paths, before_doc, after_doc)
    opn = open_defects(pr)
    hits = [d for d in opn.values() if overlaps(d, sc)]
    if defect:
        if defect not in opn and not defect.startswith("adhoc:"):
            raise PolicyError(f"unknown or resolved defect '{defect}'. Open defects: {', '.join(sorted(opn)) or '(none)'} "
                              f"(repair.suggest lists them)")
        if defect in opn and opn[defect] not in hits:
            hits.append(opn[defect])
    if intent == "repair" and not hits:                 # repair of something no report knows: still counted
        key = f"adhoc:{tool}@" + (",".join(sorted(sc.shots | sc.entities)) or "episode")
        hits = [{"id": defect or key, "family": "adhoc", "shots": sorted(sc.shots), "entities": sorted(sc.entities)}]
    dl, over = [], []
    for d in hits:
        n = attempts(pr, d["id"]) + 1
        lim = repair_limit(pr, d["id"])
        dl.append({"id": d["id"], "attempt": n, "limit": lim})
        if n > lim:
            over.append(f"{d['id']} (attempt {n} > limit {lim})")
    if over:
        raise RepairLimit("repair limit reached for " + "; ".join(over) + ". Stop and report the defect with "
                          "evidence. A further attempt needs the user's explicit approval for that defect: "
                          "python -m studio tools run policy.approve_repair --project <id> --defect <id> --by user "
                          "--note '<user's words>'")
    before_text = pr.production_file.read_text()
    snap = pr.snapshot(label)
    after_text = yaml.safe_dump(after_doc, sort_keys=False, allow_unicode=True, width=120)
    pr.production_file.write_text(after_text)
    rec = _record(pr, tool=tool, intent=intent, reason=reason or label, before_text=before_text, after_text=after_text,
                  file="production.yaml", sc=sc, defects=dl, snapshot=snap.name)
    remember(pr)
    return {"changed": True, "mutation": rec}


def record_rollback(pr, snapshot_name, before_text, after_text):
    """call sync_out_of_band BEFORE restoring files (repair.rollback does): syncing here would count the restore
    itself as a hand edit"""
    b, a = yaml.safe_load(before_text or "") or {}, yaml.safe_load(after_text or "") or {}
    sc = scope_of(diff(b, a), b, a)
    rec = _record(pr, tool=current_tool(), intent="rollback", reason=f"restore snapshot {snapshot_name}",
                  before_text=before_text, after_text=after_text, file="production.yaml", sc=sc, defects=[],
                  snapshot=snapshot_name, extra={"note": "rollback never erases attempt history"})
    remember(pr)
    return rec


def record_experiment(pr, tool, detail):
    """camera candidate experimentation (no project change): logged, never counted"""
    return _record(pr, tool=tool, intent="camera_candidate", reason="candidate comparison (temp workspace, no project "
                   "change)", before_text="", after_text="", file=None, sc=Scope(), defects=[], extra={"detail": detail})


def summary(pr):
    opn = open_defects(pr)
    rows = []
    for did, d in sorted(opn.items()):
        rows.append({"defect": did, "severity": d["severity"], "attempts": attempts(pr, did),
                     "limit": repair_limit(pr, did), "message": d["message"][:160]})
    ms = mutations(pr)
    return {"open_defects": rows, "mutations": len(ms),
            "by_intent": {k: sum(1 for m in ms if m.get("intent") == k) for k in INTENTS if any(m.get("intent") == k for m in ms)},
            "violations": violations(pr), "mode": mode().get("mode")}
