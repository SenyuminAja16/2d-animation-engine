---
name: studio-production
description: Orchestrate an animation production end to end with the studio CLI -- create a project, plan, preview cheaply, QC, repair within budget, and render/deliver only with permission. Use for any "make a video/short/episode" request.
---
# Studio production (orchestrator)

Covers: production orchestration, project management, pipeline control, budget management, resume, delivery, request triage, unsupported-request handling

You are the single orchestrator. Every operation goes through registered tools (`python -m studio tools list`);
read a tool's contract with `python -m studio tools describe <id>` before first use. Results are JSON ToolResults
(`--json`): trust `status`/`qc_status`, never claim a PASS a tool did not return.

## Workflow (cheap first, hardest shots first)
1. Triage the request. Check the style is available (`style.list`; `stickman` is reserved and returns NOT_SUPPORTED;
   never fall back silently to another style). Check every requested action/location/prop against
   `style.inspect` capabilities; report unsupported items with the listed fallback BEFORE building.
2. Capability-aware storyboard (direction-and-storyboard skill) BEFORE writing shots: list the visually critical
   beats, rate each supported / partial / high-risk / unsupported against `style.inspect`, `environment.inspect` and
   docs/studio/KNOWN_LIMITATIONS.md, pick a practical visual for every risky beat that keeps its meaning, and name
   the 1-3 hardest shots. Continuous on-screen physical interaction is not required to tell a story.
3. `project.create` -> write `production.yaml` (docs/studio/PRODUCTION_SCHEMA.md). English, en-US voices,
   9:16 1080x1920 30 fps, 20-60 s unless the user says otherwise. Factual content: `content_type: factual` and a
   sources.yaml (see research-and-script).
4. `python -m studio plan <id>` (validate + TTS + characters + plan; no Blender). Fix every BLOCKER/MAJOR from
   `story.validate`. `creative.check` is an advisory heuristic: fix what it rightly flags, but do not re-tune a
   working script line by line to hit a words/s number, and never treat its PASS as artistic acceptance.
5. Critical-shot feasibility gate (before the full preview): `tools run pipeline.run --project <id> --stages
   validate,voice,characters,plan,scene`, then only the hardest shots: `tools run camera.preview --shot N`, `tools run
   render.event_sheet --window win:...` for each critical interaction, `qc.interaction`, `qc.occlusion`,
   `qc.camera_clipping`, `interaction.inspect`. Check: subject and prop visible, reach OK, no set geometry between
   camera and the action, the beat reads, framing fits, style can show it. Ask `qc-reviewer` for these stills.
   Not feasible -> change the storyboard/coverage now (edits before the first QC report are plain edits, not repair
   attempts). Use `camera.compare` (one scene build per candidate) only on a shot that is still in doubt.
6. `python -m studio preview <id>` (scene build + archived contact sheet, local), then `render.event_sheet`
   (frames before/at/after every interaction, cut and expression -- critical handovers first). LOOK at both and
   record verdicts with `qc.review --evidence <archived path> --frames ... [--window win:...]`. A self-review is
   labelled self; ask the `qc-reviewer` agent for an independent look at every critical interaction window.
6b. Motion before materials: `tools run qc.geometry --project <id>` (every frame, nothing rendered) and
   `tools run render.solid_preview --project <id> [--start a --end b]` for the moving ranges; LOOK at the mp4.
   Then one small consecutive window per shot (`render.still` 3-5 frames --pct 100, `qc.flicker --window a-b`;
   it reprojects through a depth pass so a camera move is not flicker). For sit/stand or contacts the production
   camera cannot show, check `qc.geometry` step_clear / seat_clearance and a top or side review still.
6c. Angles and phones (both zero render): `tools run qc.safe_area --project <id> --images 'output/still/*.png'`
   (faces / working hands / hero props / subtitles on 9:16 .. 9:21, fit + fill, YouTube Shorts UI variants) and
   `tools run qc.multiangle --project <id> [--preview orbit]` (~5 min, 13 diagnostic camera builds). Tell the user
   which directions / elevations are NOT_SUPPORTED and which custom shots put a face or a working hand under the
   platform UI BEFORE asking for a render.
7. `python -m studio qc <id>` (runs every check the style QC profile requires; anything not run is NOT_TESTED in the
   coverage table) -> `repair.suggest` -> targeted-repair (max 2 attempts per defect id, then report).
8. `python -m studio preflight <id>` must be ACCEPTED. Then ask the user for remote GPU minutes, record their words
   with `render.authorize`, `render.estimate`, `python -m studio render <id>`; always `render.cancel` after.
   Every final-render entry point re-checks the gate; changing production.yaml after authorization voids it.
   Never render video frames locally unless the user asked (budget.allow_local_video).
9. `qc --levels 4,5` on the assembled video, `delivery.check`, then `video.export` (refuses unless the delivery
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
- Artistic acceptance comes from looking (contact sheet, event sheet, `qc-reviewer`), never from a numeric PASS.

## Synchronization (mandatory; root CLAUDE.md)
After any engine / tool / QC / style / workflow change, update the affected skills, agent instructions, QC
validators and gates, style profiles and capabilities, schemas, registry docs (`studio/gendocs.py`), regression
tests and docs in the same pass, and end the report with the compact sync report (engine, skills, tools, QC,
agents, tests, compatibility, unchanged + why, limitations).

## Efficiency
- Plan once, check the hardest shots, then build: no narration re-tuning loops for a metric, no full-episode
  rebuilds to test one shot (`camera.preview`, `render.event_sheet --window`).
- Long CLI runs: `run_in_background` and wait for the completion notification, or poll a known PID
  (`while kill -0 $PID`) with a bounded timeout. Never `pgrep -f "<pattern>"` from a shell whose own command line
  contains the pattern: it matches itself and never exits.
- Keep discovery compact: `tools list` (core) and `tools describe <id>` before first use; `--all` only to look
  for a missing capability. Do not add tools unless a real production need proves the existing ones insufficient.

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

## Lessons from The Moved Mug (fresh-session validation, acceptance FAILED, projects/moved_mug/VALIDATION.md)
- The whole episode was built before the one critical beat (a mug pickup) was proven; two passes could not save
  it. Prove the hardest shot first (step 5).
- A table anchor BEHIND a character projects up the screen: the arm went over the head. Anchors beside the
  character (0.3-0.6 m lateral, <= 0.3 m behind). Layout props within 0.6 m of a start position are dropped.
- 2.5D: set geometry between the camera and a character card hides the drawn arm while the 3D prop stays
  visible -- a close insert of a grab across a counter shows a floating prop. Show the grab in a medium shot
  with nothing in front of the card; use inserts for the object before/after, not for the contact.
- `facing: camera` = always the front view (frontal, repetitive). Use a world facing (angle / [x,y] / name) plus
  shot `angle` 20-30 for 3/4 views. A character next to a counter edge gets the counter drawn across the face.
- `camera.suggest` does not know set geometry (it re-proposed an island-blocked OTS); verify with a still.
