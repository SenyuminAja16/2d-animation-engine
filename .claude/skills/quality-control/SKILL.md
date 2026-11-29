---
name: quality-control
description: Run the five QC levels, read findings per shot, separate automatic, heuristic and perceptual checks, and never report an untested check as PASS.
---
# Quality control

Covers: quality control, configuration validation, scene validation, preview review, temporal QC, delivery QC, QC reporting

Levels: 1 config (`story.validate` / `qc.config`) | 2 scene (`qc.geometry`, `qc.collision`, `qc.grip`, `qc.seating`,
`qc.body_intersection`, `qc.contact`, `qc.occlusion`, `qc.framing`, `qc.camera_clipping`, `qc.z_fighting`,
`qc.continuity`, `qc.foot_sliding`, `qc.blink`) | 3 preview (contact sheet; your perceptual verdict via `qc.review`)
| 4 temporal (`qc.frames`, `qc.flicker`, `qc.black_crush`, `qc.highlights`, `qc.alpha_outline`) | 5 delivery
(`qc.provenance`, `qc.audio`, `qc.lip_sync`, `qc.assets`, `voice.check`). The ONE list of required checks is
styles/<style>/qc/profile.yaml; `qc.report` runs it and writes studio/qc/<build>/report.{json,md} with a coverage
table: every required check is run, SKIPPED (inputs missing) or failed-to-run -> NOT_TESTED with the reason. A tool
error is never acceptance. Runs are immutable (qc/<build>/runs/); a partial run never erases other checks of the
same build. `qc.diff` shows new / resolved / changed / persistent defects between builds.
- Level 2 starts with `qc.interaction` (semantic handover/contact acceptance). Level 3 = contact sheet +
  `render.event_sheet` + `qc.review` (evidence archived with SHA-256, reviewer, independence, frames, limitations).
- `preflight.run` (before any final render) and `delivery.check` (before export) are the gates. Render gate order:
  plan -> `qc.geometry` (zero-render rig + motion preflight, every frame) -> `render.solid_preview` (archived) ->
  local temporal windows (`render.still` >= 3 consecutive full-res frames per shot, then `qc.flicker --window a-b`)
  -> independent review (qc-reviewer) -> the user's approval -> paid render. Missing evidence = NOT_TESTED = blocked.
- `qc.geometry` findings name character, object, action, frame range, value vs limit and root cause; read
  docs/studio/QC_AUDIT.md for what it covers and what stays perceptual (front-view seat depth, aesthetics).
- `qc.flicker`: the global mean-luma check misses LOCAL shimmer; only the windowed tile metric measures it. The
  window reprojects the neighbour frames into the middle camera through a Workbench depth pass (`--reproject`,
  default on, cached per build): camera motion and multi-depth parallax cancel, occlusions are masked, the
  sub-pixel sampling error is bounded per pixel. Same limits as before (no weakening; injected noise is caught as
  strongly). Without depth it falls back to the calibrated tile shift and says so in the finding.
- Foot sliding is judged in WORLD space (`foot_sliding`: a planted sole's floor point along the camera ray must not
  move; camera moves cannot fake it). Screen px (`foot_sliding_screen`) is supplementary, heuristic. `step_clear`
  tests the seat's real footprint (hull of all its parts) against each standing foot, every frame + subframe from
  the end of the rise through the step-out; `seat_clearance` WARNs closer than 5 cm.
- Turns: `turn_pop` = one-frame switch at full width; `turn_edge_on` = the card goes edge-on (< 0.7 WARN,
  < 0.5 FAIL) around a mirror flip. Every exclusion in a rule needs a check for the excluded case.
- Walking rig legs (curve): `limb_pop` uses a per-joint velocity spike (a two-leg box changes owner at every step).
- Validators run on every frame (`step 1`); a sparser step is partial coverage, never a PASS for skipped frames.
- Never weaken a threshold to pass. Regression fixtures of historical failures live in tests/fixtures/geometry.
- Severity: BLOCKER (cannot deliver) > MAJOR (fix) > MINOR (acceptable, mention) > INFO.
- Status: PASS, WARN, FAIL, NOT_TESTED, NOT_APPLICABLE. NOT_TESTED is not PASS. Perceptual lip-sync and aesthetic
  quality are never automatic.
- Known engine limitations are in docs/studio/KNOWN_LIMITATIONS.md; recognise them instead of chasing them.
- Partial coverage is reported: a check that sampled 13 of 13 frames but measured 0 of them is NOT_TESTED.
- Self-reviews are labelled self; for critical windows also ask the qc-reviewer agent (independent).
