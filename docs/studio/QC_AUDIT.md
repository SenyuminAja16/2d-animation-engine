# QC audit: why defects passed QC, and what replaced the gaps (2026-11-29)

Scope: the defects in 9e429a4 (stick limbs) that QC did not catch or only partly caught:
- shimmer and crawl;
- cable-like, angular limbs;
- elbow and knee pops and flips;
- sit-to-stand pops and standing inside the chair;
- walk foot sliding;
- oversized heads.

The audit came first. New tools were added only where no existing tool could be extended. The checks were then
replayed on the historical builds (`tests/fixtures/geometry`, `tests/test_preflight_geometry.py`).

## False-negative sources found

| # | Gap | Effect | Correction |
|---|-----|--------|------------|
| 1 | `qc.flicker` measured only the **global** mean luma per frame. | Local shimmer (curtains, sunlit floor, a small boiling region) averages out to about 0, so it PASSed while visible. | Kept the global check and added a **local, motion-compensated tile metric** (`qa_rules.local_temporal_noise`, `qc.flicker --window a-b`). It works per 64 px tile, aligns ±8 px (ties keep the smallest shift; boundary matches are excluded as unaligned), measures the residual after the tile's mean change, and excludes character boxes. It was calibrated on lab runs: 16.8 % sparkle before the fix, 5.9 % after. |
| 2 | The validators in `qc.report` defaulted to `step = 2`. | One-frame defects (IK branch flips, single-frame pops) on odd frames were never sampled. | Default `step = 1`. A sparser step is reported as partial coverage. |
| 3 | `qc.foot_sliding` read only the **plan** (translation without a walk cycle). | Feet sliding *inside* walk cycles, at walk starts and stops, and during turn squashes were invisible to it. | It now also reads the measured per-frame planted-sole slide (camera-compensated screen px) from `qc.geometry`. |
| 4 | No check of **limb shape**. | Skinned stick limbs bent as two straight segments (a "cable"); hyperflex above 150° was only noted in reviews. | `qc.geometry`: `limb_length`, `hyperflex`, `angular_limb` (cable fraction). |
| 5 | Elbow-branch flips were checked only inside grip windows (`cabang_siku`). | Flips outside grips, and knee flips, were missed. | `qc.geometry`: `joint_flip` and `joint_speed`/`joint_accel` on every limb and every frame (same-view frames only). |
| 6 | Sit-to-stand was covered only by `qc.seating` (hips on the seat while seated). | The f214 drawing→rig pop, standing inside the chair footprint and the f232 knee unwind passed. | `qc.geometry` action-aware checks: `drawing_swap`, `limb_pop`, `pelvis_pop`, `rise_phase`, `rise_support`, `knee_reversal`, `step_clear`, `seat_contact`. |
| 7 | Body vs environment was checked only for held props (`qc.collision`) and the sprite silhouette (`qc.body_intersection`). | No physical body proxy, and nothing between sampled frames. | `qc.geometry`: pelvis, chest and head proxies against the environment BVH (`env_penetration` / `env_contact`) plus a swept `tunnelling` test. |
| 8 | Proportions were never measured. | The slim head (38–41 % of height, about twice the torso width) passed. | `qc.geometry`: `proportions` against the style targets (head 27–31 %, torso 31–35 %, legs 35–39 %, head/torso width 0.9–1.15). |
| 9 | Motion was reviewed only on Eevee stills or a paid video. | Bad motion was found only after rendering. | `render.solid_preview` (Workbench, about 1 s/frame locally) is now a gate item. |
| 10 | The gate did not require motion or temporal evidence. | A render could be authorized with no motion review. | `preflight` (gate.evaluate) now also requires `solid_preview` and `temporal_windows`. Missing evidence is NOT_TESTED, which blocks. |

## Duplicates avoided
- `qc.flicker` was extended rather than replaced: the global check is kept and the local window check is added.
- `qc.foot_sliding` was extended rather than replaced: the plan check is kept and the measured check is added. It
  reads the same `build/studio_preflight.json` cache as `qc.geometry`; Blender runs once per build.
- `qc.seating`, `qc.collision`, `qc.body_intersection` and `qc.grip` are kept: they measure screen-space sprites and
  props, while `qc.geometry` measures the rig and body proxies. Their findings are complementary, not the same
  measurement.

## Replay on historical builds

| Build | Detected (frames) |
|-------|-------------------|
| 9e429a4 stick, slim_check | Sam elbow flip f161, Priya hyperflex 177° f491–495 and flip f492, slim proportions FAIL, cable WARN |
| Pre-curve engine, motion_check | drawing→rig swap f214, walk sprite pops every 6 frames, step clear f232–265, seat contact FAIL |
| First curve build | knee unwind 26.9°/frame at f232, arm swing-out 37.5°/frame f235–236 |
| Curve, known-good window | no FAIL; limb shape, flips and foot slide PASS |
| Synthetic | thigh scissor walk and a single-frame elbow flip are both detected |

## Still not automatic (NOT_TESTED, never PASS)
- Front-view depth of feet tucked under a seat: a 2D rig has no depth there.
- Lip-sync and aesthetics: perceptual.
- Occlusion order of a card against 3D geometry while standing in a chair footprint: measured only as
  `env_contact` / `step_clear`. The visual read needs the solid preview and a review.

## Known limit of the local temporal metric (measured 2026-11-29)
A 64 px tile that holds several depths during a dolly, for example a window grid with the backdrop behind it and a
plant in front, can't be cancelled by one shift. Sub-pixel alignment doesn't help (measured). The parallax then
counts as sparkle.
- On motion_check f150–152 the tool reports FAIL at 11.6 %.
- A frozen-camera raw triple measures 3.8 %: real sampling noise along the kitchen-island row, near the WARN line
  after grading.
- The moving raw triple measures 6.5 %.
- Evidence: `output/curved/evidence/temporal_diagnosis.json`.
- The FAIL stands. It is never re-labelled PASS, and a calmer window is never chosen to pass the gate.

## False negatives found by the independent review after this pass (2026-11-29)
- **One-frame front ↔ 3/4 switches** (motion_check f147 and f233). `joint_speed` and `limb_pop` compare only
  same-view frames, so the switch frame itself was never tested.
  - **Fixed:** the new `turn_pop` check fires on a mirror sign flip at ≥ 0.5 width. It FAILs when the pose jumps
    as well.
  - It does not fire on the 9e429a4 cafe or slim_check builds.
  - Covered by the regression test `test_one_frame_turn_pop`.
- **Standing inside the chair footprint** (f233–245). `step_clear` PASSed. **Not fixed in this pass** (limit
  reached); the solid preview and the reviewer caught it.
- **Lesson:** every exclusion in a rule ("same view only", "turn squash excluded") needs its own check for the
  excluded case. Otherwise the exclusion itself becomes a false negative.

## Targeted correction (2026-11-29): false negatives and false positives fixed
| Gap | Effect | Correction | Regression |
|-----|--------|------------|------------|
| `step_clear` used the root-to-seat-centre distance and skipped walk frames | Omar standing among the chair parts f233-245 PASSed | Seat footprint = convex hull of every part of the seat (evaluated geometry, `preflight_geom.py`); each STANDING foot's floor point along the camera ray is tested every frame and at the midpoint between frames, from the end of the rise through the step-out (walk frames included). Inside = FAIL, < 5 cm = `seat_clearance` WARN; the seated span is intended contact. | `curve_standing_in_chair` fixture: FAIL f232-247, -22 cm |
| Foot sliding measured in screen px | camera moves could read as slides; depth changed the px scale | World foot lock: the drawn sole's floor point along the camera ray must stay put while planted (`foot_sliding`, primary). The engine declares stance per frame (`walk_feet` on the root); screen px kept as `foot_sliding_screen` (heuristic). | synthetic planted/slide/swing cases |
| No check that a drawn stance foot is where the engine planted it | IK reach clamps hid slides | `foot_mismatch` (drawn floor point vs declared plant point, WARN 3 cm / FAIL 6 cm) | build replay |
| `limb_pop` box test on walking rig legs | false FAILs every step: the two-leg box edge changes owner and a swing foot legitimately moves 2-3x body speed | curve walk legs: per-joint velocity spike (fast AND not shared by the neighbouring frames); box test kept for sprite / drawn legs (sprite walk pops still FAIL) | `old_engine_sitstand` still >= 4 FAILs |
| Temporal tile shift could not cancel multi-depth parallax | camera motion counted as flicker (motion_check f150-152 FAIL 12.0 %) | Depth-aware reprojection through a Workbench depth pass, occlusion mask, per-pixel sub-pixel error bound; same limits | synthetic two-plane dolly: shift FAIL 40 % (false positive) vs depth PASS 0 %; injected noise FAIL in both. Real window: frozen camera 3.8 %, depth 3.9 %, shift 6.5 % (raw); injected sigma 6 noise 30.2 % vs 32.6 % FAIL |

| `turn_pop` only flagged one-frame switches at full width | the 5-frame squash through a 0.4-wide card (a visible paper flip, Omar f146-147 / f232-233) PASSed; found by the independent review | `turn_edge_on`: narrowest card width within +-4 frames of every mirror sign flip; WARN < 0.7, FAIL < 0.5 (heuristic) | `curve_edge_on_turn` fixture: FAIL f147, f233 |

Calibration note: the earlier lab runs (dithered curtain, old filter) came from a scene that has since been rebuilt,
so no matching depth exists for them; their tile-shift calibration stands, and depth mode was calibrated by noise
injection on the current motion_check window (`output/motion_fix/temporal_depth_calibration.json`).
