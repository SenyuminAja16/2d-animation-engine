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
