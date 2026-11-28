"""Pure-Python view of engine/sets/atmosfer.py lighting presets (that module imports bpy). The PRESETS / TOKOH_LOOK
literals and preset_name() are extracted with ast, so there is a single source of truth."""
import ast

from engine.common import ROOT

_SRC = ROOT / "engine" / "sets" / "atmosfer.py"
_NS = None


def _ns():
    global _NS
    if _NS is None:
        tree = ast.parse(_SRC.read_text())
        keep = [n for n in tree.body if (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in ("PRESETS", "TOKOH_LOOK")
                                                                         for t in n.targets))
                or (isinstance(n, ast.FunctionDef) and n.name == "preset_name")]
        ns = {"dict": dict}
        exec(compile(ast.Module(body=keep, type_ignores=[]), str(_SRC), "exec"), ns)
        _NS = ns
    return _NS


def presets():
    return _ns()["PRESETS"]


def preset_name(waktu, cuaca, interior=False):
    return _ns()["preset_name"](waktu, cuaca, interior)


def describe(name):
    p = presets().get(name)
    if p is None:
        return {}
    return {"sun_strength": p["sun_s"], "sun_elevation_deg": p["elev"], "ambient": p["amb"], "fog": p["fog"],
            "practical_lamps_on": p["lamps"], "character_look": _ns()["TOKOH_LOOK"].get(name)}
