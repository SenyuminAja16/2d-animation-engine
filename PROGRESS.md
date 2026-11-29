# PROGRESS: directional turns, multi-angle cameras, mobile safe areas (stopped before the final render)

Branch `studio-visual-overhaul`. Baseline commit **946dbdb** (pushed). Updated 2026-11-29, end of session:
development paused; next session starts from `SESSION_HANDOVER.md`.
- **Character design and proportions: APPROVED by the user. Do not redesign them unless asked.**
- Render gate: Free Coffee Tomorrow PENDING 7/11, motion_check PENDING 6/11 (`output/gate/`). Preflight: cafe FAIL
  (Sam f47, f228), motion_check WARN. Tests 231 OK.
- Review package (public): https://github.com/SenyuminAja16/directional-review-package. User's external review:
  not yet received.
- Free Coffee Tomorrow final render: **NOT STARTED**. 0 Colab minutes, no VM, no full video.
- Details: docs/studio/DIRECTIONS_AND_DEVICES.md. Limits: docs/studio/KNOWN_LIMITATIONS.md (last section).
- Evidence: output/turn_fix/README.md, output/safe_area/, projects/motion_check/output/multiangle/.

## Done
1. **Directional turns** replace the squash/paper turn: yaw 25/50/75 % in-between drawings (front and 3/4
   unchanged), a camera-independent physical heading, a camera-relative drawing ladder (one step per frame, flips
   only on the symmetric front drawing), physical-limb identity across flips, pointing by body side, settle step.
   Gesture fixes: no U-sag, slower pointing with clearance from the target, walk arm swing. The crouched walk is
   NOT fixed (2 attempts, reverted).
2. **Multi-angle**: `qc.multiangle` (13 diagnostic cameras). The physical heading, positions and prop paths are
   identical across cameras. Direction support: front / front-3/4 supported, side partial (profile), rear-3/4
   NOT_SUPPORTED, elevation > 35 deg WARN.
3. **Mobile safe areas**: platforms/devices.yaml (9:16..9:21, fit + fill, protect up to 9:20),
   platforms/youtube_shorts.yaml (3 app variants), safe-band framing in the camera director (pan -> tilt -> lens),
   platform-safe subtitles, `qc.safe_area` + device-preview sheets. Fixed: `subtitles.position: 0.72` truncated to
   0 px (Free Coffee Tomorrow subtitles sat under the platform UI).
4. QC: 10 directional checks; false positives corrected (crossing hands, canvas-keyed feet, rear-3/4 profile);
   regression fixtures from real defective builds; tests/test_directional_turns.py, tests/test_safe_area.py.

## Open (reported, not fixed)
- Orbit through the front axis during a gesture: arm-ease hand jump (2 attempts used).
- Free Coffee Tomorrow preflight FAIL: Sam f47 heel-strike limb_pop, Sam f228 hand jump 6.7 cm (limit 6).
- Free Coffee Tomorrow safe area: Sam's pointing hand under the action rail in the custom shot 3 (f191-223), Priya's
  held cup under the rail on 9:19.5/9:20 fill (f241-266), Sam's face 3-5 % cut at f81 on 9:18-9:20 fill.
- Independent review (qc-reviewer, 6 verdicts, all WARN): turns much better than the squash (no paper card, no
  ghosting); MAJOR: Priya profile -> 3/4 one-frame switch (Free Coffee Tomorrow f226 -> f227, no 3/4-profile
  in-betweens); MAJOR: side views show a profile head on a front torso (pre-existing profile body); MINOR: Omar's
  pocket flips at a front mirror flip, beard step f147 -> f148, seated feet slide, phone framing looks zoomed out.
- Post-rise settle step slide (2 cm production, up to 13 cm from the side); seated turns move the feet.
