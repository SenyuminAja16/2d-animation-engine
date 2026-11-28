"""Studio visual overhaul: foreground layering for shots (Blender side).

shot option  foreground: auto | <asset id> | {asset: <id>, side: left|right, distance: m, height: m, scale: k}
A licensed asset is instanced between the camera and the subject, near one frame edge, so the frame gets
foreground / midground / background depth (the reference shorts frame most dialogue through counters, plants, car
doors...). It is keyed visible only inside its shot, never touches the subject's face zone (offset to the frame edge by
the camera's real field of view) and is reported. Deterministic: side alternates by shot number unless given."""
from __future__ import annotations

import math

import bpy
from mathutils import Vector

import assetlib as A

DEFAULT = {True: ["potted_plant_02", "potted_plant_01", "desk_lamp_arm_01"],       # interior
           False: ["metal_trash_can", "fire_hydrant", "potted_plant_02"]}          # exterior


def _cam_at(cam, f):
    bpy.context.scene.frame_set(f)
    return cam.matrix_world.copy(), cam.data.lens, cam.data.dof.focus_distance


def apply(plan, cam, sc, choices, interior, floor=None):
    pool = [a for a in (choices or DEFAULT[bool(interior)]) if A.available(a)]
    rep = []
    for s in plan.get("shots", []):
        spec = s.get("latar_depan")
        if not spec or spec in ("none", "tidak"):
            continue
        spec = {"asset": spec} if isinstance(spec, str) else dict(spec)
        aid = spec.get("asset", "auto")
        if aid == "auto":
            if not pool:
                rep.append({"shot": s["n"], "status": "NOT_SUPPORTED", "why": "no foreground asset downloaded"})
                continue
            aid = pool[(s["n"] - 1) % len(pool)]
        if not A.available(aid):
            rep.append({"shot": s["n"], "status": "NOT_SUPPORTED", "why": f"asset '{aid}' not downloaded"})
            continue
        f0, f1 = s["f0"], s["f1"]
        mw, lens, focus = _cam_at(cam, f0)
        pos = mw.translation
        fwd = (mw.to_3x3() @ Vector((0, 0, -1))).normalized()
        right = (mw.to_3x3() @ Vector((1, 0, 0))).normalized()
        side = spec.get("side", "left" if s["n"] % 2 else "right")
        sgn = -1.0 if side == "left" else 1.0
        d = float(spec.get("distance", max(0.7, min(1.6, focus * 0.35))))
        # half-width of the view at distance d (9:16 portrait: sensor fits the height -> width = 9/16 of it)
        half_h = d * 18.0 / lens
        half_w = half_h * 9.0 / 16.0
        p = pos + fwd * d + right * (sgn * half_w * float(spec.get("edge", 0.82)))
        ground = float(spec.get("height", floor(p.x, p.y) if floor else 0.0))
        o = A.place(aid, (p.x, p.y, ground), math.degrees(math.atan2(-fwd.y, -fwd.x)) + 90,
                    scale=float(spec.get("scale", 1.0)), name=f"foreground_shot{s['n']}")
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=1)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=f0)
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=f1 + 1)
        o.hide_viewport = False
        for fc in (o.animation_data.action.fcurves if o.animation_data and o.animation_data.action else []):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"
        rep.append({"shot": s["n"], "asset": aid, "side": side, "distance_m": round(d, 2), "status": "OK"})
    bpy.context.scene.frame_set(1)
    return rep
