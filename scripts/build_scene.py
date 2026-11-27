"""Bangun adegan 2.5D 'Peluit Jam Satu Pagi' di Blender (versi 2: lebih hidup & berwarna).
Jalankan:  blender -b -P scripts/build_scene.py
Hasil:     build/scene.blend  (lalu dirender oleh render.sh)

Konsep: latar 3D low-poly + tokoh 2D (PNG) di atas bidang datar yang selalu
menghadap kamera (billboard). Ekspresi diganti dengan menyalakan/mematikan
bidang varian pada frame tertentu yang diambil dari timestamp narasi.
"""
import bpy, json, math, random, re
from pathlib import Path
from mathutils import Vector
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
TL = json.loads((ROOT / "build/audio/timeline.json").read_text())
FPS = 30
SHOTS = {s["id"]: s for s in TL["shots"]}
random.seed(7)

def fr(t):                      # detik -> frame (frame pertama = 1)
    return int(round(t * FPS)) + 1

def word(shot, w, nth=0, end=False):
    hits = [x for x in SHOTS[shot]["words"] if re.sub(r"\W", "", x["w"]).lower() == w.lower()]
    return hits[nth]["t1" if end else "t0"]

# ------------------------------------------------------------------ reset & render
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
END = fr(TL["total"])
sc.frame_start, sc.frame_end = 1, END
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
    try:
        sc.render.engine = eng; break
    except TypeError:
        pass
ee = sc.eevee
ee.taa_render_samples = 32
for attr, val in (("use_raytracing", True), ("use_shadows", True), ("volumetric_tile_size", "8"),
                  ("volumetric_samples", 32), ("volumetric_end", 70.0), ("use_volumetric_shadows", False)):
    if hasattr(ee, attr):
        setattr(ee, attr, val)
sc.view_settings.view_transform = "AgX"
for look in ("AgX - Punchy", "AgX - Medium High Contrast"):
    try:
        sc.view_settings.look = look; break
    except TypeError:
        pass

# ------------------------------------------------------------------ helper animasi
def fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "layers") and act.layers:           # Blender 4.4+ (layered action)
        return [f for layer in act.layers for strip in layer.strips for cb in strip.channelbags for f in cb.fcurves]
    return list(act.fcurves)

def fc(idblock, path, index=0):
    for f in fcurves(idblock):
        if f.data_path == path and f.array_index == index:
            return f

def noise(idblock, path, index, strength, scale, start=None, end=None):
    """Tambahkan getaran acak (F-curve noise). Membuat keyframe dulu bila belum ada."""
    if fc(idblock, path, index) is None:
        try:
            idblock.keyframe_insert(path, index=index, frame=1)
        except TypeError:                                    # properti tunggal (bukan array)
            idblock.keyframe_insert(path, frame=1)
    m = fc(idblock, path, index).modifiers.new("NOISE")
    m.strength, m.scale, m.phase = strength, scale, random.uniform(0, 500)
    if start is not None:
        m.use_restricted_range = True
        m.frame_start, m.frame_end = start, end
        m.blend_in = m.blend_out = 3
    return m

def linear(idblock, cycles=False):
    for f in fcurves(idblock):
        for k in f.keyframe_points:
            k.interpolation = "LINEAR"
        if cycles:
            f.modifiers.new("CYCLES")

# ------------------------------------------------------------------ material & bentuk
def mat(name, color, rough=0.6, emit=None, strength=0.0, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m

def glow(name, color, strength):
    return mat(name, color, 0.4, color, strength)

def box(name, loc, size, material, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(material)
    return o

def cyl(name, loc, r, depth, material, rot=(0, 0, 0), verts=12):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name
    o.data.materials.append(material)
    return o

def ball(name, loc, r, material, sub=1):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=r, location=loc)
    o = bpy.context.object; o.name = name
    o.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return o

def light(kind, loc, energy, color, size=0.2, rot=(0, 0, 0), spot=None):
    ld = bpy.data.lights.new(f"L_{kind}", kind)
    ld.energy, ld.color = energy, color
    if kind in ("POINT", "SPOT"):
        ld.shadow_soft_size = size
    if spot:
        ld.spot_size, ld.spot_blend = spot
    o = bpy.data.objects.new(ld.name, ld); o.location = loc; o.rotation_euler = rot
    sc.collection.objects.link(o)
    return o

def text(body, loc, size, material, face_x):
    """teks menghadap jalan: face_x=+1 menghadap +X (deret kiri), -1 menghadap -X (deret kanan)"""
    bpy.ops.object.text_add(location=loc, rotation=(math.radians(90), 0, math.radians(90 * face_x)))
    t = bpy.context.object
    t.data.body, t.data.size, t.data.extrude = body, size, 0.015
    t.data.align_x, t.data.align_y = "CENTER", "CENTER"
    t.data.materials.append(material)
    return t

M = dict(
    side=mat("trotoar", (0.2, 0.2, 0.21), 0.7),
    curb=mat("kanstin", (0.55, 0.52, 0.2), 0.6),            # kanstin belang kuning-hitam
    curb2=mat("kanstin2", (0.05, 0.05, 0.05), 0.6),
    paint=mat("cat_putih", (0.8, 0.8, 0.75), 0.4),
    pole=mat("tiang", (0.12, 0.13, 0.14), 0.4, metal=0.6),
    lamp_warm=glow("lampu_hangat", (1.0, 0.62, 0.28), 30),
    lamp_cool=glow("lampu_putih", (0.8, 0.9, 1.0), 30),
    win_dark=mat("jendela_gelap", (0.03, 0.035, 0.05), 0.15),
    wood=mat("kayu", (0.4, 0.22, 0.1), 0.7),
    red=mat("merah", (0.75, 0.06, 0.05), 0.6),
    white=mat("putih", (0.85, 0.85, 0.8), 0.6),
    sign=mat("rambu_biru", (0.05, 0.2, 0.7), 0.4, (0.05, 0.2, 0.7), 0.6),
    bulb=glow("bohlam", (1.0, 0.75, 0.4), 40),
    chrome=mat("termos", (0.7, 0.7, 0.72), 0.2, metal=1.0),
    board=mat("papan", (0.02, 0.02, 0.025), 0.5),
    green=mat("hijau", (0.08, 0.45, 0.15), 0.6),
    pot=mat("pot", (0.55, 0.22, 0.1), 0.8),
    blue=mat("biru", (0.05, 0.25, 0.65), 0.4),
    glass=mat("gelas", (0.5, 0.3, 0.15), 0.1),
)
WINDOW_MATS = [glow("win_kuning", (1.0, 0.6, 0.25), 4), glow("win_putih", (0.6, 0.75, 1.0), 3),
               glow("win_pink", (1.0, 0.35, 0.55), 3), glow("win_hijau", (0.4, 1.0, 0.6), 2.5)]
WALL_COLS = [(0.55, 0.32, 0.22), (0.2, 0.42, 0.48), (0.62, 0.52, 0.3), (0.45, 0.28, 0.42), (0.3, 0.45, 0.3), (0.7, 0.66, 0.55)]
WALL_MATS = [mat(f"tembok{i}", c, 0.85) for i, c in enumerate(WALL_COLS)]
SHUTTER_COLS = [(0.08, 0.45, 0.55), (0.6, 0.12, 0.1), (0.75, 0.55, 0.08), (0.12, 0.42, 0.18), (0.18, 0.22, 0.6), (0.3, 0.3, 0.32)]
SHUTTER_MATS = [mat(f"rolling{i}", c, 0.45, metal=0.3) for i, c in enumerate(SHUTTER_COLS)]
NEON = [((1.0, 0.1, 0.55), "pink"), ((0.1, 0.85, 1.0), "cyan"), ((0.2, 1.0, 0.3), "hijau"),
        ((1.0, 0.75, 0.1), "kuning"), ((0.6, 0.3, 1.0), "ungu")]
SHOP_NAMES = ["KOPI", "APOTEK", "LAUNDRY", "BAKSO", "SERVIS HP", "FOTOKOPI", "WARNET", "SALON", "BENGKEL",
              "SEMBAKO", "MIE AYAM", "JAMU", "PULSA", "SATE"]
random.shuffle(SHOP_NAMES)

# aspal basah: genangan (kekasaran bervariasi) + bump halus
am = bpy.data.materials.new("aspal_basah"); am.use_nodes = True
nt = am.node_tree; N = nt.nodes; Lk = nt.links.new
bsdf = N["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.03, 0.03, 0.035, 1)
tc = N.new("ShaderNodeTexCoord")
nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.18; nz.inputs["Detail"].default_value = 6
ramp = N.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.42, (0.02, 0.02, 0.02, 1)
ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.58, (0.5, 0.5, 0.5, 1)
fine = N.new("ShaderNodeTexNoise"); fine.inputs["Scale"].default_value = 60
bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.08
Lk(tc.outputs["Object"], nz.inputs["Vector"]); Lk(nz.outputs["Fac"], ramp.inputs["Fac"])
Lk(ramp.outputs["Color"], bsdf.inputs["Roughness"])
Lk(tc.outputs["Object"], fine.inputs["Vector"]); Lk(fine.outputs["Fac"], bump.inputs["Height"])
Lk(bump.outputs["Normal"], bsdf.inputs["Normal"])

# ------------------------------------------------------------------ jalan & trotoar
Y0, Y1 = -25, 90
box("aspal", (0, (Y0 + Y1) / 2, -0.05), (8, Y1 - Y0, 0.1), am)
for sx in (-1, 1):
    box(f"trotoar{sx}", (sx * 5.5, (Y0 + Y1) / 2, 0.075), (3, Y1 - Y0, 0.15), M["side"])
    for i, y in enumerate(range(Y0, Y1)):
        box("kanstin", (sx * 4.05, y + 0.5, 0.09), (0.12, 1.0, 0.18), M["curb"] if i % 2 else M["curb2"])
for y in range(Y0, Y1, 5):
    box("marka", (0, y, 0.003), (0.15, 2.4, 0.01), M["paint"])
for y in (3.5, 6.0, 8.5, 11.0):
    box("garis_parkir", (-3.0, y, 0.003), (1.9, 0.1, 0.01), M["paint"])

# ------------------------------------------------------------------ deretan ruko warna-warni + papan neon
shop_i = 0
for sx in (-1, 1):
    y = Y0
    while y < Y1:
        w = random.uniform(4, 7); h = random.uniform(4.5, 10)
        cy = y + w / 2
        box("ruko", (sx * 10.5, cy, h / 2), (6, w - 0.15, h), random.choice(WALL_MATS))
        fx, nx = sx * 7.5, -sx                                   # muka ruko & arah hadapnya
        box("rolling_door", (fx + nx * 0.02, cy, 1.35), (0.05, w * 0.7, 2.5), random.choice(SHUTTER_MATS))
        if random.random() < 0.6 and -8 < y < 70:
            col, cname = random.choice(NEON)
            box("papan", (fx + nx * 0.06, cy, 3.1), (0.06, min(w * 0.75, 3.6), 0.75), M["board"])
            text(SHOP_NAMES[shop_i % len(SHOP_NAMES)], (fx + nx * 0.11, cy, 3.1), 0.48,
                 glow(f"neon_{cname}_{shop_i}", col, 12), nx)
            light("POINT", (fx + nx * 0.9, cy, 3.0), 70, col, 0.4)
            shop_i += 1
        for fl in range(1, int(h // 3)):
            for k in range(max(1, int(w // 2))):
                wy = y + 1.0 + k * 2.0
                if wy > y + w - 0.8:
                    continue
                wm = random.choice(WINDOW_MATS) if random.random() < 0.45 else M["win_dark"]
                box("jendela", (fx + nx * 0.03, wy, fl * 3 + 1.4), (0.05, 1.0, 1.3), wm)
        y += w
box("ujung_jalan", (0, Y1 + 2, 5), (30, 2, 10), WALL_MATS[1])

# ------------------------------------------------------------------ lampu jalan (hangat & putih bergantian)
def street_lamp(x, y, side, warm=True, flicker=False):
    cyl("tiang", (x, y, 2.9), 0.07, 5.6, M["pole"])
    box("lengan", (x - side * 0.6, y, 5.6), (1.3, 0.08, 0.08), M["pole"])
    box("kap", (x - side * 1.15, y, 5.5), (0.55, 0.3, 0.15), M["lamp_warm"] if warm else M["lamp_cool"])
    col = (1.0, 0.6, 0.3) if warm else (0.75, 0.85, 1.0)
    s = light("SPOT", (x - side * 1.15, y, 5.35), 1100, col, 0.15, spot=(math.radians(125), 0.7))
    light("POINT", (x - side * 1.15, y, 5.2), 50, col, 0.3)
    if flicker:
        noise(s.data, "energy", 0, 900, 2)
    return (x - side * 1.15, y, 5.4)

LAMP_U = street_lamp(-4.3, 1.5, -1, warm=True)
for y in (15, 29, 43, 57, 71):
    street_lamp(-4.3, y, -1, warm=(y // 14) % 2 == 0)
for y in (8, 22, 36, 50, 64):
    street_lamp(4.3, y, 1, warm=(y // 14) % 2 == 1, flicker=(y == 22))

# rambu parkir "P"
cyl("tiang_rambu", (-4.35, 4.0, 1.25), 0.035, 2.5, M["pole"])
box("rambu", (-4.35, 4.0, 2.35), (0.04, 0.5, 0.5), M["sign"])
text("P", (-4.32, 4.0, 2.35), 0.42, glow("huruf", (1, 1, 1), 1.5), 1)

# ------------------------------------------------------------------ lampu hias & umbul-umbul melintang jalan
def catenary(y, z, sag, n):
    for i in range(n + 1):
        t = i / n
        yield Vector((-7.4 + 14.8 * t, y, z - sag * 4 * t * (1 - t)))

def wire(points, r=0.012):
    cu = bpy.data.curves.new("kabel", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r
    sp = cu.splines.new("POLY"); sp.points.add(len(points) - 1)
    for p, v in zip(sp.points, points):
        p.co = (*v, 1)
    o = bpy.data.objects.new("kabel", cu); sc.collection.objects.link(o)
    cu.materials.append(M["pole"])

BULB_MATS = [glow(f"bohlam_{i}", c, 18) for i, c in enumerate([(1, 0.15, 0.1), (1, 0.8, 0.1), (0.1, 1, 0.3), (0.15, 0.4, 1), (1, 0.2, 0.7)])]
for y in (6.5, 19, 33, 47):
    pts = list(catenary(y, 6.6, 0.9, 30)); wire(pts)
    for i, p in enumerate(pts[1:-1]):
        ball("bohlam_hias", p - Vector((0, 0, 0.07)), 0.055, BULB_MATS[i % len(BULB_MATS)])
FLAG_MATS = [mat(f"bendera{i}", c, 0.7) for i, c in enumerate([(0.85, 0.05, 0.05), (0.95, 0.95, 0.95), (1, 0.75, 0.05), (0.1, 0.5, 0.9), (0.1, 0.7, 0.3)])]
flag_me = bpy.data.meshes.new("segitiga")
flag_me.from_pydata([(-0.17, 0, 0), (0.17, 0, 0), (0, 0, -0.42)], [], [(0, 1, 2)])
for y in (12.5, 26, 40):
    pts = list(catenary(y, 6.0, 0.7, 22)); wire(pts, 0.008)
    for i, p in enumerate(pts[1:-1]):
        o = bpy.data.objects.new("bendera", flag_me.copy()); sc.collection.objects.link(o)
        o.data.materials.append(FLAG_MATS[i % 2] if y != 26 else FLAG_MATS[i % 5])
        o.location = p
        noise(o, "rotation_euler", 0, 0.5, 18)                  # berkibar ditiup angin

# ------------------------------------------------------------------ gerobak kopi
CX, CY = 5.6, 3.6
box("gerobak", (CX, CY, 0.75), (0.8, 1.7, 0.9), mat("gerobak", (0.05, 0.45, 0.6), 0.45))
box("list", (CX - 0.41, CY, 0.95), (0.02, 1.7, 0.12), M["red"])
box("meja", (CX - 0.05, CY, 1.22), (0.95, 1.85, 0.05), M["wood"])
for dy in (-0.7, 0.7):
    cyl("roda", (CX - 0.42, CY + dy, 0.4), 0.25, 0.06, M["pole"], rot=(0, math.radians(90), 0), verts=16)
for dx, dy in ((-0.4, -0.85), (-0.4, 0.85), (0.4, -0.85), (0.4, 0.85)):
    cyl("tiang_atap", (CX + dx, CY + dy, 1.75), 0.025, 1.1, M["wood"])
for i in range(8):
    box("atap", (CX, CY - 0.95 + i * 0.27 + 0.135, 2.32), (1.1, 0.27, 0.05), M["red"] if i % 2 == 0 else M["white"])
box("papan_kopi", (CX - 0.56, CY, 2.55), (0.04, 1.4, 0.3), M["board"])
text("KOPI 24 JAM", (CX - 0.6, CY, 2.55), 0.2, glow("neon_kopi", (1.0, 0.8, 0.1), 10), -1)
for i, c in enumerate([(0.8, 0.1, 0.1), (0.9, 0.7, 0.1), (0.2, 0.3, 0.7), (0.1, 0.5, 0.2), (0.9, 0.4, 0.1)] * 2):
    box("sachet", (CX - 0.52, CY - 0.75 + i * 0.165, 2.05), (0.01, 0.12, 0.35), mat(f"sachet{i}", c, 0.5))
for dy in (-0.45, 0.0, 0.45):
    cyl("termos", (CX + 0.1, CY + dy, 1.42), 0.09, 0.35, M["chrome"], verts=16)
GLASS = Vector((CX - 0.3, CY - 0.6, 1.3))
cyl("gelas_kopi", GLASS, 0.04, 0.12, M["glass"], verts=12)
ball("bohlam_gerobak", (CX - 0.1, CY, 1.95), 0.07, M["bulb"])
light("POINT", (CX - 0.1, CY, 1.9), 90, (1.0, 0.65, 0.35), 0.05)
box("bangku", (CX - 0.9, CY + 0.2, 0.45), (0.35, 1.5, 0.05), M["wood"])
for dy in (-0.6, 0.6):
    box("kaki_bangku", (CX - 0.9, CY + 0.2 + dy, 0.27), (0.3, 0.05, 0.3), M["wood"])
cyl("drum_air", (CX + 0.2, CY + 1.25, 0.5), 0.25, 0.7, M["blue"], verts=16)
CLOCK = Vector((CX - 0.43, CY - 0.35, 0.62))                    # jam digital untuk cutaway
box("jam", CLOCK, (0.06, 0.5, 0.2), M["board"])
text("01:00", CLOCK - Vector((0.04, 0, 0)), 0.15, glow("digit", (0.2, 1.0, 0.5), 15), -1)

for x, y in ((-6.6, -1.5), (-6.6, 9.5), (6.6, 12), (-6.6, 20)):
    cyl("tong_sampah", (x, y, 0.55), 0.25, 0.8, M["green"], verts=14)
for x, y in ((-6.9, -3.5), (-6.9, 6), (6.9, 0.5), (6.9, 9), (-6.9, 14)):
    cyl("pot", (x, y, 0.4), 0.22, 0.5, M["pot"], verts=12)
    ball("tanaman", (x, y, 0.95), 0.4, M["green"], 2)

# ------------------------------------------------------------------ langit gradasi + bintang + bulan
world = bpy.data.worlds.new("malam"); sc.world = world; world.use_nodes = True
wn = world.node_tree.nodes; wl = world.node_tree.links.new
bg = wn["Background"]
wtc = wn.new("ShaderNodeTexCoord")
sep = wn.new("ShaderNodeSeparateXYZ"); wl(wtc.outputs["Generated"], sep.inputs[0])
sky = wn.new("ShaderNodeValToRGB")
sky.color_ramp.elements[0].position, sky.color_ramp.elements[0].color = 0.0, (0.12, 0.05, 0.2, 1)    # ungu di cakrawala
sky.color_ramp.elements[1].position, sky.color_ramp.elements[1].color = 0.45, (0.01, 0.02, 0.08, 1)  # biru tua di atas
wl(sep.outputs["Z"], sky.inputs["Fac"])
vor = wn.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 260
wl(wtc.outputs["Generated"], vor.inputs["Vector"])
star = wn.new("ShaderNodeMath"); star.operation = "LESS_THAN"; star.inputs[1].default_value = 0.035
wl(vor.outputs["Distance"], star.inputs[0])
starz = wn.new("ShaderNodeMath"); starz.operation = "MULTIPLY"; wl(star.outputs[0], starz.inputs[0]); wl(sep.outputs["Z"], starz.inputs[1])
starc = wn.new("ShaderNodeMath"); starc.operation = "MULTIPLY"; starc.inputs[1].default_value = 3.0; wl(starz.outputs[0], starc.inputs[0])
add = wn.new("ShaderNodeMixRGB"); add.blend_type = "ADD"; add.inputs[0].default_value = 1
wl(sky.outputs["Color"], add.inputs[1]); wl(starc.outputs[0], add.inputs[2])
wl(add.outputs[0], bg.inputs["Color"]); bg.inputs["Strength"].default_value = 2.5
vol = wn.new("ShaderNodeVolumeScatter")
vol.inputs["Density"].default_value = 0.004; vol.inputs["Anisotropy"].default_value = 0.5
wl(vol.outputs[0], wn["World Output"].inputs["Volume"])
ball("bulan", (22, 150, 52), 5.5, glow("bulan", (1.0, 0.95, 0.8), 8), 3)
light("SUN", (0, 0, 20), 0.35, (0.55, 0.65, 1.0), rot=(math.radians(55), 0, math.radians(-140)))

# ------------------------------------------------------------------ kamera
cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d)
sc.collection.objects.link(cam); sc.camera = cam
cam_d.dof.use_dof = True
cam_d.clip_end = 400

# ------------------------------------------------------------------ tokoh 2D (billboard)
def char_tex_mat(name, png, emission=0.4, fade=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    m.surface_render_method = "DITHERED"
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = png if isinstance(png, bpy.types.Image) else bpy.data.images.load(str(png))
    tex.image.alpha_mode = "STRAIGHT"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    if fade:                                                   # transparansi diatur lewat warna objek (alpha)
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
        nt.links.new(tex.outputs["Alpha"], mul.inputs[0]); nt.links.new(oi.outputs["Alpha"], mul.inputs[1])
        nt.links.new(mul.outputs[0], b.inputs["Alpha"])
    else:
        nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Emission Strength"].default_value = emission
    b.inputs["Roughness"].default_value = 1.0
    b.inputs["Specular IOR Level"].default_value = 0.0
    return m

def billboard(name, material, height, aspect, parent=None):
    w = height * aspect
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, 0, height), (-w / 2, 0, height)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    me.materials.append(material)
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
    o.parent = parent
    c = o.constraints.new("LOCKED_TRACK")                     # selalu menghadap kamera
    c.target, c.lock_axis, c.track_axis = cam, "LOCK_Z", "TRACK_NEGATIVE_Y"
    return o

def make_character(name, variants, loc, height):
    root = bpy.data.objects.new(name, None); root.location = loc
    sc.collection.objects.link(root)
    parts = {v: billboard(f"{name}_{v}", char_tex_mat(f"M_{name}_{v}", ROOT / f"build/chars/{name}_{v}.png"), height, 1000 / 1400, root)
             for v in variants}
    return root, parts

def schedule(parts, events):
    """events: list (frame, varian). 'none' = semua disembunyikan."""
    last = {}
    for f, v in sorted(events):
        last[f] = v                                            # frame sama: event terakhir menang
    for name, o in parts.items():
        for f, v in sorted(last.items()):
            o.hide_render = o.hide_viewport = (v != name)
            o.keyframe_insert("hide_render", frame=f); o.keyframe_insert("hide_viewport", frame=f)

def blinks(events, neutral="neutral", every=85):
    events = sorted(events); extra = []
    for (f0, v), (f1, _) in zip(events, events[1:] + [(END + 1, None)]):
        if v == neutral:
            f = f0 + random.randint(20, every)
            while f + 4 < f1:
                extra += [(f, "blink"), (f + 4, neutral)]
                f += every + random.randint(-25, 25)
    return events + extra

def vibrate(f0, f1, a, b, step=3):
    return [(f, a if ((f - f0) // step) % 2 == 0 else b) for f in range(f0, f1, step)]

def talk(words, open_v, closed_v, step=4):
    """mulut buka-tutup selama setiap kata diucapkan"""
    ev = []
    for w in words:
        f0 = fr(w["t0"]); f1 = max(fr(w["t1"]), f0 + step)
        ev += vibrate(f0, f1, open_v, closed_v, step) + [(f1, closed_v)]
    return ev

def pops(root, frames):
    """efek 'pop' (sedikit membesar lalu kembali) saat ganti ekspresi"""
    for f in frames:
        for ff, s in ((f - 1, 1.0), (f + 2, 1.07), (f + 7, 1.0)):
            root.scale = (s, 1, s); root.keyframe_insert("scale", frame=ff)
    root.scale = (1, 1, 1)

def words_between(sid, t0, t1=1e9):
    return [w for w in SHOTS[sid]["words"] if t0 <= w["t0"] < t1]

U, Up = make_character("udin", ["neutral", "blink", "whistle", "whistle2", "point", "smile", "talk", "look"], (-4.9, 1.2, 0.15), 1.75)
K, Kp = make_character("kopi", ["neutral", "blink", "ask", "askc"], (5.0, 2.4, 0.15), 1.75)
Pw, Pp = make_character("perawat", ["walkA", "walkB", "walkC", "walkD"], (-5.3, 19, 0.15), 1.65)
Ct, Cp = make_character("kucing", ["walkA", "walkB"], (-3.6, 2.5, 0.0), 1.1)

# ------------------------------------------------------------------ daftar shot (potong tiap 2-3 detik)
T = {
    "A": 0.0,                                   # turun dari langit
    "B": word("s1", "ada") - 0.1,               # Udin medium
    "C": word("s1", "meniup") - 0.08,           # wide rendah, Udin meniup
    "D": SHOTS["s2"]["start"],                  # cutaway jam 01:00
    "E": word("s2", "pak") - 0.1,               # low angle Udin + lampu + ngengat
    "F": word("s2", "lalu") - 0.05,             # close-up peluit panjang
    "G": SHOTS["s3"]["start"],                  # garis parkir kosong
    "H": word("s3", "tidak", 1) - 0.1,          # jalan kosong dari atas + kucing
    "I": SHOTS["s4"]["start"],                  # penjual kopi
    "J": word("s4", "buat") - 0.15,             # close-up bertanya
    "K": SHOTS["s5"]["start"],                  # Udin menunjuk
    "L": word("s5", "seorang") - 0.1,           # tele perawat
    "M": word("s5", "dan") - 0.1,               # mengikuti langkah perawat
    "N": word("s5", "itu", end=True) + 0.45,    # Udin tersenyum & bicara
    "O": word("s6", "sampai") - 0.2,            # kamera naik ke langit
    "END": TL["total"],
}
KEYS = list(T)
F = {k: fr(v) for k, v in T.items()}
def rng_(k):
    i = KEYS.index(k); return F[k], F[KEYS[i + 1]] - 1

# --- Udin
ev = [(1, "neutral"),
      *vibrate(fr(word("s1", "meniup")), fr(word("s1", "kosong", end=True)) + 15, "whistle", "whistle2"),
      (fr(word("s1", "kosong", end=True)) + 15, "neutral"),
      (F["E"], "look"), (F["F"], "neutral"),
      *vibrate(fr(word("s2", "meniup")), F["G"] + 12, "whistle", "whistle2"),
      (F["G"] + 12, "neutral"), (F["K"], "point"), (F["L"], "look"), (F["N"], "smile"),
      *talk(words_between("s6", 0)[:6], "talk", "smile"), (F["O"], "smile")]
schedule(Up, blinks(ev))
pops(U, [fr(word("s1", "meniup")), F["E"], fr(word("s2", "meniup")), F["K"], F["N"]])
noise(U, "location", 0, 0.06, 1.5, fr(word("s2", "meniup")), F["G"])   # gemetar saat meniup panjang
noise(U, "scale", 2, 0.02, 25)                                         # napas

# --- penjual kopi
ev = [(1, "neutral"), (F["J"], "askc"), *talk(words_between("s4", word("s4", "buat")), "ask", "askc"), (F["K"], "neutral")]
schedule(Kp, blinks(ev))
pops(K, [F["J"]])
noise(K, "scale", 2, 0.02, 25)

# --- perawat berjalan menjauh (siklus 4 pose)
cycle = ["walkA", "walkB", "walkC", "walkD"]
schedule(Pp, [(1, "walkA")] + [(f, cycle[(f // 6) % 4]) for f in range(F["K"], END + 1, 6)])
Pw.location = (-5.3, 19, 0.15); Pw.keyframe_insert("location", frame=1); Pw.keyframe_insert("location", frame=F["K"])
Pw.location = (-5.3, 27, 0.15); Pw.keyframe_insert("location", frame=END)
linear(Pw)
noise(Pw, "location", 2, 0.03, 3)

# --- kucing menyeberang di shot H
h0, h1 = rng_("H")
schedule(Cp, [(1, "none"), (h1 + 1, "none")] + [(f, "walkA" if ((f - h0) // 5) % 2 == 0 else "walkB") for f in range(h0, h1 + 1, 5)])
Ct.location = (-3.0, 2.5, 0.0); Ct.keyframe_insert("location", frame=h0)
Ct.location = (2.4, 2.5, 0.0); Ct.keyframe_insert("location", frame=h1)
linear(Ct)

# ------------------------------------------------------------------ detail hidup: uap kopi, ngengat, daun
puff = bpy.data.images.new("uap", 64, 64, alpha=True)
yy, xx = np.mgrid[0:64, 0:64]; d = np.sqrt((xx - 31.5) ** 2 + (yy - 31.5) ** 2) / 32
a = np.clip(1 - d, 0, 1) ** 2
puff.pixels = np.dstack([np.ones_like(a), np.ones_like(a), np.ones_like(a), a]).ravel().tolist()
puff.pack()
steam_m = char_tex_mat("M_uap", puff, emission=0.6, fade=True)
for i in range(6):
    o = billboard(f"uap{i}", steam_m, 1.0, 1.0)
    f0 = 1 + i * 12
    for f, z, s, al in ((f0, 0.0, 0.05, 0.0), (f0 + 15, 0.18, 0.12, 0.35), (f0 + 72, 0.65, 0.28, 0.0)):
        o.location = GLASS + Vector((0, 0, 0.05 + z)); o.scale = (s, s, s); o.color = (1, 1, 1, al)
        for p in ("location", "scale", "color"):
            o.keyframe_insert(p, frame=f)
    linear(o, cycles=True)
    noise(o, "location", 0, 0.03, 10)

moth_m = glow("ngengat", (1.0, 0.95, 0.8), 6)
for lamp in (LAMP_U, (CX - 0.1, CY, 2.0)):
    for i in range(9):
        o = ball("ngengat", Vector(lamp) - Vector((0, 0, 0.35)), 0.012, moth_m, 1)
        for ax in range(3):
            noise(o, "location", ax, 0.35, random.uniform(4, 8))

leaf_me = bpy.data.meshes.new("daun")
leaf_me.from_pydata([(0, 0, -0.06), (0.04, 0, 0), (0, 0, 0.06), (-0.04, 0, 0)], [], [(0, 1, 2, 3)])
LEAF_MATS = [mat(f"daun{i}", c, 0.7) for i, c in enumerate([(0.9, 0.45, 0.05), (0.85, 0.7, 0.1), (0.3, 0.6, 0.1)])]
for i in range(40):
    o = bpy.data.objects.new("daun", leaf_me.copy()); sc.collection.objects.link(o)
    o.data.materials.append(random.choice(LEAF_MATS))
    x, y = random.uniform(-6.5, 6.5), random.uniform(-4, 12)
    dur = random.randint(180, 320); f0 = random.randint(-dur, 0)
    o.location = (x, y, 7.0); o.keyframe_insert("location", index=2, frame=f0)
    o.location = (x, y, 0.02); o.keyframe_insert("location", index=2, frame=f0 + dur)
    linear(o, cycles=True)
    noise(o, "location", 0, 0.8, 40); noise(o, "location", 1, 0.5, 40)
    for ax in range(3):
        noise(o, "rotation_euler", ax, 3, random.uniform(10, 20))

# ------------------------------------------------------------------ gerak kamera per shot
def nurse_pos(frame, z=1.0):
    t = (frame - F["K"]) / max(1, END - F["K"])
    return Vector((-5.3, 19 + 8 * max(0, t), z))

UH = Vector((-4.9, 1.2, 1.3)); KH = Vector((5.0, 2.4, 1.3))
NURSE = "nurse"
MOVES = {  # shot: (pos awal, pos akhir, target awal, target akhir, lensa awal, lensa akhir, f-stop)
    "A": ((0.0, -14, 9.0), (0.3, -11.5, 3.0), (3, 60, 16), (-1, 10, 1.6), 28, 28, 5.6),
    "B": ((-3.2, -2.4, 1.2), (-3.75, -1.1, 1.25), UH, UH, 40, 42, 1.6),
    "C": ((1.4, -6.5, 0.45), (0.4, -5.4, 0.7), (-3.4, 4, 1.6), (-3.6, 3, 1.4), 24, 24, 3.2),
    "D": ((CLOCK.x - 1.3, CLOCK.y - 0.7, 0.8), (CLOCK.x - 0.95, CLOCK.y - 0.45, 0.72), CLOCK, CLOCK, 45, 52, 1.6),
    "E": ((-3.35, -1.1, 0.3), (-3.5, -0.6, 0.45), (-4.5, 1.6, 2.8), (-4.4, 1.6, 2.4), 22, 22, 2.8),
    "F": ((-3.8, -0.4, 1.32), (-4.15, 0.05, 1.33), UH, UH, 48, 62, 1.4),
    "G": ((-0.5, 0.4, 0.3), (-1.3, 0.6, 0.38), (-3.2, 9, 0.3), (-3.5, 9.5, 0.3), 30, 30, 2.4),
    "H": ((2.5, -4.5, 3.2), (2.0, -3.6, 2.8), (0, 4, 0.2), (0, 4, 0.3), 30, 32, 4.0),
    "I": ((3.0, -0.6, 1.3), (3.4, 0.2, 1.32), KH, KH, 38, 40, 1.6),
    "J": ((3.9, 0.85, 1.3), (4.15, 1.25, 1.32), KH, KH, 48, 56, 1.4),
    "K": ((-4.2, -2.8, 1.45), (-4.05, -1.9, 1.5), (-4.4, 22, 1.2), (-4.4, 22, 1.2), 30, 30, 2.4),
    "L": ((-2.6, 5.5, 1.6), (-2.75, 8.5, 1.55), NURSE, NURSE, 50, 55, 2.0),
    "M": ("follow", "follow", NURSE, NURSE, 30, 32, 1.8),
    "N": ((-3.7, -1.5, 1.3), (-4.0, -0.95, 1.3), UH, UH, 45, 48, 1.4),
    "O": ((-3.2, -2.6, 1.5), (0.0, -11, 7.5), UH, (-1, 20, 5.0), 40, 30, 4.0),
}
prev = None
for k, (p0, p1, t0, t1, l0, l1, fstop) in MOVES.items():
    f0, f1 = rng_(k)
    for f, p, t, l in ((f0, p0, t0, l0), (f1, p1, t1, l1)):
        t = nurse_pos(f) if t == NURSE else Vector(t)
        p = t + Vector((0.4, -3.2, -0.5)) if p == "follow" else Vector(p)
        cam.location = p
        q = (t - p).to_track_quat("-Z", "Y")
        eul = q.to_euler("XYZ", prev) if prev else q.to_euler()
        prev = eul
        cam.rotation_euler = eul
        cam_d.lens = l
        cam_d.dof.focus_distance = (t - p).length
        cam_d.dof.aperture_fstop = fstop
        cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
        for path in ("lens", "dof.focus_distance", "dof.aperture_fstop"):
            cam_d.keyframe_insert(path, frame=f)
for k in ("F", "J"):                                           # zoom "punch" cepat di awal shot
    f0, _ = rng_(k)
    cam_d.lens = MOVES[k][5]; cam_d.keyframe_insert("lens", frame=f0 + 8)
for o in (cam, cam_d):
    for f in fcurves(o):
        for kp in f.keyframe_points:
            kp.interpolation, kp.easing = "SINE", "EASE_IN_OUT"
# kamera genggam: goyang halus terus-menerus + guncangan saat peluit panjang
noise(cam, "rotation_euler", 0, 0.008, 45); noise(cam, "rotation_euler", 2, 0.008, 50)
noise(cam, "rotation_euler", 0, 0.02, 2.5, fr(word("s2", "meniup")), fr(word("s2", "panjang", end=True)) + 10)

# ------------------------------------------------------------------ compositor: bloom
sc.use_nodes = True
ct = sc.node_tree
rl = ct.nodes.get("Render Layers") or ct.nodes.new("CompositorNodeRLayers")
comp = ct.nodes.get("Composite") or ct.nodes.new("CompositorNodeComposite")
gl = ct.nodes.new("CompositorNodeGlare")
try:
    gl.glare_type = "BLOOM"
except TypeError:
    gl.glare_type = "FOG_GLOW"
for key, val in (("Strength", 0.9), ("Size", 0.7)):
    if key in gl.inputs:
        gl.inputs[key].default_value = val
ct.links.new(rl.outputs["Image"], gl.inputs["Image"])
ct.links.new(gl.outputs["Image"], comp.inputs["Image"])

# ------------------------------------------------------------------ output
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
sc.render.filepath = str(ROOT / "build/frames/f_")
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "build/scene.blend"))
print("SAVED", sc.frame_start, sc.frame_end, F)
