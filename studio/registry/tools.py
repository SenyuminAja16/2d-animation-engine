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

import importlib
import pkgutil
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

from ..core.result import ToolResult, error, not_supported

STATUSES = ("implemented", "partial", "deferred", "unsupported")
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

    def describe(self):
        return {"id": self.id, "purpose": self.purpose, "status": self.status, "cost": self.cost,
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


def run(tool_id, **kwargs) -> ToolResult:
    """validate arguments and execute; never raises for tool-level failures (returns ERROR result)"""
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
        msg = str(e) if isinstance(e, (StoryError, ValueError, KeyError, FileNotFoundError)) else \
            f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=4)}"
        return error(tool_id, msg, project_id=kwargs.get("project"))
    if not isinstance(res, ToolResult):
        return error(tool_id, f"tool returned {type(res).__name__}, expected ToolResult (implementation bug)")
    res.tool_id = res.tool_id or tool_id
    return res
