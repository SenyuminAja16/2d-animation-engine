---
name: character-animation
description: Animate characters with supported actions, compose unsupported requests from primitives, or report them with a fallback.
---
# Character animation

Covers: character animation, action selection, expressions, dialogue performance, locomotion, unsupported action detection, action composition

Tools: `motion.apply`, `motion.inspect`, `character.set_expression`, `character.face_target`.
- Primitives (style.inspect -> actions): idle, smile, sad, angry, surprised, sleepy, look, glance, point, wave,
  whistle, talk(mood), walk(to), face, sit (start seated), hold, eat, drink, pick, put, give, release, hide, show, cook.
- Compositions (style.inspect -> compositions): phone_call = hold(phone)+talk; laugh = talk(smile); nod = automatic
  during dialogue; toast, serve_drink, enter_room (show + walk), leave (walk + hide)...
- Unsupported (hug, dance, fight, jump, drive, type_laptop, open_door, lie_down, umbrella, run): `story.validate`
  FAILs them with the fallback. Tell the user and restage (cut away, imply off-screen, use a composed beat).
  Never claim the engine performed an unsupported action.
- Walk: straight line, no walk-then-sit. Feet are planted in WORLD space (touchdown half a stride ahead of the
  root plus the leg's hip offset) and projected through the camera onto the card, so a planted foot does not move
  in any view, camera moves included; front-on walks get a depth stride. Cadence adapts to the speed (16-26
  frames per cycle) so the stride never over-reaches; the hip height is solved for BOTH feet (no knee snap at heel
  strike); the last step lands under the stop point (no end slide). `qc.geometry` checks the world foot lock
  (`foot_sliding`, primary), screen slide (`foot_sliding_screen`, supplementary) and `foot_mismatch` (drawn vs
  declared plant point).
- Turns (2026-11-29, camera-aware 2.5D): the character has a PHYSICAL heading (facing targets, eased at 10 deg/frame;
  facing none = toward the production audience point), independent of the camera. The drawing comes from the heading
  relative to the camera: front -> yaw 25 / 50 / 75 % -> 3/4 -> profile (72-108 deg) -> back (>= 120 deg), one drawing
  step per frame, mirror flips only on the symmetric front drawing; no squash, no cross-fade. Arm poses, walk phases
  and planted feet belong to PHYSICAL limbs across a flip; pointing uses the arm on the target's side of the BODY.
  Supported: front, front-3/4 L/R; side = profile drawing (one-frame 3/4 -> profile switch); rear-3/4 NOT_SUPPORTED
  (profile then back, one-frame switch): keep cameras within ~110 deg of the face, or cut. Legacy rigs / look
  `putar: squash` keep the squash turn. `qc.multiangle` tests the same action from 8 azimuths, high/low, orbit, dolly
  and OTS before production; report its unsupported list to the user.
- Known open motion defects (reported, 2 repair attempts used): a camera orbiting through a character's front axis
  within ~16 frames of a pointing gesture cuts the arm ease (hand jump 0.17-0.28 m, multi-angle orbit Sam f221;
  Free Coffee Tomorrow Sam f228 0.067 m); slightly crouched walk with a heel-strike knee pop, visible in side views;
  Omar's post-rise settle step slides 2 cm (production camera) to 13 cm (side cameras).
- Pointing: the elbow stays above the shoulder-hand line (no U-sag), the hand stops 12 cm short of the target.
- Dialogue gestures pause while sitting down, standing up and starting/stopping a walk; a gesture eases over the
  span to the next key that changes it (no 2-3 frame snaps).
- Before any material render, check motion with `qc.geometry` (every frame, nothing rendered: joint speed/flips,
  pops, contacts, sit/stand phases, walk) and LOOK at `render.solid_preview` of the moving ranges.
- Sit -> stand is automatic when an anchored seat ends: lean, planted feet, knee flex, then the RISE GLIDES the
  hips forward over the planted feet (`plan.RISE_FRAMES` 18) to clear the seat front edge by `RISE_CLEAR` (0.14 m),
  then a short step out along the seat's facing and a turn back. `qc.geometry` `step_clear` tests every foot
  against the seat's real footprint (all its parts) on every frame and subframe after the rise. The knee eases to straight over the last 30 % of the rise (no
  final knee pop). Check it in stills from more than one camera; the chair is never
  hidden or pushed behind the character to mask an intersection.
- Lip-sync: mouth on TTS word timestamps only; `qc.lip_sync` checks timing; perceptual lip-sync is NOT_TESTED.
