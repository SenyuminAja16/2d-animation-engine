# PROGRESS: Slim Hybrid natural articulation pass (complete; awaiting approval)

Branch `studio-visual-overhaul`. Updated 2026-11-29.
Final 9.7 s render: **PAUSED**. 0 frames, 0 Colab minutes, no VM. It needs explicit approval.

## Done and verified with stills, clips and QC
- **Arms**
  - Continuous sleeve meshes: 2 bones with dual-quaternion skinning, driven by the existing joint empties.
  - Wrist joint and a hand library.
  - Target-aimed point.
  - Eased arm curves with anticipation, overshoot and follow-through.
  - Shoulder lift and emotion gesture sets.
- **Legs**
  - Continuous pant legs, with the shoe on an ankle pivot.
  - Seated legs are one silhouette. In the front view this is one lap shape (`rig2d._lap_front`), with no knee
    or hip discs.
- **Body**
  - Pelvis and waist.
  - 3/4 walk with planted-foot stride IK and pelvis drop; front/back walks use a knee lift.
  - Turn squash, eased sit/stand, waist lean.
- **Natural cup carry:** the hold point is derived from each character's own arm lengths, so the elbow hangs
  (`bl_interact._hang_hold`).
  - The hold FK pose and the IK below the shoulder now prefer the elbow down.
  - Hold heights map through the torso profile.
  - Blocking ramps in over the first or last 40 % of a carry, so a picked cup no longer passes behind the torso.
- **Regression**
  - Tests: 165 OK.
  - visual_story_cafe QC: WARN, with the same statuses as accepted build P4-a333b2b15a. qc.grip PASS.
  - slim_check
    - Passed: pick 4.7 px, drink 0 px, handover 0/0 px, seating 0 violations, grip layering 0 of 169.
    - Unchanged known findings: composition band, walk_until, shot-1 body intersection.

## Evidence (`output/articulation/`, gitignored)
- `before_after_sheet.png`, `joint_closeups.png` (the same frame and camera, old engine 5960340 vs new).
- `motion_walk_turn_point.mp4` (4.7 s) and `motion_stand_up.mp4` (2.5 s): low-res local Eevee, side by side.
- `hero_frames.png` and `hero/`: visual_story_cafe f30, f60, f175, f205, f262 at full quality.
- `stills/`, `motion/`, `motion2/`: the source frames.
- `old_engine/`: the old-engine worktree (keep it until approval).
- `scratchpad/`: helpers (`rframes.py`, `sbs.py`, `sheets.py`).

## Known limitations
- **Standing up** leaves the character at the seat position, so the chair can be drawn over the legs. The same
  happens in the old engine. No step-out move exists.
- **3/4 stride:** both legs share one colour, so legs crossing mid-stride read as a scissor.
- **Forearm foreshortening:** a 2D card cannot point the forearm at the camera. Holds close to the shoulder are
  solved by placement instead.
- **Perceptual checks** (aesthetics, lip-sync) are not automatic and are NOT_TESTED.

## Next (only after approval)
- Final 9.7 s render on Colab, within the 31 min authorization; G4 → L4 → A100, never T4. Then `render.cancel`
  and `colab_yatim.py`.
- Afterwards:
  - delete the worktree's polyhaven symlinks;
  - run `git worktree remove --force output/articulation/old_engine`.
