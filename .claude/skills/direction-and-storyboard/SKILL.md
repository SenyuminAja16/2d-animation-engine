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

## Capability-aware storyboard (do this before committing shots)
1. Inspect what the style can actually show: `style.inspect` (actions + status, cameras, objects, props),
   `environment.inspect <location>` (layout, anchors, bounds), docs/studio/KNOWN_LIMITATIONS.md.
2. Beat table, one row per beat: what the viewer must SEE for the story to work (the visually critical action),
   characters, props/assets, environment, coverage (shot types), and a risk rating:
   supported | partial (pick/put/give/drink/eat/sit/cook) | high-risk (contact across geometry, close handovers,
   anything at a prop's exact position in a close shot, crowds, walk-and-talk) | unsupported (-> fallback).
3. For every partial/high-risk/unsupported beat choose the practical visual that keeps the SAME meaning:
   - object-focused insert of the object before and after (on the counter / now in her hand)
   - reaction shot carrying the beat (face + sound) while the action happens off-frame
   - cutaway or environmental storytelling (the door, the window, the clock, the empty spot on the table)
   - implied action across a cut (before -> after coverage), a motivated reveal (sound -> look -> reveal)
   - visual demonstration / clear cause -> effect in two shots for explanations
   Honesty rule: a technique may replace showing an action, never hide a failed one. If the story needs the viewer
   to see contact or a transfer, it must be visible in a shot that QC and a reviewer accept -- otherwise rewrite the
   beat. Never imply something false (a prop changing hands without contact, a fact the images contradict).
4. Name the 1-3 technically hardest shots (usually: the critical interaction, the hook image, the payoff image) and
   prove them in the feasibility gate (studio-production step 5) before the full preview.
5. Prefer visually rich, curiosity-driven content (places, processes, cause-and-effect, reveals) over long chains of
   small domestic hand interactions; one well-staged interaction per episode is plenty.
- Script pacing: fix a line when it is genuinely slow or unclear; do not rewrite a working script to move
  `creative.check` pace by 0.01 w/s -- that check is advisory.
