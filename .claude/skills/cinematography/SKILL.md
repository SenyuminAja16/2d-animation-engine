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
- Unsupported: orbit (2D cards reveal flatness), split screen.
- Validate: `qc.framing`, `qc.occlusion`, `qc.camera_clipping`, `qc.continuity`.
