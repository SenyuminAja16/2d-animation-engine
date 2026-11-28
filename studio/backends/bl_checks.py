"""Blender-side helpers for studio tools (run: blender -b scene.blend -P bl_checks.py -- <cmd> ...).

  camclip <out.json> <f1,f2,...>
      camera inside a mesh's world bounding box (thin walls/props) or any visible mesh surface closer than
      max(clip_start, 0.12 m) straight ahead / at the frame corners.
  stills <out_dir> <pct> <samples> <name:frame,...>
      render raw stills of the opened scene (used for camera.compare candidates)
"""
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
cmd = argv[0]
sc = bpy.context.scene


def camclip(out, frames):
    cam = sc.camera
    dg = bpy.context.evaluated_depsgraph_get()
    near = max(cam.data.clip_start, 0.12)
    rows = []
    meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and not o.name.startswith(("presentasi_", "bayangan_"))]
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        p = cam.matrix_world.translation.copy()
        inside = None
        for o in meshes:
            if not o.visible_get():
                continue
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
            hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
            size = hi - lo
            if max(size) > 6.0:                       # ground/room shells: inside their box is normal
                continue
            if all(lo[i] + 0.01 < p[i] < hi[i] - 0.01 for i in range(3)):
                inside = o.name
                break
        hit_near = None
        R = cam.matrix_world.to_3x3()
        for d in ((0, 0, -1), (0.35, 0.6, -1), (-0.35, 0.6, -1), (0.35, -0.6, -1), (-0.35, -0.6, -1)):
            v = (R @ Vector(d)).normalized()
            ok, loc, _n, _i, ob, _m = sc.ray_cast(dg, p, v, distance=near)
            if ok and ob and not ob.name.startswith(("presentasi_", "bayangan_")):
                hit_near = ob.name
                break
        rows.append({"frame": f, "inside": inside, "near": hit_near, "cam": [round(x, 3) for x in p]})
    Path(out).write_text(json.dumps({"clip_start": round(near, 3), "frames": rows}, indent=1))


def stills(out_dir, pct, samples, picks):
    sc.render.resolution_percentage = pct
    sc.eevee.taa_render_samples = samples
    for item in picks:
        name, f = item.rsplit(":", 1)
        sc.frame_set(int(f))
        sc.render.filepath = str(Path(out_dir) / name)
        bpy.ops.render.render(write_still=True)


if cmd == "camclip":
    camclip(argv[1], [int(x) for x in argv[2].split(",") if x])
elif cmd == "stills":
    stills(argv[1], int(argv[2]), int(argv[3]), argv[4].split(","))
print("BL_CHECKS_OK")
