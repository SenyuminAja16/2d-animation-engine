"""Studio visual overhaul: city backdrop (distant towers) for window views and street vistas.

Ground-level HDRI photos cannot be the view from an upper-floor window (the horizon sits at eye level and the photo's
plaza fills the lower half). skyline() builds the mid/far city instead: curtain-wall glass towers that reflect the HDRI
sky, stone towers with a window grid (lit at night), a ground plane far below, all fading into an aerial-perspective
haze by camera distance. Cheap (boxes + 4 shared materials), deterministic (seeded), reusable by any set."""
from __future__ import annotations

import math
import random

import bpy

import bl_utils as B


def _haze_mix(N, L, shader_out, haze, near, far, strength=0.7):
    cam = N.new("ShaderNodeCameraData")
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = near, far
    mr.inputs["To Max"].default_value = strength
    L.new(cam.outputs["View Distance"], mr.inputs["Value"])
    em = N.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*haze, 1)
    em.inputs["Strength"].default_value = 1.0
    mx = N.new("ShaderNodeMixShader")
    L.new(mr.outputs["Result"], mx.inputs[0])
    L.new(shader_out, mx.inputs[1])
    L.new(em.outputs[0], mx.inputs[2])
    return mx.outputs[0]


def _tower_mat(name, kind, tint, night, haze, near, far, lit=0.35, seed=0.0):
    """kind 'glass' (curtain wall) | 'stone' (punched windows). Window grid from a Brick texture in object space."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    out = N["Material Output"]
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    # brick texture on the facade plane: x/y along the facade, z up. Use (x+y, z) so both facade orientations work.
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(mp.outputs["Vector"], sep.inputs[0])
    add = N.new("ShaderNodeMath"); add.operation = "ADD"
    L.new(sep.outputs["X"], add.inputs[0]); L.new(sep.outputs["Y"], add.inputs[1])
    cmb = N.new("ShaderNodeCombineXYZ")
    L.new(add.outputs[0], cmb.inputs["X"]); L.new(sep.outputs["Z"], cmb.inputs["Y"])
    br = N.new("ShaderNodeTexBrick")
    br.offset = 0.0
    br.inputs["Scale"].default_value = 1.0
    bw, bh = (1.5, 3.6) if kind == "glass" else (1.8, 3.4)
    br.inputs["Brick Width"].default_value = bw
    br.inputs["Row Height"].default_value = bh
    br.inputs["Mortar Size"].default_value = 0.08 if kind == "glass" else 0.55
    br.inputs["Mortar Smooth"].default_value = 0.0
    br.inputs["Color1"].default_value = (1, 1, 1, 1)
    br.inputs["Color2"].default_value = (0.8, 0.8, 0.8, 1)
    br.inputs["Mortar"].default_value = (0, 0, 0, 1)
    L.new(cmb.outputs[0], br.inputs["Vector"])
    win = br.outputs["Fac"]                                       # 1 = window pane, 0 = frame/wall (mortar)
    inv = N.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    L.new(win, inv.inputs[1])
    frame_c = tuple(c * (0.9 if kind == "glass" else 1.0) for c in tint)
    glass_c = (0.05, 0.08, 0.11) if kind == "glass" else (0.04, 0.05, 0.06)
    col = N.new("ShaderNodeMix"); col.data_type = "RGBA"
    L.new(inv.outputs[0], col.inputs["Factor"])
    col.inputs[6].default_value = (*glass_c, 1)
    col.inputs[7].default_value = (*frame_c, 1)
    L.new(col.outputs[2], b.inputs["Base Color"])
    rough = N.new("ShaderNodeMix"); rough.data_type = "FLOAT"
    L.new(inv.outputs[0], rough.inputs["Factor"])
    rough.inputs[2].default_value = 0.06
    rough.inputs[3].default_value = 0.6
    L.new(rough.outputs[0], b.inputs["Roughness"])
    met = N.new("ShaderNodeMix"); met.data_type = "FLOAT"
    L.new(inv.outputs[0], met.inputs["Factor"])
    met.inputs[2].default_value = 0.85 if kind == "glass" else 0.3
    met.inputs[3].default_value = 0.2
    L.new(met.outputs[0], b.inputs["Metallic"])
    if night:                                                     # lit windows: random per cell (white noise on cell id)
        cell = N.new("ShaderNodeVectorMath"); cell.operation = "SNAP"
        cell.inputs[1].default_value = (bw, bh, 1.0)
        L.new(cmb.outputs[0], cell.inputs[0])
        wn = N.new("ShaderNodeTexWhiteNoise"); wn.noise_dimensions = "3D"
        off = N.new("ShaderNodeVectorMath"); off.operation = "ADD"; off.inputs[1].default_value = (seed, seed * 1.7, 0)
        L.new(cell.outputs[0], off.inputs[0]); L.new(off.outputs[0], wn.inputs["Vector"])
        th = N.new("ShaderNodeMath"); th.operation = "LESS_THAN"; th.inputs[1].default_value = lit
        L.new(wn.outputs["Value"], th.inputs[0])
        on = N.new("ShaderNodeMath"); on.operation = "MULTIPLY"
        L.new(th.outputs[0], on.inputs[0]); L.new(win, on.inputs[1])
        hue = N.new("ShaderNodeMix"); hue.data_type = "RGBA"
        L.new(wn.outputs["Color"], hue.inputs["Factor"])
        hue.inputs[6].default_value = (1.0, 0.72, 0.42, 1)
        hue.inputs[7].default_value = (0.82, 0.9, 1.0, 1)
        L.new(hue.outputs[2], b.inputs["Emission Color"])
        k = N.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = 6.0
        L.new(on.outputs[0], k.inputs[0])
        L.new(k.outputs[0], b.inputs["Emission Strength"])
    sh = _haze_mix(N, L, b.outputs[0], haze, near, far)
    L.new(sh, out.inputs["Surface"])
    return m


def skyline(env, seed=7, x_span=(-90.0, 90.0), y_range=(28.0, 170.0), ground_z=-24.0, count=46, keep_clear=None,
            haze=None, near=40.0, far=260.0, height_bias=0.0, ground=True, slope=0.22):
    """towers beyond y_range[0]; keep_clear = (x0, x1) corridor kept low (a street axis) or None."""
    rnd = random.Random(seed)
    night = env["gelap"]
    if haze is None:
        haze = (0.05, 0.06, 0.1) if night else ((0.95, 0.62, 0.45) if env["waktu"] == "senja" else (0.62, 0.72, 0.84))
    glass = [_tower_mat(f"tower_glass{i}", "glass", c, night, haze, near, far, seed=i * 3.1)
             for i, c in enumerate([(0.42, 0.48, 0.55), (0.32, 0.36, 0.4), (0.55, 0.58, 0.6)])]
    stone = [_tower_mat(f"tower_stone{i}", "stone", c, night, haze, near, far, lit=0.45, seed=10 + i)
             for i, c in enumerate([(0.62, 0.56, 0.48), (0.5, 0.5, 0.5), (0.7, 0.66, 0.6)])]
    placed = []
    for k in range(count):
        y = rnd.uniform(*y_range)
        spread = (x_span[1] - x_span[0]) * (0.45 + 0.55 * (y - y_range[0]) / (y_range[1] - y_range[0]))
        x = rnd.uniform(-spread / 2, spread / 2)
        if keep_clear and keep_clear[0] < x < keep_clear[1]:
            continue
        w, d = rnd.uniform(9, 24), rnd.uniform(9, 22)
        # near towers low, far towers tall: a window or street view keeps sky above a readable skyline
        h = rnd.uniform(12, 32) + (25 if rnd.random() < 0.12 else 0) + (y - y_range[0]) * slope + height_bias
        if any(abs(x - px) < (w + pw) / 2 and abs(y - py) < (d + pd) / 2 for px, py, pw, pd in placed):
            continue
        placed.append((x, y, w, d))
        mat = rnd.choice(glass) if rnd.random() < 0.6 else rnd.choice(stone)
        B.box("tower", (x, y, ground_z + h / 2), (w, d, h), mat, bevel=0)
        if rnd.random() < 0.5:                                    # setback crown (silhouette variety)
            B.box("tower_crown", (x, y, ground_z + h + 2.5), (w * 0.6, d * 0.6, 5), mat, bevel=0)
    if not ground:
        return len(placed)
    gm = bpy.data.materials.new("city_ground")
    gm.use_nodes = True
    gb = gm.node_tree.nodes["Principled BSDF"]
    gb.inputs["Base Color"].default_value = (0.08, 0.08, 0.085, 1) if not night else (0.02, 0.02, 0.025, 1)
    gb.inputs["Roughness"].default_value = 0.8
    sh = _haze_mix(gm.node_tree.nodes, gm.node_tree.links, gb.outputs[0], haze, near * 0.6, far * 0.8)
    gm.node_tree.links.new(sh, gm.node_tree.nodes["Material Output"].inputs["Surface"])
    B.box("city_ground", (0, (y_range[0] + y_range[1]) / 2 + 40, ground_z - 0.1), (600, 500, 0.2), gm, bevel=0)
    return len(placed)
