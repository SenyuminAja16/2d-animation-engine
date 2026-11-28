# hybrid_cartoon — art direction (Style 01)

**Look.** Flat 2D characters with bold ink outlines, round heads, soft cheek blush and simple shapes. They act inside
stylized but believably lit 3D sets rendered with Eevee (AgX view transform). Characters are graphic; worlds are
material-rich but uncluttered.

**Audience.** International, English-language Shorts (9:16). Default settings are contemporary and placeless: a city
apartment, a downtown street. Regional packs (the Indonesian `jalan_kota`, `gang_kampung`, `desa_sawah`, `pasar`
and `dalam_rumah`) are used when a story is set there. They are never used as a generic default.

**People.**
- Vary skin tone (porcelain to ebony), hair (curly, ponytail, bob, bun, fringe, short, long, bald) and hair colour.
- Vary wardrobe (hoodie, blazer, shirt and tie, sweater, scrubs, t-shirt, apron, hijab), age (adult, old, child
  by height) and accessories (glasses, beard, tie, bag).
- Presets in `characters/presets.yaml` describe looks only. Never tie a look to a personality, profession
  stereotype or origin.
- Give each cast member a distinct top colour so silhouettes separate at Shorts size.

**Palette.**
- Base: oak, cream, warm white, charcoal, sage.
- Accents: mustard, terracotta, teal, dusty rose, one per character or prop of interest.
- Avoid saturated primaries everywhere. Signage is English and short.

**Environments.**
- `modern_apartment`: open-plan, floor-to-ceiling window with skyline, oak floor, sage accent wall, kitchen island
  with pendants. Layouts: `living_kitchen`, `living`, `kitchen` and `empty`.
- `city_street`: glass storefronts with English names, awnings, mid-rise facades, zebra crossing, LED street lamps,
  planters, bus shelter and hydrant.
- Modern props: `kitchen_island`, `cafe_table`, `modern_sofa`, `bar_stool`, `floor_lamp`, `bookshelf`, `wall_art`,
  `coffee_machine`, `planter`, `bus_stop` and `hydrant`.

**Light.**
- Motivated light: window sun by day, practicals at night.
- Keep emitters modest. Excessive bloom washes out the ink outlines.
- Check `qc.highlights` and `qc.black_crush` after any grade change.

**Camera.** Shorts pacing (2–4 s shots), establishing → coverage → emotional closeup → held ending. Keep dialogue on
one side of the 180° line.
