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
   Then `creative.check` (hook length, pace, beat order, cadence, interaction visibility) -- free.
4. `python -m studio preview <id>` (scene build + archived contact sheet, local), then `render.event_sheet`
   (frames before/at/after every interaction, cut and expression -- critical handovers first). LOOK at both and
   record verdicts with `qc.review --evidence <archived path> --frames ... [--window win:...]`. A self-review is
   labelled self; ask the `qc-reviewer` agent for an independent look at every critical interaction window.
5. `python -m studio qc <id>` (runs every check the style QC profile requires; anything not run is NOT_TESTED in the
   coverage table) -> `repair.suggest` -> targeted-repair (max 2 attempts per defect id, then report).
6. `python -m studio preflight <id>` must be ACCEPTED. Then ask the user for remote GPU minutes, record their words
   with `render.authorize`, `render.estimate`, `python -m studio render <id>`; always `render.cancel` after.
   Every final-render entry point re-checks the gate; changing production.yaml after authorization voids it.
   Never render video frames locally unless the user asked (budget.allow_local_video).
7. `qc --levels 4,5` on the assembled video, `delivery.check`, then `video.export` (refuses unless the delivery
   gate is ACCEPTED). Never publish/upload anywhere (`project.publish` is unsupported by design).

## Rules
- `python -m studio state <id>` shows the production state (CREATED ... DELIVERED / BLOCKED), open defects with
  attempts used, and policy violations. Start every resumed session with it.
- Production mode (default) edits episode configuration only. Engine, shared assets and style changes need
  development mode, set by the user (`python -m studio mode development --by user --reason ...`).
- Every production.yaml edit -- by any tool or by hand -- is attributed to the open defects it touches. A third
  attempt on one defect is refused unless the user approved THAT defect id (`policy.approve_repair`); "continue"
  is not approval. Hand edits are detected by hash and a hand edit over the limit BLOCKS the render gate.
- Voice rights: `voice.check`. edge-tts is internal-only; commercial delivery is blocked without a verified licence
  record (docs/studio/VOICE.md). Tell the user before any commercial plan.
- Resume, don't restart: `pipeline.resume`; `cache.reuse_frames` keeps frames whose scene fingerprint is unchanged.
- Never edit engine/ code to make one story work; production-level changes only (production.yaml, project.yaml).
- Never re-render the archived Phase benchmark stories (stories/*).
- Snapshots are automatic on every tool edit; `repair.rollback` restores.
- Report honestly: what passed, what is NOT_TESTED (perceptual lip-sync, aesthetics), what was skipped and why.

## Delegation (optional)
Default is to do everything yourself. Use the `qc-reviewer` agent only for an independent look at a contact sheet
or clip; the `researcher` agent only for factual scripts needing sources.

## Creative direction (creative_profile, default cinematic_narrative)
The style pack decides the look; the creative profile (creative_profiles/<id>) decides story shape, pacing and
camera intent. cinematic_narrative = curiosity short: absurd hook (line 1, <= 4.5 s) -> setup -> escalation ->
question -> "You see / it's called X" explanation -> twist payoff; dense narration (2.6-4 w/s); a visual change
every 1.5-4 s; original English scripts, true/science/history/engineering/mystery topics, facts sourced.

## Lessons from the pilot (The Spare Cup, v1.0) -- check these on every preview
- Weak hook: line 1 was a plain statement. Open on the most surprising image/claim.
- Establishing shots showed too much ceiling and floor: subject >= 40 % of frame height, <= 25 % empty bands.
- Dark faces: fix light/exposure/grade -- NEVER change a character's skin tone to compensate.
- The handover was occluded by a foreground head and failed (cup floated, receiver in back view, still walking).
  QC said PASS because unmeasured frames looked like success. Stage gives in a two-shot with both hands visible,
  both characters standing still, 0.8-1.3 m apart; review the event sheet window.
- Cropped subjects in MCUs: check headroom/edges on the contact sheet, not only the automatic framing check.
- Blank faces in profile/3-4 views on low-sample CPU previews: confirm on a full-quality still before repairing
  (it may be a preview limitation, see KNOWN_LIMITATIONS); report which it is.
- Tools marked deferred/unsupported in `tools list --all` do not exist in practice -- name the fallback instead.
