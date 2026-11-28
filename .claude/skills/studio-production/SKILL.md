---
name: studio-production
description: Orchestrate an animation production end to end with the studio CLI -- create a project, plan, preview cheaply, QC, repair within budget, and render/deliver only with permission. Use for any "make a video/short/episode" request.
---
# Studio production (orchestrator)

Covers: production orchestration, project management, pipeline control, budget management, resume, delivery, request triage, unsupported-request handling

You are the single orchestrator. Every operation goes through registered tools (`python -m studio tools list`);
read a tool's contract with `python -m studio tools describe <id>` before first use. Results are JSON ToolResults
(`--json`): trust `status`/`qc_status`, never claim a PASS a tool did not return.

## Workflow (cheap first)
1. Triage the request. Check the style is available (`style.list`; `stickman` is reserved and returns NOT_SUPPORTED;
   never fall back silently to another style). Check every requested action/location/prop against
   `style.inspect` capabilities; report unsupported items with the listed fallback BEFORE building.
2. `project.create` -> write `production.yaml` (docs/studio/PRODUCTION_SCHEMA.md). English, en-US voices,
   9:16 1080x1920 30 fps, 20-60 s unless the user says otherwise. Factual content: `content_type: factual` and a
   sources.yaml (see research-and-script).
3. `python -m studio plan <id>` (validate + TTS + characters + plan; no Blender). Fix every BLOCKER/MAJOR from
   `story.validate` / `qc.config`.
4. `python -m studio preview <id>` (scene build + contact sheet, local). LOOK at the contact sheet
   (projects/<id>/output/<id>_cek.png) and record what you see with `qc.review` (perceptual = your judgement,
   labelled as such).
5. `python -m studio qc <id>` -> fix BLOCKER/MAJOR with targeted-repair (max 2 attempts per defect, then report).
6. Final render ONLY when the user allowed remote GPU spend (project.yaml budget.gpu_remote_minutes > 0) --
   `render.estimate` first, then `python -m studio render <id>`; always `render.cancel` (stops the Colab VM) after.
   If budget/permission is missing: stop and report the exact blocker + estimate. Never render video frames locally
   unless the user asked (budget.allow_local_video).
7. `video.export` -> deliveries/. Never publish/upload anywhere (`project.publish` is unsupported by design).

## Rules
- Resume, don't restart: `pipeline.resume`; `cache.reuse_frames` keeps frames whose scene fingerprint is unchanged.
- Never edit engine/ code to make one story work; production-level changes only (production.yaml, project.yaml).
- Never re-render the archived Phase benchmark stories (stories/*).
- Snapshots are automatic on every tool edit; `repair.rollback` restores.
- Report honestly: what passed, what is NOT_TESTED (perceptual lip-sync, aesthetics), what was skipped and why.

## Delegation (optional)
Default is to do everything yourself. Use the `qc-reviewer` agent only for an independent look at a contact sheet
or clip; the `researcher` agent only for factual scripts needing sources.
