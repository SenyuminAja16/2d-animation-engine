"""preflight.*, render.authorize, delivery.check, policy.*, voice.*, studio.mode (Studio v1.1)"""
from __future__ import annotations

from ..core import gate as G
from ..core import policy
from ..core import voice as V
from ..core.result import Finding
from ..registry.tools import tool
from ._common import PROJECT, ToolResult, proj, rel, result


def _gate_result(tool_id, pr, ev, save_kind=None):
    from ..core import qcstore
    res = result(tool_id, pr)
    for i in ev["items"]:
        res.add(Finding(f"gate:{i['id']}", "PASS" if i["ok"] else "FAIL", "INFO" if i["ok"] else
                        ("BLOCKER" if ev["verdict"] == "BLOCKED" and i["id"] in ("no_blockers", "policy:repair_limit",
                                                                                 "policy:engine_integrity", "config_valid",
                                                                                 "usage_rights", "provenance") else "MAJOR"),
                        i["msg"], kind="automatic"))
    res.finish_qc()
    res.data = {"verdict": ev["verdict"], "build_id": ev["build_id"], "critical_windows": ev.get("critical_windows"),
                "state": G.state(pr)["state"]}
    if save_kind and ev.get("build_id"):
        res.artifacts.append(rel(qcstore.write_gate(pr, ev["build_id"], save_kind, {**ev, "state": res.data["state"]})))
    bad = [i for i in ev["items"] if not i["ok"]]
    res.summary = f"{tool_id}: {ev['verdict']} ({len(ev['items']) - len(bad)}/{len(ev['items'])} conditions met)"
    res.data["next"] = bad[0]["msg"][:200] if bad else ("render.authorize (ask the user)" if tool_id == "preflight.run" else "")
    return res


@tool("preflight.run", "Evaluate pre-render acceptance for the CURRENT build: config valid, build current, required "
      "level 1-2 checks ran, critical interaction windows reviewed with evidence, no BLOCKER, MAJOR fixed or accepted, "
      "evidence archived, no repair-policy violation, engine unchanged in production mode. Does not render.",
      inputs={"project": PROJECT}, cost="free", artifacts=("studio/qc/<build>/preflight.json",),
      example="python -m studio tools run preflight.run --project ep1")
def preflight_run(project):
    pr = proj(project)
    return _gate_result("preflight.run", pr, G.evaluate(pr, "preflight"), "preflight")


@tool("render.authorize", "Record the USER's explicit authorization to spend remote GPU on the current build (bound "
      "to its build id and production hash). Raises project budget.gpu_remote_minutes to cover it.",
      inputs={"project": PROJECT, "minutes": {"type": "float", "required": True},
              "by": {"type": "str", "required": True, "help": "who authorized (e.g. user)"},
              "note": {"type": "str", "required": True, "help": "the user's explicit words, quoted"}},
      mutates=True, cost="free", example="python -m studio tools run render.authorize --project ep1 --minutes 30 "
                                         "--by user --note \"yes, render it on Colab, 30 min\"")
def render_authorize(project, minutes, by, note):
    pr = proj(project)
    bid = G._bid(pr)
    if not bid:
        raise ValueError("no scene build to authorize")
    pre = G.evaluate(pr, "preflight")
    if pre["verdict"] != "ACCEPTED":
        res = _gate_result("render.authorize", pr, pre)
        res.status = "BLOCKED_BUDGET"
        res.summary = f"not authorized: preflight is {pre['verdict']} -- authorize only an accepted build"
        return res
    from ..core.budget import Ledger
    led = Ledger(pr)
    rec = policy.approve(pr, "render_authorization", by, note, build_id=bid, minutes=float(minutes),
                         production_sha=G._prod_sha(pr))
    b = pr.meta.setdefault("budget", {})
    need = round(led.used("gpu_remote") + float(minutes), 1)
    if float(b.get("gpu_remote_minutes", 0) or 0) < need:
        b["gpu_remote_minutes"] = need
        pr.save_meta()
        policy.remember(pr)
    return result("render.authorize", pr, summary=f"{rec['approval_id']}: {minutes} remote minutes for build {bid} "
                  f"authorized by {by}", data={"approval": rec})


@tool("delivery.check", "Evaluate delivery acceptance of the assembled video (delivery QC on THIS video, no BLOCKER, "
      "MAJOR fixed/accepted, preflight accepted, usage rights for the declared use). Does not export.",
      inputs={"project": PROJECT}, cost="free", artifacts=("studio/qc/<build>/delivery.json",))
def delivery_check(project):
    pr = proj(project)
    return _gate_result("delivery.check", pr, G.evaluate(pr, "delivery"), "delivery")


@tool("policy.status", "Operating mode, open defects with repair attempts/limits, mutation counts by intent, "
      "policy violations, production state", inputs={"project": PROJECT}, cost="free")
def policy_status(project):
    pr = proj(project)
    policy.sync_out_of_band(pr)
    s = policy.summary(pr)
    st = G.state(pr)
    res = result("policy.status", pr, summary=f"{st['state']} | mode {s['mode']} | {len(s['open_defects'])} open defect(s) | "
                 f"{s['mutations']} mutation(s) | {len(s['violations'])} violation(s)",
                 data={**s, "state": st, "engine": policy.engine_integrity()})
    for d in s["open_defects"]:
        res.add(Finding(f"defect:{d['defect']}", "WARN" if d["attempts"] < d["limit"] else "FAIL",
                        "MAJOR" if d["severity"] != "BLOCKER" else "BLOCKER",
                        f"{d['attempts']}/{d['limit']} attempts -- {d['message']}"))
    return res.finish_qc() if res.findings else res


@tool("policy.approve_repair", "Record the user's explicit approval for extra repair attempts on ONE defect id "
      "(a general 'continue' is not approval)", mutates=True, cost="free",
      inputs={"project": PROJECT, "defect": {"type": "str", "required": True}, "by": {"type": "str", "required": True},
              "note": {"type": "str", "required": True, "help": "the user's explicit words, quoted"},
              "attempts": {"type": "int", "default": 1}})
def approve_repair(project, defect, by, note, attempts):
    pr = proj(project)
    if defect not in policy.open_defects(pr) and not defect.startswith("adhoc:"):
        raise ValueError(f"'{defect}' is not an open defect (repair.suggest lists the ids)")
    rec = policy.approve(pr, "repair_extra", by, note, defect=defect, extra_attempts=int(attempts))
    return result("policy.approve_repair", pr, summary=f"{rec['approval_id']}: +{attempts} attempt(s) for {defect} "
                  f"(limit now {policy.repair_limit(pr, defect)})")


@tool("policy.accept_finding", "Record the user's explicit acceptance of a MAJOR finding for delivery (BLOCKER cannot "
      "be accepted)", mutates=True, cost="free",
      inputs={"project": PROJECT, "defect": {"type": "str", "required": True}, "by": {"type": "str", "required": True},
              "note": {"type": "str", "required": True}})
def accept_finding(project, defect, by, note):
    pr = proj(project)
    d = policy.open_defects(pr).get(defect)
    if d is None:
        raise ValueError(f"'{defect}' is not an open defect")
    if d["severity"] == "BLOCKER":
        raise ValueError("a BLOCKER cannot be accepted: fix it, restage, or drop the beat")
    rec = policy.approve(pr, "major_accept", by, note, defect=defect, build_id=G._bid(pr))
    return result("policy.accept_finding", pr, summary=f"{rec['approval_id']}: {defect} accepted by {by} for build "
                  f"{rec['build_id']}")


@tool("policy.waive_violation", "Record the user's decision about an out-of-band edit that exceeded a repair limit",
      mutates=True, cost="free", inputs={"project": PROJECT, "defect": {"type": "str", "required": True},
                                         "by": {"type": "str", "required": True}, "note": {"type": "str", "required": True}})
def waive_violation(project, defect, by, note):
    pr = proj(project)
    rec = policy.approve(pr, "violation_waiver", by, note, defect=defect)
    return result("policy.waive_violation", pr, summary=f"{rec['approval_id']}: violation on {defect} waived by {by}")


@tool("studio.mode", "Show or set the studio operating mode: production (default; episode config only) or "
      "development (explicitly authorized shared engine/asset work)",
      inputs={"set": {"type": "str", "choices": ("production", "development")}, "by": {"type": "str"},
              "reason": {"type": "str"}}, mutates=True, cost="free",
      example="python -m studio mode development --by user --reason 'fix handover solver (approved)'")
def studio_mode(set, by, reason):
    if set:
        rec = policy.set_mode(set, by, reason)
        return ToolResult(tool_id="studio.mode", summary=f"mode -> {rec['mode']} (by {by}; engine baseline "
                          f"{rec['engine_source_hash'][:12]})", data=rec)
    m = policy.mode()
    ei = policy.engine_integrity()
    return ToolResult(tool_id="studio.mode", summary=f"mode {m['mode']}; engine {ei['status']}", data={**m, "engine": ei})


@tool("voice.providers", "Voice providers with implementation status, cost, word timestamps and commercial-use terms",
      cost="free", example="python -m studio tools run voice.providers")
def voice_providers():
    return ToolResult(tool_id="voice.providers", summary=", ".join(f"{k} ({'ok' if v['implemented'] else 'deferred'}; "
                      f"commercial: {v['commercial_use']})" for k, v in V.PROVIDERS.items()), data={"providers": V.PROVIDERS})


@tool("voice.check", "Usage-rights check for the project's voice provider against its declared use "
      "(project.yaml delivery.use); commercial use is blocked without a verified licence record",
      inputs={"project": PROJECT}, cost="free")
def voice_check(project):
    pr = proj(project)
    c = V.check(pr)
    res = result("voice.check", pr, summary=c["message"], data=c)
    res.add(Finding("usage_rights:voice", "PASS" if c["ok"] and c.get("commercial_cleared", c["use"] != "commercial")
                    else ("WARN" if c["ok"] else "FAIL"), "INFO" if c["ok"] else "BLOCKER", c["message"]))
    return res.finish_qc()
