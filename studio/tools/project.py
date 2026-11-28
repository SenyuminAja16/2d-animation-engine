"""project.* and style.* tools"""
from __future__ import annotations

from ..core import project as P
from ..core.budget import Ledger
from ..registry import styles as S
from ..registry.tools import tool
from ._common import PROJECT, ToolResult, proj, rel, result


@tool("project.create", "Create an independent episode workspace (project.yaml + production.yaml template)",
      inputs={"project": {"type": "str", "required": True, "help": "new project id (lowercase, digits, _ -)"},
              "style": {"type": "str", "default": "hybrid_cartoon", "help": "style pack id"},
              "title": {"type": "str", "help": "working title"},
              "locale": {"type": "str", "default": "en-US", "help": "language locale"},
              "mode": {"type": "str", "default": "standard", "choices": tuple(P.MODES)},
              "creative_profile": {"type": "str", "default": "cinematic_narrative",
                                   "help": "creative profile id (creative.profiles)"}},
      mutates=True, cost="free", artifacts=("projects/<id>/project.yaml", "projects/<id>/production.yaml"),
      example="python -m studio project create episode_0001 --style hybrid_cartoon")
def project_create(project, style, title, locale, mode, creative_profile):
    from .creative import available
    if creative_profile not in available():
        return ToolResult(tool_id="project.create", status="NOT_SUPPORTED", qc_status="NOT_TESTED",
                          summary=f"creative profile '{creative_profile}' not found; available: {available()}",
                          errors=[f"creative profile '{creative_profile}' unavailable"])
    st = S.get(style)
    if not st.available:
        return ToolResult(tool_id="project.create", status="NOT_SUPPORTED", qc_status="NOT_TESTED",
                          summary=f"style '{style}' is {st.status}: {st.reason.strip()}",
                          errors=[f"style '{style}' unavailable"])
    pr = P.create(project, style=style, title=title, locale=locale, mode=mode)
    if pr.meta.get("creative_profile") != creative_profile:
        pr.meta["creative_profile"] = creative_profile
        pr.save_meta()
    return result("project.create", pr, summary=f"created {rel(pr.dir)} (style {style}, creative profile "
                  f"{creative_profile}, {locale}, mode {mode})",
                  artifacts=[rel(pr.dir / "project.yaml"), rel(pr.production_file)])


@tool("project.list", "List studio projects", cost="free", example="python -m studio tools run project.list")
def project_list():
    ids = P.list_projects()
    return ToolResult(tool_id="project.list", summary=f"{len(ids)} project(s)", data={"projects": ids})


@tool("project.inspect", "Show project metadata, style, budget and file layout", inputs={"project": PROJECT},
      cost="free", example="python -m studio tools run project.inspect --project episode_0001")
def project_inspect(project):
    pr = proj(project)
    files = sorted(rel(p) for p in pr.dir.iterdir() if p.is_file())
    return result("project.inspect", pr, summary=f"{pr.id}: style {pr.style}, mode {pr.mode}, locale {pr.meta.get('locale')}",
                  data={"meta": pr.meta, "files": files, "legacy": pr.legacy, "snapshots": [p.name for p in pr.snapshots()]})


@tool("project.status", "Pipeline progress (which artifacts exist), build id, budget usage", inputs={"project": PROJECT},
      cost="free", example="python -m studio project status episode_0001")
def project_status(project):
    pr = proj(project)
    st = P.status(pr)
    led = Ledger(pr).summary() if not pr.legacy else {}
    first = "story.yaml" if pr.legacy else "production.yaml"
    nxt = next((k for k in (first, "timeline", "characters", "plan", "scene", "contact_sheet", "audio_mix",
                            "final_video") if not st.get(k)), None)
    if st.get("frames_total") and st["frames_rendered"] < st["frames_total"] and st.get("scene"):
        nxt = nxt or "render"
    if st.get("scene_current") is False:
        nxt = "scene (inputs changed since the last scene build: rebuild before rendering/delivery)"
    state = None
    if not pr.legacy:
        from ..core import gate as G
        from ..core import policy
        policy.sync_out_of_band(pr)
        try:
            state = G.state(pr)
        except Exception as e:                              # noqa: BLE001 -- status must never fail
            state = {"state": "UNKNOWN", "why": str(e)[:200]}
    return result("project.status", pr, summary=f"{pr.id}: {state['state'] + ' -- ' if state else ''}next missing = "
                  f"{nxt or 'nothing (delivered)'}" + (f" ({state['why'][:160]})" if state and state.get("why") else ""),
                  data={"artifacts": st, "budget": led, "next": nxt, "state": state})


@tool("style.list", "List style packs and their availability", cost="free", example="python -m studio styles list")
def style_list():
    sts = [s.summary() for s in S.all_styles()]
    return ToolResult(tool_id="style.list", summary=", ".join(f"{s['id']} ({s['status']})" for s in sts),
                      data={"styles": sts})


@tool("style.inspect", "Show a style's manifest and capability catalog (actions, cameras, props, locations, ...)",
      inputs={"style": {"type": "str", "required": True, "help": "style id"},
              "section": {"type": "str", "help": "only this capabilities section (actions, cameras, objects, props, "
                                                 "locations, character, compositions, lighting, audio)"}},
      cost="free", example="python -m studio styles inspect hybrid_cartoon --section actions")
def style_inspect(style, section):
    st = S.get(style)
    if not st.available:
        return ToolResult(tool_id="style.inspect", status="NOT_SUPPORTED", qc_status="NOT_TESTED",
                          summary=f"{style}: {st.status} -- {st.reason.strip()}", data={"manifest": st.manifest})
    caps = st.capabilities if not section else {section: st.capabilities.get(section)}
    return ToolResult(tool_id="style.inspect", summary=f"{style} v{st.manifest.get('version')} ({st.status})",
                      data={"manifest": st.manifest, "capabilities": caps,
                            "character_presets": sorted(st.character_presets()),
                            "lighting_presets": sorted(st.lighting_presets())})
