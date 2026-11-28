---
name: physical-interaction
description: Stage object interactions (pick, put, give, drink, eat, cook) with anchors, reach and handover limits, and verify them.
---
# Physical interaction

Covers: object interaction, grip, handover, table contact, seating, prop continuity

Tools: `interaction.inspect`, `interaction.handover`, `motion.apply`, `qc.grip`, `qc.contact`, `qc.seating`, `qc.collision`, `qc.body_intersection`.
- pick/put `at:` a table anchor ('<prop name>.meja[k]') or [x, y, z]; within arm reach (~0.4 x height). The plan
  prints a reach warning otherwise -- move the character (`scene.move`), not the object.
- give `to:` another character 0.8-1.3 m away; the engine plans the handover path; `qc.collision` reports path
  clearance (mepet = tight).
- drink/eat bring the object to the mouth; keep the drinker in a medium/closeup during the cycle.
- Seats: start the character on '<prop>.duduk[k]' (sofa, chair, bench, stool). No walk-to-sit.
- Known limits: reach/grip/release IK to arbitrary points is unsupported; held props may shift at camera cuts
  (sprite presentation) -- `qc.continuity` reports jumps > 25 cm.
