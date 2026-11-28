# Baseline inventory (Phase 4.2 → studio)

**Baseline checkpoint:** commit `55d5932` ("Phase 4.2 final source") on `main`. Studio work is on branch
`studio-foundation`, uncommitted until the user asks. `make.py` and every Phase 4.2 capability stay intact, and the
89 legacy tests pass on the studio branch.

Classification:

| Class | Meaning |
|---|---|
| REUSE_DIRECTLY | Called as-is |
| WRAP_WITH_TOOL | Exposed through a registered tool with a JSON result |
| EXTEND | Generic additions in place |
| REFACTOR_IF_NEEDED | Kept; refactor only when a tool needs it |
| DEFER | Planned |
| UNSUPPORTED | Not possible with this backend |

| Capability | Where | Class | Studio access |
|---|---|---|---|
| Pipeline CLI (8 steps, Colab, clips, stills) | make.py | WRAP_WITH_TOOL | backends/legacy.py → pipeline.run/resume, render.* |
| Story schema, cues (`n2:word.end+0.3`), ms timeline | engine/common.py | REUSE_DIRECTLY | production.yaml compiles to it; timeline.* |
| TTS + word timestamps (edge-tts) | engine/tts.py | WRAP_WITH_TOOL | audio.generate, voice stage |
| Procedural characters (PIL, 4 views, layered rig) | engine/chars.py, rig2d.py | EXTEND | Hair curly/ponytail/bob, tops hoodie/blazer/sweater/scrubs, tie, beard, EN skins/colours; character.* |
| Blender rig, IK, props, handovers | engine/bl_rig.py, bl_interact.py, grip.py | REUSE_DIRECTLY | motion.apply, interaction.* (via plan) |
| Planner: actions, cameras, moves, blocking | engine/plan.py, actions.py, schedule.py | REUSE_DIRECTLY | Compiler vocab tables; camera.* edit shots |
| Performance layer (eyes, brows, head) | engine/performance.py | REUSE_DIRECTLY | Automatic |
| Camera solver + composition bands | engine/bl_camsolve.py | REUSE_DIRECTLY | camera.inspect, camera.reframe |
| Sets: jalan_kota, gang_kampung, desa_sawah, pasar, dalam_rumah | engine/sets/*.py | REUSE_DIRECTLY | Regional pack (Indonesia) |
| Prop kit (≈45 kinds), anchors, seats | engine/sets/kit.py, kit_anchors.py, seats.py | EXTEND | +11 modern props (modern_props.py); stable seeds |
| New modern environments | engine/sets/modern_apartment.py, city_street.py | EXTEND (new) | environment.* |
| Atmosphere/lighting presets | engine/sets/atmosfer.py | WRAP_WITH_TOOL | lighting.* (bpy-free via core/lighting.py) |
| Grading (auto + manual) | engine/grade.py | WRAP_WITH_TOOL | grade.inspect/apply |
| Audio mix (synth music/ambience/SFX) | engine/audio.py | WRAP_WITH_TOOL | audio.mix/inspect |
| Subtitles (ASS word highlight) | engine/captions.py | WRAP_WITH_TOOL | subtitle.generate |
| Build ID + manifest | engine/manifest.py | EXTEND | git_commit recorded, not hashed |
| Frame provenance (chunks, checksums) | engine/provenance.py | WRAP_WITH_TOOL | qc.provenance; reuse chunks from cache.reuse_frames |
| Colab remote render | engine/colab/ | REUSE_DIRECTLY | render.* (budget-gated), render.cancel |
| QA rules (flicker, crush, clipping, alpha) | engine/qa_rules.py, scripts/dev/qa_render.py, qa_kedip.py | WRAP_WITH_TOOL | qc.frames/flicker/black_crush/highlights/alpha_outline/audio/lip_sync |
| Interaction validator (Blender) | scripts/dev/validasi_interaksi.py | WRAP_WITH_TOOL | qc.grip/seating/body_intersection/contact/blink/occlusion |
| Camera validator | scripts/dev/validasi_kamera.py | WRAP_WITH_TOOL | qc.framing, qc.occlusion |
| Z-fighting scan | scripts/dev/cek_sebidang.py | WRAP_WITH_TOOL | qc.z_fighting |
| External assets (Poly Haven, licenses) | scripts/aset_eksternal.py, assets/external | WRAP_WITH_TOOL | asset.import/search/register, qc.assets |
| Phase packaging/diagnostic scripts | scripts/dev/paket_*, banding_*, klip_diagnostik | REFACTOR_IF_NEEDED | Not exposed (benchmark-specific) |
| Benchmark stories | stories/* | REUSE_DIRECTLY (read-only) | Legacy projects by path; never re-rendered |
| Stickman style | — | DEFER | styles/stickman reserved (NOT_SUPPORTED) |
| Cycles, crowds, physics, phoneme lip-sync, image-to-character | — | UNSUPPORTED | Catalog placeholders with reasons |

## Engine changes made by the studio work (generic, verified)

- `chars.py`: modern tops, hood, tie, beard, curly/ponytail/bob hair, and `kind="skin"` colour resolution.
  VERSION is unchanged because legacy looks render pixel-identical: 9 benchmark characters were checked layer by
  layer before and after.
- `palette.py`: English colour/skin names (additive).
- `bl_utils._rim_nodes`: rim only on inked silhouette edges (fixes patches on arm joint ends). Changes the look of every character slightly: rim no longer appears on uninked joint ends.
- `sets/atmosfer.py`: rain drops fade within 1.2–2.8 m of the camera.
- `chars.py` VERSION 21: `bob` hair uses the side part instead of full bangs. No legacy story uses bob, so their layers are unchanged; the bump only forces regeneration.
- `sets/kit.py`: modern prop dispatch. Prop decoration was seeded with Python's per-process randomized `hash()`;
  it now uses a stable crc32, so identical inputs give identical scenes (a reproducibility bug).
- `seats.py`, `locations.py`, `audio.py`: modern_sofa seats, two locations, no crickets downtown.
- `manifest.py`: build ID ignores git_commit. Stored Phase build IDs still reproduce.
- New: `sets/modern_props.py`, `sets/modern_apartment.py`, `sets/city_street.py`.

These change `source_hash`, so earlier Phase builds report "inputs changed" (`project.status`, `qc.provenance`).
Their delivered videos are unaffected and are not re-rendered.
