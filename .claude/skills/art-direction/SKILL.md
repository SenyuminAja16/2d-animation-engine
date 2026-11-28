---
name: art-direction
description: Choose the style pack and keep a consistent international visual language -- palettes, wardrobe diversity, environments, grading.
---
# Art direction

Covers: visual style, style pack selection, color palette, international art direction, wardrobe diversity, regional packs

- Style 01 `hybrid_cartoon` (active): procedural 2D sprite characters with ink outlines in a lit 3D Eevee world.
  Read styles/hybrid_cartoon/ART_DIRECTION.md. Style 02 `stickman` is reserved (`style.inspect` -> NOT_SUPPORTED).
- Default to the international modern packs: `modern_apartment`, `city_street`, modern props (kitchen_island,
  cafe_table, modern_sofa, floor_lamp, bookshelf, wall_art, planter, bus_stop...). Indonesian environments
  (jalan_kota, gang_kampung, desa_sawah, pasar, dalam_rumah) are a regional pack: use them when the story is set there.
- Casting looks: `character.presets` lists archetypes (looks only). Vary skin tone, hair style/colour, age and
  wardrobe across a cast; never encode ethnicity as a personality or role.
- Palette: muted contemporary base (oak, cream, charcoal, sage) + one accent per character so silhouettes separate.
  Avoid putting two characters in the same top colour.
- Grade: `grade.inspect` / `grade.apply` (saturation, contrast, lift_blacks, vignette). Keep bloom modest;
  check `qc.highlights` / `qc.black_crush` after changes.
