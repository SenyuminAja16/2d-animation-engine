# Blender (Workbench): cheap solid-view motion preview of a built scene -- no Eevee materials, no lighting, no GI.
# blender -b scene.blend --python bl_solid.py -- OUT F0 F1 PCT [STEP]
# Character cards keep their drawn colour and alpha (texture colour + alpha clip), environment is flat matcap-free
# solid grey, so motion, silhouettes, contacts and intersections read without any noise. ~0.05-0.2 s per frame.
import os
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
out, f0, f1, pct = a[0], int(a[1]), int(a[2]), int(a[3])
step = int(a[4]) if len(a) > 4 else 1
os.makedirs(out, exist_ok=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.color_type = "TEXTURE"
sh.show_shadows = False
sh.show_cavity = False
sh.show_object_outline = False
sc.render.resolution_percentage = pct
sc.render.film_transparent = False
sc.render.use_compositing = False
sc.render.use_sequencer = False
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.render.image_settings.file_format = "PNG"
sh.light = "STUDIO"                              # form shading so furniture, floor and walls read as volumes
grey = bpy.data.images.new("solid_grey", 1, 1)
grey.pixels = [0.62, 0.62, 0.64, 1.0]
for m in bpy.data.materials:
    if not m.use_nodes:
        continue
    N = m.node_tree.nodes
    if m.name.startswith("M_"):                  # character layers: drawn colour + alpha clip (Workbench reads blend_method)
        try:
            m.blend_method = "CLIP"
        except (AttributeError, TypeError):
            pass
        continue
    t = N.new("ShaderNodeTexImage")              # environment: one neutral solid (the active image node is what
    t.image = grey                               # Workbench TEXTURE mode shows; the node is not linked -> Eevee unchanged)
    N.active = t
for f in range(f0, f1 + 1, step):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out, f"f_{f:04d}.png")
    bpy.ops.render.render(write_still=True)
print("BL_SOLID_OK", (f1 - f0) // step + 1)
