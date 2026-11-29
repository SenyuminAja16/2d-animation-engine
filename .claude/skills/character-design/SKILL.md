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
- Proportions: Style 01 default is **slim** (Slim Hybrid reference: smaller head, narrower body, long thin legs,
  hands just below the hem); **slender** is an optional stronger young-adult variant (hands at the upper thigh);
  **chibi** is the legacy v1.1 look. Production `character_proportions: slim|slender|chibi`, per cast member
  `look: {proportions: chibi}`. Same face/hair/wardrobe drawings in both, so identities stay; anchors (mouth, eyes,
  hands, seat line) follow the profile automatically. Do not mix profiles in one scene unless the story asks for it.
- Limbs (slim/slender): Style 01 default is **stick** (one constant-width ink stroke per arm/leg with a thin
  mid-tone edge so it reads on dark sets, mitten hands, small shoes, no cheek blush); **sleeve** is the legacy
  Slim Hybrid drawing. Production `character_limbs: stick|sleeve`, per cast member `look: {limbs: sleeve}`.
  Chibi always keeps its own limbs.
- Limits: one body silhouette per profile (no weight/body-shape control), no custom drawn outfits, no image-to-character
  (`character.create_from_image` unsupported). Species: human, cat.
- Consistency is automatic: the same look hash -> identical sprites across shots and projects.
