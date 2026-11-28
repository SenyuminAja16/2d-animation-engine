"""qc.interaction -- semantic interaction acceptance (Studio v1.1).

Path clearance is not handover success. This check reads the engine's own records of the scene build
(build/interaksi.json, written by engine/bl_interact.py for EVERY frame) and judges each critical interaction window:

  interaction:handover_reach        solver verdict at the transfer frame (serah_terima.status_jangkauan)
  interaction:ik_critical           arm IK misses (> tolerance) of the giver/receiver inside the window
  interaction:giver_contact         giver hand <-> prop residual on the frames before the transfer
  interaction:receiver_contact      receiver hand <-> prop at the transfer (solver estimate + measured frames)
  interaction:ownership_transition  the prop changed holder only while BOTH hands were in contact
  interaction:contact_continuity    receiver keeps contact after the transfer
  interaction:action_contact        pick / put / drink / eat phases: IK misses + measurement coverage
  interaction:engine_note           other engine notes (unsupported or failed states)

Measured vs. missing: the engine writes residual 0.0 for a held prop also when it could NOT measure it (the holder is
seen from the back or the arm is not IK-solved). A frame counts as measured only when the engine logged an arm solve
for it (props[<prop>].lengan_per_frame). An empty or partial measured set is NOT_TESTED, never PASS.

Severity follows narrative criticality: an action with `critical: true` (default for give) fails as BLOCKER,
otherwise MAJOR. Every finding carries action id, prop id, shot ids, frame range and a suggested recovery.
"""
from __future__ import annotations

import json
import math

from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, plan_of, proj, rel, result

TOL_PX = 6.0             # engine tolerance: bl_interact marks a handover 'tidak_terjangkau' and an ik_miss above 6 px
JUMP_M = 0.05            # prop displacement at a holder change that reads as a pop
CRITICAL_DEFAULT = {"give": True, "hand_over": True, "receive": True}
HAND_OF_SIDE = {-1: "right", 1: "left"}          # engine side convention (engine/plan.py HAND_SIDE: kanan -1, kiri +1)


def _shots(plan, a, b):
    return [f"shot_{s['n']:03d}" for s in plan.get("shots", []) if s["f0"] <= b and s["f1"] >= a]


def _shot_of(plan, f):
    return next((s for s in plan.get("shots", []) if s["f0"] <= f <= s["f1"]), None)


def _holder_segments(inter, prop):
    tl = (inter.get("timeline") or {}).get(f"benda_{prop}") or []
    return [(a, b, m, who, hs) for a, b, m, who, hs in tl]


def _holder_at(segs, f):
    for a, b, m, who, hs in segs:
        if a <= f < b:
            return m, who, hs
    return None, None, None


def _measured(inter, prop):
    p = (inter.get("props") or {}).get(prop) or {}
    return {int(k) for k in (p.get("lengan_per_frame") or {})}


def _rows(inter, prop):
    return {int(r[0]): r for r in (inter.get("per_frame") or {}).get(prop, [])}


def _loc(plan, name, f):
    c = next((c for c in plan.get("characters", []) if c["name"] == name), None)
    if not c or not c.get("loc"):
        return None
    keys = sorted(c["loc"], key=lambda k: k[0])
    if f <= keys[0][0]:
        return keys[0][1], keys[0][2]
    for (f0, x0, y0, *_), (f1, x1, y1, *_) in zip(keys, keys[1:]):
        if f0 <= f <= f1:
            t = (f - f0) / max(1, f1 - f0)
            return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
    return keys[-1][1], keys[-1][2]


def _walking(plan, name, f):
    c = next((c for c in plan.get("characters", []) if c["name"] == name), None)
    return next(([a, b] for a, b in (c or {}).get("walking") or [] if a <= f <= b), None)


def _match_action(actions, do, who, to=None):
    for i, a in enumerate(actions or []):
        if str(a.get("do")) in ((do,) if do != "give" else ("give", "hand_over")) and a.get("who") == who and \
                (to is None or a.get("to") == to):
            return i, a
    return None, None


def _action_ref(i, a, fallback):
    if a is None:
        return fallback, None
    return (a.get("id") or f"actions[{i}]"), i


def _contact(rows, measured, frames, tol=TOL_PX):
    """-> (status, max_px, n_measured, n_total, worst_frames)"""
    meas = [f for f in frames if f in measured and f in rows]
    if not frames:
        return "NOT_APPLICABLE", None, 0, 0, []
    if not meas:
        return "NOT_TESTED", None, 0, len(frames), []
    px = {f: rows[f][2] for f in meas}
    worst = sorted((f for f in meas if px[f] > tol), key=lambda f: -px[f])
    mx = max(px.values())
    if worst:
        return "FAIL", mx, len(meas), len(frames), worst
    if len(meas) < len(frames):
        return "NOT_TESTED", mx, len(meas), len(frames), []
    return "PASS", mx, len(meas), len(frames), []


def _recoveries(h, plan, action_idx, giver, recv, shot, recv_view, dist, giver_side=None):
    rec = []
    alt = ((h.get("diagnosa") or {}).get("tangan_pemberi_lain_px") or [])
    other = HAND_OF_SIDE.get(-giver_side, "<other hand>") if giver_side in (-1, 1) else "<other hand>"
    if alt and max(alt) <= TOL_PX:
        rec.append(f"repair.interaction --action {action_idx if action_idx is not None else '<n>'} --hand {other}: the "
                   f"engine's search shows the giver's other hand reaches the transfer point (residual "
                   f"{alt[0]}/{alt[1]} px)")
    if recv_view == "back" and shot:
        rec.append(f"camera.compose --shot {shot['n']} --camera medium --subject {giver} --toward {recv}: the receiver "
                   f"faces away from the camera at the transfer, so her hand cannot be seen or measured; an interaction "
                   f"shot must show both hands (visibility of the action > an impressive angle)")
    for who in (recv, giver):
        w = _walking(plan, who, h["frame"])
        if w:
            rec.insert(0, f"{who} is still walking at the transfer (walk f{w[0]}-{w[1]}): end the walk before the "
                          f"handover (set `until:` on the walk action to a cue before the give) so both stand within "
                          f"reach")
    if dist is not None and dist > 1.3:
        rec.append(f"repair.blocking --name {recv} (move ~{dist - 1.1:.2f} m toward {giver}): characters are "
                   f"{dist:.2f} m apart; supported handover distance is 0.8-1.3 m")
    rec.append(f"narrative fallback (no transfer): {giver} puts the object on a table anchor (`put`) and {recv} picks it up "
               f"(`pick`), or keep it with {giver} and cover the beat with an insert/reaction shot -- never let the "
               f"object change hands without contact")
    return rec


def evaluate(inter, plan, production=None):
    """pure function over engine records -> (findings, windows). Used by qc.interaction and the regression tests."""
    actions = (production or {}).get("actions") or []
    findings, windows = [], []
    notes_used = set()
    measured_cache = {}
    for h in inter.get("serah_terima") or []:
        prop, fx, giver, recv = h["benda"], int(h["frame"]), h["pemberi"], h["penerima"]
        fase = [x for x in inter.get("fase") or [] if x["benda"] == prop]
        f_start = min([x["f0"] for x in fase if x["tokoh"] == giver and str(x["fase"]).startswith("carry(serah")
                       and x["f1"] == fx] or [fx - 14])
        f_end = max([x["f1"] for x in fase if x["tokoh"] == recv and x["fase"] == "carry" and x["f0"] == fx] or [fx + 12])
        i, a = _match_action(actions, "give", giver, recv)
        aid, aidx = _action_ref(i, a, f"{giver}.give->{recv}@f{fx}")
        critical = bool((a or {}).get("critical", CRITICAL_DEFAULT["give"]))
        sev = "BLOCKER" if critical else "MAJOR"
        shots = _shots(plan, f_start, f_end)
        shot = _shot_of(plan, fx)
        tampak = (h.get("diagnosa") or {}).get("tampak") or [None, None, None, None]
        recv_view = tampak[2] if len(tampak) > 2 else None
        pg, pr_ = _loc(plan, giver, fx), _loc(plan, recv, fx)
        dist = math.dist(pg, pr_) if pg and pr_ else None
        g_side = next((hs for a_, b_, m_, who_, hs in _holder_segments(inter, prop) if who_ == giver and a_ < fx <= b_), None)
        rec = _recoveries(h, plan, aidx, giver, recv, shot, recv_view, dist, g_side)
        wid = f"win:{aid}:{prop}"
        frames = [f_start, f_end]
        base = {"distance_m": round(dist, 2) if dist is not None else None, "action_id": aid, "action_index": aidx, "prop": prop, "frames": frames, "transfer_frame": fx,
                "giver": giver, "receiver": recv, "critical": critical, "window_id": wid,
                "defect_scope": f"{aid}:{prop}", "entities": sorted({f"char:{giver}", f"char:{recv}",
                                                                     f"prop:{prop}"} | ({f"action:{aidx}"} if aidx is not None else set())),
                "recovery": rec}
        windows.append({"id": wid, "kind": "give", "action_id": aid, "prop": prop, "frames": frames, "transfer": fx,
                        "shots": shots, "critical": critical, "who": [giver, recv]})
        segs = _holder_segments(inter, prop)
        rows = _rows(inter, prop)
        measured = measured_cache.setdefault(prop, _measured(inter, prop))

        def F(check, status, msg, extra=None, severity=None, fr=None):
            findings.append(Finding(f"interaction:{check}", status,
                                    severity or (sev if status == "FAIL" else ("MINOR" if status == "WARN" else "INFO")),
                                    msg, shot_ids=shots, frames=fr if fr is not None else list(range(f_start, f_end + 1, 4)),
                                    kind="automatic", data={**base, **(extra or {})}))

        # 1 reachability
        st = h.get("status_jangkauan")
        rp, rr = h.get("residual_pemberi_px"), h.get("residual_penerima_px")
        if st == "ok":
            F("handover_reach", "PASS", f"{aid} {prop} f{fx}: transfer point reachable by both hands "
              f"(giver {rp} px, receiver {rr} px)", {"residual_px": [rp, rr]}, fr=[fx])
        elif st is None:
            F("handover_reach", "NOT_TESTED", f"{aid} {prop} f{fx}: engine record has no reach verdict", fr=[fx])
        else:
            F("handover_reach", "FAIL", f"{aid} {prop} f{fx}: transfer point NOT reachable ({st}; giver {rp} px, "
              f"receiver {rr} px > {TOL_PX:g} px). A collision-free path does not make this a handover.",
              {"residual_px": [rp, rr], "engine_status": st}, fr=[fx])
            notes_used.add(prop)
        # 2 IK misses inside the window
        miss = [m for m in inter.get("ik_miss") or [] if f_start <= m[1] <= f_end and m[0] in (giver, recv)]
        win_frames = list(range(f_start, f_end + 1))
        cov = sum(1 for f in win_frames if f in measured)
        if miss:
            F("ik_critical", "FAIL", f"{aid}: {len(miss)} arm IK miss(es) in the critical window f{f_start}-{f_end} "
              f"(max {max(m[3] for m in miss)} px: " + ", ".join(f"{m[0]} f{m[1]} {m[3]}px" for m in miss[:6]) + ")",
              {"ik_miss": [[m[0], m[1], m[3]] for m in miss], "measured_frames": cov, "window_frames": len(win_frames)},
              fr=[m[1] for m in miss])
        elif cov == 0:
            F("ik_critical", "NOT_TESTED", f"{aid}: no arm solve logged in f{f_start}-{f_end} (0/{len(win_frames)} "
              f"frames measured)", {"measured_frames": 0, "window_frames": len(win_frames)})
        else:
            F("ik_critical", "PASS" if cov == len(win_frames) else "NOT_TESTED",
              f"{aid}: no IK miss; {cov}/{len(win_frames)} window frames measured",
              {"measured_frames": cov, "window_frames": len(win_frames)})
        # 3 giver contact before the transfer
        gfr = [f for f in range(f_start, fx) if _holder_at(segs, f)[1] == giver]
        s3, mx3, n3, t3, w3 = _contact(rows, measured, gfr)
        F("giver_contact", s3, f"{aid}: giver {giver} hand-prop residual before transfer f{f_start}-{fx - 1}: "
          + (f"max {mx3} px over {n3}/{t3} measured frames" if mx3 is not None else f"0/{t3} frames measured (not success)")
          + (f"; worst {', '.join(f'f{f}' for f in w3[:5])}" if w3 else ""),
          {"max_px": mx3, "measured": n3, "frames_total": t3}, fr=w3[:10] or gfr[-4:])
        # 4 receiver contact at transfer
        rfr = [f for f in range(fx, min(fx + 3, f_end + 1)) if _holder_at(segs, f)[1] == recv]
        s4, mx4, n4, t4, _w4 = _contact(rows, measured, rfr)
        est_bad = rr is not None and rr > TOL_PX
        if est_bad:
            s4b = "FAIL"
            msg4 = f"{aid}: receiver {recv} hand does not reach the prop at f{fx} (solver residual {rr} px > {TOL_PX:g})"
        elif s4 == "NOT_TESTED":
            s4b = "NOT_TESTED"
            msg4 = (f"{aid}: receiver {recv} contact at f{fx} not measurable ({n4}/{t4} frames; receiver view "
                    f"'{recv_view}') -- review the window visually")
        else:
            s4b = s4
            msg4 = f"{aid}: receiver {recv} contact at f{fx}: {s4} (max {mx4} px, {n4}/{t4} measured)"
        F("receiver_contact", s4b, msg4, {"solver_residual_px": rr, "measured": n4, "receiver_view": recv_view}, fr=[fx])
        # 5 ownership transition
        tr = next((t for t in inter.get("transisi_kepemilikan") or [] if t["benda"] == prop and t["frame"] == fx), None)
        g_last = [f for f in gfr if fx - 3 <= f < fx]
        s_g_last = _contact(rows, measured, g_last)
        reasons = []
        if st not in (None, "ok"):
            reasons.append("transfer point unreachable")
        if s_g_last[0] == "FAIL":
            reasons.append(f"giver hand {s_g_last[1]} px from the prop just before the transfer")
        if est_bad:
            reasons.append(f"receiver hand {rr} px from the prop at the transfer")
        if tr and tr.get("lompatan_m") is not None and tr["lompatan_m"] > JUMP_M:
            reasons.append(f"prop jumps {tr['lompatan_m']} m at the transfer")
        own = f"{tr['dari']} -> {tr['ke']}" if tr else f"{giver} -> {recv}"
        if reasons:
            F("ownership_transition", "FAIL", f"{aid} {prop} f{fx}: ownership {own} while " + "; ".join(reasons)
              + " -- the object changes hands without contact", {"transition": tr, "reasons": reasons}, fr=[fx - 1, fx])
        elif tr is None:
            F("ownership_transition", "NOT_TESTED", f"{aid} {prop} f{fx}: no ownership transition recorded", fr=[fx])
        elif s4b == "NOT_TESTED" or s_g_last[0] == "NOT_TESTED":
            F("ownership_transition", "NOT_TESTED", f"{aid} {prop} f{fx}: {own}; contact on one side not measurable",
              {"transition": tr}, fr=[fx])
        else:
            F("ownership_transition", "PASS", f"{aid} {prop} f{fx}: {own} with both hands in contact "
              f"(jump {tr.get('lompatan_m')} m)", {"transition": tr}, fr=[fx])
        # 6 contact continuity after the transfer
        afr = [f for f in range(fx, f_end + 1) if _holder_at(segs, f)[1] == recv]
        s6, mx6, n6, t6, w6 = _contact(rows, measured, afr)
        F("contact_continuity", s6, f"{aid}: receiver {recv} keeps contact f{fx}-{f_end}: "
          + (f"max {mx6} px, {n6}/{t6} frames measured" if mx6 is not None else
             f"0/{t6} frames measured -- an empty sample set is not success (receiver view '{recv_view}')"),
          {"max_px": mx6, "measured": n6, "frames_total": t6}, fr=w6[:10] or afr[::3])

    # other physical actions: pick / put / drink / eat phases
    phase_kinds = {"reach": "pick", "grip": "pick", "lift": "pick", "grip+minum": "drink", "grip+makan": "eat",
                   "letak": "put", "put": "put", "taruh": "put"}
    for x in inter.get("fase") or []:
        kind = phase_kinds.get(str(x["fase"]))
        if kind is None or x["f1"] - x["f0"] < 1:
            continue
        prop, who, a0, a1 = x["benda"], x["tokoh"], x["f0"], x["f1"]
        if kind == "pick" and x["fase"] != "lift":
            continue                                   # judge the pick once, over its lift phase (+ reach before)
        if kind == "pick":
            a0 = min([y["f0"] for y in inter["fase"] if y["benda"] == prop and y["tokoh"] == who and y["fase"] == "reach"
                      and y["f1"] <= x["f1"]] or [a0])
        i, a = _match_action(actions, {"pick": "pick", "put": "put", "drink": "drink", "eat": "drink"}[kind], who)
        if a is None and kind == "drink":
            i, a = _match_action(actions, "eat", who)
        aid, aidx = _action_ref(i, a, f"{who}.{kind}@f{a0}")
        critical = bool((a or {}).get("critical", False))
        sev = "BLOCKER" if critical else "MAJOR"
        shots = _shots(plan, a0, a1)
        measured = measured_cache.setdefault(prop, _measured(inter, prop))
        rows = _rows(inter, prop)
        segs = _holder_segments(inter, prop)
        held = [f for f in range(a0, a1 + 1) if _holder_at(segs, f)[1] == who]
        miss = [m for m in inter.get("ik_miss") or [] if a0 <= m[1] <= a1 and m[0] == who]
        s, mx, n, t, w = _contact(rows, measured, held)
        if miss and s != "FAIL":
            s, w = "FAIL", [m[1] for m in miss]
        data = {"action_id": aid, "action_index": aidx, "prop": prop, "frames": [a0, a1], "critical": critical,
                "defect_scope": f"{aid}:{prop}", "entities": sorted({f"char:{who}", f"prop:{prop}"} |
                                                                    ({f"action:{aidx}"} if aidx is not None else set())),
                "measured": n, "frames_total": t, "max_px": mx,
                "recovery": ["repair.interaction: other hand or a closer anchor (`at`)", "repair.blocking: move the "
                             "character within reach (~0.4 x height)", "camera: keep the acting hand visible (medium or "
                             "wider on the acting character)"]}
        windows.append({"id": f"win:{aid}:{prop}", "kind": kind, "action_id": aid, "prop": prop, "frames": [a0, a1],
                        "shots": shots, "critical": critical, "who": [who]})
        msg = (f"{aid} {kind} {prop} f{a0}-{a1}: " +
               (f"{len(miss)} IK miss(es) max {max(m[3] for m in miss)} px; " if miss else "") +
               (f"hand-prop residual max {mx} px, {n}/{t} frames measured" if mx is not None else
                f"0/{t} frames measured (not success)"))
        findings.append(Finding("interaction:action_contact", s, sev if s == "FAIL" else "INFO", msg, shot_ids=shots,
                                frames=w[:10] or held[::6], kind="automatic", data=data))
    # unsupported / failed states reported by the engine that no check above consumed
    for n in inter.get("notes") or []:
        if any(p in n for p in notes_used):
            continue
        findings.append(Finding("interaction:engine_note", "WARN", "MINOR", f"engine note: {n}", kind="automatic",
                                data={"defect_scope": "note:" + n[:40]}))
    if not findings:
        findings.append(Finding("interaction", "NOT_APPLICABLE", "INFO", "no physical interactions in this episode"))
    return findings, windows


@tool("qc.interaction", "Semantic interaction acceptance per critical window (handover reach, IK misses, giver/receiver "
      "contact, ownership transition, contact continuity, pick/put/drink/eat contact) from the engine's per-frame "
      "records; missing measurements are NOT_TESTED, never PASS", inputs={"project": PROJECT}, cost="free",
      artifacts=("build/interaksi.json",), example="python -m studio tools run qc.interaction --project ep1")
def qc_interaction(project):
    pr = proj(project)
    f = pr.dir / "build" / "interaksi.json"
    if not f.exists():
        return result("qc.interaction", pr, status="SKIPPED", qc_status="NOT_TESTED",
                      summary="no scene build (build/interaksi.json): run preview first")
    inter = json.loads(f.read_text())
    plan = plan_of(pr)
    findings, windows = evaluate(inter, plan, pr.production() if pr.production_file.exists() else None)
    res = result("qc.interaction", pr, artifacts=[rel(f)], data={"windows": windows,
                 "record_build_id": inter.get("build_id")})
    for x in findings:
        res.add(x)
    res.finish_qc()
    bad = [x for x in findings if x.status == "FAIL"]
    nt = [x for x in findings if x.status == "NOT_TESTED"]
    res.metrics = {"windows": len(windows), "critical_windows": sum(1 for w in windows if w["critical"]),
                   "fail": len(bad), "not_tested": len(nt), "frame_coverage": "every frame (engine per-frame record)"}
    res.summary = (f"qc.interaction: {res.qc_status} -- {len(windows)} window(s), {len(bad)} FAIL, {len(nt)} NOT_TESTED")
    return res
