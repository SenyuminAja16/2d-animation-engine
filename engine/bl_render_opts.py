"""Opsi render sesaat-sebelum-render (Phase 4D-D1), dijalankan di dalam Blender oleh make.py:
  ANIM_ALPHA = scene | DITHERED | BLENDED | CLIP     metode alpha material sprite tokoh (M_<tokoh>_*)
     CLIP = alpha ambang: alpha tekstur > ANIM_ALPHA_T (bawaan 0.5) -> 1, selain itu 0 (tanpa dither, tanpa sorting)
  ANIM_GLARE = 0 | 1                                 matikan/nyalakan bloom compositor
Tidak mengubah scene.blend di disk (hanya sesi render)."""
import os

import bpy

mode = os.environ.get("ANIM_ALPHA", "scene").upper()
thr = float(os.environ.get("ANIM_ALPHA_T", "0.5"))
chars = {o.name[len("presentasi_"):] for o in bpy.data.objects if o.name.startswith("presentasi_")}


def _sprite_mats():
    for m in bpy.data.materials:
        if m.use_nodes and any(m.name.startswith(f"M_{c}_") for c in chars):
            yield m


if mode in ("DITHERED", "BLENDED"):
    for m in _sprite_mats():
        m.surface_render_method = mode
elif mode == "CLIP":
    for m in _sprite_mats():
        m.surface_render_method = "DITHERED"           # alpha biner -> dither tidak terlihat
        nt = m.node_tree
        tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
        if tex is None:
            continue
        for l in list(nt.links):
            if l.from_node == tex and l.from_socket.name == "Alpha":
                gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = thr
                to = l.to_socket
                nt.links.remove(l)
                nt.links.new(tex.outputs["Alpha"], gt.inputs[0]); nt.links.new(gt.outputs[0], to)

g = os.environ.get("ANIM_GLARE")
if g is not None and bpy.context.scene.node_tree:
    for n in bpy.context.scene.node_tree.nodes:
        if n.type == "GLARE" and "Strength" in n.inputs:
            n.inputs["Strength"].default_value = n.inputs["Strength"].default_value if g == "1" else 0.0
print("RENDER_OPTS", mode, thr, sorted(chars))
