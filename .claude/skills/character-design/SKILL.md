---
name: character-design
description: Design and preview characters for hybrid_cartoon -- skin, hair, wardrobe, accessories, age, height -- and check their sprite sheets.
---
# Character design

Covers: character design, character casting, wardrobe, hair design, accessories, character turnaround, character consistency

Tools: `character.presets`, `character.create`, `character.inspect`, `character.preview`, `character.set_expression`, `character.face_target`.
- Vocabulary (style.inspect -> character): skins porcelain..ebony; hair short|fringe|long|bun|bald|curly|ponytail|bob
  + colour; tops shirt|tshirt|hoodie|blazer|sweater|scrubs; layers jacket|vest|apron|dress|hijab|bag; accessories
  glasses|tie|beard|mustache|hat; age old; height in metres.
- After any look change run `character.preview` and LOOK at the sheet (front, 3/4, profile, back). Record your
  judgement with `qc.review --scope character_<name>`; it is perceptual, not automatic.
- Proportions: Style 01 default is **balanced** (head 28-30 % of height, torso 32-34 %, legs 36-38 %; torso ~79 %
  of the earlier wide balanced width, slightly tapered toward the hem -> head/torso width ~1.35, 1.2-1.5 is the
  target; the head is NOT matched to the torso width, user correction 2026-11-29). `balanced_wide` (the earlier
  torso) exists only for comparison sheets; **slim** (larger head, 2026-11-28), **slender** (young-adult variant) and **chibi**
  (legacy v1.1) stay selectable. Production `character_proportions: balanced|slim|slender|chibi`, per cast member
  `look: {proportions: chibi}`. Every rig also draws three in-between turn drawings (yaw 25 / 50 / 75 % between
  front and 3/4: body, head, hair, ears, beard, hat, face features; front and 3/4 stay pixel-identical) used by the
  camera-aware turn; `look: {putar: squash}` keeps the legacy squash turn. `qc.geometry` measures them per character (`proportions`); a big curly/bun hairdo
  can push head % up (WARN) -- report it, do not shrink the hair. Same face/hair/wardrobe drawings in both, so identities stay; anchors (mouth, eyes,
  hands, seat line) follow the profile automatically. Do not mix profiles in one scene unless the story asks for it.
- Limbs (balanced/slim/slender): Style 01 default is **curve**: each arm/leg is ONE continuous Bezier ink stroke
  driven live by the rig joints (no visible elbow/knee hinge, no cable outline, lengths preserved to >= 0.9 at a
  90 deg bend), mitten hands, small shoes, no cheek blush. **stick** (9e429a4 skinned strokes, read as hinged
  cables) and **sleeve** (legacy) stay selectable. Production `character_limbs: curve|stick|sleeve`, per cast
  member `look: {limbs: sleeve}`. Curve limbs use a slightly lighter warm charcoal (`rig2d.CURVE_INK` 76,64,60:
  L* ~14 rendered vs ~4.5 for the old ink, readable on dark sets, still an ink line). One colour for every frame
  (no per-frame colour switching, no outline). Still LOOK at the darkest set area in an Eevee crop.
  Chibi always keeps its own limbs.
- Limits: one body silhouette per profile (no weight/body-shape control), no custom drawn outfits, no image-to-character
  (`character.create_from_image` unsupported). Species: human, cat.
- Consistency is automatic: the same look hash -> identical sprites across shots and projects.
