# CLI reference: `python -m studio`

Run with `.venv/bin/python -m studio <command>`. Add `--json` to any command to get the full ToolResult. The exit
code is 0 for OK/SKIPPED and 2 otherwise.

| Command | Does | Tool |
|---|---|---|
| `doctor` | Python modules, Blender version, ffmpeg/ffprobe, font, registry consistency, styles, skills ↔ tools, Colab CLI (never starts a VM) | — |
| `styles list` / `styles describe <id>` | Style packs, availability, manifest + capabilities | style.list / style.inspect |
| `project create <id> [--style S --title T --locale en-US --mode standard]` | New workspace + template production.yaml. Refuses reserved styles | project.create |
| `project list` / `project status <id>` / `project inspect <id>` | Workspaces, the next missing artifact, a stale-build warning, budget | project.* |
| `plan <id>` | validate → voice → characters → plan → validate (no Blender) | pipeline.run stages=plan |
| `preview <id>` | plan + scene build (+ fingerprints) + contact sheet + audio + subtitles (local stills only) | pipeline.run stages=preview |
| `qc <id> [--levels 1,2,4,5 --step 2]` | Aggregated QC report per build | qc.report |
| `render <id> [--local]` | Final frames (Colab by policy, budget-gated) + video + QC | pipeline.run stages=render |
| `resume <id> [--until STAGE]` | Continue from the first missing artifact | pipeline.resume |
| `tools list [--group G --status S]` | Registry listing (M = mutates project state) | — |
| `tools describe <tool_id>` | Full machine-readable contract | — |
| `tools run <tool_id> --arg value …` | Run any tool. Flags map to inputs (`--shot 4`, `--frames 10,20`, `--refresh true`) | any |
| `skills list` | Grouped skills and what they cover | — |

Stages for `pipeline.run --stages`: validate, voice, characters, plan, scene, contact, audio, subtitles, render,
video and qc, or a preset: plan, preview or render.

Docs regeneration: `.venv/bin/python -m studio.gendocs`. Tests: `.venv/bin/python -m unittest tests.test_studio`
(plus the 89 legacy tests: `tests.test_dialogue tests.test_phase4 tests.test_phase41 tests.test_phase42
tests.test_phase42_b tests.test_qa_render`).

Legacy: `python make.py stories/<x> [step] [--colab --cek --frame N …]` still works. Studio tools accept a legacy
story path as `--project stories/<x>`; no production.yaml is needed.
