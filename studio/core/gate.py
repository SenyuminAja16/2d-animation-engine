"""Production gates and states (Studio v1.1).

States (derived from artifacts + records, never stored as a free-form flag):
  CREATED -> PLANNED -> SCENE_READY -> PREVIEW_READY -> PREFLIGHT_PENDING -> PREFLIGHT_ACCEPTED -> RENDER_AUTHORIZED
  -> RENDERING -> RENDERED -> DELIVERY_QC_PENDING -> DELIVERY_ACCEPTED -> DELIVERED          (BLOCKED at any point)

evaluate(pr, "preflight")     the 7 pre-render conditions (config valid, build current, required checks ran on this
                              build, critical interaction windows reviewed, no BLOCKER, MAJOR fixed or accepted,
                              evidence available) + policy integrity (out-of-band repair violations, engine changes
                              in production mode)
evaluate(pr, "final_render")  preflight + remote budget + an authorization bound to THIS build and production hash
evaluate(pr, "delivery")      final video of the current build, delivery QC (levels 4-5) run on THIS video,
                              no BLOCKER, MAJOR accepted, preflight accepted, commercial-use rights when required
Every final-render entry point calls require(pr, "final_render") before any GPU work; video.export calls
require(pr, "delivery"). Diagnostic renders (render.shot / render.clip) use diagnostic_allowance() instead.
"""
from __future__ import annotations

import json
import time

from . import evidence as EV
from . import policy, qcstore
from .budget import BudgetExceeded, Ledger, throughput


class GateBlocked(BudgetExceeded):
    """raised by require(); the registry turns it into status BLOCKED_BUDGET with the reasons"""


def _bid(pr):
    f = pr.dir / "build" / "manifest.json"
    return json.loads(f.read_text()).get("build_id") if f.exists() else None


def _profile(pr):
    from ..tools.qc import load_profile
    return load_profile(pr.style)


def _prod_sha(pr):
    return policy.sha(pr.production_file.read_text())[:16] if pr.production_file.exists() else None


def critical_windows(report):
    wins = {}
    for f in report.get("findings", []) if report else []:
        d = f.get("data") or {}
        if f["check"].startswith("interaction:") and d.get("critical") and d.get("window_id"):
            wins.setdefault(d["window_id"], {"id": d["window_id"], "frames": d.get("frames"), "shots": f.get("shot_ids"),
                                             "action_id": d.get("action_id"), "prop": d.get("prop")})
    return list(wins.values())


def _accepted(pr, did, bid):
    for a in policy.approvals(pr, "major_accept"):
        if a.get("defect") == did and a.get("build_id") in (None, bid):
            return a
    return None


def _authorization(pr, bid):
    auths = [a for a in policy.approvals(pr, "render_authorization") if a.get("build_id") == bid]
    return auths[-1] if auths else None


def _live_findings(pr, bid, rep):
    """report findings + perceptual reviews recorded AFTER the report (reviews are read live, never stale)"""
    out = [f for f in (rep or {}).get("findings", []) if not f["check"].startswith("review:")]
    for rv in qcstore.reviews(pr, bid) if bid else []:
        out.append({"check": f"review:{rv['scope']}", "status": rv["status"], "severity": rv["severity"],
                    "message": rv["note"], "shot_ids": rv.get("shot_ids") or [], "frames": rv.get("frames") or [],
                    "data": {"level": 3, "tool": "qc.review", "reviewer": rv.get("reviewer"),
                             "defect_scope": rv.get("window") or rv["scope"]}})
    return out


def evaluate(pr, purpose="preflight", run_validate=True):
    from ..core.project import status as pstatus
    bid = _bid(pr)
    prof = _profile(pr)
    items = []

    def add(iid, ok, msg, kind="required"):
        items.append({"id": iid, "ok": ok, "msg": msg, "kind": kind})

    policy.sync_out_of_band(pr)
    # --- policy integrity
    vio = policy.violations(pr)
    add("policy:repair_limit", not vio, "no out-of-band repair beyond the limit" if not vio else
        f"{len(vio)} out-of-band edit(s) exceeded a repair limit: " + ", ".join(v["defect"] for v in vio[:5]))
    ei = policy.engine_integrity()
    add("policy:engine_integrity", ei["ok"], {"ok": "shared engine source unchanged since production mode was set",
                                              "development": "development mode (authorized engine work)",
                                              "no_baseline": ei.get("note", ""),
                                              "changed": "shared engine source changed in PRODUCTION mode without a "
                                                         "development authorization"}[ei["status"]])
    # --- 1 configuration valid
    if run_validate:
        from ..registry.tools import run
        v = run("story.validate", project=str(pr.dir))
        blk = [f for f in v.findings if (f.status if not isinstance(f, dict) else f["status"]) == "FAIL"
               and (f.severity if not isinstance(f, dict) else f["severity"]) == "BLOCKER"]
        add("config_valid", v.status == "OK" and not blk, "production.yaml validates" if v.status == "OK" and not blk
            else f"story.validate: {v.status}, {len(blk)} BLOCKER(s): {v.summary[:200]}")
    # --- 2 build current
    st = pstatus(pr)
    cur = st.get("scene_current")
    add("build_current", bool(bid) and cur is True, f"scene build {bid} matches the current inputs" if cur else
        ("no scene build" if not bid else "inputs changed since the scene build (stale): rebuild (preview)"))
    rep = qcstore.load_report(pr, bid) if bid else None
    # --- 3 required checks ran on this build
    lv_req = prof.get("preflight", {}).get("levels", [1, 2])
    allow = set(prof.get("preflight", {}).get("allow_not_tested", []))
    if not rep or rep.get("legacy_v1"):
        add("preflight_checks", False, f"no v1.1 QC report for build {bid}: run `python -m studio qc {pr.id} --levels 1,2`")
    else:
        miss = [c for c in rep.get("coverage", []) if c["level"] in lv_req and c["tool"] not in allow
                and (c["state"] != "OK" or c["qc"] == "NOT_TESTED")]           # ran but measured nothing != covered
        add("preflight_checks", not miss, f"all {sum(1 for c in rep['coverage'] if c['level'] in lv_req)} required "
            f"level {lv_req} checks ran on {bid}" if not miss else
            "required checks not run / failed to run: " + ", ".join(f"{c['tool']} ({c['state']}: {c.get('reason') or ''})"[:90] for c in miss[:6]))
    # --- 4 critical interaction windows reviewed
    wins = critical_windows(rep)
    revs = qcstore.reviews(pr, bid) if bid else []
    unrev = [w for w in wins if not any((r.get("window") == w["id"] or r.get("scope") == w["id"])
                                        and r.get("evidence") and all(isinstance(e, dict) and EV.verify(e)[0] for e in r["evidence"])
                                        for r in revs)]
    if prof.get("preflight", {}).get("review_critical_windows", True):
        add("critical_windows_reviewed", not unrev, f"{len(wins)} critical interaction window(s) reviewed with evidence"
            if not unrev else "not reviewed: " + ", ".join(f"{w['id']} f{w['frames']}" for w in unrev[:5])
            + " (render.event_sheet, then qc.review --window <id> --evidence <sheet>)")
    # --- 5/6 BLOCKER / MAJOR
    blockers, majors_open, majors_acc = [], [], []
    live = _live_findings(pr, bid, rep)
    for f in live:
        sev, sts = f["severity"], f["status"]
        if sts in ("FAIL", "WARN") or (sts == "NOT_TESTED" and sev in ("BLOCKER", "MAJOR") and f["check"].startswith(("qc_error", "coverage"))):
            did = policy.defect_id(f)
            if (f.get("data") or {}).get("level", 0) >= 4 and purpose != "delivery":
                continue                                  # temporal/delivery findings are judged at delivery
            if sev == "BLOCKER":
                blockers.append(did)
            elif sev == "MAJOR":
                (majors_acc if _accepted(pr, did, bid) else majors_open).append(did)
    add("no_blockers", not blockers, "no unresolved BLOCKER" if not blockers else
        f"{len(blockers)} BLOCKER(s): " + ", ".join(blockers[:5]))
    add("majors_resolved", not majors_open, (f"no open MAJOR ({len(majors_acc)} explicitly accepted)" if not majors_open
                                             else f"{len(majors_open)} MAJOR not fixed or accepted: " + ", ".join(majors_open[:5])
                                             + " (repair, or policy.accept_finding with the user's words)"))
    # --- 7 evidence
    cs = list((pr.state / "evidence" / str(bid) / "contact_sheet").glob("*")) if bid else []
    bad_ev = [r.get("review_id") or r["scope"] for r in revs if r.get("evidence")
              and not all(isinstance(e, dict) and EV.verify(e)[0] for e in r["evidence"])]
    if prof.get("preflight", {}).get("contact_sheet_evidence", True):
        add("evidence", bool(cs) and not bad_ev, (f"contact sheet archived for {bid}" if cs else
                                                  f"no archived contact sheet for {bid} (render.contact_sheet)")
            + (f"; {len(bad_ev)} review(s) with missing/changed evidence" if bad_ev else ""))
    # --- 8 solid-view motion preview + 9 local temporal windows (2026-11-29 render gate: plan -> geometric preflight
    # (qc.geometry, level 2) -> solid preview -> local temporal checks -> independent review -> user approval -> render)
    pf = prof.get("preflight", {})
    if pf.get("solid_preview_evidence"):
        sp = list((pr.state / "evidence" / str(bid) / "solid_preview").glob("*")) if bid else []
        add("solid_preview", bool(sp), f"solid-view motion preview archived for {bid}" if sp else
            f"no solid-view motion preview for {bid} (render.solid_preview, then review the motion)")
    if pf.get("temporal_windows"):
        import json as _json
        loc = pr.dir / "build" / "studio_flicker_local.json"
        d = _json.loads(loc.read_text()) if loc.exists() else {}
        cur = {k: v for k, v in d.items() if v.get("build_id") == bid}
        try:
            shots = _json.loads((pr.dir / "build" / "plan.json").read_text())["shots"]
        except (OSError, ValueError, KeyError):
            shots = []
        def win_of(sh):
            return [v for k, v in cur.items() if sh["f0"] <= int(k.split("-")[0]) <= sh["f1"]]
        missing = [sh["n"] for sh in shots if not any(w.get("status") in ("PASS", "WARN", "FAIL") for w in win_of(sh))]
        failed = [k for k, v in cur.items() if v.get("status") == "FAIL"]
        ok = bool(shots) and not missing and not failed
        why = ([f"shots without a measured local temporal window: {missing[:8]}"] if missing else []) + \
              ([f"local shimmer FAIL in window(s) {failed[:5]}"] if failed else []) + ([] if shots else ["no plan.json shots"])
        add("temporal_windows", ok, f"local temporal check on {len(cur)} window(s), every shot covered, no FAIL" if ok else
            "; ".join(why) + " (render.still >= 3 consecutive frames --pct 100, then qc.flicker --window a-b)")
    pre = _verdict(items)
    out = {"purpose": purpose, "build_id": bid, "production_sha": _prod_sha(pr), "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "items": items, "critical_windows": wins}
    if purpose == "preflight":
        out.update(verdict=pre)
        return out
    if purpose == "final_render":
        auth = _authorization(pr, bid) if bid else None
        led = Ledger(pr)
        plan_end = st.get("frames_total") or 0
        est = plan_end * (throughput().get("colab_L4") or 5.0) / 60 + 6
        lim = float(pr.meta.get("budget", {}).get("gpu_remote_minutes", 0) or 0)
        used = led.used("gpu_remote")
        ok_budget = used + est <= lim and led.count("render.final") < int(pr.meta.get("budget", {}).get("max_full_renders", 1))
        items.append({"id": "remote_budget", "ok": ok_budget, "kind": "required",
                      "msg": f"remote budget: used {used:.1f} + est {est:.1f} min vs limit {lim:.1f} min; full renders "
                             f"{led.count('render.final')}/{pr.meta.get('budget', {}).get('max_full_renders', 1)}"})
        items.append({"id": "render_authorized", "ok": bool(auth), "kind": "required",
                      "msg": (f"authorized by {auth['by']} at {auth['at']} ({auth.get('minutes')} min): "
                              f"\"{auth['note'][:80]}\"") if auth else
                      f"no render authorization for build {bid}: ask the user, then render.authorize"})
        same = bool(auth) and auth.get("production_sha") == _prod_sha(pr) and auth.get("build_id") == bid
        items.append({"id": "approved_build_unchanged", "ok": same, "kind": "required",
                      "msg": "authorized build and production.yaml unchanged" if same else
                      "the authorized build/production differs from the current one (re-run preflight and re-authorize)"})
        out.update(verdict=_verdict(items), preflight_verdict=pre)
        return out
    if purpose == "delivery":
        di = []
        vsha = None
        v = pr.dir / "output" / f"{pr.id}.mp4"
        if v.exists():
            vsha = EV.sha256_file(v)
        di.append({"id": "video_exists", "ok": bool(vsha), "kind": "required", "msg": "final video assembled" if vsha
                   else "no output/<id>.mp4"})
        dl = prof.get("delivery", {}).get("levels", [4, 5])
        dallow = set(prof.get("delivery", {}).get("allow_not_tested", []))
        if rep and not rep.get("legacy_v1"):
            dcov = [c for c in rep.get("coverage", []) if c["level"] in dl]
            miss = [c for c in dcov if c["tool"] not in dallow and (c["state"] != "OK" or c["qc"] == "NOT_TESTED")]
            stale = [c for c in dcov if c["state"] == "OK" and c.get("video_sha256") not in (None, vsha) and c["level"] == 5]
            di.append({"id": "delivery_checks", "ok": not miss and not stale, "kind": "required",
                       "msg": (f"delivery checks {dl} ran on this video" if not miss and not stale else
                               ("not run: " + ", ".join(c["tool"] for c in miss[:6]) if miss else "")
                               + (" stale (ran on another video): " + ", ".join(c["tool"] for c in stale[:6]) if stale else ""))})
            prov = [f for f in rep["findings"] if f["check"].startswith("provenance:") and f["status"] == "FAIL"]
            di.append({"id": "provenance", "ok": not prov, "kind": "required",
                       "msg": "frame provenance PASS" if not prov else f"{len(prov)} provenance failure(s)"})
        else:
            di.append({"id": "delivery_checks", "ok": False, "kind": "required", "msg": f"no v1.1 QC report for {bid}"})
        dblk, dmaj = [], []
        for f in live:
            if f["status"] in ("FAIL", "WARN") and f["severity"] in ("BLOCKER", "MAJOR"):
                did = policy.defect_id(f)
                if f["severity"] == "BLOCKER":
                    dblk.append(did)
                elif not _accepted(pr, did, bid):
                    dmaj.append(did)
        di.append({"id": "no_blockers", "ok": not dblk, "kind": "required", "msg": "no BLOCKER" if not dblk else ", ".join(dblk[:5])})
        di.append({"id": "majors_resolved", "ok": not dmaj, "kind": "required",
                   "msg": "MAJOR fixed or accepted" if not dmaj else f"{len(dmaj)} open MAJOR: " + ", ".join(dmaj[:5])})
        if prof.get("delivery", {}).get("require_preflight", True):
            di.append({"id": "preflight_accepted", "ok": pre == "ACCEPTED", "kind": "required",
                       "msg": f"preflight {pre} for {bid}"})
        di.append({"id": "inputs_current", "ok": cur is True, "kind": "required",
                   "msg": "video's build matches current inputs" if cur else "inputs changed since the build (stale)"})
        from . import voice
        vc = voice.check(pr)
        di.append({"id": "usage_rights", "ok": vc["ok"], "kind": "required", "msg": vc["message"]})
        out.update(items=di, verdict=_verdict(di), preflight_verdict=pre, video_sha256=vsha, use=vc["use"])
        return out
    raise ValueError(f"unknown gate purpose {purpose}")


def _verdict(items):
    if all(i["ok"] for i in items):
        return "ACCEPTED"
    hard = {"policy:repair_limit", "policy:engine_integrity", "no_blockers", "config_valid", "usage_rights", "provenance"}
    if any(not i["ok"] and i["id"] in hard for i in items):
        return "BLOCKED"
    return "PENDING"


def require(pr, purpose):
    """raise GateBlocked unless the gate is ACCEPTED (called by every final-render / delivery entry point)"""
    ev = evaluate(pr, purpose)
    if ev["verdict"] != "ACCEPTED":
        bad = [f"{i['id']}: {i['msg']}" for i in ev["items"] if not i["ok"]]
        raise GateBlocked(f"{purpose} gate {ev['verdict']} for build {ev['build_id']}:\n  - " + "\n  - ".join(bad))
    return ev


def diagnostic_allowance(pr, frames):
    """render.shot / render.clip before preflight acceptance: bounded fraction of the episode per build"""
    bid = _bid(pr)
    prof = _profile(pr)
    st_total = None
    f = pr.dir / "build" / "plan.json"
    if f.exists():
        st_total = json.loads(f.read_text())["end"]
    frac = float((prof.get("diagnostic_render") or {}).get("max_fraction_of_episode", 0.35))
    used = sum(e.get("n", 0) for e in Ledger(pr).d["entries"] if e.get("diagnostic") and e.get("build_id") == bid)
    cap = int(frac * (st_total or 0))
    pre = evaluate(pr, "preflight", run_validate=False)["verdict"]
    if pre == "ACCEPTED":
        return {"ok": True, "used": used, "cap": None, "msg": "preflight accepted: diagnostic cap not applied"}
    ok = used + len(frames) <= cap
    return {"ok": ok, "used": used, "cap": cap,
            "msg": f"diagnostic frames for {bid}: used {used} + {len(frames)} vs cap {cap} "
                   f"({frac:.0%} of {st_total}) before preflight acceptance"}


def state(pr):
    from ..core.project import status as pstatus
    st = pstatus(pr)
    bid = st.get("build_id")
    if not st.get("plan"):
        return {"state": "CREATED", "why": "no plan"}
    if not st.get("scene"):
        return {"state": "PLANNED", "why": "no scene build"}
    if st.get("scene_current") is False:
        return {"state": "PLANNED", "why": "inputs changed after the scene build (stale)"}
    if not list((pr.state / "evidence" / str(bid) / "contact_sheet").glob("*")):
        return {"state": "SCENE_READY", "why": "no archived contact sheet for this build"}
    pre = evaluate(pr, "preflight", run_validate=False)
    if pre["verdict"] == "BLOCKED":
        return {"state": "BLOCKED", "why": "; ".join(i["msg"] for i in pre["items"] if not i["ok"])[:400]}
    if pre["verdict"] != "ACCEPTED":
        has_rep = qcstore.load_report(pr, bid) is not None
        return {"state": "PREFLIGHT_PENDING" if has_rep else "PREVIEW_READY",
                "why": "; ".join(i["msg"] for i in pre["items"] if not i["ok"])[:400]}
    if (pr.state / "render_lock.json").exists():
        return {"state": "RENDERING", "why": json.loads((pr.state / "render_lock.json").read_text()).get("since", "")}
    complete = bool(st.get("frames_total")) and st["frames_rendered"] >= st["frames_total"]
    if not complete:
        fr = evaluate(pr, "final_render", run_validate=False)
        return {"state": "RENDER_AUTHORIZED" if fr["verdict"] == "ACCEPTED" else "PREFLIGHT_ACCEPTED",
                "why": "; ".join(i["msg"] for i in fr["items"] if not i["ok"])[:400]}
    if not st.get("final_video"):
        return {"state": "RENDERED", "why": "video not assembled"}
    dv = evaluate(pr, "delivery", run_validate=False)
    exp = list((pr.dir / "deliveries").glob(f"{pr.id}_*.json")) if (pr.dir / "deliveries").exists() else []
    if any(json.loads(e.read_text()).get("sha256") == dv.get("video_sha256") and
           json.loads(e.read_text()).get("delivery_accepted") for e in exp):
        return {"state": "DELIVERED", "why": "exported with an accepted delivery gate"}
    if dv["verdict"] == "ACCEPTED":
        return {"state": "DELIVERY_ACCEPTED", "why": "ready for video.export"}
    return {"state": "DELIVERY_QC_PENDING" if dv["verdict"] == "PENDING" else "BLOCKED",
            "why": "; ".join(i["msg"] for i in dv["items"] if not i["ok"])[:400]}
