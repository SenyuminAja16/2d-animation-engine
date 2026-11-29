"""Dijalankan DI DALAM Blender:  blender -b -P engine/blender_build.py -- <plan.json> <scene.blend>
Membangun latar, tokoh billboard, efek, dan kamera dari plan.json."""
import json
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ENGINE = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ENGINE / "sets"))
sys.path.insert(1, str(ENGINE))
import bl_utils as B  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
plan = json.loads(Path(argv[0]).read_text())
blend_out = argv[1]
BUILD_ID = argv[2] if len(argv) > 2 else "tanpa_id"
random.seed(plan.get("seed", 7))

# ------------------------------------------------------------------ scene & render
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc["build_id"] = BUILD_ID                                       # Phase 4A-A2: provenance di dalam .blend
END = plan["end"]
sc.render.fps = plan["fps"]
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
# Temporal stability (flicker root-cause lab, output/flicker_lab, 2026-11-29): Eevee re-seeds its per-pixel sampling every
# frame (static camera + static scene, no animation: frames still differ; the SAME frame re-rendered is bit-identical),
# so residual sampling noise "crawls" on ceilings, curtains and sunlit floors. The old 0.9 px reconstruction filter
# (sharper than Blender's 1.5 default) passed that noise through: 1.5 px cuts the frame-to-frame noise 20-40 % in every
# region at zero cost (64 samples at 0.9 px cost 1.8x and removed less). Ink outlines lose ~15 % of their edge step.
sc.render.filter_size = 1.5
# Phase 4.2: pantulan dari light probe, BUKAN pelacakan ruang-layar. Pelacakan ruang-layar (SCREEN) tidak stabil antar-
# frame di GPU Colab: permukaan licin (meja aluminium gerobak, kaca jendela) "menyala"/berganti isi per frame -> kedip
# FAIL di QA video (benchmark f478, uji3 shot 2), padahal di GPU lokal hanya tampak berbintik. PROBE deterministik.
if hasattr(ee, "ray_tracing_method"):
    ee.ray_tracing_method = "PROBE"
rto = getattr(ee, "ray_tracing_options", None)
if rto is not None:
    for attr, val in (("resolution_scale", "1"), ("use_denoise", True)):
        try:
            setattr(rto, attr, val)
        except (TypeError, AttributeError):
            pass
# clamp_surface_indirect 3 (was 10): bounce-light fireflies on the white ceiling (-13 % temporal noise, same look)
for attr, val in (("shadow_resolution_scale", 1.0), ("use_fast_gi", True), ("fast_gi_distance", 2.0),
                  ("clamp_surface_indirect", 3.0)):
    if hasattr(ee, attr):
        try:
            setattr(ee, attr, val)
        except TypeError:
            pass
sc.view_settings.view_transform = "AgX"
for look in ("AgX - Punchy", "AgX - Medium High Contrast"):
    try:
        sc.view_settings.look = look; break
    except TypeError:
        pass

# ------------------------------------------------------------------ latar: atmosfer (waktu & cuaca) + lokasi + properti
import atmosfer  # noqa: E402
import kit  # noqa: E402
import locations  # noqa: E402

latar = plan["latar"]
B.ALPHA_POLICY = str(latar.get("alpha_tokoh", "auto")).lower()                 # Phase 4D-D1: auto | dithered | clip
loc_name = locations.location_name(latar)
loc_name = "jalan_kota" if loc_name == "jalan_malam" else loc_name
meta = locations.get(loc_name)
set_mod = __import__(loc_name)
# Studio visual overhaul: per-location look defaults (HDRI sky, sun through the window, exposure) per time of day.
# Explicit story/production values always win; legacy sets without LOOK are unchanged.
_look = (getattr(set_mod, "LOOK", {}) or {}).get(latar.get("waktu", "malam"), {})
if _look and latar.get("look", "auto") != "legacy":
    latar = {**_look, **latar}
    plan["latar"] = latar
env = atmosfer.build(latar, interior=meta["dalam"])
M = kit.Mats(env)
for wm in M.win_on:                                           # terang jendela ruko/rumah (latar.terang_jendela)
    bsdf = wm.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Emission Strength"].default_value *= float(latar.get("terang_jendela", 1.0))
avoid = [tuple(c["loc"][0][1:3]) for c in plan["characters"]] + [tuple(p["posisi"][:2]) for p in latar.get("properti", [])]
info = set_mod.build(latar, env, M, avoid)
for p in latar.get("properti", []):
    kit.build_prop(dict(p), M, env, info, meta["lantai"])
AUS_REPORT = kit.wear_pass(latar)                               # Phase 4.1-C2: variasi & aus material (sebelum tokoh)
print("AUS", AUS_REPORT.get("jumlah"))
LOOKDEV = info.get("lookdev")                                   # Studio visual overhaul: probes dipanggang sebelum tokoh dibuat
LOOKDEV_REPORT = {}
if LOOKDEV:
    import lookdev  # noqa: E402
    if LOOKDEV.get("probe_bounds") and latar.get("probe", True):
        LOOKDEV_REPORT["probe"] = lookdev.probes(LOOKDEV["probe_bounds"], {**LOOKDEV, **(latar.get("lookdev") or {})})
    import assetlib  # noqa: E402
    LOOKDEV_REPORT["aset"] = assetlib.REPORT
    print("ASET", json.dumps(assetlib.REPORT))

# ------------------------------------------------------------------ kamera
cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d)
sc.collection.objects.link(cam); sc.camera = cam
cam_d.dof.use_dof = True
cam_d.dof.aperture_blades = 0                                   # bokeh bundar (bukan segi enam)
cam_d.dof.aperture_ratio = 1.0
cam_d.clip_end = 400
if env["malam"] and float(latar.get("cahaya_isi", 1.0)) > 0:   # fill lembut dari arah kamera: angkat bayangan latar depan
    fill = B.light("AREA", (0, 0.35, 0.2), 70 * float(latar.get("cahaya_isi", 1.0)), (0.78, 0.84, 1.0), parent=cam)
    fill.data.size = 2.5; fill.data.use_shadow = False        # tanpa bayangan: tidak menambah siluet ganda
    fill.data.diffuse_factor, fill.data.specular_factor = 1.0, 0.15   # tidak memantul putih di aspal basah
import bl_camsolve  # noqa: E402

if plan.get("solver_kamera", True):                             # geser kamera minimal agar wajah subjek tidak terhalang
    cam_report, _ = bl_camsolve.solve(plan, cam, sc)
    comp_report = bl_camsolve.frame_shots(plan, cam, sc) if plan.get("komposisi_kamera", True) else []   # Phase 4.2-C
    Path(blend_out).with_name("kamera.json").write_text(json.dumps({"build_id": BUILD_ID, "shots": cam_report,
                                                                    "komposisi": comp_report}, indent=1))
    for r in cam_report:
        if r["pilih"]["yaw_derajat"] or r["pilih"]["naik_m"] or r["pilih"]["geser_m"]:
            print("KAMERA shot", r["shot"], r["kamera"], r["pilih"], r["awal"], "->", r["akhir"])
prev = None
for f, pos, tgt, lens, fstop in plan["camera"]:
    p, t = Vector(pos), Vector(tgt)
    cam.location = p
    q = (t - p).to_track_quat("-Z", "Y")
    eul = q.to_euler("XYZ", prev) if prev else q.to_euler()
    prev = eul
    cam.rotation_euler = eul
    cam_d.lens, cam_d.dof.focus_distance, cam_d.dof.aperture_fstop = lens, (t - p).length, fstop
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
    for path in ("lens", "dof.focus_distance", "dof.aperture_fstop"):
        cam_d.keyframe_insert(path, frame=f)
for f, lens in plan["zoom"]:                                   # zoom "punch" cepat di awal shot
    cam_d.lens = lens; cam_d.keyframe_insert("lens", frame=f)
for o in (cam, cam_d):
    B.interp(o, "SINE", "EASE_IN_OUT")
B.noise(cam, "rotation_euler", 0, 0.008, 45); B.noise(cam, "rotation_euler", 2, 0.008, 50)   # kamera genggam
for a, b in plan["cam_shakes"]:
    B.noise(cam, "rotation_euler", 0, 0.02, 2.5, a, b)

# ------------------------------------------------------------------ tokoh
chars_dir = Path(plan["chars_dir"])
char_pos = []
import bl_rig  # noqa: E402

import bl_interact  # noqa: E402

# Phase 4.1-C1: sumber rim tokoh = lampu NYATA di adegan (practical terkuat di sekitar posisi tokoh) + matahari/bulan.
# Dipilih otomatis (tanpa nama tokoh/cerita); dimatikan dengan latar.rim_tokoh: false, kekuatan latar.rim_kuat.
if env.get("tokoh_look") is not None and latar.get("rim_tokoh", True):
    import math as _m
    from mathutils import Vector as _V
    pos = [_V(tuple(c["loc"][0][1:])) + _V((0, 0, 1.0)) for c in plan["characters"] if c.get("rig")]
    cand = []
    for o in bpy.data.objects:
        if o.type != "LIGHT" or o.data.type not in ("POINT", "SPOT", "AREA") or o.data.energy <= 0:
            continue
        lp = o.matrix_world.translation
        if not pos:
            break
        e = max(o.data.energy / (4 * _m.pi * max(0.25, (lp - p).length_squared)) for p in pos)
        cand.append((e, o, lp.copy()))
    cand.sort(key=lambda t: -t[0])
    gain = float(latar.get("rim_kuat", 1.0))
    rims = []
    for e, o, lp in cand[:2]:
        if e < 0.05:
            continue
        c_ = tuple(o.data.color)
        rims.append({"jenis": "titik", "pos": tuple(lp), "warna": c_, "kuat": o.data.energy / (4 * _m.pi) * 0.6,
                     "gain": 1.3 * gain, "nama": o.name})
    sun = next((o for o in bpy.data.objects if o.type == "LIGHT" and o.data.type == "SUN"), None)
    if sun is not None and not meta["dalam"]:                    # interior: matahari terhalang tembok (shader tak tahu oklusi)
        d = _V((0, 0, -1)); d.rotate(sun.rotation_euler)
        k = min(1.0, sun.data.energy / 2.0)
        rims = rims[:1] + [{"jenis": "arah", "arah": tuple(-d), "warna": tuple(sun.data.color), "gain": 0.9 * k * gain,
                            "nama": sun.name}]                     # maks 2 sumber: practical terkuat + matahari/bulan
    env["tokoh_look"]["rim"] = rims
    print("RIM_TOKOH", [(r["nama"], round(r["gain"], 2)) for r in rims])

rigs = []
for c in plan["characters"]:
    if c.get("rig"):
        rigs.append(bl_rig.Rig(c, chars_dir / c["name"], cam, env["emisi_tokoh"], env.get("tokoh_look")).build())
        # physical 'face the audience' point (camera-independent heading for facing None): plan 'audience' or the
        # first plan camera position (diagnostic camera builds keep the production audience point)
        rigs[-1].audience = (plan.get("audience") or (plan["camera"][0][1] if plan.get("camera") else None))
        char_pos.append(tuple(c["loc"][0][1:]))
        continue
    root = B.empty(c["name"], c["loc"][0][1:])
    for f, x, y, z in c["loc"]:
        root.location = (x, y, z); root.keyframe_insert("location", frame=f)
    B.interp(root, "LINEAR")
    char_pos.append(tuple(c["loc"][0][1:]))
    parts = {}
    for v in c["variants"]:
        img = bpy.data.images.load(str(chars_dir / f"{c['name']}_{v}.png"))
        parts[v] = B.billboard(f"{c['name']}_{v}", B.image_mat(f"M_{c['name']}_{v}", img, env["emisi_tokoh"]), c["height"], 1000 / 1400, cam, root)
    for name, o in parts.items():
        for f, v in c["events"]:
            o.hide_render = o.hide_viewport = (v != name)
            o.keyframe_insert("hide_render", frame=f); o.keyframe_insert("hide_viewport", frame=f)
    for f in c["pops"]:                                        # 'pop' kecil saat ganti ekspresi
        for ff, s in ((f - 1, 1.0), (f + 2, 1.07), (f + 7, 1.0)):
            root.scale = (s, 1, s); root.keyframe_insert("scale", frame=max(1, ff))
    root.scale = (1, 1, 1)
    if not c["cat"]:
        B.noise(root, "scale", 2, 0.02, 25)                    # napas
    for a, b in c["shakes"]:
        B.noise(root, "location", 0, 0.06, 1.5, a, b)          # gemetar
    if not c.get("rig"):                                         # rigged characters: bob from the planted stance leg
        for a, b in c["walking"]:
            B.noise(root, "location", 2, 0.03, 3, a, b)            # memantul saat melangkah

# interaksi dunia: timeline benda -> animasi rig -> bake per frame (IK, benda, lapisan lengan, arah mata)
if rigs:
    director = bl_interact.Director(rigs, END, cuts=[s["f0"] for s in plan.get("shots", [])])
    for r in rigs:
        r.cut_frames = {s["f0"] for s in plan.get("shots", [])}
        r.animate(END)
    rep = director.bake()
    rep["build_id"] = BUILD_ID
    import bl_rim                                                  # Phase 4.1-C1: rim 2D dari lampu nyata
    rims_ = (env.get("tokoh_look") or {}).get("rim") or []
    rep["aus_material"] = AUS_REPORT
    rep["rim_tokoh"] = {"sumber": [{k: (list(v) if isinstance(v, tuple) else v) for k, v in r_.items()} for r_ in rims_[:2]],
                        "per_tokoh": bl_rim.bake(rigs, rims_, cam, END)}
    Path(blend_out).with_name("interaksi.json").write_text(json.dumps(rep, indent=1, default=str))
    print("INTERAKSI", json.dumps({k: v for k, v in rep.items() if k != "ik_miss"}, default=str), "ik_miss:", len(rep["ik_miss"]))

# ------------------------------------------------------------------ efek hidup
efek = latar.get("efek", ["ngengat", "daun", "debu"])
import bl_fxguard
fx_objs = []                                                       # (objek, jari-jari m, jenis, bisa pudar) -> jaga wajah
if info["steam"]:
    n = 128                                                        # uap berserat: noise fraktal x jatuhan radial
    rng = np.random.default_rng(3)
    base = np.zeros((n, n))

    def _up(g):                                                    # interpolasi bilinear (halus, tidak kotak-kotak)
        xs = np.linspace(0, g.shape[0] - 1, n)
        rows = np.array([np.interp(xs, np.arange(g.shape[1]), r) for r in g])
        return np.array([np.interp(xs, np.arange(g.shape[0]), c) for c in rows.T]).T
    for octv, amp in ((4, 1.0), (7, 0.55), (12, 0.2)):
        base += amp * _up(rng.random((octv, octv)))
    yy, xx = np.mgrid[0:n, 0:n]
    rad = np.clip(1 - np.sqrt(((xx - 63.5) / 64) ** 2 + ((yy - 63.5) / 58) ** 2), 0, 1) ** 1.6
    a = np.clip((base / 1.75 - 0.25) * 1.6, 0, 1) * rad
    puff = bpy.data.images.new("uap", n, n, alpha=True)
    puff.pixels = np.dstack([np.ones_like(a)] * 3 + [a]).ravel().tolist(); puff.pack()
    steam_m = B.image_mat("M_uap", puff, emission=0.12, fade=True)
    steam_m.surface_render_method = "BLENDED"                     # uap: tembus pandang halus, bukan dither berbintik
    sb = steam_m.node_tree.nodes["Principled BSDF"]
    for l in list(steam_m.node_tree.links):                       # warna putih bersih (bukan tekstur) -> tidak cokelat keruh
        if l.to_socket in (sb.inputs["Base Color"], sb.inputs["Emission Color"]):
            steam_m.node_tree.links.remove(l)
    sb.inputs["Base Color"].default_value = (0.92, 0.92, 0.93, 1)
    sb.inputs["Emission Color"].default_value = (1.0, 0.97, 0.93, 1)
    sb.inputs["Emission Strength"].default_value = 0.55
    steam_fade = bl_fxguard.add_fade_input(steam_m)
    for g in info["steam"]:
        for i in range(10):
            o = B.billboard("uap", steam_m, 1.0, 1.0, cam)
            f0 = 1 + i * 8
            o.visible_shadow = False
            for f, z, s, al in ((f0, 0.0, 0.06, 0.0), (f0 + 14, 0.1, 0.12, 0.2), (f0 + 44, 0.32, 0.22, 0.11), (f0 + 80, 0.62, 0.34, 0.0)):
                o.location = Vector(g) + Vector((0.02 * math.sin(i), 0, z)); o.scale = (s, s, s); o.color = (1, 1, 1, al)
                for p in ("location", "scale", "color"):
                    o.keyframe_insert(p, frame=f)
            B.interp(o, "LINEAR", cycles=True)
            B.noise(o, "location", 0, 0.04, 9); B.noise(o, "location", 1, 0.03, 11)
            fx_objs.append((o, 0.4, "uap", steam_fade))

if "ngengat" in efek and env["malam"]:
    # ngengat mengitari bohlam: sumbernya jelas (bohlam), kecil, redup, rapat di sekitar bohlam
    # (Phase 2: 8 bola terang/lampu, radius 0.35 m di bawah lampu -> terbaca 'segi enam putih' di sekitar kepala penjual)
    moth = B.glow("ngengat", (1.0, 0.93, 0.8), 1.6)
    for lamp in info["bulbs"]:
        for i in range(3):
            o = B.ball("ngengat", Vector(lamp) + Vector((0, 0, 0.02)), 0.005, moth, 2)
            o.visible_shadow = False
            for ax in range(3):
                B.noise(o, "location", ax, 0.12 if ax < 2 else 0.06, random.uniform(3, 6))

if info.get("kunang"):                                         # kunang-kunang (sawah malam)
    fly = B.glow("kunang", (0.7, 1.0, 0.3), 25)
    for p in info["kunang"]:
        o = B.ball("kunang", p, 0.02, fly, 1)
        for ax in range(3):
            B.noise(o, "location", ax, 0.6, random.uniform(15, 30))
        o.scale = (1, 1, 1); B.noise(o, "scale", 0, 0.8, 8); B.noise(o, "scale", 1, 0.8, 8); B.noise(o, "scale", 2, 0.8, 8)

if "debu" in efek and meta["dalam"] and not env["gelap"]:     # debu melayang di cahaya jendela
    dust = B.glow("debu", (1.0, 0.95, 0.85), 4)
    for i in range(40):
        o = B.ball("debu", (random.uniform(-1, 3), random.uniform(1, 4.5), random.uniform(0.8, 2.4)), 0.006, dust, 1)
        for ax in range(3):
            B.noise(o, "location", ax, 0.3, random.uniform(40, 80))

if env["hujan"] and meta.get("hujan", None) is not False:
    area = meta.get("hujan")
    if not area:
        ys = [p[1] for p in char_pos] or [0]
        area = (-9, 9, min(ys) - 12, max(ys) + 25)
    atmosfer.rain(area, END, latar.get("hujan_lebat", 1.0))

if "daun" in efek and char_pos and not meta["dalam"]:              # daun kering berserakan di tanah
    gl_me = bpy.data.meshes.new("daun_tanah")
    gl_me.from_pydata([(0, -0.07, 0), (0.035, 0, 0.004), (0, 0.07, 0), (-0.035, 0, 0.004)], [], [(0, 1, 2, 3)])
    gl_m = [B.mat(f"daun_kering{i}", c, 0.8) for i, c in enumerate([(0.45, 0.15, 0.02), (0.6, 0.3, 0.03), (0.3, 0.12, 0.03), (0.55, 0.45, 0.08)])]
    ys = [p[1] for p in char_pos]; bx = min(meta["batas_x"] + 0.3, 7.0)
    for i in range(220):
        x, y = random.uniform(-bx, bx), random.uniform(min(ys) - 6, max(ys) + 14)
        o = bpy.data.objects.new("daun_tanah", gl_me); sc.collection.objects.link(o)
        o.data.materials.append(random.choice(gl_m)) if not o.data.materials else None
        o.material_slots[0].link = "OBJECT"; o.material_slots[0].material = random.choice(gl_m)
        s = random.uniform(0.7, 1.6)
        o.location = (x, y, meta["lantai"](x) + 0.006); o.rotation_euler = (0, 0, random.uniform(0, 6.3)); o.scale = (s, s, s)

if "daun" in efek and char_pos and not meta["dalam"] and not env["hujan"]:
    leaf_me = bpy.data.meshes.new("daun")
    leaf_me.from_pydata([(0, 0, -0.06), (0.04, 0, 0), (0, 0, 0.06), (-0.04, 0, 0)], [], [(0, 1, 2, 3)])
    leaf_m = [B.mat(f"daun{i}", c, 0.7) for i, c in enumerate([(0.9, 0.45, 0.05), (0.85, 0.7, 0.1), (0.3, 0.6, 0.1)])]
    ys = [p[1] for p in char_pos]
    for i in range(45):
        o = bpy.data.objects.new("daun", leaf_me.copy()); sc.collection.objects.link(o)
        o.data.materials.append(random.choice(leaf_m))
        x, y = random.uniform(-6.5, 6.5), random.uniform(min(ys) - 5, max(ys) + 10)
        dur = random.randint(180, 320); f0 = random.randint(-dur, 0)
        o.location = (x, y, 7.0); o.keyframe_insert("location", index=2, frame=f0)
        o.location = (x, y, 0.02); o.keyframe_insert("location", index=2, frame=f0 + dur)
        B.interp(o, "LINEAR", cycles=True)
        B.noise(o, "location", 0, 0.8, 40); B.noise(o, "location", 1, 0.5, 40)
        for ax in range(3):
            B.noise(o, "rotation_euler", ax, 3, random.uniform(10, 20))
        fx_objs.append((o, 0.07, "daun_jatuh", False))

if fx_objs and rigs:
    fx_rep = bl_fxguard.guard(fx_objs, rigs, cam, END)
    print("FXGUARD", json.dumps(fx_rep))
    ip = Path(blend_out).with_name("interaksi.json")
    if ip.exists():
        d = json.loads(ip.read_text()); d["efek_jaga_wajah"] = fx_rep; ip.write_text(json.dumps(d, indent=1, default=str))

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
bloom = {"kuat": 0.35, "ukuran": 0.4, "ambang": 1.4, **(plan.get("bloom") or latar.get("bloom") or {})}
if plan.get("glare_mati"):                                      # uji cahaya bagian 7: tahap glare OFF
    bloom["kuat"] = 0.0
for key, val in (("Strength", float(bloom["kuat"])), ("Size", float(bloom["ukuran"])), ("Threshold", float(bloom["ambang"]))):   # selektif
    if key in gl.inputs:
        gl.inputs[key].default_value = val
ct.links.new(rl.outputs["Image"], gl.inputs["Image"])
ct.links.new(gl.outputs["Image"], comp.inputs["Image"])

# Studio visual overhaul: foreground layering per shot (shot.foreground / latar_depan). A framing object close to the
# lens on one side of the frame (out of focus with the shot's DOF), visible only during that shot. Generic: the object
# comes from the location's FOREGROUND list (licensed assets) unless the shot names an asset id.
FG_REPORT = []
if any(s_.get("latar_depan") for s_ in plan.get("shots", [])):
    import foreground  # noqa: E402
    FG_REPORT = foreground.apply(plan, cam, sc, getattr(set_mod, "FOREGROUND", None), meta["dalam"],
                                 lambda x, y: meta["lantai"](x) if callable(meta.get("lantai")) else 0.0)
    print("LATAR_DEPAN", json.dumps(FG_REPORT))

if LOOKDEV:                                                      # kualitas render (setelah semua lampu ada)
    LOOKDEV_REPORT["quality"] = lookdev.quality(sc, {**LOOKDEV, **(latar.get("lookdev") or {})})
    Path(blend_out).with_name("lookdev.json").write_text(json.dumps(LOOKDEV_REPORT, indent=1, default=str))
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGB"
bpy.ops.wm.save_as_mainfile(filepath=blend_out)
print("SCENE_OK", END)
