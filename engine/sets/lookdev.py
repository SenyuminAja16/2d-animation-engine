"""Studio visual overhaul: render look for asset-based sets (Eevee Next, Blender 4.5).

  quality(sc, cfg)        soft ray-traced shadows, horizon-scan GI, light jitter, film filter -- the settings that make
                          PBR assets read as solid objects in a lit space instead of a flat-lit CG preview
  probes(bounds, cfg)     interior: a baked volume light probe (indirect bounce light + occlusion of sky light, so
                          rooms are brighter near windows and darker in corners) + a sphere probe for reflections.
                          Baked in the scene build (deterministic, stored in scene.blend; ~10-40 s on the local GPU).
Sets opt in by returning info['lookdev'] = {...}; legacy sets keep their old look unchanged."""
from __future__ import annotations

import time

import bpy


def quality(sc, cfg):
    ee = sc.eevee
    for attr, val in (("taa_render_samples", int(cfg.get("samples", 64))), ("use_shadows", True),
                      ("shadow_ray_count", int(cfg.get("shadow_rays", 2))), ("shadow_step_count", 8),
                      ("shadow_resolution_scale", 1.0), ("use_fast_gi", True),
                      ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("fast_gi_resolution", "2"),
                      ("fast_gi_step_count", 8), ("fast_gi_distance", float(cfg.get("gi_jarak", 3.0))),
                      ("fast_gi_thickness_near", 0.25), ("fast_gi_thickness_far", 0.785),
                      ("horizon_quality", 0.5), ("use_volumetric_shadows", bool(cfg.get("volume_bayangan", False))),
                      ("volumetric_samples", 48), ("volumetric_tile_size", "4" if cfg.get("volume_bayangan") else "8"),
                      ("shadow_pool_size", "1024")):
        if hasattr(ee, attr):
            try:
                setattr(ee, attr, val)
            except (TypeError, ValueError):
                pass
    for o in sc.objects:                                      # soft shadows from sized lights (render-time jitter)
        if o.type == "LIGHT" and hasattr(o.data, "use_shadow_jitter"):
            o.data.use_shadow_jitter = o.data.type in ("SUN", "AREA") or o.data.shadow_soft_size >= 0.05
            if hasattr(o.data, "shadow_jitter_overblur"):
                o.data.shadow_jitter_overblur = 10.0
    return {k: getattr(ee, k, None) for k in ("taa_render_samples", "shadow_ray_count", "fast_gi_method")}


def probes(bounds, cfg, hide=()):
    """bounds = (x0, x1, y0, y1, z0, z1) of the interior. -> report dict"""
    x0, x1, y0, y1, z0, z1 = bounds
    rep = {}
    vol = bpy.data.lightprobes.new("room_gi", "VOLUME")
    vo = bpy.data.objects.new("room_gi", vol)
    bpy.context.scene.collection.objects.link(vo)
    vo.location = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    vo.scale = ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2)          # volume probe = unit cube scaled to the room
    res = cfg.get("probe_res", (10, 14, 5))
    for attr, val in (("resolution_x", res[0]), ("resolution_y", res[1]), ("resolution_z", res[2]),
                      ("bake_samples", int(cfg.get("probe_samples", 512))), ("capture_world", True),
                      ("capture_indirect", True), ("capture_emission", True), ("surface_bias", 0.05),
                      ("escape_bias", 0.1), ("clamp_indirect", 6.0)):
        if hasattr(vol, attr):
            setattr(vol, attr, val)
    sph = bpy.data.lightprobes.new("room_reflect", "SPHERE")
    so = bpy.data.objects.new("room_reflect", sph)
    bpy.context.scene.collection.objects.link(so)
    so.location = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) * 0.45)
    if hasattr(sph, "influence_distance"):
        sph.influence_distance = max(x1 - x0, y1 - y0) * 0.8
    if not cfg.get("bake", True):
        return {"baked": False}
    hidden = []
    for o in hide:                                               # billboards / effects must not be baked into GI
        if not o.hide_render:
            o.hide_render = True
            hidden.append(o)
    bpy.context.view_layer.objects.active = vo
    t = time.time()
    try:
        r = bpy.ops.object.lightprobe_cache_bake(subset="ALL")
        rep = {"baked": "FINISHED" in r, "seconds": round(time.time() - t, 1)}
    except Exception as e:                                      # noqa: BLE001  (bake must never kill a build)
        rep = {"baked": False, "error": str(e)}
    for o in hidden:
        o.hide_render = False
    print("PROBE_BAKE", rep)
    return rep
