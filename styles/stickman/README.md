# Style 02 — stickman (reserved)

**Status: reserved, not implemented.** `python -m studio project create x --style stickman` and any tool run with
this style return `NOT_SUPPORTED`. Nothing silently falls back to `hybrid_cartoon`.

## Intended scope
Minimal stickman characters with expressive poses inside the same 3D environments, aimed at informative shorts
(science, history, "why does X happen"): clear silhouettes, quick pacing, motivated camera movement.

## Interface a future implementation must provide
| Piece | Contract |
|---|---|
| `style.yaml` | set `status: active`, list capabilities file, skills, QC profile |
| `capabilities.yaml` | same keys as `styles/hybrid_cartoon/capabilities.yaml` (actions, cameras, objects, props, locations, character) |
| character renderer | produce per-character assets from `cast.<name>.look` (its own look vocabulary) |
| rig adapter | consume the normalized plan (`build/plan.json`: characters, rig_acts, events, walks) — same semantic actions |
| backend | Blender build hook equivalent to `engine/bl_rig.py` for its rig type |
| QC profile | pose readability, silhouette clarity, limb intersection |

Shared, style-independent parts it reuses unchanged: cue timeline (`engine/common.py`), TTS/audio/subtitles,
camera presets & composition solver, environments (`engine/sets`), render orchestration, provenance, QC levels
1, 4 and 5, the studio tool registry and project workspaces.

## Reference
Inspiration only (pacing, clarity, efficient production) from public stickman explainer channels such as the
one named in the master prompt. That channel's videos were **not** inspected for this reservation; do not copy
branding, characters, scripts, voices, assets or specific videos.
