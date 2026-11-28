"""helpers shared by tool modules"""
from __future__ import annotations

import json
from pathlib import Path

from engine.common import ROOT

from ..core.project import Project
from ..core.result import Finding, ToolResult

PROJECT = {"type": "str", "required": True, "help": "project id (projects/<id>) or legacy story path (stories/<name>)"}
SHOT = {"type": "int", "help": "shot number (1-based, as in plan.json / contact sheet)"}


def proj(ref) -> Project:
    return Project(ref)


def rel(p):
    p = Path(p)
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def plan_of(pr, required=True):
    f = pr.dir / "build" / "plan.json"
    if not f.exists():
        if required:
            raise FileNotFoundError(f"{pr.id}: build/plan.json missing -- run `python -m studio plan {pr.id}` first")
        return None
    return json.loads(f.read_text())


def build_id(pr):
    f = pr.dir / "build" / "manifest.json"
    return json.loads(f.read_text()).get("build_id") if f.exists() else None


def shot_by_n(plan, n):
    s = next((s for s in plan["shots"] if s["n"] == int(n)), None)
    if s is None:
        raise ValueError(f"shot {n} not in plan (1..{len(plan['shots'])})")
    return s


def shot_label(s):
    return f"shot_{s['n']:03d}"


def shots_for_frames(plan, frames):
    out = []
    for s in plan.get("shots", []):
        if any(s["f0"] <= f <= s["f1"] for f in frames):
            out.append(shot_label(s))
    return out


def result(tool_id, pr=None, **kw):
    return ToolResult(tool_id=tool_id, project_id=pr.id if pr else None, build_id=build_id(pr) if pr else None, **kw)


__all__ = ["PROJECT", "SHOT", "proj", "rel", "plan_of", "build_id", "shot_by_n", "shot_label", "shots_for_frames",
           "result", "Finding", "ToolResult"]
