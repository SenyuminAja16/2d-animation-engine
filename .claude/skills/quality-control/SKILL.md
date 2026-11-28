---
name: quality-control
description: Run the five QC levels, read findings per shot, separate automatic, heuristic and perceptual checks, and never report an untested check as PASS.
---
# Quality control

Covers: quality control, configuration validation, scene validation, preview review, temporal QC, delivery QC, QC reporting

Levels: 1 config (`story.validate` / `qc.config`) | 2 scene (`qc.collision`, `qc.grip`, `qc.seating`,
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
- `preflight.run` (before any final render) and `delivery.check` (before export) are the gates.
- Severity: BLOCKER (cannot deliver) > MAJOR (fix) > MINOR (acceptable, mention) > INFO.
- Status: PASS, WARN, FAIL, NOT_TESTED, NOT_APPLICABLE. NOT_TESTED is not PASS. Perceptual lip-sync and aesthetic
  quality are never automatic.
- Known engine limitations are in docs/studio/KNOWN_LIMITATIONS.md; recognise them instead of chasing them.
- Partial coverage is reported: a check that sampled 13 of 13 frames but measured 0 of them is NOT_TESTED.
- Self-reviews are labelled self; for critical windows also ask the qc-reviewer agent (independent).
