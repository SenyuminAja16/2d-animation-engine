#!/usr/bin/env bash
# Render semua frame dengan GPU NVIDIA (laptop hybrid). Frame yang sudah ada dilewati.
cd "$(dirname "$0")/.."
export __NV_PRIME_RENDER_OFFLOAD=1 __GLX_VENDOR_LIBRARY_NAME=nvidia
blender -b build/scene.blend --python-expr "import bpy; s=bpy.context.scene; s.render.use_overwrite=False; s.render.use_placeholder=True; s.eevee.taa_render_samples=32" -a
