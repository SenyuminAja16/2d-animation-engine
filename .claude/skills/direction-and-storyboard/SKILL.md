---
name: direction-and-storyboard
description: Turn a script into beats, blocking and a shot list with word-level cue timing for the hybrid_cartoon engine.
---
# Direction & storyboard

Covers: story structure, beat sheet, storyboard, shot list, staging, blocking, pacing, scene continuity

- Shots start on cues: `n2`, `n2:word`, `n2:word.end+0.3`, `end`. Resolve with `timeline.resolve_cue`.
  Words are matched against TTS timestamps; `story.validate` warns on cue words missing from the line text.
- Draft a shot list with `camera.suggest` (heuristic), then edit it: establishing -> medium/OTS for dialogue ->
  closeup on the emotional beat -> ending. 2-4 s per shot for Shorts; a visual change (cut, move, insert) every
  1.5-4 s; no static shot over 5 s; hold the last shot (`hold: 0.6-1.0`). Give each shot an `objective:` (studio
  metadata, not compiled) so reviews and camera choices can be checked against it.
- Blocking: positions are metres [x, y] on the set floor; cameras look toward +y in interiors. Keep two talking
  characters 0.9-1.4 m apart (handovers need reach); put the important prop between them and the camera.
  Use `scene.move` / `scene.place` for edits; `environment.inspect` shows the set layout and bounds.
- 180-degree rule: keep OTS/two-shots on one side of the pair; `qc.continuity` flags line crossings.
- Interaction beats (pick/give/drink) must be visible in a medium or wider shot of the acting character
  (`qc.framing` checks action visibility). Walks must END before an interaction (`until:`); a character still
  walking at a give cue makes the handover unreachable (pilot f390).
- Unsupported beats (hug, run, dance, open door, type on laptop...): see character-animation for compositions and
  fallbacks; restage before building.
