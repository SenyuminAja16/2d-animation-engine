# 2D animation studio — operating notes for Claude

AI-operated, configuration-driven animation studio. Layers:

- `.claude/skills` and `agents`: the AI interface.
- `studio/`: orchestration, tool registry and CLI.
- `engine/`: the Blender Eevee backend (Phase 4.2 source). Studio wraps it and does not fork it.
- `styles/`: style packs.
- `projects/<id>/`: independent workspaces.

Start with the `studio-production` skill.

## Commands
```
python -m studio doctor                      # environment + registry check
python -m studio styles list                 # hybrid_cartoon (active), stickman (reserved -> NOT_SUPPORTED)
python -m studio project create <id> [--style hybrid_cartoon --title T]
python -m studio plan <id>                   # validate + TTS + characters + plan (cheap)
python -m studio preview <id>                # scene build + contact sheet (local stills, no video frames)
python -m studio qc <id> [--levels 1,2,4,5]
python -m studio render <id>                 # Colab, budget-gated; then: tools run render.cancel
python -m studio resume <id> --until video
python -m studio tools list | describe <id> | run <id> --project <id> ...
.venv/bin/python -m pytest tests -q
```
Use `.venv/bin/python`. Blender 4.5 LTS. Every tool returns a JSON ToolResult (`--json`).

## Rules
- Go through the registered tools. Do not hand-edit `story.yaml` of a studio project: it is compiled from
  `production.yaml`.
- Cheap first: plan, then contact sheet, then QC and repairs, then the final render. Render video frames on Colab
  only, within `project.yaml` budget and with the user's permission. Always stop the VM afterwards (`render.cancel`).
  Never render video frames locally unless asked (`budget.allow_local_video`).
- At most 2 repair attempts per defect. After that, report the defect with evidence.
- Never report NOT_TESTED as PASS. Perceptual checks (lip-sync, aesthetics) are never automatic.
- An unsupported request returns NOT_SUPPORTED plus a fallback. It never silently substitutes something else,
  including another style.
- No story-specific hacks in `engine/`. Engine changes must be generic, deterministic and verified with stills.
  They invalidate builds, and the build id hashes the engine source.
- Do not re-render the Phase benchmark stories in `stories/`. Do not publish anywhere. Do not commit unless asked.
- edge-tts has no granted commercial-use terms (docs/studio/VOICE.md). Say so before any commercial delivery.
- Factual content needs `sources.yaml` records. Never invent facts.

## Where things are
- Docs: `docs/studio/`. Start with OPERATION_GUIDE.md and ARCHITECTURE.md. Limits are in KNOWN_LIMITATIONS.md.
- Style capabilities: `styles/hybrid_cartoon/capabilities.yaml`. It must match the engine;
  `tests/test_studio.py` checks this.
- The legacy CLI `python make.py stories/<x>` still works unchanged.
