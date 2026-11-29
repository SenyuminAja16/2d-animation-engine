# Known limitations (hybrid_cartoon on the Phase 4.2 engine)

Recognise these instead of chasing them with repairs. Each lists the QC signal and the practical mitigation.

## Engine / style (carried from Phase 4.2)

| Limitation | Signal | Mitigation |
|---|---|---|
| Characters are 2D cards. Large camera orbits or strongly oblique angles reveal flatness. | Perceptual | `camera.orbit` is unsupported. Cut between angles. |
| Held props can shift at camera cuts (camera-dependent sprite presentation). | `qc.continuity` prop_jump_at_cut | Accept small jumps or cut to an insert shot. |
| Close handovers can overlap sprites; handover path clearance can be tight ("mepet"). | `qc.collision` handover | Characters 0.9–1.3 m apart; two-shot coverage. |
| Lip-sync is mouth open/close on TTS word timestamps (no phoneme visemes). | `qc.lip_sync` timing; perceptual NOT_TESTED | Keep dialogue shots medium or wider for long lines. |
| Arm IK reaches anchors only; no free reach, custom grips or physics release. | `story.validate` | Use anchors and supported actions. |
| No walk-then-sit; sitting starts on the seat. | `story.validate` | Cut, or start seated. |
| Walk is a straight line with a 4-frame cycle; no run. | `qc.foot_sliding` | `run` falls back to walk + tracking. |
| One body silhouette: no weight or body-shape control; outfits are procedural shapes. | — | Vary silhouettes through hair, tops, height and age. |
| Lip-sync, aesthetics and character appeal cannot be verified automatically. | NOT_TESTED | `qc.review` by a person or AI, with evidence. |

## Found while building the studio pilot (2026-11-28)

| Limitation | Evidence | Mitigation |
|---|---|---|
| **Camera-dependent sprite keys interpolate across cuts.** Editing one shot's camera also changed arm presentation in the last ~75 frames of the previous shot. | Fingerprint experiment: shot 3 camera edit changed 221 frames, 146 in shot 3 and 75 in shot 2. Arm world matrices moved by 2–3 cm. | Real render change: frame reuse correctly re-renders those frames. Engine fix (deferred): key presentation with CONSTANT interpolation at cuts. |
| **Composition corrects vertical bands only.** Lead room on big-headed MCU/closeups can push a face past the side edge. | Pilot shots 6–7 at distance 1.0. No automatic check exists: an attempt to derive one from kamera.json gave false positives, so it was removed. | Look at the contact sheet. `repair.camera --distance +0.25` fixed it. |
| **Reverse OTS defaults to the right shoulder** (`shoulder` = 1). A reverse after an OTS from the other side flips screen direction. | `qc.continuity` 180_line, pilot shots 4→5 | Set `shoulder: left` on the reverse shot. |
| ~~Rim-light blotches on thin limbs~~ **Fixed.** Uninked joint ends of arm layers were treated as silhouette edges and lit as patches. | A/B stills: only disabling rim removed them; shadows and samples had no effect | `bl_utils._rim_nodes` now lights a rim only where an inked edge lies between fill and transparency (sample at half the offset must be ink). |
| ~~Rain streaks huge near the camera~~ **Fixed.** 0.8 m drops passing within 1 m of the lens. | brief_the_umbrella shots 2/5/6 | Rain material fades with camera distance (`atmosfer.RAIN_NEAR` 1.2–2.8 m). |
| Street sets: a camera placed in the road shows a large empty foreground on full/medium shots. | qc.framing composition bands, brief_the_umbrella shots 2 and 6 | Use a higher camera (`height`) or wide/establishing coverage; not resolved in the brief (repair budget used). |
| Regular `table` (meja) registers no pick/put anchors. | — | Use coordinates, or modern `kitchen_island` / `cafe_table` (anchors `<name>.meja[k]`). |
| `kit.PROP_KINDS` (error-message list) omits bufet / tas_sekolah / sandal, which are built. | tests/test_studio.py | Cosmetic. Tests check the real dispatch. |

## Studio layer

- TTS: edge-tts commercial-use terms are not granted (VOICE.md).
- `camera.compare` rebuilds the full scene per candidate, about 1–3 min each locally. Use it on hard shots only.
- QC validators reuse their output for the same build id. Since v1.1 each `qc.report` run is stored immutably
  (qc/<build>/runs/) and the report aggregates the latest result per check, so a partial run keeps earlier evidence.
- ~~Repair attempts counted per tool + target~~ **Fixed in v1.1**: attempts are attributed by edit scope to stable
  defect ids, for every tool, direct ProductionEdit and hand edit (core/policy.py).
- Hand edits of production.yaml cannot be prevented (it is a file on disk). They are detected by hash on the next
  tool call and recorded; one beyond a repair limit becomes a violation that blocks the render gate.
- Defects are opened from the latest QC report plus perceptual reviews read by the gate. A defect never reported
  (e.g. a visual problem nobody reviewed) cannot be counted; event sheets + independent review reduce that gap.
- `qc.interaction` measures what the engine solved: frames where a hand has no IK solve (e.g. a back-view receiver)
  are NOT measured and reported NOT_TESTED, never PASS. It cannot see occlusion; the event sheet review can.
- Blank faces in profile / 3-4 views on low-sample CPU previews: not yet characterised. Confirm on a full-quality
  still of the same frame before treating it as a defect; the pilot's final Colab frames showed faces correctly.
- Build identity: the engine build id hashes the Colab transport code (engine/colab). The studio treats a build as
  current when the only difference is transport code AND that is proven by exact hash reconstruction
  (core/identity.py, proof in studio/identity/<build>.json). The engine id itself is unchanged.
- `creative.check` reads timing from the TTS timeline; before `plan` it estimates at 2.75 words/s (labelled).
- Event sheets reuse rendered frames only when the frame provenance index names the same build; otherwise they
  render low-resolution local stills (gpu_local budget).
- `creative.check` is an advisory heuristic (numbers and shot types only, no image analysis). Its PASS is not
  artistic acceptance; judge composition from the contact sheet / event sheet and an independent reviewer.

## Found in The Moved Mug fresh-session validation (2026-11-28, projects/moved_mug, acceptance FAILED)

| Limitation | Evidence | Mitigation |
|---|---|---|
| **Arm hidden by set geometry in close shots (2.5D).** The arm is drawn on the character card; a counter between the camera and the card hides it while the 3D prop stays visible. | Build P4-d4c924244c shot 3 f189-213: mug lifts with finger fragments only, IK miss 212.9 px, qc-reviewer BLOCKER | Show contact in a medium shot with nothing in front of the card; inserts for the object before/after only. |
| **Anchors behind a character** project up the screen: the reaching arm swings above the head. | Build P4-7e3bd37ec6 shot 2 f174 (anchor 0.49 m behind), IK miss 38.5 px | Anchor beside the actor (0.3-0.6 m lateral, <= 0.3 m behind), hand on that side. |
| **`insert` on a character aims at the head**; layout props and held props cannot be shot subjects. | engine/plan.py camera presets; P4-7e3bd37ec6 shot 3 | `camera: custom` + `camera_position` + `target`, no subject, aimed at a static object. |
| **`facing: camera` gives the front view in every shot.** | P4-7e3bd37ec6 contact sheet (all frontal) | World facing + shot `angle` 20-30 for 3/4 views. |
| **Counter edges cross faces** when a character stands at a counter corner and the camera is low. | P4-d4c924244c f516/636/703/704 (reviewer) | Keep characters >= 0.3 m from counter corners in their close shots; check the still. |
| **Small held props read poorly** (the mug has no handle, noisy texture, colour shifts between shots). | reviewer, shots 1/3/4/9 | Asset work (not production config); stage prop beats in medium/insert with a clean background. |
| Floor speckle / banding of `modern_apartment` is not configurable. | reviewer, every floor shot | Frame tighter (medium), rug/props; engine material work otherwise. |
| `camera.suggest` is geometry-blind (proposed the island-blocked OTS again). | camera.suggest on moved_mug | Verify with `camera.preview` / `camera.compare` before committing. |
| Grade auto-correction lowers requested vignette/contrast to protect blacks (by design). | P4-d4c924244c: vignette 0.45 -> 0.18 on 9/10 shots | Darken mood with lighting (`sky_light`, `fill_light`, practicals), not grade alone. |
| ~~`visible: false` passed validation and crashed the plan~~ **Fixed** (5825277): `story.validate` BLOCKER. | | `visible: [<cue>, end]` |
| ~~Walk without `until` silently lasts to the last frame~~ **Warned** (5825277): `story.validate` MAJOR. Engine behaviour unchanged. | baseline Jo walk f389-752 | Always set `until:` on walks. |
| ~~creative interaction_visibility always PASS~~ **Fixed** (5825277). ~~Held-prop/handover defect ids changed with the shot~~ **Fixed** (5825277): keyed by prop instance. | | |

## Curved characters and pre-render gates (2026-11-29, measured with `qc.geometry` on motion_check)
Updated after the targeted correction (silhouette, motion and QC) the same day. Build P4-04c5db2bec: 0 FAIL,
21 WARN (before: 12 FAIL, 43 WARN on the same rules). Fixed and no longer limitations: front-on walk foot slide
(world-planted feet), walk-start slide, arm swing-out at f235 (canvas arm channels swapped at the mirror flip; the
Director was NOT the cause), one-frame front <-> 3/4 switches (5-frame squash), arm flap during the rise (gestures
pause in body transitions), standing inside the chair footprint (rise glide; `step_clear` now uses the real
footprint), the motion_check f150-152 temporal FAIL (camera parallax; depth reprojection measures 5.3 % PASS).
Remaining:
- ~~Edge-on card turns~~ and ~~turn-squash foot drift~~: replaced by directional drawings (next section). Legacy
  rigs and look `putar: squash` still squash and still carry both limitations.
- **Walk knees:** the stance knee stays bent ~30-45 deg (a slightly crouched walk), and the knee re-flexes ~13 deg
  in one frame at heel strike (`joint_accel` WARN, Sam f30/49/68). The hip height is smoothed for continuity, which
  keeps it lower than a real vaulting gait.
- **Walk arms** hang mostly still in the 3/4 walk; `arm_swing` WARN at the start of Omar's front-on walk.
- **Hip-spacing ramp after a walk** moves the standing feet 1.25 cm in one frame (Sam f78, WARN).
- **Head/torso width** for big curly hair: 1.43 (in range); head share 32 % (WARN against 27-31 %). The hair is not
  shrunk to pass.
- **Remaining frame-to-frame shimmer** on motion_check is Eevee's per-frame anti-aliasing jitter on high-contrast
  edges (window frames, appliance outline, counter edge, chair rails): unchanged by 64 samples, raytracing, fast GI,
  shadow rays or light threshold (static-camera lab, `output/motion_fix/island_static_variants.json`). Measured
  below the WARN line after reprojection. No Eevee setting tested removes it.
- **Depth reprojection** needs the scene (Workbench depth pass, ~1 s/frame). Animated, non-rigid surfaces (cloth,
  water) and characters are not reprojected correctly: characters are excluded by their screen boxes, and animated
  set dressing would read as change. Without a scene it falls back to the tile shift (parallax limit, says so).
- **Sideways review cameras** see 2D cards edge-on; chair clearance from the side/top is judged from the card
  position and contact shadow, not a body silhouette.
- **Front-view seat depth** (feet tucked under a seat): a 2D rig has no depth there, so it is NOT_TESTED.
- **Curve limb contrast** on the darkest set area (motion_check island): rendered L* ~14 vs ~2-4 background
  (old ink ~4.5). Readable but modest; still check an Eevee crop of the darkest area per set.
- **Front-3/4 rise:** the two curved legs run parallel during the rise (knock-kneed read, perceptual, unchanged).
- **Local temporal QC** needs at least 3 consecutive full-resolution frames per shot (`render.still` plus
  `qc.flicker --window`). Without them the gate reports `temporal_windows` NOT_TESTED and blocks. Not measured yet on
  the Free Coffee Tomorrow set (NOT_TESTED). -> Measured 2026-11-29 on f225-227 (Priya's turn): PASS 0.0 %
  (characters excluded by design: the window measures environment shimmer, not the turn).

## Directional turns, multi-angle cameras, mobile safe areas (2026-11-29; docs/studio/DIRECTIONS_AND_DEVICES.md)
- **Rear-3/4 has no drawing (NOT_SUPPORTED):** 112-120 deg shows the profile, >= 120 deg the back sprite; the
  3/4 -> profile and profile -> back switches are one frame (`turn_pop` FAIL under diagnostic cameras, e.g. Omar f149
  az000, f33 orbit). Fallback: keep cameras within ~110 deg of the face during turns, or cut.
- **3/4 <-> profile is a one-frame switch (MAJOR in production, independent review):** Free Coffee Tomorrow shot 4
  opens (cut f224) with Priya at -92 deg (profile); turning toward Sam she switches profile -> 3/4 at f227 (hairline,
  ponytail, torso, near arm change at once). No in-between drawings exist between 3/4 and profile. Fix = yaw drawings
  between 3/4 and profile (engine + drawing work, not done); production workaround = start Priya at 3/4 at the cut
  (facing change before f224) or turn her off-screen. `face_feature_jump` WARNs it (1 -> 2 eyes).
- **Side views: profile head on a front-style torso (MAJOR, independent review of the diagnostic orbit):** the
  profile body (`badan_s`) is the front torso narrowed and shifted (unchanged since before 40af821), so collar,
  button strip, hoodie strings and pocket still face the camera under a profile head (orbit f9, f17, f137, f145,
  f217-233). Rear views (back sprite) and front / 3/4 read correctly; no paper-thin card at any angle. Fix = true
  side-body drawings per top (not done). Until then avoid holding side views; side stays `partial`.
- **Diagnostic orbit preview** hides set pieces on three lines of sight per character (feet, chest, head); smaller
  pieces still overlap at some angles (f25, f41, f73, f249 floating books / plant). Diagnostic only.
- **Asymmetric front details flip at a front mirror flip:** the front drawing is treated as symmetric, but Omar's
  shirt pocket sits on one side, so it jumps sides when a turn crosses the front (f145 -> f146, review). Mirrored
  left-facing drawings show every asymmetric detail on the other side.
- **In-between drawing quality:** Omar's beard changes from a full ring to a wedge between yaw 25 and 50 (f147 ->
  f148), the largest step in his turn; side profiles differ more in style than the in-betweens (review).
- **Back sprite** arms / feet are drawn, not rigged: no pointing, no foot lock, excluded from foot invariance.
- **Steep cameras:** > 35 deg WARN, > 55 deg NOT_SUPPORTED (the vertical card foreshortens).
- **Orbit through the front axis during a gesture (2 repair attempts used, open):** the canvas arm channels step at a
  mirror flip; an arm still easing down after a point act jumps (diagnostic orbit Sam f221: 0.17 / 0.28 m; Free
  Coffee Tomorrow Sam f228: 0.067 m, limit 0.06). Attempt 1 (per-physical-arm curves) failed: the channels use
  per-side angle conventions, so it regressed production (Omar f240 / f258) and was reverted. Attempt 2 (defer the
  invisible front flip for 16 frames after a point act) halves it but cannot stop a flip forced by leaving the
  front drawing. A real fix needs side-agnostic arm angles (engine work).
- **Seated / rising feet depend on the camera:** the drawn foot of a seated card sits on the camera-facing plane,
  so its floor point moves with the camera (up to ~0.4 m between 3/4 diagnostic cameras during Omar's rise). WARN in
  `qc.multiangle`, never PASS.
- **Post-rise settle step** slides the planted foot 2.2 cm at the production camera and 3-13 cm under side cameras
  (Omar f232; pre-existing, now visible). The step does not lift the foot enough. Not repaired in this pass.
- **Heel-strike knee pop** of the crouched walk is a `limb_pop` FAIL in side views (Sam f11/30/49, 3.1-3.4 cm vs
  3.0) and in the Free Coffee Tomorrow walk (Sam f47). The crouched walk itself is unchanged (2 attempts used).
- **Seated turns move the feet:** a seated body turning inside the seat clamp drags the drawn feet with it (Omar
  f146-150, up to 11 cm/frame on the floor). Foot-lock QC covers standing / walking only (`turn_foot_drift`:
  stand): seated foot drift is NOT_TESTED by an automatic check -- judge it in the solid preview.
- **Profile walks:** hands cross each other; `limb_swap` ignores hands closer than 8 cm (cannot be told apart).
- **Safe-area overlays are estimates:** YouTube Shorts zones come in three app variants (default, compact, expanded
  description) and are never assumed identical across devices; QC uses every variant. Hands and held props are
  protected by QC only (the camera director protects faces, pointing hands and their targets on framed shots, not
  held objects); `custom` cameras are never reframed (Free Coffee Tomorrow shot 3: Sam's pointing hand under the
  action rail f191-223, reported). Protecting 9:20 fill costs ~20 % of the width on edge-to-edge two-shots
  (Free Coffee Tomorrow shot 4: lens 24.6 -> 20 mm); `protect_up_to` decides. Subtitle width is estimated from the
  text length (Poppins ~0.56 em/char), not measured from the rendered glyphs.
