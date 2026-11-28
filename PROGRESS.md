# PROGRESS: Slim Hybrid natural articulation pass (checkpoint 2026-11-29)

Branch `studio-visual-overhaul`. This checkpoint commit sits on top of 5960340 and is **not pushed**.
Studio mode: **development** (engine baseline 39e2c82ef829).
Final 9.7 s render: **PAUSED**. 0 frames rendered, 0 Colab minutes used, no VM running. It needs explicit approval.

## Completed (implemented and seen in stills)
- **Arms**
  - One continuous sleeve mesh per arm. It uses 2 bones with dual-quaternion skinning, driven by the existing
    shoulder, elbow and wrist empties, so there is no hinge, seam or joint disc. IK and the Director are unchanged.
  - Wrist joint.
  - Hand library: relaxed, open, point, fist, half, talk, ask, tense, reach, each with left and right variants.
  - Dialogue gestures are relative to arm length, with the elbows down.
  - `do: point, to: <prop|character|[x,y]>` aims the hand at the target.
  - Eased arm curves with anticipation, overshoot and wrist follow-through (`bl_rig._key_arm_curve`).
  - The shoulder rises on raised arms (`bl_interact._shoulder_lift`).
  - Emotion gesture sets (`performance.GESTURES`).
- **Legs**
  - One continuous pant-leg mesh per leg (hip, knee, ankle), with the shoe on an ankle pivot.
  - Seated legs (`lutut_sit`, `lutut_sit_q`) are one silhouette per leg: the circular knee and hip discs are gone.
- **Body**
  - Pelvis and waist empties (identity at rest). The legs hang from the pelvis; the torso, head and arms ride the
    waist. The Director uses the waist frame.
- The character cache key now includes a hash of the drawing source (chars VERSION 22).
- **Seen in stills (build P4-2dbe2d1ddc)**
  - Sam points at the sign (f205).
  - Angry bent-arm reaction (f175).
  - Front-view walk legs no longer splay (f30, f40).
  - The 2D leg/seated sheet is `output/articulation/scratchpad/legs2d.png`.
- **Tests:** 165 OK, run before the last two engine edits.

## Implemented, NOT verified (no build or still since the change)
- **3/4 walk:** the planted foot strides with IK, the pelvis drops, and the arms counter-swing. Front/back walks use
  a knee lift. The stride only applies to the 3/4 view; this fixes the splay seen at f40.
- **Turns:** an in-shot view or mirror change squashes through instead of popping. Camera cuts are excluded.
- **Sit and stand:** 8-frame eased descent before the seated sprites appear, and an eased rise after.
- **Waist lean:** into a point, toward the gesturing hand, and forward when angry in 3/4.
- **Cup and hold heights** now follow each body type's torso (`torso_map` in rig.json, `bl_interact.Body.tz`).
  - This fixes Priya's cup sitting at hip height (f262).
  - It changes every slim/slender hold, drink and handover height, so the slim_check interactions must be
    re-checked.
- The tests have not been re-run after the last two edits.

## Builds and evidence (all local and gitignored/untracked; keep them)
- `projects/visual_story_cafe/build`: P4-2dbe2d1ddc. **Stale**: the current source builds P4-cf2b92a6c3.
- `projects/slim_check/build`: P4-206ff21dfd. **Stale**.
- `projects/motion_check/` (untracked scratch project): walk, stop, turn, point, stand up. Plan and audio only;
  no scene yet.
- `output/articulation/old_engine/`: a git worktree at 5960340 (the "before" engine).
  - It holds `projects/motion_check` (audio and partial chars).
  - Its polyhaven folders are symlinks.
- `output/articulation/before_build/`: the old-engine cafe build P4-a333b2b15a (chars, scene.blend, plan.json).
- `output/articulation/before_slim_check/`: the old-engine slim_check build.
- `output/articulation/scratchpad/`: the session scratchpad.
  - Interim stills: new4, new5, priya262, legs2d.
  - Helpers: `rframes.py` (render frames, remap old chars, character boxes), `sbs.py` (side-by-side clip),
    `dbg2.py` (joint values).
- **Budget**
  - Colab: 0 min this pass.
  - Local GPU on visual_story_cafe: 37.3 min recorded, of which 4.9 min was this pass.
  - The local cap was raised from 36 to 60 for the requested local stills and clips (see the project.yaml comment).

## Resume (run one Blender job at a time: two parallel builds ran out of memory on 14 GB RAM)
```
cd ~/Documents/2d-animation
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
.venv/bin/python -m unittest discover -s tests -t .
.venv/bin/python -m studio tools run pipeline.run --project visual_story_cafe --stages characters,plan,scene
.venv/bin/python -m studio tools run render.still --project visual_story_cafe --frames 40,175,205,262
.venv/bin/python -m studio tools run pipeline.run --project slim_check --stages characters,plan,scene
.venv/bin/python -m studio preview slim_check && .venv/bin/python -m studio qc slim_check
.venv/bin/python -m studio tools run pipeline.run --project motion_check --stages characters,plan,scene
(cd output/articulation/old_engine && ~/Documents/2d-animation/.venv/bin/python -m studio tools run pipeline.run \
   --project motion_check --stages validate,voice,characters,plan,scene)
```
Motion clips are low-res, local and requested by the user. rframes takes: OUT FRAMES PCT SAMPLES CHARS_DIR|- NAMES.
```
S=output/articulation/scratchpad
blender -b projects/motion_check/build/scene.blend --python $S/rframes.py -- output/articulation/motion/new 1-140 50 8 - sam,omar
blender -b output/articulation/old_engine/projects/motion_check/build/scene.blend --python $S/rframes.py -- output/articulation/motion/old 1-140 50 8 - sam,omar
.venv/bin/python $S/sbs.py output/articulation/motion/old output/articulation/motion/new output/articulation/walk_turn_point.mp4 "Walk, stop, turn, point"
```
- **Stand-up clip:** repeat with frames 190-265.
- **Cafe gesture clip:** frames 150-260. Render "before" from `output/articulation/before_build/scene.blend` with
  CHARS_DIR `output/articulation/before_build/chars`.

## Remaining
1. Verify everything in the "not verified" list with stills. At most 2 repair attempts per defect.
2. Regression:
   - the tests;
   - `studio qc visual_story_cafe` (after `render.contact_sheet` and `qc.grip`);
   - slim_check pick, give, drink and seating.
3. Evidence:
   - Before/after sheet: idle, point, open palm, cup, reach, bent-arm emotion, walk, sit.
   - Close-ups: shoulder, elbow, wrist, hand, hand-object contact, hip, knee, ankle.
   - The 3 motion clips.
   - Hero frames via `render.still`: f30, f60, f175, f205, f262.
4. Record a new baseline with `studio mode production --by user --reason ...`, then commit, push and report.
5. Then STOP. Do not start Colab or the final 9.7 s render without explicit approval.
6. Clean-up when done:
   - Delete the polyhaven symlinks in the worktree.
   - Run `git worktree remove --force output/articulation/old_engine`.

**Open question:** the image attached to the "visible mechanical joints" message was not visible to Claude. The
seated knee/hip discs and the stick legs were assumed to be the defect.
