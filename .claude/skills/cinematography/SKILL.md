---
name: cinematography
description: Choose and refine cameras -- framing, lens, moves, coverage -- and compare candidates for one shot without re-rendering the episode.
---
# Cinematography

Covers: cinematography, shot selection, framing, lens choice, camera movement, coverage, composition, camera comparison

Tools: `camera.suggest`, `camera.compose`, `camera.set_lens`, `camera.set_focus`, `camera.dolly`, `camera.track`, `camera.crane`, `camera.pan_tilt`, `camera.reframe`, `camera.inspect`, `camera.preview`, `camera.compare`, `camera.check_occlusion`, `camera.check_continuity`.
- Types: establishing, wide, full, medium, medium_closeup, closeup, extreme_closeup, over_shoulder, insert, low,
  high, tracking, dolly, ending, custom. Moves: push, pull, pan_left/right, rise, crane_up/down, zoom, shake, static.
- The engine solves cameras (occlusion-aware, inside set bounds) and composes per type (occupancy, headroom, eye
  line). Override with angle/distance/height/lens or `camera.reframe` bands.
- `camera.compare --shot N` builds each candidate exactly (temp workspace) and renders one still per candidate:
  look at the sheet, then `--apply <index>`. Cost: one scene build + still per candidate (local, minutes).
- Unsupported: orbit (2D cards reveal flatness), split screen. Directions: front and front-3/4 supported, side via
  the profile drawing, rear-3/4 NOT_SUPPORTED; steep cameras > 35 deg WARN, > 55 deg NOT_SUPPORTED. `qc.multiangle`
  reports which camera angles a scene can survive before you pick them.
- Mobile safe areas (style default `platform: youtube_shorts`; `platform: false` in production.yaml = legacy): the
  master stays 1080x1920; the composition pass keeps faces (pointing hands + target too) inside the centre crop of
  every protected phone ratio and clear of the platform UI -- pan first, then tilt (heads above the action rail),
  wider lens last. mcu / closeup protect the eyes only; `custom` cameras are never reframed (qc.safe_area reports
  them: move the camera yourself). A two-shot with heads near the frame edges needs ~20 % more width on 9:20 fill --
  set `protect_up_to` in platforms/devices.yaml to trade that off deliberately.
- Validate: `qc.framing`, `qc.occlusion`, `qc.camera_clipping`, `qc.continuity`, `qc.safe_area`, `qc.multiangle`.

## Objectives (v1.1)
- Choose the camera from the shot's objective, not by stacking setters: `camera.suggest` proposes per-beat
  objectives from the creative profile (hook: show the claim at once; interaction: both hands + object visible;
  explanation: insert/closeup; payoff: reaction). Use one `camera.compose` with all fields instead of several
  single-field setters.
- Interaction shots favour visibility: two-shot or side angle; no OTS whose foreground head covers the transfer.
- Consider neighbouring shots: avoid two consecutive shots of the same type and subject (unless a push-in), keep
  screen direction across the cut, and check the cut pair on the event sheet (cut:N-M rows).
- Establishing shots: crop empty ceiling/floor (subject >= 40 % of frame height); a wide only if it reads in 2 s.
- Every camera edit on a shot with an open defect counts as a repair attempt (all camera tools, not only repair.*).

## Practical notes (moved_mug validation)
- `insert` on a character aims at the HEAD. Shot subjects are cast members or named props under setting: props; layout props
  (island, sofa) and held props are not. For an object insert use `camera: custom` with `camera_position` (one
  point or [start, end]) + `target` + `lens`, and NO `subject` (the occlusion solver and composition pass then leave
  it alone). Aim it at a static object on its anchor, not at a held prop (held props follow the camera-facing card).
- 3/4 views need a world facing on the character (`facing: <angle>|[x,y]|<name>`) and shot `angle` 20-30
  (front view < 38 degrees between body and camera, 3/4 up to 140, profile 72-108). `facing: camera` is always front.
- Two-shots: `camera: full|medium|ending` + `subject` + `toward` -> camera on the viewer side of the pair, `angle`
  default 40 (smaller = flatter profiles).
- 9:16 frames show a lot of floor/ceiling on full/wide shots; prefer medium coverage or a longer lens for sets.
- `camera.suggest` is line-level and geometry-blind: check its proposals with `camera.preview` before using them.

## Composition rules that made the visual transformation read (verified on rendered stills)
- Subject big: a character fills 30-65% of frame height (1.3-2.5 m from a 20-24 mm lens, camera 0.45-0.8 m high).
- One idea per shot: opening (leading dolly, character walks toward a low camera), object insert (the story object
  sharp and sunlit, 26-32 mm, f/2-2.4, location soft behind), reaction close-up (low three-quarter, the object over the
  shoulder), conclusion (two or three subjects at different depths, never lined up behind each other).
- Check each camera with angles: a prop between camera and subject hides the subject (it happened twice); a walker
  needs `until:` or he walks for the whole episode; a character facing away from the lens shows the back sprite.
- Use `foreground:` for a near-lens plant/hydrant and keep the sun behind or beside the camera for faces.
- Prefer presets over `camera: custom`: with `camera_composition: balanced` (Style 01 default) the solver keeps the
  establishing subject at 20-36 % of frame height, medium/two-shots at 50-70 %, MCU head+chest at 65-85 %, three-quarter
  angles and eye level. `toward: <prop>` makes a two-shot with the object (slightly oblique, the prop stays in frame).
  Hidden characters never drive framing. Legacy bands: `camera_composition: true`.
