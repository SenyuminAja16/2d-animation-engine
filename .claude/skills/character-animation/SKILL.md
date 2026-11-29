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
- Walk: straight line, no walk-then-sit; `qc.foot_sliding` flags translation without a walk cycle.
- Sit -> stand is automatic when an anchored seat ends: lean, planted feet, knee flex, rise, then a short step
  out along the seat's facing and a turn back. Check it in stills from more than one camera; the chair is never
  hidden or pushed behind the character to mask an intersection.
- Lip-sync: mouth on TTS word timestamps only; `qc.lip_sync` checks timing; perceptual lip-sync is NOT_TESTED.
