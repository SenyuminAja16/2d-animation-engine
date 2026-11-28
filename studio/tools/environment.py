"""environment.*, asset.*, scene.* (prop placement) and lighting.* / grade.* tools"""
from __future__ import annotations

import json

from engine import locations
from ..core import lighting as AP

from ..core import compile as CC
from ..core.edit import ProductionEdit
from ..core.result import Finding
from ..registry import assets as A
from ..registry import styles as S
from ..registry.tools import tool
from ._common import PROJECT, SHOT, ToolResult, plan_of, proj, rel, result


# ------------------------------------------------------------------ environments
@tool("environment.list", "List environments (locations) for a style with family, interior flag and status",
      inputs={"style": {"type": "str", "default": "hybrid_cartoon"}}, cost="free",
      example="python -m studio tools run environment.list")
def environment_list(style):
    st = S.get(style)
    rows = []
    for k, v in (st.capabilities.get("locations") or {}).items():
        meta = locations.LOCATIONS.get(k)
        rows.append({"id": k, "status": v.get("status"), "family": v.get("family"), "interior": v.get("interior"),
                     "note": v.get("note"), "fallback": v.get("fallback"),
                     "camera_bounds": {"x": meta["batas_x"], "z_max": meta["z_max"]} if meta else None})
    ok = [r["id"] for r in rows if r["status"] == "supported"]
    return ToolResult(tool_id="environment.list", summary=f"{len(ok)} supported: {', '.join(ok)}", data={"environments": rows})


@tool("environment.inspect", "Environment details: coordinate frame, camera bounds, options, recommended staging",
      inputs={"environment": {"type": "str", "required": True}}, cost="free",
      example="python -m studio tools run environment.inspect --environment modern_apartment")
def environment_inspect(environment):
    if environment not in locations.LOCATIONS:
        return ToolResult(tool_id="environment.inspect", status="NOT_SUPPORTED", qc_status="NOT_TESTED",
                          summary=f"no engine environment '{environment}'", errors=["unknown environment"])
    import importlib
    import sys
    from engine.common import ROOT
    meta = dict(locations.LOCATIONS[environment])
    doc = None
    try:
        sys.path.insert(0, str(ROOT / "engine" / "sets"))
        src = (ROOT / "engine" / "sets" / f"{environment}.py").read_text()
        doc = src.split('"""')[1] if src.startswith('"""') else None
    except (FileNotFoundError, IndexError):
        pass
    a = A.get(f"environment.{environment}")
    return ToolResult(tool_id="environment.inspect", summary=f"{environment}",
                      data={"camera_bounds": {"batas_x": meta["batas_x"], "y_min": meta["y_min"], "z_max": meta["z_max"],
                                              "interior": meta["dalam"]},
                            "doc": doc, "catalog": a})


# ------------------------------------------------------------------ assets
@tool("asset.search", "Search the asset registry (curated + external + style capabilities)",
      inputs={"query": {"type": "str", "help": "words that must all appear"},
              "category": {"type": "str", "help": "environment | prop | holdable | model | texture | character_preset"},
              "style": {"type": "str"}}, cost="free",
      example="python -m studio tools run asset.search --query \"table anchor\"")
def asset_search(query, category, style):
    res = A.search(query, category, style)
    return ToolResult(tool_id="asset.search", summary=f"{len(res)} asset(s)",
                      data={"assets": [{k: a.get(k) for k in ("id", "category", "styles", "curation", "notes", "usage",
                                                              "license", "available")} for a in res]})


@tool("asset.inspect", "Full metadata of one asset", inputs={"asset": {"type": "str", "required": True}}, cost="free",
      example="python -m studio tools run asset.inspect --asset prop.kitchen_island")
def asset_inspect(asset):
    a = A.get(asset)
    if a is None:
        return ToolResult(tool_id="asset.inspect", status="ERROR", qc_status="NOT_TESTED", summary=f"no asset '{asset}'",
                          errors=["not found"])
    return ToolResult(tool_id="asset.inspect", summary=asset, data={"asset": a})


@tool("asset.register", "Register/replace a curated asset entry (requires id, category, source, license, version, styles)",
      inputs={"entry": {"type": "dict", "required": True, "help": "JSON object"}}, mutates=True, cost="free",
      artifacts=("assets/catalog/assets.yaml",),
      example="python -m studio tools run asset.register --entry '{\"id\":\"prop.x\",\"category\":\"prop\",...}'")
def asset_register(entry):
    from ..core import policy
    policy.require_development("asset.register (curated shared asset registry)")
    A.register(entry)
    policy.record_shared("shared_asset", "asset.register", {"asset": entry.get("id")})
    return ToolResult(tool_id="asset.register", summary=f"registered {entry['id']}", artifacts=[rel(A.CATALOG)])


@tool("asset.import", "Download a CC0 asset from Poly Haven (glTF/texture data only, no scripts) into assets/external "
      "and record source + license", inputs={"asset_id": {"type": "str", "required": True, "help": "Poly Haven id"},
                                             "kind": {"type": "str", "default": "model", "choices": ("model", "tekstur")},
                                             "usage": {"type": "str", "default": ""}},
      mutates=True, cost="network", artifacts=("assets/external/polyhaven/<id>/", "assets/external/aset.json"),
      limits="Poly Haven only (CC0). Changing aset.json changes the asset_manifest_hash -> next scene build of every "
             "project gets a new build id (conservative; frame reuse then needs fingerprint proof).",
      example="python -m studio tools run asset.import --asset_id wooden_table_02")
def asset_import(asset_id, kind, usage):
    from ..core import policy
    policy.require_development("asset.import (shared external asset set; changes every project's asset hash)")
    import importlib.util
    from engine.common import ROOT
    spec = importlib.util.spec_from_file_location("aset_eksternal", ROOT / "scripts" / "aset_eksternal.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if not any(a[0] == asset_id for a in m.ASSETS):
        m.ASSETS.append((asset_id, kind, usage or "studio import"))
    import sys
    argv = sys.argv
    try:
        sys.argv = ["aset_eksternal.py"]
        m.main()
    finally:
        sys.argv = argv
    ok = A.external_available(asset_id)
    from ..core import policy
    policy.record_shared("shared_asset", "asset.import", {"asset": asset_id, "ok": ok,
                                                         "note": "approved CC0 import workflow; changes asset_manifest_hash"})
    return ToolResult(tool_id="asset.import", status="OK" if ok else "ERROR", qc_status="NOT_APPLICABLE" if ok else "NOT_TESTED",
                      summary=f"{asset_id}: {'available' if ok else 'download failed'}",
                      artifacts=[f"assets/external/polyhaven/{asset_id}"],
                      warnings=["scripts/aset_eksternal.py keeps its own fixed list; add the id there to make the import "
                                "reproducible from a clean checkout"])


# ------------------------------------------------------------------ scene (prop placement = production edits)
def _props(doc):
    return doc.setdefault("setting", {}).setdefault("props", [])


def _find_prop(doc, name):
    p = next((p for p in _props(doc) if p.get("name") == name), None)
    if p is None:
        raise ValueError(f"no prop named '{name}' (props need a 'name' to be edited)")
    return p


@tool("scene.place", "Add a named prop to the project's setting", mutates=True, cost="free",
      inputs={"project": PROJECT, "type": {"type": "str", "required": True}, "name": {"type": "str", "required": True},
              "x": {"type": "float", "required": True}, "y": {"type": "float", "required": True},
              "rotation": {"type": "float", "default": 0.0}, "color": {"type": "str"}},
      example="python -m studio tools run scene.place --project ep1 --type chair --name chair2 --x 1 --y 2")
def scene_place(project, type, name, x, y, rotation, color):
    pr = proj(project)
    st = S.get(pr.style)
    if type not in (st.capabilities.get("props") or {}) and type not in CC.PROP.values():
        raise ValueError(f"prop type '{type}' not supported by {st.id}")
    with ProductionEdit(pr, f"place_{name}") as doc:
        if any(p.get("name") == name for p in _props(doc)):
            raise ValueError(f"prop '{name}' exists; use scene.move")
        p = {"type": type, "name": name, "position": [x, y], "rotation": rotation}
        if color:
            p["color"] = color
        _props(doc).append(p)
    return result("scene.place", pr, summary=f"placed {type} '{name}' at [{x}, {y}]", artifacts=[rel(pr.production_file)])


@tool("scene.move", "Move a named prop or cast member to [x, y]", mutates=True, cost="free",
      inputs={"project": PROJECT, "name": {"type": "str", "required": True}, "x": {"type": "float", "required": True},
              "y": {"type": "float", "required": True}},
      example="python -m studio tools run scene.move --project ep1 --name counter --x 0.5 --y 2.8")
def scene_move(project, name, x, y):
    pr = proj(project)
    with ProductionEdit(pr, f"move_{name}") as doc:
        if name in (doc.get("cast") or {}):
            doc["cast"][name]["position"] = [x, y]
        else:
            _find_prop(doc, name)["position"] = [x, y]
    return result("scene.move", pr, summary=f"{name} -> [{x}, {y}]", artifacts=[rel(pr.production_file)])


@tool("scene.rotate", "Rotate a named prop (degrees)", mutates=True, cost="free",
      inputs={"project": PROJECT, "name": {"type": "str", "required": True},
              "rotation": {"type": "float", "required": True}})
def scene_rotate(project, name, rotation):
    pr = proj(project)
    with ProductionEdit(pr, f"rotate_{name}") as doc:
        _find_prop(doc, name)["rotation"] = rotation
    return result("scene.rotate", pr, summary=f"{name} rotation {rotation}", artifacts=[rel(pr.production_file)])


@tool("scene.remove", "Remove a named prop", mutates=True, cost="free",
      inputs={"project": PROJECT, "name": {"type": "str", "required": True}})
def scene_remove(project, name):
    pr = proj(project)
    with ProductionEdit(pr, f"remove_{name}") as doc:
        _find_prop(doc, name)
        doc["setting"]["props"] = [p for p in _props(doc) if p.get("name") != name]
    return result("scene.remove", pr, summary=f"removed {name}", artifacts=[rel(pr.production_file)])


@tool("scene.check_collision", "World-collision audit from the last scene build (props vs world proxies, handovers) "
      "-- reads build/interaksi.json written by the Blender build", inputs={"project": PROJECT}, cost="free",
      example="python -m studio tools run scene.check_collision --project ep1")
def scene_check_collision(project):
    from .qc import _interaction_collision
    return _interaction_collision(project, "scene.check_collision")


# ------------------------------------------------------------------ lighting & grade
@tool("lighting.list", "Lighting presets (style names -> engine presets) and the automatic choice per time/weather",
      cost="free", example="python -m studio tools run lighting.list")
def lighting_list():
    rows = {en: {"engine": eng, **AP.describe(eng)} for en, eng in CC.LIGHTING.items()}
    return ToolResult(tool_id="lighting.list", summary=", ".join(CC.LIGHTING), data={"presets": rows,
                      "automatic": "preset chosen from time + weather + interior unless setting.lighting is given"})


@tool("lighting.inspect", "Resolved lighting for a project (preset, time, weather, interior)", inputs={"project": PROJECT},
      cost="free")
def lighting_inspect(project):
    pr = proj(project)
    lat = pr.story().data.get("latar", {})
    loc = locations.location_name(lat)
    interior = locations.get(loc)["dalam"]
    name = lat.get("cahaya") or AP.preset_name(lat.get("waktu", "malam"), lat.get("cuaca", "cerah"), interior)
    en = {v: k for k, v in CC.LIGHTING.items()}.get(name, name)
    return result("lighting.inspect", pr, summary=f"{en} ({name}) {'forced' if lat.get('cahaya') else 'automatic'}",
                  data={"preset": en, "engine_preset": name, "time": lat.get("waktu"), "weather": lat.get("cuaca"),
                        "interior": interior, "values": AP.describe(name)})


def _set_setting(project, key, value, tool_id, table=None):
    pr = proj(project)
    if table is not None and value not in table:
        raise ValueError(f"{key} '{value}' unknown; choose {', '.join(table)}")
    with ProductionEdit(pr, f"{key}_{value}") as doc:
        doc.setdefault("setting", {})[key] = value
    return result(tool_id, pr, summary=f"setting.{key} = {value}", artifacts=[rel(pr.production_file)],
                  warnings=["changes the whole scene: next build gets a new build id; re-run preview"])


@tool("lighting.apply_preset", "Force a lighting preset for the project", mutates=True, cost="free",
      inputs={"project": PROJECT, "preset": {"type": "str", "required": True, "choices": tuple(CC.LIGHTING)}})
def lighting_apply(project, preset):
    return _set_setting(project, "lighting", preset, "lighting.apply_preset")


@tool("lighting.set_time", "Set time of day", mutates=True, cost="free",
      inputs={"project": PROJECT, "time": {"type": "str", "required": True, "choices": tuple(CC.TIME)}})
def lighting_time(project, time):
    return _set_setting(project, "time", time, "lighting.set_time")


@tool("lighting.set_weather", "Set weather", mutates=True, cost="free",
      inputs={"project": PROJECT, "weather": {"type": "str", "required": True, "choices": tuple(CC.WEATHER)}})
def lighting_weather(project, weather):
    return _set_setting(project, "weather", weather, "lighting.set_weather")


@tool("grade.inspect", "Show the final ffmpeg grading chain for a shot (base grade + per-shot auto/override)",
      inputs={"project": PROJECT, "shot": SHOT}, cost="free")
def grade_inspect(project, shot):
    pr = proj(project)
    import make as M
    story = pr.story()
    plan = plan_of(pr)
    s = next(x for x in plan["shots"] if x["n"] == int(shot or 1))
    f = (s["f0"] + s["f1"]) // 2
    chain = M.grade_filters(story, frame=f, plan=plan)
    return result("grade.inspect", pr, shot_ids=[f"shot_{s['n']:03d}"], summary=f"shot {s['n']} grade", data={"ffmpeg": chain})


@tool("grade.apply", "Set grade values globally or for one shot (saturation, contrast, brightness, vignette, "
      "orange_teal, lift_blacks, sharpen, grain)", mutates=True, cost="free",
      inputs={"project": PROJECT, "values": {"type": "dict", "required": True}, "shot": SHOT})
def grade_apply(project, values, shot):
    pr = proj(project)
    bad = set(values) - set(CC.KEYS["grade"])
    if bad:
        raise ValueError(f"unknown grade keys {sorted(bad)}; allowed {sorted(CC.KEYS['grade'])}")
    from ..core.edit import shot_entry
    with ProductionEdit(pr, "grade") as doc:
        tgt = shot_entry(doc, shot).setdefault("grade", {}) if shot else doc.setdefault("grade", {})
        tgt.update(values)
    return result("grade.apply", pr, summary=f"grade {'shot ' + str(shot) if shot else 'global'} {values}",
                  shot_ids=[f"shot_{int(shot):03d}"] if shot else [], artifacts=[rel(pr.production_file)],
                  warnings=["grading is applied at assembly (ffmpeg): frames do not need re-rendering"])
