# SESSION HANDOVER (end of 2026-11-29)

Read this first, then `PROGRESS.md`. Details live in `docs/studio/DIRECTIONS_AND_DEVICES.md` and
`docs/studio/KNOWN_LIMITATIONS.md` (last section). Rules: `CLAUDE.md` (synchronization policy is permanent and unchanged).

## Baseline
- Branch `studio-visual-overhaul`. **Recoverable baseline: `946dbdb`** ("Checkpoint: directional turns, multi-angle
  preflight, mobile safe areas"), pushed to https://github.com/SenyuminAja16/2d-animation-engine/commit/946dbdb.
  Previous checkpoint: 40af821. The handover / PROGRESS documentation commit sits on top of 946dbdb (docs only).
- Working tree: clean except files that must NEVER be committed: `image.png`, `image copy.png`,
  `image copy 2.png`, `projects/motion_check/`, `projects/slim_check/`, `assets/external/polyhaven/*`.
- Projects: `visual_story_cafe` ("Free Coffee Tomorrow", the production) and `motion_check` (test project,
  uncommitted). Current builds: cafe `P4-0fd3a9b4db`, motion_check `P4-8ac1299301`.

## Approved by the user
- **Character design and proportions are APPROVED. Do not redesign characters, change proportions, faces,
  wardrobe or the curved-limb style unless the user asks.** New drawings (for example true side bodies or
  3/4 -> profile in-betweens) must be derived from the approved design and keep its proportions.
- Nothing else in this pass is approved yet. Final render: NOT approved, NOT started.

## Completed (awaiting user approval)
1. Directional turns: yaw 25/50/75 in-between drawings, camera-independent physical heading, camera-relative
   drawing ladder (one step per frame, flips on the front drawing), physical limbs across flips, pointing by body
   side; legacy squash only for old rigs / `putar: squash`.
2. Gesture fixes: no U-sag, pointing clearance from plants, walk arm swing, slower pointing.
3. Multi-angle: `qc.multiangle` (13 diagnostic cameras); heading / root / prop invariance 0.0 across cameras.
4. Mobile safe areas: `platforms/` (9:16..9:21 fit + fill, YouTube Shorts 3 variants), safe-band camera director,
   platform-safe subtitles (fixed `position: 0.72` -> 0 px bug), `qc.safe_area` + device previews.
5. Last change before stopping (in 946dbdb, NOT yet verified visually): leaving the profile re-enters the drawing
   ladder at 3/4 (`engine/bl_rig.py views_directional`). Priya f227 still shows `face_feature_jump` WARN.

## Unresolved defects (priority order)
| # | defect | severity | where | status |
|---|---|---|---|---|
| 1 | Side views: profile head on a narrowed FRONT torso (collar / pocket face camera) | MAJOR (review) | orbit f9, f17, f137, f145, f217-233; `rig2d.py` `badan_s` | not fixed; needs side-body drawings from the approved design |
| 2 | Priya profile -> 3/4 one-frame switch | MAJOR (review) | cafe shot 4, f226 -> f227 | no 3/4-profile in-betweens; workaround: start Priya at 3/4 at the f224 cut via production.yaml |
| 3 | Cafe preflight FAIL: Sam heel-strike `limb_pop` f47 (0.041), Sam `limb_discontinuity` f228 (0.067, limit 0.06) | FAIL | cafe | not fixed |
| 4 | Cafe safe area 25 FAIL groups: Sam pointing hand under right rail in CUSTOM shot 3 (f191-223), Priya cup under rail 9:19.5/9:20 fill (f241-266), Sam face cut 3-5 % f81 | FAIL | cafe | shot 3 camera is the user's custom camera (user decision) |
| 5 | Orbit-gesture hand jump (Sam f221, 0.17 / 0.28 m) | WARN | diagnostic orbit | 2 attempts used -> report only |
| 6 | Crouched walk / heel pop | WARN | walk | 2 attempts used -> report only |
| 7 | Post-rise step slide (2 cm production, up to 13 cm side); seated turns move feet | WARN | Omar | open |
| 8 | Omar pocket flips at front mirror flip; beard step f147 -> f148; side profiles differ in style | MINOR | motion_check | open |
| 9 | Phone framing looks zoomed out (shot 4 lens 24.6 -> 20 mm to protect 9:20 fill) | MINOR | cafe | trade-off via `protect_up_to` in platforms/devices.yaml |
| 10 | Rear-3/4 not supported (profile/back switch); elevation > 35 deg WARN | NOT_SUPPORTED | capabilities.yaml | documented |

## QC and production gate status (no failures hidden)
- `preflight.run` (render gate): cafe **PENDING 7/11**, motion_check **PENDING 6/11**
  (reports: `output/gate/preflight_*.json`). Missing for the current cafe build: QC levels 1,2 report, contact
  sheet, solid preview, temporal windows for shots 1-3 (shot 4 f225-227 measured: flicker PASS 0.0 %).
  motion_check additionally has the orbit side-view MAJOR open.
- The Priya MAJOR is recorded on the OLD cafe build `P4-45651d5342`; it was not re-reviewed on `P4-0fd3a9b4db`,
  so the gate does not list it. It is still open (treat as open).
- Geometric preflight: cafe FAIL (defect 3), motion_check WARN. Multi-angle: 0 invariance FAIL; per-camera
  findings WARN (diagnostic). Tests: 231 OK (`.venv/bin/python -m unittest discover -s tests`; pytest not installed).

## Review findings
- Independent reviewer (agent qc-reviewer), 6 verdicts, all WARN: turns WARN MINOR (much better, no paper card,
  no ghosting); sprites WARN MINOR; Priya turn WARN MAJOR; device safe area WARN MINOR; orbit v1 WARN MINOR (walls
  blocked camera; fixed by hiding occluders); orbit v2 WARN MAJOR (side torso). Files:
  `projects/motion_check/studio/qc/P4-8294bb4fa9/reviews.json`, `.../P4-8ac1299301/reviews.json`,
  `projects/visual_story_cafe/studio/qc/P4-45651d5342/reviews.json`.
- **External (user) review: package delivered, findings NOT yet received.** Ask for them first tomorrow and rank
  them above the list above if they conflict.

## Evidence and links
- Review package (public): https://github.com/SenyuminAja16/directional-review-package (README, MANIFEST.md,
  MANIFEST.json with sha256). Local copy: `output/review_bundle/` (its own git repo).
- Local evidence: `output/turn_fix/README.md`, `output/multiangle/`, `output/safe_area/`, `output/gate/`.
- Stale evidence: `projects/motion_check/output/solid/motion_check_solid_1-265.mp4` (before 40af821); still
  frames in `projects/visual_story_cafe/output/still/` other than f225-227 are from older engines.

## Resource consumption and budgets (as of 2026-11-29 end)
- This pass: ~60 min local tool time since 40af821 + 8 min test suite; 3 full-res stills; 0 video frames; 0 Colab.
- `visual_story_cafe`: GPU local 47.2 / 60 min (12.8 left); Colab 0 / 31 min; full renders 0 / 1; CPU heavy 133 min.
- `motion_check`: GPU local 6.3 / 30 min; Colab 0 / 0; full renders 0 / 1; CPU heavy 40 min.
- No budget was increased. No VM running.

## Exact next steps (tomorrow)
1. Ask the user for their external review findings; do not change anything before reading them.
2. Get decisions on the two MAJORs: (a) side-body drawings derived from the approved design (engine + rig2d work)
   or accept side view as partial and avoid side shots; (b) Priya: production workaround (start at 3/4 at the
   f224 cut, via `production.yaml`) or 3/4 -> profile in-between drawings.
3. Fix cafe FAILs (defect 3), max 2 attempts each; `qc.geometry` first (zero render).
4. Shot 3 custom camera vs right rail: ask the user (adjust the camera or accept with `policy.accept_finding`).
5. One rebuild, then fill the gate cheaply: `python -m studio qc visual_story_cafe --levels 1,2`,
   `render.contact_sheet`, `render.solid_preview`, `render.still` 3 consecutive frames + `qc.flicker --window`
   for shots 1-3 (watch the 12.8 min local GPU budget), qc-reviewer on the current build (Priya window again).
6. Sync per CLAUDE.md, tests, checkpoint commit, then ask approval for the Colab final render
   (always `render.cancel` afterwards). edge-tts has no commercial-use terms: say so before any commercial delivery.
