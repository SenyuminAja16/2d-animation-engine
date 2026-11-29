# PROGRESS: Targeted correction -- silhouette, motion and QC (stopped before the final render)

Branch `studio-visual-overhaul`. Updated 2026-11-29. Continues the curved-character pass (same day) on top of
9e429a4. Studio mode: development (engine baseline 658e6a35e622). Backup of the pre-correction tree:
`output/checkpoints/curved_pre_torso_1730/`.
- Free Coffee Tomorrow final render: **NOT STARTED**. 0 Colab minutes, no VM, no full video.

## Done (measured on motion_check, build P4-04c5db2bec)
- **Torso:** `balanced` ~79 % of the earlier width (`body_w` 0.95), 9 % taper toward the hem; head size, height,
  torso height, legs, faces, hair, clothes unchanged; anchors recalculated. Head/torso width 1.35 (Omar), 1.43 (Sam).
  The proportion check targets 1.2-1.5 (not 1:1).
- **Limbs:** warm charcoal 76,64,60 (L* ~14 on the darkest set vs ~4.5 for the old ink), continuous curves, one
  colour, no outline.
- **Motion root causes fixed:**
  - one-frame turns -> 5-frame squash at every mirror flip;
  - arm swing-out f235 -> canvas arm channels swapped at the flip (NOT the Director): per-arm steps at the flip;
  - flap during the rise -> gestures pause during sit/stand/walk transitions; eases span to the next changing key;
  - standing inside the chair -> rise glide over planted feet, 14 cm past the seat front edge, then the step;
  - walk foot slide / scissor -> world-planted feet projected through the camera, adaptive cadence, both-feet hip
    solve, last step under the stop point, one hip-spacing formula for keys and planting.
- **QC false negatives fixed:** `step_clear` on the real seat footprint (detects the old f232-247 at -22 cm),
  `seat_clearance`, world foot lock (`foot_sliding`; screen px now supplementary), `foot_mismatch`, per-joint walk
  `limb_pop`, depth-reprojected `qc.flicker --window` (camera motion is not flicker).
- **Preflight:** 12 FAIL / 43 WARN -> 0 FAIL / 21 WARN on the motion checks (every frame, zero render); the new
  `turn_edge_on` check then FAILs the two edge-on turns (see the review).
- **Flicker:** f150-152 graded full-res: tile shift FAIL 12.0 % -> depth reprojection **PASS 5.3 %**. The island
  residual is per-frame anti-aliasing jitter on high-contrast edges (no setting tested changes it; same-frame
  repeat = 0). Filter 1.5 + clamp 3 kept; no threshold changed.
- **Tests:** tests/test_motion_silhouette.py (11) + 3 new preflight tests + fixtures
  (`curve_standing_in_chair`, `curve_edge_on_turn`, `plan/standup`).

## Remaining WARNs (see docs/studio/KNOWN_LIMITATIONS.md)
- Turn squash moves planted feet 2-4 cm/frame for 3 frames (Omar f232-235).
- Slightly crouched walk (stance knee 30-45 deg) and a knee re-flex at heel strike (Sam f30/49/68).
- Walk arms mostly still in 3/4; hip-spacing ramp after a stop moves feet 1.25 cm once (Sam f78).

## Independent review (qc-reviewer, recorded with qc.review): NOT ready for approval
- **MAJOR / FAIL: edge-on card turns.** The 5-frame squash through 0.4 width reads as a paper flip (Omar f145-148,
  f230-235). `turn_pop` missed it; the new `turn_edge_on` check FAILs it (fixture + test). Not repaired: needs your
  choice of turn design (see the completion report).
- PASS: torso (79 %); walk and planted feet (f13-30, stop f72-78); chair cleared in the top view (from f237).
- WARN / MINOR: limb contrast moderate on the dark island; extended-arm U-sag (f94-99); fast gesture f90-95 and the
  hand landing on the plant; Sam's turn f76-79 eye-size jump; front view f245 still reads ambiguous against the
  chair; flicker not judged by eye.
- `qc.geometry` on build P4-04c5db2bec: **FAIL** (turn_edge_on f147, f233), otherwise 0 FAIL / 21 WARN.

## Evidence
`output/motion_fix/` (README.md indexes it), `output/torso/silhouette_current_vs_corrected.png`.

## Resources (this correction)
- Local only, sequential Blender: 7 scene builds (107 s), 7 preflight extractions (~30 s), 2 solid previews
  (131 s), 3 full-res stills (33 s), 4 Eevee border crops (22 s), 8 static island lab runs (~85 s), 5 Workbench
  depth passes (~20 s), 2 review-camera solid runs (~30 s). About 8 minutes of local Blender in total.
- Colab: 0. Remote CU: 0. Budgets unchanged.
