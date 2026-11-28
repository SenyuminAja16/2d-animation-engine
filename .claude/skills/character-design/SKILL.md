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
- Limits: one body silhouette (no weight/body-shape control), no custom drawn outfits, no image-to-character
  (`character.create_from_image` unsupported). Species: human, cat.
- Consistency is automatic: the same look hash -> identical sprites across shots and projects.
