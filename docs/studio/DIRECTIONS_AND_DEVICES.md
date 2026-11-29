# Directional turns, multi-angle cameras and mobile safe areas (2026-11-29)

Three linked changes on branch `studio-visual-overhaul` (after 40af821). All are engine-generic and deterministic;
legacy stories keep their behaviour (no yaw drawings -> squash turn; no `platform` -> classic framing).

## 1. Directional turns (camera-aware 2.5D)
- **Drawings** (`engine/rig2d.py`, `engine/chars.py`): every rig adds yaw 25 / 50 / 75 % in-between drawings between
  front and 3/4 for body, head, hair, ears, beard, hat, face, eyes, brows and mouths (`_y25/_y50/_y75`; 75 extra
  layers). Front and 3/4 stay pixel-identical. `rig.json` carries `yaw_steps` and `turn_metrics` (body / head boxes
  and eye boxes per drawing) for QC.
- **Physical orientation** (`engine/bl_rig.py` `headings`): per-frame heading from facing targets (seat turn clamp),
  facing none = toward the production audience point (`plan.audience`, else the first camera position), jumps >= 6
  deg eased at 10 deg/frame. Independent of the camera.
- **Representation** (`views_directional`): signed angle to the camera -> ladder front / y25 / y50 / y75 / 3/4
  (centres 0 / 11 / 22 / 33 / 45 deg, 3 deg hysteresis), one step per frame, profile 72-108 deg, back >= 120 deg.
  Mirror flips happen only on the symmetric front drawing (and are deferred while a pointing arm still moves).
  `orient` per frame -> heading, relative angle, class (front, front_3q, side, rear_3q, back), drawing.
- **Physical limbs:** arm variant poses, walk phases and plants follow physical sides across a flip; pointing picks
  the arm on the target's side of the body; flip-frame arm keys are never deduplicated; settle step after walks.
- **Gestures:** pointing elbow above the shoulder-hand line (`_ik(up=True)`), hand stops 12 cm short of the target,
  re-aims < 6 deg do not shorten a move, walk arm swing 22 deg (+9 deg depth) on every rigged walk.

| direction | status |
|---|---|
| front, front-3/4 L/R | supported (5 drawings) |
| side L/R | partial: profile drawing, one-frame 3/4 -> profile switch |
| rear-3/4 L/R | NOT_SUPPORTED: profile to 120 deg, then the back sprite |
| back | supported (sprite, arms / feet not rigged) |
| elevation | <= 35 deg supported, 35-55 WARN, > 55 NOT_SUPPORTED |

## 2. Multi-angle preflight (`qc.multiangle`)
Rebuilds the project's plan under 13 diagnostic cameras tracking the cast (eye-level azimuths 0..315 every 45 deg,
high 40, low -10, a full orbit, a dolly-in, an over-the-shoulder), with the production audience point, and runs the
zero-render preflight on each (`output/multiangle/report.md`, `runs/*.json.gz`, optional `--preview orbit` solid
frames). It checks camera invariance (heading, root, prop paths: FAIL if they change; standing-foot floor points:
WARN, 2.5D) and lists every unsupported direction / elevation. Per-camera defects are WARN (diagnostic cameras are
hypothetical) with the FAIL checks named.

## 3. Mobile adaptive composition (`platforms/`, `engine/safe_area.py`, `qc.safe_area`)
- **Master:** 1080x1920 always. Devices (`platforms/devices.yaml`): 9:16, 9:18, 9:19.5, 9:20, 9:21; modes fit
  (letterbox) and fill (centre crop). `protect_up_to: "9:20"`: critical subjects must survive these; 9:21 is
  evaluated and reported.
- **Platform profile** (`platforms/youtube_shorts.yaml`): top navigation, right action rail, bottom info, progress
  bar, in screen fractions, three app variants (default, compact, expanded description). Add a platform by adding a
  file; the style default is `platform: youtube_shorts` (production.yaml `platform: false` = legacy framing).
- **Camera director** (`bl_camsolve.frame_shots`): the group's heads (and, on framed shots, a pointing hand and its
  target) must fit the safe band: centre crop of the tallest protected phone, left of the action rail at the heads'
  height, below the top navigation. Order: pan, tilt the heads above the rail (within the shot's head band), then a
  wider lens. mcu / closeup protect the eyes only; `custom` cameras are never reframed.
- **Subtitles** (`captions.py`): margins from the platform-safe band (above every bottom zone, left of the rail, inside
  the 9:21 crop). `position <= 1` is a fraction of the height (it used to truncate to 0 px).
- **QC** (`qc.safe_area`, from the preflight's screen-space points, no render): device_crop, overlay_occlusion,
  subtitle_clip, subtitle_overlay, safe_exit; `--images` writes `output/safe_area/device_preview.png` from existing
  stills / solid frames.

## Evidence
`output/turn_fix/` (README.md): directional sprite sheet, matched before/after turns, solid frames,
Free Coffee Tomorrow flicker window, regression sources. `output/safe_area/` (cafe_before, cafe_after, motion_check).
`projects/motion_check/output/multiangle/` (report, runs, orbit solid frames).
