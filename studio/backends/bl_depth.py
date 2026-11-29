# Blender (Workbench): per-pixel camera depth + camera geometry for a frame window (temporal QC reprojection).
# blender -b scene.blend --python bl_depth.py -- OUT.npz F0 F1 [envonly]
# envonly: characters removed (matches environment-only lab renders)
# Depth = Z pass (distance from the camera plane, metres) at full resolution, written as float EXR by a File Output
# node and read back in Blender (the Viewer image is not filled in background mode);
# camera = matrix_world + the view-frame extents at unit depth (lens, sensor fit and shift included). Cheap: Workbench,
# no materials or lighting. The .blend is never saved.
import os
import sys
import tempfile

import bpy
import numpy as np

a = sys.argv[sys.argv.index("--") + 1:]
out, f0, f1 = a[0], int(a[1]), int(a[2])
sc = bpy.context.scene
if len(a) > 3 and a[3] == "envonly":
    import json
    plan = json.load(open(bpy.path.abspath("//plan.json")))
    kill, stack = set(), [bpy.data.objects.get(c["name"]) for c in plan["characters"]]
    while stack:
        o = stack.pop()
        if o is not None and o not in kill:
            kill.add(o)
            stack.extend(o.children)
    for o in kill:
        bpy.data.objects.remove(o, do_unlink=True)
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_percentage = 100
sc.render.use_border = False
sc.render.film_transparent = False
sc.render.use_sequencer = False
sc.render.use_compositing = True
bpy.context.view_layer.use_pass_z = True
sc.use_nodes = True
nt = sc.node_tree
for n in list(nt.nodes):
    nt.nodes.remove(n)
rl = nt.nodes.new("CompositorNodeRLayers")
tmp = tempfile.mkdtemp(prefix="studio_depth_")
fo = nt.nodes.new("CompositorNodeOutputFile")
fo.base_path = tmp
fo.format.file_format = "OPEN_EXR"
fo.format.color_depth = "32"
fo.format.color_mode = "RGB"
fo.file_slots[0].path = "z_"
nt.links.new(rl.outputs["Depth"], fo.inputs[0])
W = sc.render.resolution_x
H = sc.render.resolution_y
depth, mats, frames = [], [], []
ext = []
for f in range(f0, f1 + 1):
    sc.frame_set(f)
    bpy.ops.render.render()
    fp = os.path.join(tmp, f"z_{f:04d}.exr")
    img = bpy.data.images.load(fp)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    z = px.reshape(h, w, 4)[::-1, :, 0]                       # Blender rows start at the bottom -> top-first
    depth.append(z.astype(np.float32))
    bpy.data.images.remove(img)
    os.remove(fp)
    cam = sc.camera
    mats.append(np.array(cam.matrix_world, np.float64))
    vf = [v for v in cam.data.view_frame(scene=sc)]
    xs, ys, zs = [v.x for v in vf], [v.y for v in vf], [v.z for v in vf]
    zf = -zs[0]
    ext.append([min(xs) / zf, max(xs) / zf, min(ys) / zf, max(ys) / zf])
    frames.append(f)
np.savez_compressed(out, frames=np.array(frames), depth=np.stack(depth), mats=np.stack(mats), ext=np.array(ext))
print("DEPTH", out, len(frames), "frames", depth[0].shape, float(np.nanmin(depth[0])), float(np.nanmax(depth[0])))
