---
name: environment-design
description: Pick, dress and adjust sets (locations, props, licensed external assets) and register new assets with license records.
---
# Environment design

Covers: environment selection, set dressing, prop placement, asset search, asset import, asset licensing, new environment authoring

Tools: `environment.list`, `environment.inspect`, `scene.place`, `scene.move`, `scene.rotate`, `scene.remove`, `scene.check_collision`, `asset.search`, `asset.inspect`, `asset.import`, `asset.register`.
- `modern_apartment` options: layout living_kitchen | living | kitchen | empty; wall_color, accent_color,
  city_view. Table anchors: island.meja / island.meja1 / island.meja2 (kitchen island), side_table.meja (living).
  Seats: sofa.duduk / sofa.duduk1 / sofa.duduk2.
- `city_street` options: shop_names, crosswalk_y, bus_stop, lamps_left/right, color_palette warm|cool.
- Layout props are skipped automatically within 0.6 m of a character start position.
- Every prop gets world collision automatically (bounding-box proxies); `qc.collision` reports held-prop
  penetration and handover clearance.
- External assets need id, source, license (CC0/CC-BY... allow-list), version: `asset.register` refuses otherwise;
  `qc.assets` checks records. Never use assets with unknown licenses.
- New environments are engine code (engine/sets/<name>.py with build(cfg, env, M, avoid) + an entry in
  engine/locations.py + capabilities.yaml). That is engine work: do it deliberately, generic (no story-specific
  geometry), and verify with stills; `environment.create` is deferred as a runtime tool.

## Street life and the story's hero shop (city_street, 2026-11-28)
- Every shop dresses its pavement by type (from its name): CAFE/BAKERY/TEA HOUSE -> terrace (striped awning, bistro
  tables with cups, A-frame chalkboard, flower boxes, blade sign, lit interior with counter/espresso/menu);
  GROCERY/DELI -> fruit stand; FLOWERS -> flower boxes + buckets. The kerb gets trees, bike hoops, news boxes, signs.
- Put the story's event at a designed place: `options.feature: {kind: cafe, side: left, y: 8, name: "CORNER CAFE",
  sign: [FREE COFFEE, TOMORROW], sign_at: [x, y], sign_rot: 90}`. Hero objects can also be placed as props:
  `chalkboard` (text), `fruit_stand`, `flower_box`, `delivery_stack`, `cafe_set`.
- Move lamps that land behind a hero's head with `lamps_left` / `lamps_right`.
- Morning light rakes from the north-east: the left (x<0) pavement is sunlit; shoot faces from the north or west side.
