"""Unified tool registry.

Every production operation is a registered tool with machine-readable metadata. Tools are plain Python functions
returning a ToolResult; the CLI (`python -m studio tools ...`) and Claude both call them through `run()`.

Implementation status values (honest, per tool):
  implemented   real operation backed by working code
  partial       real operation, but covers only part of the described scope (see `limits`)
  deferred      planned; running it returns NOT_SUPPORTED
  unsupported   not planned for the current style/backend; running it returns NOT_SUPPORTED
Cost classes: free (<1 s, pure python) | cpu_light (seconds) | cpu_heavy (minutes, local CPU/Blender w/o render)
              | gpu_local (local Blender render) | gpu_remote (paid remote GPU, e.g. Colab) | network (external API)
"""
from __future__ import annotations

import contextvars
import hashlib
import importlib
import json
import pkgutil
import re
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..core.result import ToolResult, error, not_supported

STATUSES = ("implemented", "partial", "deferred", "unsupported")
TIERS = ("core", "specialist", "advanced", "experimental", "deferred")
COSTS = ("free", "cpu_light", "cpu_heavy", "gpu_local", "gpu_remote", "network")
TYPES = {"str": str, "int": int, "float": float, "bool": bool, "list": list, "dict": dict}


@dataclass
class Param:
    type: str = "str"
    required: bool = False
    default: Any = None
    help: str = ""
    choices: tuple | None = None


@dataclass
class Tool:
    id: str
    purpose: str
    fn: Callable | None
    inputs: dict = field(default_factory=dict)
    outputs: str = "ToolResult"
    styles: tuple = ("*",)
    deps: tuple = ()
    mutates: bool = False
    cost: str = "free"
    status: str = "implemented"
    artifacts: tuple = ()
    example: str = ""
    limits: str = ""
    errors: str = ""
    tier: str = ""                       # discovery tier (see tier_of); "" = derived
    alias_of: str = ""                   # compatibility alias of another tool (hidden by default discovery)

    @property
    def effective_tier(self):
        return tier_of(self)

    @property
    def stages(self):
        return stages_of(self.id)

    def describe(self):
        return {"id": self.id, "purpose": self.purpose, "status": self.status, "cost": self.cost,
                "tier": self.effective_tier, "stages": self.stages, "alias_of": self.alias_of or None,
                "modifies_project_state": self.mutates, "styles": list(self.styles), "dependencies": list(self.deps),
                "inputs": {k: {"type": p.type, "required": p.required, "default": p.default, "help": p.help,
                               **({"choices": list(p.choices)} if p.choices else {})} for k, p in self.inputs.items()},
                "outputs": self.outputs, "artifacts": list(self.artifacts), "example": self.example,
                "limits": self.limits, "error_handling": self.errors or
                "returns status=ERROR with message; NOT_SUPPORTED when capability unavailable"}


REGISTRY: dict[str, Tool] = {}


def tool(id, purpose, inputs=None, **meta):
    """decorator: register an implemented tool"""
    def deco(fn):
        REGISTRY[id] = Tool(id=id, purpose=purpose, fn=fn,
                            inputs={k: (v if isinstance(v, Param) else Param(**v)) for k, v in (inputs or {}).items()},
                            **meta)
        return fn
    return deco


def placeholder(id, purpose, status="deferred", reason="", **meta):
    """register a catalog entry that is NOT implemented (honest discovery; run -> NOT_SUPPORTED)"""
    assert status in ("deferred", "unsupported")
    REGISTRY.setdefault(id, Tool(id=id, purpose=purpose, fn=None, status=status, limits=reason, **meta))


_LOADED = False


def load_all():
    global _LOADED
    if _LOADED:
        return REGISTRY
    from .. import tools as pkg
    for m in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{pkg.__name__}.{m.name}")
    finalize_metadata()
    _LOADED = True
    return REGISTRY


def get(tool_id) -> Tool:
    load_all()
    if tool_id not in REGISTRY:
        close = [k for k in REGISTRY if k.split(".")[0] == tool_id.split(".")[0]]
        raise KeyError(f"unknown tool '{tool_id}'" + (f"; tools in this group: {', '.join(sorted(close))}" if close else ""))
    return REGISTRY[tool_id]


def coerce(p: Param, v):
    if v is None:
        return v
    t = TYPES[p.type]
    if t is bool and isinstance(v, str):
        return v.lower() in ("1", "true", "yes", "on")
    if t is list and isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    if t is dict and isinstance(v, str):
        import json
        return json.loads(v)
    return t(v)


# ====================================================================== discovery tiers / stages
CORE = {"project.create", "project.status", "project.inspect", "project.list", "style.list", "style.inspect",
        "story.validate", "story.compile", "pipeline.run", "pipeline.resume", "render.estimate", "render.contact_sheet",
        "render.still", "render.event_sheet", "render.final", "render.cancel", "render.authorize", "preflight.run",
        "delivery.check", "qc.report", "qc.review", "qc.interaction", "qc.diff", "repair.suggest", "repair.camera",
        "repair.blocking", "repair.interaction", "repair.lighting", "repair.preview", "repair.rollback",
        "camera.suggest", "camera.compose", "camera.compare", "camera.inspect", "scene.move", "scene.place",
        "motion.apply", "interaction.handover", "interaction.inspect", "environment.list", "environment.inspect",
        "character.presets", "character.preview", "video.assemble", "video.export", "voice.providers",
        "voice.check", "policy.status", "policy.approve_repair", "timeline.inspect", "lighting.apply_preset"}
ADVANCED = {"camera.set_lens", "camera.set_focus", "camera.dolly", "camera.track", "camera.crane", "camera.pan_tilt",
            "camera.reframe", "cache.fingerprint", "cache.reuse_frames", "render.shot", "render.clip",
            "render.animatic", "render.resume", "repair.rerender_affected", "asset.register", "asset.import",
            "policy.accept_finding", "policy.waive_violation", "studio.mode"}
ALIASES = {"camera.set_lens": "camera.compose", "camera.dolly": "camera.compose", "camera.track": "camera.compose",
           "camera.crane": "camera.compose", "camera.pan_tilt": "camera.compose", "camera.check_occlusion": "qc.occlusion",
           "camera.check_continuity": "qc.continuity", "qc.config": "story.validate", "scene.check_collision": "qc.collision"}
STAGE_OF_GROUP = {"project": ["setup"], "style": ["setup"], "story": ["plan"], "timeline": ["plan"],
                  "character": ["plan", "preview"], "motion": ["plan"], "interaction": ["plan", "preview"],
                  "environment": ["plan"], "asset": ["plan"], "scene": ["plan", "repair"], "lighting": ["plan", "repair"],
                  "grade": ["repair", "delivery"], "camera": ["plan", "preview", "repair"], "pipeline": ["plan", "preview"],
                  "render": ["preview", "render"], "preflight": ["preflight"], "qc": ["preflight", "delivery"],
                  "repair": ["repair"], "cache": ["render"], "audio": ["plan", "delivery"], "subtitle": ["delivery"],
                  "video": ["delivery"], "delivery": ["delivery"], "voice": ["plan", "delivery"], "policy": ["repair", "render"],
                  "research": ["plan"], "crowd": ["plan"], "vfx": ["plan"], "material": ["plan"], "studio": ["setup"]}


def tier_of(t):
    if t.tier:
        return t.tier
    if t.fn is None or t.status in ("deferred", "unsupported"):
        return "deferred"
    if t.id in CORE:
        return "core"
    if t.id in ADVANCED or t.alias_of or t.id in ALIASES:
        return "advanced"
    if t.status == "partial":
        return "experimental"
    return "specialist"


def stages_of(tool_id):
    return STAGE_OF_GROUP.get(tool_id.split(".")[0], ["other"])


def finalize_metadata():
    for k, v in ALIASES.items():
        if k in REGISTRY and not REGISTRY[k].alias_of:
            REGISTRY[k].alias_of = v


# ====================================================================== invocation context + logging
_STACK: contextvars.ContextVar = contextvars.ContextVar("studio_tool_stack", default=())
_MUTATIONS: contextvars.ContextVar = contextvars.ContextVar("studio_mutations", default=None)
_SECRET = re.compile(r"(?i)(token|secret|password|passwd|api[_-]?key|authorization|bearer|cookie)([\"'=:\s]+)([^\s\"',]+)")
_REDACT_ARGS = {"note", "text", "candidates", "values", "limitations"}


def current_tool_id():
    st = _STACK.get()
    return st[-1] if st else None


def sanitize(text, limit=600):
    text = _SECRET.sub(lambda m: f"{m.group(1)}{m.group(2)}<redacted>", str(text))
    text = re.sub(r"ya29\.[\w\-.]+", "<redacted-oauth>", text)
    return text[:limit]


def _args_for_log(kwargs):
    out = {}
    for k, v in kwargs.items():
        s = json.dumps(v, default=str) if not isinstance(v, str) else v
        if k in _REDACT_ARGS or len(s) > 120:
            out[k] = {"sha256_12": hashlib.sha256(s.encode()).hexdigest()[:12], "chars": len(s)}
        else:
            out[k] = v
    return out


def _log_path(kwargs):
    from engine.common import ROOT
    proj = kwargs.get("project")
    if proj:
        try:
            from ..core.project import resolve_dir
            d = resolve_dir(proj)
            if d.exists() and (d / "project.yaml").exists():
                return d / "studio" / "invocations.jsonl"
        except Exception:                                  # noqa: BLE001 - logging must never break a tool
            pass
    return ROOT / "cache" / "studio" / "invocations.jsonl"


def note_mutation(mid):
    lst = _MUTATIONS.get()
    if lst is not None:
        lst.append(mid)


def _log(tool_id, t, kwargs, res, t0, parent, muts=()):
    try:
        f = _log_path(kwargs)
        f.parent.mkdir(parents=True, exist_ok=True)
        rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t0)), "tool": tool_id, "parent": parent,
               "project": res.project_id or kwargs.get("project"), "build_id": res.build_id,
               "wall_s": round(time.time() - t0, 3), "status": res.status, "qc_status": res.qc_status,
               "resource_class": t.cost if t else None, "mutates": bool(t and t.mutates),
               "args": _args_for_log(kwargs), "artifacts": [str(a) for a in res.artifacts[:20]],
               "errors": [sanitize(e, 300) for e in res.errors[:3]],
               "mutations": list(muts)}
        with open(f, "a") as h:
            h.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    except Exception:                                      # noqa: BLE001
        pass


def run(tool_id, **kwargs) -> ToolResult:
    """validate arguments and execute; never raises for tool-level failures (returns ERROR result). Every call --
    including tools called by other tools -- is logged to projects/<id>/studio/invocations.jsonl with its parent."""
    t0 = time.time()
    parent = current_tool_id()
    token = _STACK.set(_STACK.get() + (tool_id,))
    muts = []
    mtoken = _MUTATIONS.set(muts)
    try:
        res = _run(tool_id, **kwargs)
    finally:
        _STACK.reset(token)
        _MUTATIONS.reset(mtoken)
    parent_muts = _MUTATIONS.get()
    if parent_muts is not None:
        parent_muts.extend(muts)
    try:
        t = REGISTRY.get(tool_id)
    except Exception:                                      # noqa: BLE001
        t = None
    _log(tool_id, t, kwargs, res, t0, parent, muts)
    return res


def _run(tool_id, **kwargs) -> ToolResult:
    try:
        t = get(tool_id)
    except KeyError as e:
        return error(tool_id, str(e))
    if t.fn is None:
        return not_supported(tool_id, f"{tool_id} is {t.status}: {t.limits or 'not implemented yet'}",
                             project_id=kwargs.get("project"))
    args = {}
    for k, p in t.inputs.items():
        v = kwargs.get(k, p.default)
        if v is None and p.required:
            return error(tool_id, f"missing required argument '{k}' ({p.help})", project_id=kwargs.get("project"))
        try:
            v = coerce(p, v)
        except (TypeError, ValueError) as e:
            return error(tool_id, f"argument '{k}': {e}", project_id=kwargs.get("project"))
        if p.choices and v is not None and v not in p.choices:
            return error(tool_id, f"argument '{k}' must be one of {', '.join(map(str, p.choices))}")
        args[k] = v
    unknown = set(kwargs) - set(t.inputs)
    if unknown:
        return error(tool_id, f"unknown argument(s): {', '.join(sorted(unknown))}; accepted: {', '.join(t.inputs) or '(none)'}")
    try:
        res = t.fn(**args)
    except Exception as e:                                       # noqa: BLE001 - tool boundary
        from engine.common import StoryError
        from ..core.budget import BudgetExceeded
        if isinstance(e, BudgetExceeded):
            return ToolResult(tool_id=tool_id, status="BLOCKED_BUDGET", qc_status="NOT_TESTED",
                              project_id=kwargs.get("project"), summary=str(e), errors=[str(e)])
        msg = str(e) if isinstance(e, (StoryError, ValueError, KeyError, FileNotFoundError)) else \
            f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=4)}"
        return error(tool_id, msg, project_id=kwargs.get("project"))
    if not isinstance(res, ToolResult):
        return error(tool_id, f"tool returned {type(res).__name__}, expected ToolResult (implementation bug)")
    res.tool_id = res.tool_id or tool_id
    return res
