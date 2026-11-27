"""Lokasi 'desa_sawah': jalan tanah lurus di tengah sawah, pematang, pohon kelapa, gubuk,
tiang listrik, gunung di kejauhan.
Koordinat: jalan tanah x=-1.6..1.6, rumput tepi sampai ±2.4, sawah di luar itu, jalan sepanjang Y."""
import math
import random

import bpy

import bl_utils as B
import kit

Y0, Y1 = -40, 160


def rice_clump(color):
    """satu rumpun padi: beberapa helai daun tipis yang mekar ke segala arah"""
    verts, faces = [], []
    for k in range(7):
        a = k / 7 * math.tau
        px, py = -math.sin(a) * 0.012, math.cos(a) * 0.012          # lebar pangkal helai
        tip = (0.75 + 0.15 * math.sin(k * 3.7), math.cos(a) * 0.22, math.sin(a) * 0.22)
        i = len(verts)
        verts += [(0, px, py), (0, -px, -py), tip]
        faces.append((i, i + 1, i + 2))
    me = bpy.data.meshes.new("rumpun_padi"); me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("rumpun_padi", me); B.scene().collection.objects.link(o)
    o.location = (0, 0, -200)
    me.materials.append(B.mat("padi", color, 0.7))
    return o


def build(cfg, env, M, avoid):
    rnd = random.Random(cfg.get("acak", 7))
    info = {"lamps": [], "steam": [], "bulbs": [], "kunang": []}
    road = kit.ground_mat("jalan_tanah", (0.36, 0.19, 0.08), env["basah"], var=0.25, bump=0.2)
    grass = kit.ground_mat("rumput", (0.12, 0.32, 0.07), env["basah"] * 0.3, var=0.35)
    water = kit.ground_mat("air_sawah", (0.07, 0.16, 0.05), 0.6, scale=0.5, var=0.3, bump=0.02)
    mud = kit.ground_mat("pematang", (0.28, 0.22, 0.12), env["basah"] * 0.5, var=0.2)
    B.box("jalan_tanah", (0, (Y0 + Y1) / 2, -0.05), (3.2, Y1 - Y0, 0.1), road)
    for sx in (-1, 1):
        B.box("rumput_tepi", (sx * 2.0, (Y0 + Y1) / 2, -0.06), (0.9, Y1 - Y0, 0.1), grass)
        B.box("sawah", (sx * 52, (Y0 + Y1) / 2, -0.2), (100, Y1 - Y0, 0.1), water)
        for k in range(1, 8):                                      # pematang memanjang
            B.box("pematang", (sx * (2.45 + k * 9), (Y0 + Y1) / 2, -0.1), (0.4, Y1 - Y0, 0.2), mud)
        for y in range(Y0, Y1, 12):                                 # pematang melintang
            B.box("pematang", (sx * 40, y, -0.1), (75, 0.4, 0.2), mud)

    # padi: ribuan rumpun lewat partikel
    phase = cfg.get("padi", "hijau")
    pc = {"hijau": (0.2, 0.55, 0.08), "kuning": (0.75, 0.62, 0.12), "muda": (0.35, 0.7, 0.15)}.get(phase, (0.2, 0.55, 0.08))
    if phase != "tidak":
        clump = rice_clump(pc)
        for sx in (-1, 1):
            bpy.ops.mesh.primitive_plane_add(size=1, location=(sx * 17, 35, -0.15))
            f = bpy.context.object; f.scale = (29, 110, 1); bpy.ops.object.transform_apply(scale=True)
            f.data.materials.append(water)
            f.hide_render = False
            ps = f.modifiers.new("padi", "PARTICLE_SYSTEM").particle_system
            s = ps.settings
            s.type = "HAIR"; s.count = int(cfg.get("kepadatan_padi", 45000)); s.hair_length = 0.5
            s.render_type = "OBJECT"; s.instance_object = clump
            s.particle_size = 1.0; s.size_random = 0.4
            s.use_rotations = True; s.rotation_mode = "NOR"; s.phase_factor_random = 2.0
            s.emit_from = "FACE"; s.use_emit_random = True
            f.show_instancer_for_render = True

    # pohon kelapa & pohon
    for i in range(int(cfg.get("jumlah_kelapa", 14))):
        sx = rnd.choice((-1, 1))
        x = sx * rnd.uniform(2.6, 3.4) if i < 6 else sx * rnd.uniform(6, 45)
        y = rnd.uniform(-10, 120)
        if any(abs(x - a[0]) < 1.5 and abs(y - a[1]) < 2 for a in avoid):
            continue
        kit.coconut(M, x, y, rnd.uniform(6, 9), rnd=rnd)
    for i in range(10):
        kit.tree(M, rnd.choice((-1, 1)) * rnd.uniform(30, 70), rnd.uniform(60, 160), rnd.uniform(1.5, 2.5), rnd)
    if cfg.get("gubuk", True):
        kit.build_prop({"jenis": "gubuk", "posisi": [-12, 22]}, M, env, info)
        kit.build_prop({"jenis": "orang_orangan", "posisi": [9, 12]}, M, env, info)
    if cfg.get("rumah_desa", True):
        for i in range(4):
            sx = rnd.choice((-1, 1))
            kit.house(M, env, rnd, sx * rnd.uniform(25, 40), rnd.uniform(70, 130), 6, -sx, storeys=1)
    if cfg.get("tiang_listrik", True):
        tops = [kit.power_pole(M, -2.1, y) for y in range(-10, Y1, 30)]
        for a, b in zip(tops, tops[1:]):
            for i in range(3):
                kit.cable(M, a[i], b[i], 1.2)
        if env["malam"]:                                             # lampu bohlam di tiang
            for t in tops:
                p = t[1].copy(); p.z -= 1.2; p.x += 0.5
                B.ball("bohlam_tiang", p, 0.08, M.bulb)
                B.light("POINT", p, 150, (1.0, 0.75, 0.45), 0.05)
                info["lamps"].append(tuple(p))
    kit.mountains(260, rnd, (0.25, 0.38, 0.45) if not env["gelap"] else (0.03, 0.04, 0.06))
    if env["gelap"] and cfg.get("kunang", True):
        info["kunang"] = [(rnd.uniform(-15, 15), rnd.uniform(-5, 40), rnd.uniform(0.3, 1.5)) for _ in range(60)]
    return info
