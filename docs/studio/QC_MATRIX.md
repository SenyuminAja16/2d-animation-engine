# QC matrix

**Statuses:**
- PASS
- WARN
- FAIL
- NOT_TESTED: the check could not run or needs a human. It is never treated as PASS.
- NOT_APPLICABLE: nothing to check.

Tool execution status is separate: OK, ERROR, NOT_SUPPORTED, BLOCKED_BUDGET or SKIPPED.

**Severity:**
- BLOCKER: cannot deliver.
- MAJOR: fix, or get the user's explicit acceptance.
- MINOR: acceptable; mention it.
- INFO.

**Kind:**
- automatic: a measurement with a threshold.
- heuristic: an indicator that can misfire.
- perceptual: a judgement by a person or AI, recorded with `qc.review` and an evidence path.

| Level | Tool | Checks | Kind | Source | Needs |
|---|---|---|---|---|---|
| 1 config | `story.validate` / `qc.config` | Schema, vocabulary vs style capabilities, references, cue words, unsupported actions plus fallback, sources for factual lines, voice locale, duration estimate, engine dry-run plan | automatic | studio/tools/story.py | production.yaml |
| 2 scene | `qc.collision` | Held prop vs world proxies per frame, handover path clearance, blocking resolutions | automatic | interaksi.json (scene build) | scene |
| 2 | `qc.grip` | Floating objects, grip point in hand, hidden arm, grip orientation (needs step 1), handovers, ownership | automatic | validasi_interaksi.py (Blender) | scene |
| 2 | `qc.seating` | Hips on seat surface (screen-measured) | automatic | validasi_interaksi.py | scene |
| 2 | `qc.body_intersection` | 3D objects crossing a sprite silhouette | automatic/heuristic | validasi_interaksi.py | scene |
| 2 | `qc.contact` | Cup/spoon to mouth, gaze at target, surface contact on pick/put | automatic | validasi_interaksi.py | scene |
| 2 | `qc.blink` | Mouth events per line, blinks in long open-eye holds | automatic | validasi_interaksi.py | scene |
| 2 | `qc.occlusion` | Subject face hidden (ray cast + alpha), face-away in face shots | automatic | validasi_interaksi.py + validasi_kamera.py | scene |
| 2 | `qc.framing` | Composition bands per shot type, action visibility in framing shots | heuristic | validasi_kamera.py | scene |
| 2 | `qc.camera_clipping` | Camera inside a prop's bounds; geometry nearer than the clip distance (start/mid/end of every shot) | automatic | studio/backends/bl_checks.py | scene |
| 2 | `qc.z_fighting` | Coplanar overlapping faces of different meshes | heuristic | cek_sebidang.py | scene |
| 2 | `qc.continuity` | 180° line between a shot's two subjects across cuts; held-prop jumps > 25 cm at cuts | heuristic / automatic | plan.json + interaksi.json | plan (+ scene) |
| 2 | `qc.foot_sliding` | Translation without a walk cycle | heuristic | plan.json | plan |
| 2 | `qc.geometry` (directional additions, 2026-11-29) | sprite_pop, face_feature_jump, view_orientation, view_unsupported (WARN), camera_elevation, limb_swap (separated hands, physical arms), limb_discontinuity, turn_foot_drift, arm_sag, prop_detach | automatic | scripts/dev/preflight_geom.py + engine/qa_rules.py | scene |
| 2 | `qc.safe_area` | Faces / working hands / moving hero props / subtitles vs device crop (9:16..9:21, fit + fill) and platform UI variants; subjects leaving the safe area | automatic (overlay zones are estimates) | engine/safe_area.py + preflight screen points | scene (+ captions) |
| 2 | `qc.multiangle` | 13 diagnostic camera builds: per-camera preflight (WARN), camera invariance of heading / root / props (FAIL) and feet (WARN), unsupported directions / elevations | automatic | studio/tools/qc.py + preflight | plan (cpu_heavy) |
| 3 preview | `render.contact_sheet` + `qc.review` | Readability, faces, staging, light, art direction | perceptual | Reviewer | stills |
| 4 temporal | `qc.frames` | Completeness, readability, duplicated frames | automatic | qa_render.py | frames |
| 4 | `qc.flicker` | Luma 2nd derivative per shot (global + tiles), excluding fades | heuristic | qa_kedip.py | frames/video |
| 4 | `qc.black_crush` | Shadow detail lost by grading (raw vs graded) | automatic | qa_render.py | frames |
| 4 | `qc.highlights` | Clipped highlight fraction | automatic | qa_render.py | frames |
| 4 | `qc.alpha_outline` | Speckle/dither on ink outlines, magenta missing textures | heuristic | qa_render.py | frames |
| 5 delivery | `qc.provenance` | Every frame from the current build, checksums, chunk identity, render settings uniform; current inputs still hash to that build | automatic | engine/provenance.py | frames |
| 5 | `qc.audio` | Video, audio and plan durations agree | automatic | qa_render.py | video |
| 5 | `qc.lip_sync` | Mouth events vs TTS timestamps and audio onsets. **Perceptual lip-sync = NOT_TESTED.** | automatic + perceptual NOT_TESTED | qa_render.py | video |
| 5 | `qc.assets` | External assets present with license + source; font | automatic | asset records | — |
| all | `qc.report` | Runs levels whose inputs exist; JSON + Markdown per build (`studio/qc/report_<build>.*`) with findings per shot and recorded reviews | — | — | — |

**Delivery gate** (styles/hybrid_cartoon/qc/profile.yaml): no BLOCKER; MAJOR fixed or accepted by the user;
MINOR listed. At most 2 repair attempts per defect (`repair.*` counts them in the ledger). After that, report the
defect as unresolved with its evidence.
