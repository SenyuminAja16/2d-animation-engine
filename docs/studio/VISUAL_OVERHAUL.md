# Visual overhaul (2026-11-28): outlined 2D characters in rich 3D environments

Baseline tag: `pre-visual-overhaul` (= 2703fd8). Branch: `studio-visual-overhaul`.

## What changed in the engine (generic, all productions)
| Subsystem | Module | What it does |
|---|---|---|
| Asset library | `engine/sets/assetlib.py` | glTF loaded once, instanced per placement (collection instances); variants/parts; `fit` to size; re-skin (`skin=`) and repaint (`tinted(repaint=True)`); placement report `REPORT` (placed / fallback). Missing asset -> procedural fallback, never a crash. |
| PBR materials | `engine/sets/pbr.py` | Texture sets at real-world scale (from `aset.json` `dimensi_mm`), anti-tiling (rotated second lookup + noise mask), macro variation, AO, tint that keeps detail, `coords="wall"` for meshes without UVs. |
| Metric UVs | `engine/bl_utils.py` | Every procedural box/cylinder/ball gets 1 UV unit = 1 m (textures + normal maps work on procedural geometry). |
| Sky & sun | `engine/sets/atmosfer.py` | HDRI world (separate camera-visible and lighting strength, rotation, saturation), sun direction from the HDRI or explicit, exposure. |
| Look per location | `LOOK` dict in each set | Default HDRI/sun/exposure per time of day, merged *under* story values in `blender_build.py` (`latar.look: legacy` disables it). |
| Render quality | `engine/sets/lookdev.py` | Baked volume light probe (bounce light, ~10-20 s per build) + sphere probe; soft ray-traced shadows, horizon-scan GI, shadow jitter. Sets opt in with `info['lookdev']`. |
| Backdrop | `engine/sets/backdrop.py` | Modelled skyline (glass/stone towers with window grids, lit at night) with aerial haze; used for window views and street vistas. |
| Foreground layering | `engine/foreground.py` | Shot option `foreground: auto | <asset id> | {asset, side, distance, edge, scale}`: framing object near the lens, visible only in that shot. |
| Cameras | `engine/plan.py` | Interior establishing is eye-level (was a high angle looking down on the floor). |
| Props | `modern_props.py`, `kit.py`, `bl_rig.py` | Sofa = CC0 leather sofa + pillows; island = lacquer + marble; hydrant asset; generic `aset` prop accepts `putar`, `varian`; coffee = ceramic mug. Contact shadows are smooth (blended). |

## Kits
* `modern_apartment` (loft): oak laminate, plaster walls (tintable), marble kitchen with open shelving, steel-grid window,
  sheer curtains, beams, 17 CC0 furniture/decor models, practical lamps, sun through the window, skyline + HDRI sky.
  Same coordinates and anchor names as v1.1 (`sofa`, `island`, `coffee_table`).
  Options: `layout`, `wall_color`, `accent_color`, `rug_color`, `city_view`, `dressing`, `dining`.
* `city_street` (urban block): CC0 modular facade kit assembled per 3 m bay (base / dado / cornice / crown, `_01/_02/_03`
  window storeys), painted or brick skins, shopfronts with English signs and lit interiors, fire escapes, AC units,
  wall lights, classic lamps, hydrants, bins, benches, planters, manholes; skyline beyond. Same coordinates as v1.1.
  Options: `color_palette`, `storeys`, `fire_escapes`, `parked_cars`, `bus_stop`, `dressing`, `shop_names`.

## Assets and licences
`python scripts/aset_eksternal.py --kit loft|street|look` downloads the per-kit sets (1k-2k) and rewrites
`assets/external/aset.json` + `LISENSI_ASET.md` (one record per asset: author, licence, source URL, date). Only
Poly Haven (CC0 per asset) is used. BlenderKit and Sketchfab have mixed per-asset licences (incl. non-commercial and
editorial), so they are not used by the downloader. ambientCG (CC0) would also work but is not needed yet.

## Render-time cost (local RTX 3050 Ti laptop)
Build with probe bake: about 60 s. 1080x1920 still at 64 samples: about 9 s. Eevee vs Cycles on the same loft view
(540x960): Eevee 7.5-12.6 s, Cycles 128 spp + OIDN 30-146 s with a character-shader substitute. Eevee stays the renderer.

## Visual transformation pass (street life, story staging)
* `engine/sets/streetscape.py`: frontages by shop type (cafe terrace with interior, fruit stand, florist, delivery
  clutter), kerb zone (trees in grates, bike hoops, news boxes, parking signs, bins, hydrants), striped awnings, blade
  signs, A-frame chalkboard with chalk text (Permanent Marker, Apache-2.0), placeable street props.
* `city_street`: `feature` option puts the story's hero shop where the story happens; new 'sunny storefront' morning
  profile (warm NE sun 40 deg raking the street, HDRI rotated to match, face ambient lifted, bounce probes around the
  story); warmer pavers; shop interiors warm and dim by day. `atmosfer`: `warna_matahari` (sun colour).
* 15 more CC0 Poly Haven assets (`--kit streetlife`, ~71 MB incl. a 46 MB street tree).
* Demo: `projects/visual_story_cafe` ("Free Coffee Tomorrow", 9.7 s, 4 shots).

## Slim Hybrid proportions (Style 01 default) and balanced composition
* `engine/rig2d.py` `PROFILES`: the same drawings (head, face, clothes, hands, shoes) re-proportioned. `slim`
  (default, measured against the Slim Hybrid reference drawing): head 80 % about the neck, torso 86 % wide and 10 %
  longer, hips 130 canvas px higher (legs ~1.45x, thinner), arms ~1.45x (hands just below the hem), limb outlines 86 %;
  height fractions head:torso:legs 0.41/0.27/0.31 (chibi 0.52/0.25/0.22, reference 0.45/0.26/0.27). `slender`
  (optional): head 64 %, torso 25 % longer, hands at the upper thigh (0.33/0.31/0.35). Head and face layers are
  affine-transformed (identity preserved); limbs and back views are redrawn natively at the new joints. Every rig.json
  anchor moves with it (neck, shoulders, elbow, wrist, hand, eye, mouth, seat line, pose IK, new `head`, `shoulder_y`).
  Foot line unchanged (ground contact). The character cache key includes the profile values.
* `styles/hybrid_cartoon/style.yaml`: `character_proportions: slim` (legacy `chibi`), `camera_composition: balanced`.
  Legacy `stories/` via make.py are unchanged (engine default = classic, composition = legacy bands).
* Camera system: aim heights from the profile (`rig2d.subject_heights`); face-shot preset distances scale with head
  size; balanced bands in `bl_camsolve.FRAME_SPEC_BALANCED`; eye-level establishing in front of the subject;
  `toward: <prop>` two-shots keep the object in frame; three-quarter preset offset 34 deg.
* Solver fixes (generic): hidden characters no longer drive framing; walking characters are framed where they are
  (linear between loc keys, was: where the walk started); `camera_solver`/`camera_composition` now reach the build.
* Evidence: `output/visual_slim/compare_ABC.png` (chibi / slim same cameras / slim + presets), `rig_check_sheet.png`
  (hold, give, drink, MCU, seated). Known: `point` always uses the same arm (no direction control).
