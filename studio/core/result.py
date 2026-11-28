"""Uniform tool result envelope.

Two independent status axes:
  exec_status  OK | ERROR | NOT_SUPPORTED | BLOCKED_BUDGET | SKIPPED   (did the tool run?)
  qc_status    PASS | WARN | FAIL | NOT_TESTED | NOT_APPLICABLE        (what did a check conclude?)

A tool that did not really measure something must report NOT_TESTED, never PASS.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

EXEC = ("OK", "ERROR", "NOT_SUPPORTED", "BLOCKED_BUDGET", "SKIPPED")
QC = ("PASS", "WARN", "FAIL", "NOT_TESTED", "NOT_APPLICABLE")
SEVERITY = ("BLOCKER", "MAJOR", "MINOR", "INFO")

# severity order used for "worst-of" aggregation
_QC_RANK = {"FAIL": 4, "WARN": 3, "NOT_TESTED": 2, "PASS": 1, "NOT_APPLICABLE": 0}


def worst_qc(statuses):
    """aggregate QC statuses: FAIL > WARN > NOT_TESTED > PASS > NOT_APPLICABLE (empty -> NOT_TESTED)"""
    st = [s for s in statuses if s]
    if not st:
        return "NOT_TESTED"
    return max(st, key=lambda s: _QC_RANK.get(s, 2))


@dataclass
class Finding:
    check: str
    status: str                       # QC status of this check
    severity: str = "INFO"            # BLOCKER | MAJOR | MINOR | INFO
    message: str = ""
    shot_ids: list = field(default_factory=list)
    frames: list = field(default_factory=list)
    artifacts: list = field(default_factory=list)
    kind: str = "automatic"           # automatic | heuristic | perceptual
    data: dict = field(default_factory=dict)

    def __post_init__(self):
        assert self.status in QC, self.status
        assert self.severity in SEVERITY, self.severity


@dataclass
class ToolResult:
    tool_id: str
    status: str = "OK"
    qc_status: str = "NOT_APPLICABLE"
    project_id: str | None = None
    shot_ids: list = field(default_factory=list)
    build_id: str | None = None
    summary: str = ""
    metrics: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    artifacts: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    suggested_repairs: list = field(default_factory=list)
    resource_usage: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)

    def __post_init__(self):
        assert self.status in EXEC, self.status
        assert self.qc_status in QC, self.qc_status

    # ------------------------------------------------------------------ helpers
    def add(self, finding: Finding):
        self.findings.append(finding)
        return finding

    def finish_qc(self):
        """qc_status = worst of findings (only when findings exist)"""
        if self.findings:
            self.qc_status = worst_qc([f.status for f in self.findings])
        return self

    def to_dict(self):
        d = asdict(self)
        d["findings"] = [asdict(f) if isinstance(f, Finding) else f for f in self.findings]
        return d

    def to_json(self, indent=1):
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False, default=str)


def not_supported(tool_id, reason, project_id=None, **kw):
    return ToolResult(tool_id=tool_id, status="NOT_SUPPORTED", qc_status="NOT_TESTED", project_id=project_id,
                      summary=reason, errors=[reason], **kw)


def error(tool_id, message, project_id=None, **kw):
    return ToolResult(tool_id=tool_id, status="ERROR", qc_status="NOT_TESTED", project_id=project_id,
                      summary=message, errors=[message], **kw)


class Timer:
    def __init__(self):
        self.t0 = time.time()

    def usage(self, **extra):
        return {"wall_seconds": round(time.time() - self.t0, 2), **extra}
