# PROGRESS: Style 01 final stick-limb refinement (awaiting approval)

Branch `studio-visual-overhaul`. Updated 2026-11-29.
- Checkpoint before this pass: `8dce6ac` (stick limbs, no blush, sit-to-stand).
- Final Free Coffee Tomorrow render: **PAUSED**. 0 Colab minutes, no VM. It needs explicit approval.

## Done (one pass; verified with stills, multi-view stills, a 4 s preview, joint audit, QC and flicker metric)
- **Limbs** (`rig2d`):
  - strokes are 20 % thicker (arm 18 px, leg 20 px);
  - a thin mid-tone edge (2 px) keeps dark limbs readable on dark sets;
  - the arm roots are inset into the torso;
  - mittens are 10 % larger;
  - there is no dark silhouette ring on stick legs (it made an ink/light/ink "rail").
- **Hands** (`bl_interact._free_roll`): free hands roll on the forearm axis with hysteresis when the forearm rises past
  horizontal, so the thumb never ends up facing down. Grip frames keep their own supination.
  Joint audit, 3 scenes: thumb-down 438 → 8 (grip frames), elbow snaps 32 → 12 (the rest are pre-existing slim_check grip-IK
  flips), knee reversals 0.
- **Gestures** (`bl_rig._key_arm_curve`): large swings get up to 16 frames, with a shorter anticipation and a later
  overshoot. Cafe maximum elbow speed: 39.6 → 22.4 °/frame. Elbow snaps: 12 → 0.
- **3/4 walk** (`bl_rig`): while walking, the hips share one pivot (an inverted-V stride, not an X). The spacing ramps
  back to 0.3 × the front spacing over about 7 frames when standing.
- **Sit-to-stand** (fixes after the independent review found three MAJOR defects, all present in A as well):
  - The first rig frame matches the seated 3/4 drawing (feet a thigh-length forward). The feet tuck in over 30 % of
    the rise; the leg lengthens as the drawing does while the foot is out of reach. Before, the legs jumped under
    the seat in one frame (f213→214).
  - A 3/4 ↔ front change eases at 0.9 width. Only 3/4 ↔ 3/4 turns go through the profile squash. Before, the body
    went edge-on (a sliver) at f231–233. View segments of 1–2 frames are dropped (no one-frame profile flash).
  - A seated body faces along its seat (±60°, `bl_rig.SEAT_TURN`), so it is never drawn sitting backwards.
  - Seen from behind, the seated/rising sprite plane sits beyond the seat (k > 1, screen-identical), so the chair
    occludes the hips and legs physically. A seen-from-front body stays in front of the seat. There is no forced
    draw order.
  - Verified from three cameras (`sit_stand_views.png`): front, seat side (+x), front-3/4.
- **Stability:** the flicker metric A (8dce6ac) vs B is identical in all 5 regions (curtains, face, awning). The blush
  stays removed.
- **Skills:** a limbs note in character-design, a sit-to-stand note in character-animation.

## Evidence (`output/refine/`, gitignored)
- `A_vs_B_stills.png`, `joint_closeups_A_vs_B.png`, `sit_stand_step_B.png`, `sit_stand_views.png` (3 cameras)
- `motion_preview_A_vs_B.mp4` (4.1 s, 50 % / 8 spp)
- `hero_frames_cafe_B.png`
- `slim_carry_f172_178.png`
- `audit/` (joint audit), `flicker_metric.json`

## QC
- visual_story_cafe: **WARN**, the same 3 MINOR findings as 8dce6ac (pole near the camera in shot 1, band
  composition in shot 4, coplanar pairs). qc.grip PASS. 9/24 required checks NOT_TESTED (perceptual or render-only).
- slim_check (test project): **FAIL**.
  - Pre-existing:
    - `komposisi_pita` (shots 1, 2, 8);
    - `walk_until` (Priya);
    - `cabang_siku` WARN f174.
  - `transisi_kepemilikan`: the cup stops 2.31 cm in one frame at f180 (tolerance 2.0 cm), 0 px on screen.
    - First seen in 8dce6ac.
    - Two repair attempts both failed (a push fade, and an anatomical elbow-branch preference, which made it
      7 cm). Both were reverted.
  - `action_contact`: one frame (f174) misses the cup by 10 px during the same elbow-branch blend.
    - New in this pass; most likely from the shoulder inset.
    - Not visible at 60 % (see `slim_carry_f172_178.png`). Covered by the same two-attempt limit.
- Tests: 170 run; all pass after updating the stick-limb test for the deliberate shoulder inset.

## Known limitations
- Sit-to-stand residuals (re-review: FAIL on these two):
  - **Swap pop at f213→214:** the thigh goes from flat on the seat to a diagonal, and the hips jump up. The drawn hip
    is lower than the rig hip; the feet match. Two attempts used.
  - **Seat-side camera, f236:** standing inside the chair footprint, the legs are drawn over the cushion. The seated
    and rising frames from behind are correct (PASS). Two attempts used.
  - The knee unwinds its last ~26° in one frame at the end of the rise (f231→232); the same value as A.
  - Front and front-3/4 cameras (WARN): the shins cross the seat's front rail while the feet are tucked under it
    (f222–236).
  - Acting trade-off of the ±60° seat clamp: in motion_check the chair faces away from the partner, so seated Omar
    is front-on with only a glance toward Sam. The fix is staging: face the chair toward the partner.
  - The Free Coffee Tomorrow episode has no sitting, so none of this affects it.
- Light edge: where two limbs lie parallel (seated legs), the doubled edges read slightly as rails (reviewer: WARN).
- The cup lift in slim_check folds the elbow into a tight V (f172–176). It is pre-existing; the mitten meets the
  cup low.
- Priya's drink in slim_check hyperflexes the elbow beyond 150° at f490–497. This is pre-existing and unchanged.
- slim_check grip IK still flips the elbow branch at Sam f161/362/390 and Priya f426/558. Pre-existing.
- Omar's arms swing out at about 38°/frame at the stand-up (motion_check f235–236).
- Sunlit floor speckle is Eevee sampling at 32 spp (present in A and B).
- Perceptual checks (aesthetics, lip-sync) are NOT_TESTED by automation; see the independent review below.

## Independent review (qc-reviewer, 2 rounds)
- **Round 1:**
  - PASS: limb readability on dark sets, shoulder/hip joins, thickness balance, faces/hair/outlines.
  - WARN:
    - the light edge (rails where limbs are parallel);
    - hands (mitten low on the cup in the lift);
    - elbows (tight V in the cup lift);
    - walk (shins briefly cross at the passing pose).
  - FAIL: sit-to-stand (a leg pop, an edge-on turn, legs over the chair).
- **Round 2, after the fixes:**
  - leg pop: FAIL, smaller (the feet now hold);
  - edge-on turn: WARN, a one-frame flick that was then fixed;
  - chair from behind while seated or rising: PASS;
  - f236 standing in the chair footprint: FAIL;
  - front-on seated Omar: WARN (staging);
  - items a–i otherwise unchanged.
- **Overall: WARN.** Limb readability and joint attachment are clearly better than A; the sit-to-stand is improved
  but not clean.

## Resources (this pass)
- About 2 h 10 min of local Blender, strictly sequential: scene builds, stills, low-res motion frames, flicker frames,
  audits, QC. The two review rounds forced the evidence to be rebuilt and re-rendered three times.
- Tests: 4 runs × 3 min. Colab: 0 min, no VM. No full video render; Eevee; no budget change.
