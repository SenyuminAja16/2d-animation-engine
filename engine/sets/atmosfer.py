"""Lapisan waktu & cuaca — berlaku untuk semua lokasi.
waktu: pagi | siang | senja | malam      cuaca: cerah | mendung | hujan | habis_hujan | kabut
preset cahaya (latar.cahaya) menimpa pilihan otomatis: lihat PRESETS.
Mengembalikan 'env' yang dipakai lokasi: env['malam'] (lampu menyala?), env['basah'], dll."""
import math
import random

import bpy
from mathutils import Vector

import bl_utils as B

# ------------------------------------------------------------------ preset pencahayaan sinematik
# sky: langit atas / cakrawala, sun: warna, kekuatan, elevasi, azimut (arah datang cahaya utama),
# amb: kekuatan cahaya sekitar dari langit (kecil = bayangan dalam), fog: kepekatan & warna kabut
PRESETS = {
    "pagi_cerah":   dict(top=(0.30, 0.52, 0.88), hor=(1.00, 0.74, 0.52), sun=(1.0, 0.80, 0.58), sun_s=3.8, elev=14, azim=-40,
                         sky_s=1.0, amb=0.9, fog=0.0025, fog_c=(1.0, 0.88, 0.75), lamps=False),
    "siang_cerah":  dict(top=(0.18, 0.44, 0.95), hor=(0.72, 0.85, 1.00), sun=(1.0, 0.96, 0.9), sun_s=5.0, elev=58, azim=-25,
                         sky_s=1.1, amb=1.0, fog=0.0008, fog_c=(0.85, 0.9, 1.0), lamps=False),
    "siang_mendung": dict(top=(0.42, 0.45, 0.5), hor=(0.62, 0.64, 0.68), sun=(0.9, 0.92, 1.0), sun_s=1.2, elev=60, azim=-25,
                          sky_s=1.3, amb=1.4, fog=0.003, fog_c=(0.8, 0.82, 0.86), lamps=False),
    "senja_emas":   dict(top=(0.16, 0.16, 0.42), hor=(1.00, 0.45, 0.20), sun=(1.0, 0.48, 0.22), sun_s=3.0, elev=5, azim=180,
                         sky_s=1.2, amb=0.85, fog=0.0035, fog_c=(1.0, 0.65, 0.5), lamps=True),
    # malam: ambient biru dingin + lampu praktis hangat; bulan sebagai cahaya pinggir (rim) dari belakang
    "malam_cerah":  dict(top=(0.02, 0.035, 0.08), hor=(0.10, 0.045, 0.16), sun=(0.5, 0.62, 1.0), sun_s=0.45, elev=35, azim=170,
                         sky_s=2.5, amb=0.75, fog=0.004, fog_c=(0.7, 0.8, 1.0), lamps=True),
    "malam_hujan":  dict(top=(0.025, 0.03, 0.045), hor=(0.06, 0.07, 0.1), sun=(0.45, 0.6, 1.0), sun_s=0.3, elev=40, azim=170,
                         sky_s=2.0, amb=0.8, fog=0.012, fog_c=(0.6, 0.7, 0.9), lamps=True),
    "dalam_hangat": dict(top=(0.05, 0.06, 0.1), hor=(0.1, 0.08, 0.12), sun=(1.0, 0.8, 0.6), sun_s=0.2, elev=40, azim=-30,
                         sky_s=1.5, amb=0.4, fog=0.001, fog_c=(1.0, 0.85, 0.7), lamps=True, lamp_color=(1.0, 0.75, 0.48)),
    "dalam_sejuk":  dict(top=(0.3, 0.45, 0.7), hor=(0.7, 0.8, 0.95), sun=(0.9, 0.95, 1.0), sun_s=2.0, elev=45, azim=-30,
                         sky_s=1.0, amb=0.7, fog=0.001, fog_c=(0.85, 0.9, 1.0), lamps=False, lamp_color=(0.85, 0.92, 1.0)),
}


TOKOH_LOOK = {   # ambien = terang minimum (RGB, bertint suasana); gain = kepekaan thd lampu; batas = terang maksimum
    "pagi_cerah":    {"ambien": (0.62, 0.6, 0.58), "gain": 1.2, "batas": 1.0, "tint_lampu": 0.35},
    "siang_cerah":   {"ambien": (0.66, 0.66, 0.66), "gain": 1.0, "batas": 1.0, "tint_lampu": 0.25},
    "siang_mendung": {"ambien": (0.64, 0.66, 0.7), "gain": 1.2, "batas": 0.97, "tint_lampu": 0.2},
    "senja_emas":    {"ambien": (0.7, 0.64, 0.64), "gain": 1.6, "batas": 1.0, "tint_lampu": 0.45},
    "malam_cerah":   {"ambien": (0.66, 0.7, 0.82), "gain": 2.0, "batas": 1.0, "tint_lampu": 0.35},
    "malam_hujan":   {"ambien": (0.64, 0.69, 0.82), "gain": 2.0, "batas": 1.0, "tint_lampu": 0.35},
    "dalam_hangat":  {"ambien": (0.7, 0.66, 0.62), "gain": 1.6, "batas": 1.0, "tint_lampu": 0.35},
    "dalam_sejuk":   {"ambien": (0.6, 0.62, 0.66), "gain": 1.2, "batas": 1.0, "tint_lampu": 0.25},
}


def preset_name(waktu, cuaca, interior=False):
    if interior and waktu in ("malam", "senja"):
        return "dalam_hangat"
    if waktu == "malam":
        return "malam_hujan" if cuaca in ("hujan", "habis_hujan", "mendung", "kabut") else "malam_cerah"
    if waktu == "senja":
        return "senja_emas"
    if cuaca in ("mendung", "hujan", "habis_hujan"):
        return "siang_mendung"
    return "pagi_cerah" if waktu == "pagi" else "siang_cerah"


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def build(cfg, interior=False):
    waktu = cfg.get("waktu", "malam")
    cuaca = cfg.get("cuaca", "cerah")
    name = cfg.get("cahaya") or preset_name(waktu, cuaca, interior)
    if name not in PRESETS:
        raise SystemExit(f"preset cahaya '{name}' tidak dikenal. Pilihan: {', '.join(PRESETS)}")
    pr = dict(PRESETS[name])
    top, hor, sun_c, sun_s, elev, azim, sky_s, fog, fog_c = (pr[k] for k in ("top", "hor", "sun", "sun_s", "elev", "azim", "sky_s", "fog", "fog_c"))
    night = pr["lamps"] or waktu in ("malam", "senja")
    grey = (0.42, 0.44, 0.48) if waktu != "malam" else (0.03, 0.035, 0.045)
    if cuaca == "hujan" and waktu != "malam":
        fog *= 2.0
    if cuaca == "kabut":
        top, hor = mix(top, grey, 0.5), mix(hor, grey, 0.5)
        fog = max(fog * 6, 0.02); sun_s *= 0.5
    if cuaca == "habis_hujan":                                  # udara lembap: sedikit berkabut
        fog = max(fog, 0.008)
    if interior:
        fog *= 0.3
    if "kabut_tebal" in cfg:
        fog = float(cfg["kabut_tebal"])
    if "kabut" in cfg and isinstance(cfg["kabut"], (int, float)):
        fog = float(cfg["kabut"])
    if cfg.get("warna_langit"):
        from palette import to_rgb
        top = B.srgb(to_rgb(cfg["warna_langit"]))
    if cfg.get("warna_cakrawala"):
        from palette import to_rgb
        hor = B.srgb(to_rgb(cfg["warna_cakrawala"]))

    # --- langit gradasi (+ bintang malam)   | Studio visual overhaul: atau HDRI berlisensi (latar.hdri)
    world = bpy.data.worlds.new("langit"); B.scene().world = world; world.use_nodes = True
    wn = world.node_tree.nodes; wl = world.node_tree.links.new
    bg = wn["Background"]
    tc = wn.new("ShaderNodeTexCoord")
    hdri = _hdri_image(cfg.get("hdri"))
    hdri_sun = None
    if hdri is not None:
        mp = wn.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0, 0, math.radians(float(cfg.get("hdri_putar", 0.0))))
        wl(tc.outputs["Generated"], mp.inputs["Vector"])
        et = wn.new("ShaderNodeTexEnvironment"); et.image = hdri
        wl(mp.outputs["Vector"], et.inputs["Vector"])
        hs = wn.new("ShaderNodeHueSaturation")                     # langit kartun cerah: saturasi dapat dinaikkan
        hs.inputs["Saturation"].default_value = float(cfg.get("hdri_saturasi", 1.0))
        wl(et.outputs["Color"], hs.inputs["Color"])
        out = hs.outputs["Color"]
        sky_s = float(cfg.get("hdri_latar", sky_s))                # kuat langit yang terlihat kamera
        pr["amb"] = float(cfg.get("hdri_kuat", pr["amb"]))          # kuat cahaya langit pada adegan
        if cfg.get("hdri_matahari", True):
            hdri_sun = _hdri_sun_dir(hdri, float(cfg.get("hdri_putar", 0.0)))
    else:
        sep = wn.new("ShaderNodeSeparateXYZ"); wl(tc.outputs["Generated"], sep.inputs[0])
        ramp = wn.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (*hor, 1)
        ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.45, (*top, 1)
        wl(sep.outputs["Z"], ramp.inputs["Fac"])
        out = ramp.outputs["Color"]
    if hdri is None and waktu == "malam" and cuaca == "cerah" and cfg.get("bintang", True):
        vor = wn.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 260
        wl(tc.outputs["Generated"], vor.inputs["Vector"])
        st = wn.new("ShaderNodeMath"); st.operation = "LESS_THAN"; st.inputs[1].default_value = 0.035
        wl(vor.outputs["Distance"], st.inputs[0])
        sz = wn.new("ShaderNodeMath"); sz.operation = "MULTIPLY"; wl(st.outputs[0], sz.inputs[0]); wl(sep.outputs["Z"], sz.inputs[1])
        sc = wn.new("ShaderNodeMath"); sc.operation = "MULTIPLY"; sc.inputs[1].default_value = 3.0; wl(sz.outputs[0], sc.inputs[0])
        addn = wn.new("ShaderNodeMixRGB"); addn.blend_type = "ADD"; addn.inputs[0].default_value = 1
        wl(out, addn.inputs[1]); wl(sc.outputs[0], addn.inputs[2]); out = addn.outputs[0]
    wl(out, bg.inputs["Color"]); bg.inputs["Strength"].default_value = sky_s
    # langit terlihat terang di kamera, tapi cahaya sekitarnya lebih redup -> bayangan lebih dalam & kontras
    amb = wn.new("ShaderNodeBackground"); wl(out, amb.inputs["Color"])
    amb.inputs["Strength"].default_value = float(cfg.get("cahaya_langit", pr["amb"]))
    lp = wn.new("ShaderNodeLightPath"); mx = wn.new("ShaderNodeMixShader")
    wl(lp.outputs["Is Camera Ray"], mx.inputs[0]); wl(amb.outputs[0], mx.inputs[1]); wl(bg.outputs[0], mx.inputs[2])
    wl(mx.outputs[0], wn["World Output"].inputs["Surface"])
    # kabut: kotak volume besar (volume di 'world' menyerap seluruh cahaya matahari di Eevee Next)
    if fog > 0:
        fm = bpy.data.materials.new("kabut"); fm.use_nodes = True
        fn = fm.node_tree.nodes; fn.remove(fn["Principled BSDF"])
        vol = fn.new("ShaderNodeVolumeScatter")
        vol.inputs["Density"].default_value = fog; vol.inputs["Anisotropy"].default_value = 0.5
        vol.inputs["Color"].default_value = (*fog_c, 1)
        fm.node_tree.links.new(vol.outputs[0], fn["Material Output"].inputs["Volume"])
        size, center = ((12, 22, 3.2), (0, -3.5, 1.6)) if interior else ((160, 240, 50), (0, 50, 24))
        B.box("kabut", center, size, fm)

    # --- matahari / bulan (HDRI: arah dari piksel paling terang langit -> bayangan searah dengan langit yang tampak)
    if hdri_sun is not None:
        elev, azim = hdri_sun
        elev = max(float(cfg.get("hdri_elev_min", 8.0)), min(70.0, elev))
    if "elev_matahari" in cfg:
        elev = float(cfg["elev_matahari"])
    if "azim_matahari" in cfg:
        azim = float(cfg["azim_matahari"])
    if "kuat_matahari" in cfg:
        sun_s = float(cfg["kuat_matahari"])
    if "warna_matahari" in cfg:                                   # lighting profile: sun colour (linear RGB)
        sun_c = tuple(float(v) for v in cfg["warna_matahari"])[:3]
    rot = (math.radians(90 - elev), 0, math.radians(azim))
    sun = B.light("SUN", (0, 0, 30), sun_s, sun_c, rot=rot)
    sun.data.angle = math.radians(1.5 if cuaca == "cerah" else 15)
    d = Vector((0, 0, -1)); d.rotate(sun.rotation_euler)            # arah cahaya
    if cuaca == "cerah" and not interior and hdri is None:
        if waktu == "malam" and cfg.get("bulan", True):
            B.ball("bulan", (22, 150, 52), 5.5, B.glow("bulan", (1.0, 0.95, 0.8), 8), 3)
        elif waktu in ("pagi", "senja"):
            p = -d * 260 + Vector((0, 0, 8))
            B.ball("matahari", p, 9, B.glow("matahari", sun_c, 25), 3)
    if waktu != "malam" and not interior and cfg.get("awan", True) and hdri is None:
        clouds(waktu, cuaca)
    env = {"waktu": waktu, "cuaca": cuaca, "malam": night, "gelap": waktu == "malam", "preset": name,
           "warna_lampu": pr.get("lamp_color", (1.0, 0.7, 0.4)),
           "basah": float(cfg.get("basah", 0.95 if cuaca == "hujan" else 0.85 if cuaca == "habis_hujan" else
                                  {"malam": 0.5, "senja": 0.25, "pagi": 0.1}.get(waktu, 0.0) + (0.25 if cuaca in ("mendung", "kabut") else 0))),
           "hujan": cuaca == "hujan", "emisi_tokoh": 0.4 if waktu == "malam" else (0.3 if waktu == "senja" else 0.12),
           "hdri": cfg.get("hdri") if hdri is not None else None, "matahari": (elev, azim, sun_s)}
    # shader tokoh (bl_utils.char_mat): lantai ambien bertint, kepekaan cahaya, plafon terang
    look = dict(TOKOH_LOOK.get(name, TOKOH_LOOK["siang_cerah"]))
    look.update(cfg.get("tokoh_cahaya", {}) or {})
    look["ambien"] = tuple(look["ambien"])
    env["tokoh_look"] = look
    B.scene().view_settings.exposure = float(cfg.get("eksposur", {"pagi": -0.2, "siang": -0.4, "senja": 0.0, "malam": 0.0}[waktu]))
    return env


# ------------------------------------------------------------------ Studio visual overhaul: HDRI (Poly Haven CC0)
HDRI_DIR = __import__("pathlib").Path(__file__).resolve().parents[2] / "assets" / "external" / "polyhaven"


def _hdri_image(hdri_id):
    if not hdri_id:
        return None
    d = HDRI_DIR / str(hdri_id)
    f = next(iter(sorted(d.glob("*.hdr"))), None) if d.exists() else None
    if f is None:
        print("HDRI_TIDAK_ADA", hdri_id, "-> langit gradasi")
        return None
    return bpy.data.images.load(str(f), check_existing=True)


def _hdri_sun_dir(img, rot_deg):
    """(elevasi, azimut) derajat dari piksel paling terang (rerata 0.5% teratas, bobot luminans) di belahan atas HDRI.
    Azimut dalam konvensi PRESETS (arah datang cahaya, rotasi Z lampu SUN) setelah rotasi latar hdri_putar."""
    import numpy as np
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    a = px.reshape(h, w, 4)[h // 2:, :, :3]                  # baris bawah gambar = bawah; ambil belahan langit
    lum = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    thr = np.quantile(lum, 0.995)
    ys, xs = np.nonzero(lum >= thr)
    wgt = lum[ys, xs]
    v = (ys.astype(np.float64) + h // 2 + 0.5) / h                # 0 = bawah, 1 = atas
    u = (xs.astype(np.float64) + 0.5) / w
    elev = (v - 0.5) * 180.0
    phi = (u - 0.5) * 2 * math.pi              # equirect Blender: phi = atan2(d.y, -d.x)  ->  d = (-cos phi, sin phi)
    dx, dy = np.average(-np.cos(phi), weights=wgt), np.average(np.sin(phi), weights=wgt)
    # Mapping (rotasi Z = r) memutar arah pandang sebelum lookup: piksel arah p tampak di arah dunia R(-r) p
    to_sun_az = math.degrees(math.atan2(dy, dx)) - rot_deg
    el = float(np.average(elev, weights=wgt))
    # lampu SUN rot=(90-elev, 0, rz): arah ke matahari = azimut rz-90  ->  rz = azimut + 90
    return el, to_sun_az + 90.0


def clouds(waktu, cuaca):
    rnd = random.Random(5)
    col = {"pagi": (1.0, 0.9, 0.85), "siang": (1, 1, 1), "senja": (1.0, 0.6, 0.5)}[waktu]
    if cuaca != "cerah":
        col = (0.6, 0.62, 0.66)
    m = B.mat("awan", col, 1.0, col, 0.6 if waktu != "senja" else 1.2)
    for i in range(14 if cuaca == "cerah" else 26):
        cx, cy, cz = rnd.uniform(-120, 120), rnd.uniform(110, 260), rnd.uniform(35, 75)
        for k in range(4):
            o = B.ball("awan", (cx + rnd.uniform(-10, 10), cy + rnd.uniform(-4, 4), cz + rnd.uniform(-2, 3)), rnd.uniform(5, 10), m, 2)
            o.scale = (1.6, 1.0, 0.45)


RAIN_NEAR = (1.2, 2.8)          # m dari kamera: tetes < 1.2 m tak terlihat, memudar penuh terlihat di 2.8 m


def _rain_mat():
    """Studio: tetes hujan memudar dekat kamera. Tetes 0.8 m yang lewat < 1 m dari lensa tampil sebagai garis putih
    raksasa (brief_the_umbrella shot 2/5/6). Jarak dari Camera Data (View Distance) -> alpha; generik untuk semua shot."""
    m = bpy.data.materials.new("air_hujan"); m.use_nodes = True
    m.surface_render_method = "BLENDED"
    N, L = m.node_tree.nodes, m.node_tree.links
    b = N["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.75, 0.82, 0.9, 1)
    b.inputs["Roughness"].default_value = 0.1
    b.inputs["Emission Color"].default_value = (0.7, 0.8, 0.95, 1)
    b.inputs["Emission Strength"].default_value = 0.7
    cam = N.new("ShaderNodeCameraData")
    fade = N.new("ShaderNodeMapRange"); fade.interpolation_type = "SMOOTHSTEP"
    fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = RAIN_NEAR
    L.new(cam.outputs["View Distance"], fade.inputs["Value"])
    L.new(fade.outputs["Result"], b.inputs["Alpha"])
    return m


def rain(area, end, dens=1.0):
    """hujan: partikel garis tipis jatuh di area (x0, x1, y0, y1)"""
    x0, x1, y0, y1 = area
    bpy.ops.mesh.primitive_cylinder_add(vertices=4, radius=0.006, depth=0.8, location=(0, 0, -100))   # tegak (sumbu Z)
    drop = bpy.context.object; drop.name = "tetes_hujan"
    drop.data.materials.append(_rain_mat())
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, 9))
    em = bpy.context.object; em.name = "awan_hujan"; em.scale = (x1 - x0, y1 - y0, 1)
    bpy.ops.object.transform_apply(scale=True)
    em.show_instancer_for_render = False; em.show_instancer_for_viewport = False
    ps = em.modifiers.new("hujan", "PARTICLE_SYSTEM").particle_system
    s = ps.settings
    area_m2 = (x1 - x0) * (y1 - y0)
    s.frame_start, s.frame_end, s.lifetime = -40, end, 22          # 12 m/s dari ketinggian 9 m ~ 22 frame
    s.count = int(min(400000, area_m2 * float(dens) * 12 * (end + 40) / 22))
    s.emit_from = "FACE"; s.normal_factor = -12.0
    s.effector_weights.gravity = 0.0
    s.render_type = "OBJECT"; s.instance_object = drop
    s.particle_size = 1.0; s.size_random = 0.4
    s.use_rotations = False
    return em
