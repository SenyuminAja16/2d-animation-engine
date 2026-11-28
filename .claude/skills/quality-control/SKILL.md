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
(`qc.provenance`, `qc.audio`, `qc.lip_sync`, `qc.assets`). `qc.report` runs what has inputs and writes
studio/qc/report_<build>.{json,md}.
- Severity: BLOCKER (cannot deliver) > MAJOR (fix) > MINOR (acceptable, mention) > INFO.
- Status: PASS, WARN, FAIL, NOT_TESTED, NOT_APPLICABLE. NOT_TESTED is not PASS. Perceptual lip-sync and aesthetic
  quality are never automatic.
- Known engine limitations are in docs/studio/KNOWN_LIMITATIONS.md; recognise them instead of chasing them.
