"""Metrics of a fresh-session production run (Studio v1.1 §16). Reads only local files.

usage: fresh_session_metrics.py <project_id> [--transcript <claude session .jsonl>]
"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _jsonl(p):
    return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()] if Path(p).exists() else []


def _t(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, AttributeError):
        return None


TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _is_user_prompt(r):
    """a prompt typed by the user -- not a tool result, not injected meta text (skill bodies, image notes, reminders)"""
    if r.get("type") != "user" or r.get("isMeta") or r.get("sourceToolUseID"):
        return False
    origin = (r.get("origin") or {}).get("kind")
    if origin is not None and origin != "human":
        return False
    c = (r.get("message") or {}).get("content")
    if isinstance(c, str):
        return bool(c.strip())
    return any(isinstance(x, dict) and x.get("type") == "text" for x in c or [])


def metrics_from_records(rows):
    """Streamed transcripts repeat an assistant message in several records (one per content block, each carrying the
    message usage): count every tool_use id once and the usage of each message id once (last record wins)."""
    skills, tools, seen, usage, prompts, first = Counter(), Counter(), set(), {}, 0, None
    for r in rows:
        first = first or _t(r.get("timestamp", ""))
        msg = r.get("message") or {}
        if _is_user_prompt(r):
            prompts += 1
        content = msg.get("content") if isinstance(msg.get("content"), list) else []
        if r.get("type") == "assistant":
            mid = msg.get("id") or r.get("uuid")
            if msg.get("usage"):
                usage[mid] = msg["usage"]
            for c in content:
                if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("id") not in seen:
                    seen.add(c.get("id"))
                    tools[c["name"]] += 1
                    if c["name"] == "Skill":
                        skills[(c.get("input") or {}).get("skill", "?")] += 1
    tokens = {k: sum((u.get(k) or 0) for u in usage.values()) for k in TOKEN_KEYS}
    return {"skills_invoked": dict(skills), "claude_tools": dict(tools), "claude_tool_calls": sum(tools.values()),
            "assistant_messages": len(usage), "tokens": tokens,
            "user_interventions_after_brief": max(0, prompts - 1), "session_start": str(first)}


def transcript_metrics(path):
    return metrics_from_records(_jsonl(path))


def project_metrics(pid):
    from studio.core import policy, qcstore
    from studio.core.project import Project
    pr = Project(pid)
    inv = _jsonl(pr.state / "invocations.jsonl")
    top = [r for r in inv if not r.get("parent")]
    st = Counter(r["status"] for r in inv)
    t0 = _t(inv[0]["at"]) if inv else None
    plan_ok = next((r for r in inv if r["tool"] in ("pipeline.run", "pipeline.plan") and r["status"] == "OK"), None)
    previews = sum(1 for r in inv if r["tool"] in ("render.contact_sheet", "render.event_sheet", "camera.preview",
                                                   "repair.preview", "render.still") and r["status"] == "OK")
    rep = qcstore.latest_report(pr) or {}
    cov = rep.get("coverage", [])
    muts = policy.mutations(pr)
    att = Counter(d["id"] for m in muts if m.get("intent") != "rollback" for d in m.get("defects", []))
    return {"studio_tool_calls": len(inv), "top_level_calls": len(top), "by_status": dict(st),
            "failures": [f"{r['tool']}: {'; '.join(r.get('errors') or [])[:160]}" for r in inv if r["status"] == "ERROR"],
            "blocked": [r["tool"] for r in inv if r["status"] == "BLOCKED_BUDGET"],
            "time_to_plan_s": (_t(plan_ok["at"]) - t0).total_seconds() if plan_ok and t0 else None,
            "preview_iterations": previews,
            "qc_build": rep.get("build_id"), "qc_status": rep.get("qc_status"),
            "qc_coverage": {"required": len(cov), "ran": sum(1 for c in cov if c["state"] == "OK"),
                            "not_tested": [c["tool"] for c in cov if c["qc"] == "NOT_TESTED"]},
            "repair_attempts": dict(att), "mutations_by_intent": dict(Counter(m["intent"] for m in muts)),
            "policy_violations": policy.violations(pr)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--transcript")
    a = ap.parse_args()
    out = {"project": project_metrics(a.project)}
    out["source_changes_outside_projects"] = subprocess.run(
        ["git", "-C", str(ROOT), "status", "--short", "--", ".", ":!projects", ":!cache"], capture_output=True,
        text=True).stdout.splitlines()
    if a.transcript:
        out["session"] = transcript_metrics(a.transcript)
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
