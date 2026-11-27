"""Render still dengan glare kompositor DIMATIKAN (uji cahaya Phase 3, bagian 7). Di dalam Blender:
  blender -b scene.blend -P scripts/dev/still_tanpa_glare.py -- <folder_keluaran> <f1,f2,...> [sampel]"""
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
out, frames = argv[0], [int(x) for x in argv[1].split(",")]
sc = bpy.context.scene
sc.eevee.taa_render_samples = int(argv[2]) if len(argv) > 2 else 64
if sc.node_tree:
    for n in sc.node_tree.nodes:
        if n.type == "GLARE":
            n.mute = True
for f in frames:
    sc.frame_set(f)
    sc.render.filepath = f"{out}/f_{f:04d}.png"
    bpy.ops.render.render(write_still=True)
print("SELESAI", frames)
