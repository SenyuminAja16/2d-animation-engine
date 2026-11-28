---
name: physical-interaction
description: Stage object interactions (pick, put, give, drink, eat, cook) with anchors, reach and handover limits, and verify them.
---
# Physical interaction

Covers: object interaction, grip, handover, table contact, seating, prop continuity

Tools: `interaction.inspect`, `interaction.handover`, `motion.apply`, `qc.grip`, `qc.contact`, `qc.seating`, `qc.collision`, `qc.body_intersection`.
- pick/put `at:` a table anchor ('<prop name>.meja[k]') or [x, y, z]; within arm reach (~0.4 x height). The plan
  prints a reach warning otherwise -- move the character (`scene.move`), not the object.
- give `to:` another character 0.8-1.3 m away, BOTH standing still at the transfer (end walks with `until:` before
  the give cue), both facing each other, receiver NOT in back view. The engine plans the handover path;
  `qc.collision` only reports path clearance -- it is not a handover check.
- `qc.interaction` is the acceptance check: transfer reachable, giver contact before, receiver contact at the
  transfer, ownership change with contact, continuity after, IK misses in the window. Frames without an IK solve
  are NOT measured (NOT_TESTED), never "0 px". Mark the story-critical interaction `critical: true` on the action
  (default true for give): a failure is then a BLOCKER. Each finding carries action/prop/shot/frames + a recovery.
- Recovery order (from the finding): end the walk -> other hand -> two-shot camera -> move closer -> narrative
  fallback (put on the table + pick up, or keep the prop with the giver). Never let a prop change hands without
  contact; never accept a teleport.
- drink/eat bring the object to the mouth; keep the drinker in a medium/closeup during the cycle.
- Seats: start the character on '<prop>.duduk[k]' (sofa, chair, bench, stool). No walk-to-sit.
- Known limits: reach/grip/release IK to arbitrary points is unsupported; held props may shift at camera cuts
  (sprite presentation) -- `qc.continuity` reports jumps > 25 cm.
- Verify with `render.event_sheet --window win:<action>:<prop>` (before / contact / transfer / after frames) and
  record a `qc.review --window ...`; the preflight gate requires a reviewed critical window.
