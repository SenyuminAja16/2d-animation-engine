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
