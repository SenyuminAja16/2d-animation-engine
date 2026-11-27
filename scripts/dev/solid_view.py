"""Solid view (Workbench) dari scene.blend: kamera shot + tampak atas orthografik di sekitar tokoh.
  blender -b scene.blend -P scripts/dev/solid_view.py -- <frame> <keluaran_kamera.png> <keluaran_atas.png>
Bidang sprite tokoh tampil sebagai persegi (tanpa alpha) -> terlihat posisi bidang presentasi vs benda/dudukan dunia."""
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
f, out_cam, out_top = int(a[0]), a[1], a[2]
sc = bpy.context.scene
sc.frame_set(f)
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light = "STUDIO"; sh.color_type = "RANDOM"; sh.show_cavity = True; sh.show_shadows = False
sc.render.resolution_percentage = 50
sc.use_nodes = False
sc.render.filepath = out_cam
bpy.ops.render.render(write_still=True)
# tampak atas: orthografik di atas pusat semua tokoh
roots = [o for o in bpy.data.objects if o.name.startswith("presentasi_")]
pts = [o.parent.matrix_world.translation for o in roots if o.parent] or [Vector((0, 0, 0))]
c = sum(pts, Vector()) / len(pts)
cd = bpy.data.cameras.new("atas"); cd.type = "ORTHO"; cd.ortho_scale = 5.0
cam = bpy.data.objects.new("atas", cd); sc.collection.objects.link(cam)
cam.location = (c.x, c.y, 8.0); cam.rotation_euler = (0, 0, 0)
for o in bpy.data.objects:                                          # buang atap/plafon/kanopi agar tampak atas terbuka
    if o.type == "MESH" and o.matrix_world.translation.z > 2.2 and o.dimensions.x * o.dimensions.y > 1.0:
        o.hide_render = True
sc.camera = cam
sc.render.resolution_x, sc.render.resolution_y = 1080, 1080
sc.render.filepath = out_top
bpy.ops.render.render(write_still=True)
