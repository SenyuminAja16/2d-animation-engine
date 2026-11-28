# Pilot report: "The Spare Cup" (projects/pilot_spare_cup)

Original English short (en-US), 21.4 s, 8 shots, 642 frames, 9:16 1080×1920 at 30 fps.

- **Setting:** `modern_apartment` (layout living_kitchen), morning.
- **Cast:** Sam (preset urban_creative: deep skin, curly hair, mustard hoodie) and Priya (young_professional:
  ponytail, glasses, sage sweater).
- **Beats:** pick (cup from the kitchen island anchor), walk, give (handover), drink, talk ×3, smile.
- **Voices:** narrator en-US-AndrewNeural, Brian (Sam), Emma (Priya).

## What ran

| Step | Result |
|---|---|
| `story.validate` | Fixed 2 schema gaps it exposed (`id`/`options` keys, colour `sage`); then 0 blockers |
| `plan` | OK. The TTS gave a 21.4 s timeline; also fixed `facing: camera` translation |
| `preview` (scene + contact sheet, local) | OK, build P4-1551dfe22a |
| `qc` levels 1–2 | FAIL: cup through island (3 frames, MAJOR) and 180° line crossed between shots 4 and 5 (MAJOR). Contact-sheet review: face cut at the frame edge in shots 6–7 (MAJOR, perceptual) |
| Repair round 1 | Pick anchor moved to the near island point; shot 5 angle flipped; shots 6–7 distance ×1.25 |
| Repair round 2 | Shot 5 changed to a reverse OTS; Sam moved 10 cm toward the island. The collision got worse (2 frames), so **rolled back** |
| Round 3 (user-approved) | Shot 5 `shoulder: left` → build P4-cb78050260: QC 1 MAJOR (the accepted invisible cup overlap) + 2 MINOR |
| Engine fix (rim) | Rebuilt as P4-48fc762d87: same automatic QC, sleeves clean |

## Final QC (studio/qc/report_P4-48fc762d87.md, current build)

| Finding | Status | Resolution |
|---|---|---|
| Face cut in shots 6–7 | **Fixed** (perceptual PASS) | Camera distance ×1.25 |
| Cup/island intersection | MAJOR (automatic): 2.7 cm on 1 frame (f170) | Still rendered: the overlap is hidden behind Sam's head and not visible. Accepted after 2 attempts |
| 180° line, shots 4→5 | **Fixed** with a 3rd attempt approved by the user: `shoulder: left` on shot 5 (build P4-cb78050260). qc.continuity PASS | Sam stays screen-left in 4 and 5 |
| Light blotches on sleeves | **Fixed** (perceptual PASS, build P4-48fc762d87) | Not the sun: A/B stills proved the rim-light shader lit the uninked joint ends of arm layers. Engine fix: rim only on inked silhouette edges |
| Grip layering (3/184 samples), composition bands (shots 1, 8) | MINOR | Accepted |
| Lip-sync perceptual | NOT_TESTED | Needs a video review |

## Final render: done (2026-11-28, Colab L4, user-approved budget 60 min)

- **Deliverable:** `projects/pilot_spare_cup/output/pilot_spare_cup.mp4`: H.264 1080×1920, 30 fps, 21.4 s, AAC.
  Final build P4-ac73423d85. QC report: `studio/qc/report_P4-ac73423d85.md`.
- **Render:**
  - G4 was unavailable, so it ran on L4: 642 frames at 2.3 s/frame average, about 25 min.
  - Cost: about 1.2 compute units (balance 80.31 → 79.53; rate 2.33 CU/h).
  - VM stopped right after with `render.cancel` (0 active assignments, so no orphan VM).
- **Hiccup 1, chunk 1 exec hang:**
  - The `colab exec` client waits only 10 s for the kernel websocket. The Colab proxy handshake took 31 s, and
    the client hung.
  - In colab.log, 52 of 60 slow handshakes (> 10 s) hung.
  - The automatic retry recovered. Fixed afterwards in `engine/colab/remote.py`:
    - `REQUEST_TIMEOUT=60` for the CLI;
    - the job start is idempotent (no duplicate Blender while the same job runs), with a 60 s limit and 2 retries.
- **Hiccup 2, provenance BLOCKER (config hash):**
  - Cause: the story.compile fix (no timestamp in the header) rewrote story.yaml once after the scene build.
  - The bodies were byte-identical, proven by reconstructing the old header: SHA-256 equal to the recorded
    story_hash.
  - Resolved without re-rendering: rebuilt the scene, then `cache.reuse_frames` proved 642/642 frames identical
    by fingerprint and re-recorded them under the new build. Provenance PASS.
- **Final QC:**
  - 0 BLOCKER.
  - 1 MAJOR: the accepted, invisible cup overlap at f170.
  - MINOR: composition bands in shots 1 and 8, grip layering, slight black crush in shot 7.
  - Lip-sync perceptual: NOT_TESTED.
  - Reviewer stills from the final MP4: PASS.
- **Note:** the remote.py fix changes the engine source hash, so `project.status` now reports the pilot build as
  "inputs changed". The delivered MP4 is still consistent with its own build. If a fresh build is ever needed,
  fingerprint reuse re-records the frames in about a minute without rendering.

**Resources used:** about 2.0 min local GPU (stills, contact sheets), 1.8 min heavy CPU (4 scene builds, Blender
validators), 1.6 min light CPU (fingerprints), 0 remote GPU.

## Second brief: "The Umbrella" (projects/brief_the_umbrella), previewed only, not rendered

- **Setting:** `city_street`, night, rain.
- **Cast:** Maya (office_blazer preset) and Leo (barista).
- **As requested** (`production.unsupported_request.yaml`): `story.validate` returned 2 BLOCKERs, *umbrella* and
  *hug*, each with the style's fallback.
- **Fallbacks applied** (`production.yaml`): shelter beside the bus stop, Leo waves Maya over; side-by-side smiles
  instead of the hug. The cast was moved out of the bus-stop footprint, because layout props are skipped within
  0.9 m of characters.
- **Result:** `plan` OK, 19.3 s, 6 shots, 581 frames. Building it exposed `shoulder: left` failing in the engine
  plan; fixed in the compiler (left/right → -1/1).
- Preview done locally, with stills only and no video. Current build P4-b398d0ee63, contact sheet
  `projects/brief_the_umbrella/output/brief_the_umbrella_cek.png`.
  - **Works:** the set reads as a downtown street at night, with lit shopfronts and English signs (FLOWERS,
    BAKERY), a bus shelter, a wet road and LED lamps.
  - **Fixed after the first preview:**
    - Huge rain streaks near the camera (engine: rain fades near the lens).
    - Scene too dark (`sky_light: 1.4`, `rain_density: 0.7`).
    - Maya's bob read like a helmet (engine: side-parted bob).
    - Leo cut at the edge in shot 2 (`camera.compare` → `full`).
  - **Open (repair budget used):** shots 2 and 6 put the subject high with an empty road below (qc.framing FAIL,
    MAJOR). Next try: a higher camera or wider coverage.
