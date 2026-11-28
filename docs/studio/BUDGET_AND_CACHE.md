# Budget, compute and cache policy

## Budgets (`projects/<id>/project.yaml` → `budget`)

```yaml
budget:
  gpu_remote_minutes: 0        # Colab minutes allowed. 0 = video renders BLOCKED until the user grants them
  gpu_local_minutes: 30        # local Blender stills/contact sheets/compare
  max_repair_attempts: 2       # per defect
  max_full_renders: 1
  render_video_location: colab
  allow_local_video: false     # set true only when the user asks for local video frames
```

- Every costly tool checks the ledger (`studio/ledger.json`) before running and records wall time afterwards. If the
  estimate exceeds what's left, the tool returns `BLOCKED_BUDGET` with the numbers and spends nothing.
- `render.estimate` uses measured throughput (`cache/throughput.json`): G4 ≈ 0.8 s/frame, A100 ≈ 2.3, L4 ≈ 5,
  T4 ≈ 37, plus about 6 min of VM setup. Local stills take about 4–20 s each depending on the set.
- Order of spend: plan (free) → scene build and contact sheet (local, minutes) → QC → targeted repairs and stills →
  short Colab clip of a risky range → final frames. Never jump to final frames.
- **Colab hygiene:** every remote render is followed by `render.cancel`, which stops the VM. Idle VMs burn compute
  units.
- Modes (`mode:` in project.yaml):

  | Mode | Stills | Contact sheet | Final frames |
  |---|---|---|---|
  | draft | 25% / 8 spp | 25% / 8 | 16 spp |
  | preview | 50% / 16 | 50% / 16 | 24 |
  | standard | 100% / 32 | 50% / 16 | 32 |
  | high_quality | 100% / 64 | 50% / 24 | 64 |

## Cache layers (all dependency-proven)

| Layer | Key | Location |
|---|---|---|
| TTS audio + timestamps | Line text + voice + rate/pitch | engine tts cache |
| Character art | Look hash + chars.VERSION | build/chars/cache.json |
| Scene build | Build id: engine source, story, timeline, plan, characters, assets (not git commit) | build/manifest.json. Scene stage skipped when unchanged |
| Validators | Build id (+ frame step) | build/studio_validasi.json |
| **Rendered frames** | **Per-frame scene fingerprint** | build/fingerprints/<build>.json + provenance chunks |

### Frame reuse by fingerprint (`cache.fingerprint`, `cache.reuse_frames`)

`studio/backends/bl_fingerprint.py` runs inside Blender on the built scene.blend.

- **static hash**, over everything that does not vary over time:
  - object set, hierarchy, modifiers and constraints;
  - mesh geometry and UVs;
  - materials and node trees, including links;
  - image file bytes;
  - lights, cameras and world;
  - render, Eevee, colour-management and compositor settings;
  - Blender version.
- **frame hash**: static hash + evaluated state at frame f: every rendered object's world matrix and visibility,
  every animated property's evaluated value (fcurves and drivers), and camera lens/DOF. With motion blur on,
  neighbouring frames are included. Objects that don't render at f and aren't referenced by others (parent,
  modifier, constraint, driver) count only as "not rendered".

A frame from an earlier build is reused only when all of these hold:
1. its fingerprint equals the new frame's fingerprint;
2. its PNG still matches the checksum in its provenance chunk;
3. its render settings (engine, resolution, samples) equal the current mode's.

Matching is by fingerprint, so frames whose timing shifted are found too. Each reused frame gets a new chunk with
`peristiwa: reuse_fingerprint`, naming its source build, frame and chunk, so `qc.provenance` stays truthful.

**Verification (2026-11-28):**
- Two independent builds of the same plan produced identical fingerprints for all 616 frames. This needed the
  stable-seed fix in kit.py and order-independent enum sets.
- Moving one shot's camera changed exactly the frames that render differently: that shot, plus the previous shot's
  tail, where arm presentation keys interpolate across the cut.

**Not covered** (keeps reuse conservative; if any of these change, rebuild without reuse):
- Images referenced only through driver-less runtime Python.
- Different GPU or driver across render sessions. Already accepted by Phase provenance; recorded per chunk.

### Do not
- Re-render the Phase benchmark stories (`stories/*`): their deliveries are final.
- Reuse frames by build label or file presence alone.
- Raise samples or resolution for a final without telling the user the cost (`render.estimate`).
