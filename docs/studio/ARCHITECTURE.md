# Studio architecture

The repo is a reusable, configuration-driven animation studio that an AI operates through registered tools. The
Phase 4.2 engine is the rendering backend. It is wrapped rather than forked: `python make.py stories/<x>` still works
unchanged.

```
 A  AI interface      .claude/skills/*/SKILL.md (14 grouped skills)   .claude/agents/ (qc-reviewer, researcher)   CLAUDE.md
          │  natural language → tool calls
 B  Orchestration     studio/cli.py  (python -m studio …)   studio/tools/pipeline.py (stages, resume)
          │           studio/registry/tools.py (unified registry: metadata, arg validation, JSON ToolResult)
 C  Shared core       studio/core/  project.py (workspaces, modes, budgets, snapshots)  compile.py (production.yaml → story.yaml)
          │           result.py (ToolResult/Finding/QC statuses)  budget.py (ledger, throughput, repair limits)
          │           edit.py (snapshot + edit)  lighting.py (bpy-free preset access)
          │           studio/tools/*  (≈100 implemented tools in 14 groups + honest placeholders)
 D  Style packs       styles/hybrid_cartoon/ (active)  styles/stickman/ (reserved → NOT_SUPPORTED)
          │           style.yaml, capabilities.yaml, characters/presets.yaml, lighting/, cameras/, qc/, ART_DIRECTION.md
 E  Backend           studio/backends/legacy.py → make.py + engine/ (Blender 4.5 Eevee, PIL characters, Colab bridge)
          │           studio/backends/bl_fingerprint.py, bl_checks.py (Blender-side studio helpers)
 F  Workspaces        projects/<id>/  project.yaml  production.yaml  story.yaml (compiled)  build/  output/
                      studio/ (state: ledger, snapshots, qc reports, pipeline runs)  deliveries/
```

## Data flow

```
production.yaml (English, studio.production/1)
   │ story.compile  (style vocabulary → engine names; presets merged; unknown keys reported)
   ▼
story.yaml (engine format, header carries source_hash; never hand-edited in studio projects)
   │ voice → characters → plan → scene → [contact sheet] → render (Colab) → audio → subtitles → video
   ▼
build/ (timeline, chars, plan.json, scene.blend, interaksi.json, kamera.json, frames_penuh/ + provenance chunks,
        fingerprints/<build>.json)  →  output/<id>.mp4  →  deliveries/ (video.export)
```

## Key design decisions

- **One registry, one result type.** Every operation is a `@tool` with id, purpose, input schema, cost class,
  mutates flag, implementation status, artifacts, example and limits. `run()` validates arguments and turns exceptions
  into `ERROR` results. A placeholder (`fn=None`) can only return `NOT_SUPPORTED`; tests enforce this.
- **Compile instead of a second engine format.** `production.yaml` is English and style-scoped, and the compiler maps
  it onto the engine schema. Projects stay data, and the engine keeps a single input format.
- **Styles are data plus capability catalogs.** `capabilities.yaml` lists every action, composition/fallback,
  camera, prop, location and character option, and tests check it against the engine source. A reserved style is a
  manifest with `status: reserved`, and every entry point refuses it.
- **Build identity.** `manifest.build_id_of` hashes engine source, story, timeline, plan, characters and assets.
  `git_commit` is recorded but not hashed, so docs-only commits don't invalidate frames. Frames carry provenance
  chunks, and assembly refuses mixed builds.
- **Reuse is proven, not assumed.** A rendered frame is reused only when its per-frame scene fingerprint matches
  (see BUDGET_AND_CACHE.md).
- **Cheap first.** Plan (no Blender), then the scene build and stills locally, then QC and targeted repairs. Remote
  video frames come last and are budget-gated.
- **Honest QC.** Automatic, heuristic and perceptual checks are labelled. NOT_TESTED is never PASS. Perceptual
  verdicts are recorded explicitly (`qc.review`) with evidence paths.

## Folder structure

```
.claude/skills/<skill>/SKILL.md     grouped skills (studio-production is the entry point)
.claude/agents/                     qc-reviewer.md, researcher.md
CLAUDE.md                           operating rules for Claude
studio/
  cli.py __main__.py gendocs.py
  core/        project, compile, result, budget, edit, lighting
  registry/    tools, styles, skills, assets
  tools/       project story character environment camera render qc repair pipeline cache catalog _common
  backends/    legacy.py (engine adapter), bl_fingerprint.py, bl_checks.py (run inside Blender)
styles/
  hybrid_cartoon/  style.yaml capabilities.yaml ART_DIRECTION.md characters/ lighting/ cameras/ qc/
  stickman/        style.yaml (reserved) README.md
assets/catalog/assets.yaml          curated asset records (license + source)
engine/                             Phase 4.2 backend (+ studio additions: modern sets/props, palette EN names,
                                    modern wardrobe/hair/beard in chars.py, deterministic prop seeds)
projects/<id>/                      workspaces (pilot_spare_cup, brief_the_umbrella)
stories/                            legacy Phase benchmark stories (archived; not re-rendered)
docs/studio/                        this documentation (registries generated by studio.gendocs)
tests/test_studio.py                studio tests (+ 89 legacy engine tests)
```

## Studio v1.1 additions (operational hardening)

```
studio/core/policy.py     mutation + repair policy: every production.yaml edit diffed -> edit families + scope ->
                          attributed to open defects (stable ids) -> attempt limit enforced BEFORE writing;
                          out-of-band (hand) edits detected by hash; approvals; operating mode + engine baseline
studio/core/gate.py       production states + preflight / final_render / delivery gates + diagnostic allowance
studio/core/qcstore.py    build-scoped QC: qc/<build>/runs/*.json (immutable), report.json (aggregate per check),
                          reviews.json, preflight.json / delivery.json (+ history)
studio/core/evidence.py   content-addressed evidence: studio/evidence/<build>/<kind>/<sha12>_<name>, verify()
studio/core/identity.py   source / scene-render / execution / delivery identities; proven transport-only equivalence
studio/core/voice.py      voice providers + usage-rights policy; user-supplied narration
studio/tools/qc_interaction.py   semantic interaction acceptance from build/interaksi.json
studio/tools/event_sheet.py      event-based review sheets
studio/tools/gates.py            preflight.run, render.authorize, delivery.check, policy.*, studio.mode, voice.*
studio/tools/creative.py         creative profiles (creative_profiles/<id>) + creative.check
styles/<style>/qc/profile.yaml   the one authoritative list of required checks + gate settings
```

Records per project (projects/<id>/studio/): `invocations.jsonl` (every tool call: parent, build, wall time,
status, QC status, resource class, sanitized args/errors, mutation ids), `mutations.jsonl`, `approvals.jsonl`,
`known/` (last sanctioned config, for hand-edit detection), `qc/<build>/`, `evidence/<build>/`, `identity/`,
`ledger.json`. Studio-wide: `cache/studio/mode.json`, `shared_mutations.jsonl`.

Tool discovery is progressive: tiers core / specialist / advanced / experimental / deferred; `tools list` shows
core by default (`--all`, `--tier`, `--stage`, `--mutating`, `--tested`). Aliases stay callable but are hidden.
CLI output is compact (status, key metrics, blocking findings, artifacts, next step); `--full` / `--json` for all.
