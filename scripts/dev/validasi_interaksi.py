"""Validasi interaksi & klip (Phase 3 Tahap A/B). Dijalankan DI DALAM Blender:
  blender -b <scene.blend> -P scripts/dev/validasi_interaksi.py -- <interaksi.json> <keluaran.json> [frame_awal frame_akhir langkah]

Per frame (semua frame, atau rentang/langkah yang diberikan):
  1 melayang     benda yang dipegang: pusat tangan (empty) harus berada di dalam kotak layar benda (+toleransi)
  2 lapisan      benda dipegang: semua titik di depan bidang tokoh (tangan terlihat) / di belakang (tampak belakang)
  3 lengan       lengan pemegang harus terlihat (tidak tersembunyi) bila tokoh tidak membelakangi kamera
  4 dingklik     dudukan seluruhnya di belakang bidang sprite; tinggi dudukan = garis pantat sprite (selisih cm)
  5 sutil        ujung bilah di dalam lingkar wajan
  6 tembus       objek 3D yang menembus bidang tokoh di dalam kotak siluet (kandidat klip)
  7 wajah        per shot: titik wajah subjek terhalang benda/tokoh lain (ray cast + alpha sprite)
Phase 4E (tambahan):
  8 genggam      titik genggam tangan berlapis (lapisan jari depan) di dalam kotak layar benda; lapisan telapak terlihat
  9 dudukan      pantat sprite vs permukaan dudukan DUNIA diukur di LAYAR (presentasi tidak menipu pengukuran)
 10 pandang      tokoh yang memasak/makan: mata mengarah ke target (wajan/piring), bukan ke kamera
 11 efek_wajah   daun jatuh / uap di depan wajah subjek (dipudarkan = lolos)
 12 temporal     lompatan posisi layar benda dipegang antar frame berurutan (bukan potongan kamera)
 13 rencana      statis dari plan.json: event mulut per baris dialog, kedip di tiap emosi bermata terbuka >4 dtk
Setiap cek -> status PASS / WARN / FAIL / NOT_TESTED (+ alasan). Cek render (crush, alpha) ada di make.py/grade.py.
Hasil: ringkasan + daftar pelanggaran (frame, objek, nilai) + status."""
import json
import math
import sys
from collections import defaultdict

import os

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "engine"))
import qa_rules as QA  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
rep = json.loads(open(argv[0]).read())
out_path = argv[1]
sc = bpy.context.scene
f_a = int(argv[2]) if len(argv) > 2 else 1
f_b = int(argv[3]) if len(argv) > 3 else sc.frame_end
step = int(argv[4]) if len(argv) > 4 else 1
cam = sc.camera
RX, RY = sc.render.resolution_x, sc.render.resolution_y
plan = json.loads(open(bpy.path.abspath("//plan.json")).read())
rigs = [c["name"] for c in plan["characters"] if c.get("rig")]
O = bpy.data.objects
dg = bpy.context.evaluated_depsgraph_get()


def px(p):
    v = world_to_camera_view(sc, cam, p)
    return Vector((v.x * RX, (1 - v.y) * RY)), v.z


def visible(o):
    return not o.hide_render


def mesh_world_pts(o):
    pts = []
    for ob in [o] + list(o.children_recursive):
        if ob.type == "MESH" and visible(ob):
            me = ob.data
            M = ob.matrix_world
            n = len(me.vertices)
            co = np.empty(n * 3); me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            if n > 400:
                co = co[np.linspace(0, n - 1, 400).astype(int)]
            pts += [M @ Vector(c) for c in co]
    return pts


def plane_depth(rig, p):
    m = O[f"cermin_{rig}"].matrix_world.inverted()
    return -(m @ p).y


def seg_at(tl, f):
    for a, b, mode, holder, hs in tl:
        if a <= f < b:
            return mode, holder, hs
    return None


# sprite alpha untuk ray cast wajah
_alpha = {}


def sprite_alpha(o, hit):
    """alpha piksel sprite di titik hit (bidang lokal XZ)"""
    if o.name not in _alpha:
        mat = o.active_material
        img = None
        if mat and mat.use_nodes:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    img = n.image
        if img is None:
            _alpha[o.name] = None
        else:
            a = np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], 4)[..., 3]
            xs = [v.co.x for v in o.data.vertices]; zs = [v.co.z for v in o.data.vertices]
            _alpha[o.name] = (a, min(xs), max(xs), min(zs), max(zs))
    d = _alpha[o.name]
    if d is None:
        return 1.0
    a, x0, x1, z0, z1 = d
    lp = o.matrix_world.inverted() @ hit
    u = (lp.x - x0) / max(1e-6, x1 - x0); v = (lp.z - z0) / max(1e-6, z1 - z0)
    if not (0 <= u <= 1 and 0 <= v <= 1):
        return 0.0
    h, w = a.shape
    return float(a[min(h - 1, int(v * h)), min(w - 1, int(u * w))])


def ray_opaque(origin, target, ignore_prefix):
    """True jika garis kamera->target terhalang benda tak tembus pandang (sprite: cek alpha)"""
    d = target - origin
    dist = d.length; d.normalize()
    o = origin.copy(); travelled = 0.0
    for _ in range(24):
        hit, loc, nor, idx, ob, _m = sc.ray_cast(dg, o, d, distance=dist - travelled - 0.02)
        if not hit:
            return None
        name = ob.name
        is_sprite = any(name.startswith(r + "_") for r in rigs)
        if name.startswith(ignore_prefix) or name.startswith("hujan") or name.startswith("uap") or name.startswith("ngengat") \
                or (is_sprite and sprite_alpha(ob, loc) < 0.5) or name.startswith("bayangan"):
            step_ = (loc - o).length + 0.003
            o = loc + d * 0.003; travelled += step_
            continue
        return name
    return None


V = defaultdict(list)
stats = defaultdict(list)
tested = defaultdict(int)                       # cek -> jumlah sampel yang benar-benar diuji
vis = defaultdict(set)                          # benda -> frame terlihat di bingkai saat dipegang (aturan qa_rules)
cdefs = {c["name"]: c for c in plan["characters"]}
metas = {r: json.loads(open(bpy.path.abspath(f"//chars/{r}/rig.json")).read()) for r in rigs}
U = {r: cdefs[r]["height"] / metas[r]["canvas"][1] for r in rigs}
cuts = {s["f0"] for s in plan.get("shots", [])}
prev_prop_px = {}


def grip_point(holder, nm):
    """titik genggam (dunia) dari lapisan jari depan yang terlihat -> (titik, gaya) | (None, None)"""
    for style, g in metas[holder].get("grip_hand", {}).items():
        ov = O.get(f"{holder}_tangan_{style}_{nm}_f")
        if ov is not None and visible(ov):
            return ov.matrix_world @ Vector((0, 0, -g[1] * U[holder])), style
    return None, None

shots = plan.get("shots", [])
shot_of = lambda f: next((s for s in shots if s["f0"] <= f <= s["f1"]), None)
frames = list(range(f_a, f_b + 1, step))
for f in frames:
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    for pname, tl in rep.get("timeline", {}).items():
        o = O.get(pname)
        st = seg_at(tl, f)
        if o is None or st is None or not visible(o):
            continue
        mode, holder, hs = st
        if mode not in ("hand", "carry") or holder is None:
            continue
        mir = O[f"cermin_{holder}"]
        view_back = O.get(f"{holder}_belakang") is not None and (visible(O[f"{holder}_belakang"]) or
                                                                   (O.get(f"{holder}_belakang_sit") and visible(O[f"{holder}_belakang_sit"])))
        mirror = 1 if mir.matrix_world.to_3x3().determinant() > 0 else -1
        side = hs * mirror
        nm = "kiri" if side < 0 else "kanan"
        pts = mesh_world_pts(o)
        if not pts:
            continue
        # Phase 4.1: hanya benda yang benar-benar di bingkai (semua titik di depan kamera); di luar bingkai = tidak relevan
        PZ = [px(p) for p in pts]
        if min(z for _, z in PZ) <= 0:
            prev_prop_px.pop(pname, None)
            continue
        P2 = [q for q, _ in PZ]
        onscreen = max(p.x for p in P2) > 0 and min(p.x for p in P2) < RX and max(p.y for p in P2) > 0 and min(p.y for p in P2) < RY
        if not onscreen:
            prev_prop_px.pop(pname, None)
            continue
        deps = [plane_depth(holder, p) for p in pts]
        tested["lapisan"] += 1
        if not view_back:
            stats["kedalaman_min_benda_m"].append(min(deps))
            if min(deps) < 0.02:
                # di belakang bidang tokoh: salah HANYA bila badan tokoh benar-benar menutupinya di layar
                # (lengan/tangan di depan benda yang digenggam itu benar)
                Cw = cam.matrix_world.translation
                occ = [ray_opaque(Cw, q, pname) for q, dq in zip(pts, deps) if dq < 0.02]
                bad = [n for n in occ if n and n.startswith(holder + "_") and "tangan" not in n and "lengan" not in n]
                if bad:
                    V["lapisan"].append((f, pname, round(min(deps), 3), bad[0]))
                else:
                    stats["lapisan_belakang_tak_tertutup"].append(f)
            gp, style = grip_point(holder, nm)
            if gp is not None:
                hp, _ = px(gp)
                tested["genggam"] += 1
                back = O.get(f"{holder}_tangan_{style}_{nm}_b")
                if back is not None and not visible(back):
                    V["telapak_genggam_tersembunyi"].append((f, pname, nm, style))
            else:
                hand = O[f"tangan_lengan_{nm}_{holder}"]
                hp, _ = px(hand.matrix_world.translation)
            tested["melayang"] += 1
            cpx = Vector((sum(p.x for p in P2) / len(P2), sum(p.y for p in P2) / len(P2)))
            if pname in prev_prop_px and prev_prop_px[pname][0] == f - 1 and f not in cuts:
                jump = (cpx - prev_prop_px[pname][1]).length
                stats["lompatan_layar_benda_px"].append(jump); tested["temporal"] += 1
                if jump > 0.06 * RY:
                    V["lompatan_benda"].append((f, pname, round(jump, 1)))
            if onscreen:
                prev_prop_px[pname] = (f, cpx)
                vis[pname].add(f)
            x0, x1 = min(p.x for p in P2), max(p.x for p in P2); y0, y1 = min(p.y for p in P2), max(p.y for p in P2)
            dx = max(x0 - hp.x, 0, hp.x - x1); dy = max(y0 - hp.y, 0, hp.y - y1)
            dist = math.hypot(dx, dy)
            # skala: toleransi 2% tinggi layar
            stats["jarak_tangan_ke_benda_px"].append(dist)
            if dist > 0.02 * RY:
                V["melayang" if gp is None else "genggam_meleset"].append((f, pname, round(dist, 1)))
            arm = O.get(f"{holder}_lengan_bawah_{nm}_genggam")
            arm2 = O.get(f"{holder}_lengan_bawah_{nm}_lepas")
            if not ((arm is not None and visible(arm)) or (arm2 is not None and visible(arm2))):
                V["lengan_tersembunyi_saat_memegang"].append((f, pname, nm))
        else:
            stats["kedalaman_maks_benda_belakang_m"].append(max(deps))
            if max(deps) > -0.015:
                V["lapisan_belakang"].append((f, pname, round(max(deps), 3)))
    # sutil di wajan
    for o in O:
        if o.name.startswith("benda_sutil") and visible(o):
            blade = next((c for c in o.children_recursive if c.name.startswith("sutil")), None)
            wok = next((w for w in O if w.name.startswith("wajan")), None)
            if blade and wok:
                tip = blade.matrix_world.translation
                wc = wok.matrix_world.translation
                d_xy = math.hypot(tip.x - wc.x, tip.y - wc.y)
                stats["sutil_jarak_ke_pusat_wajan_m"].append(d_xy)
                tested["sutil"] += 1
                if d_xy > 0.17 or tip.z < wc.z - 0.2 or tip.z > wc.z + 0.12:
                    V["sutil_di_luar_wajan"].append((f, round(d_xy, 3), round(tip.z - wc.z, 3)))
    # dudukan jangkar dunia (kursi/sofa/bangku/jok): pantat logis (tanpa presentasi) di tinggi jangkar + di atas pusatnya
    for r in rigs:
        for sa in cdefs[r].get("rig_acts", []):
            jk = sa.get("kursi_jangkar") if sa["type"] == "sit" else None
            if not jk or not (sa["f0"] <= f < sa.get("f1", 10 ** 9)):
                continue
            meta = metas[r]; u = U[r]
            butt_w = O[f"cermin_{r}"].matrix_world @ Vector((0, 0, (meta["canvas"][1] - meta["seat_y"]) * u))
            Ci = cam.matrix_world.translation
            k_ = O[f"presentasi_{r}"].scale.x if O.get(f"presentasi_{r}") else 1.0
            lg = Ci + (butt_w - Ci) / k_
            dz = lg.z - jk["pos"][2]
            dxy = math.hypot(lg.x - jk["pos"][0], lg.y - jk["pos"][1])
            tested["dudukan"] += 1
            stats["jangkar_selisih_tinggi_cm"].append(abs(dz) * 100); stats["jangkar_selisih_datar_cm"].append(dxy * 100)
            if abs(dz) > 0.02 or dxy > jk.get("lebar", 0.2):
                V["pantat_tidak_di_dudukan"].append((f, r, jk["name"], round(dz * 100, 1), round(dxy * 100, 1)))
    # dingklik
    for r in rigs:
        st_o = O.get(f"dingklik_{r}")
        if st_o is None or not visible(st_o):
            continue
        seat = next((c for c in st_o.children if c.name.startswith("dudukan")), None)
        pts = mesh_world_pts(seat)
        if not pts:
            continue
        dmax = max(plane_depth(r, p) for p in pts)
        stats["dingklik_kedalaman_maks_m"].append(dmax)
        if dmax > -0.01:
            V["dingklik_memotong_tokoh"].append((f, r, round(dmax, 3)))
        top = max(p.z for p in pts)
        meta = metas[r]; u = U[r]
        cx_ = sum(p.x for p in pts) / len(pts); cy_ = sum(p.y for p in pts) / len(pts)
        butt_w = O[f"cermin_{r}"].matrix_world @ Vector((0, 0, (meta["canvas"][1] - meta["seat_y"]) * u))
        b2, _ = px(butt_w); t2, _ = px(Vector((cx_, cy_, top)))
        up_w = O[f"cermin_{r}"].matrix_world @ Vector((0, 0, (meta["canvas"][1] - meta["seat_y"] + 100) * u))
        ppc = abs(px(up_w)[0].y - b2.y) / 100.0                        # px layar per px kanvas tokoh (skala shot)
        d_c = (b2.y - t2.y) / max(ppc, 1e-6)                           # selisih dalam px KANVAS: + = pantat di bawah dudukan
        Ci = cam.matrix_world.translation                              # fisik: buang presentasi (skala thd kamera)
        k_ = O[f"presentasi_{r}"].scale.x if O.get(f"presentasi_{r}") else 1.0
        logical_z = (Ci + (butt_w - Ci) / k_).z
        stats["dudukan_selisih_fisik_cm"].append(abs(logical_z - top) * 100)
        if not (0 <= b2.x <= RX and 0 <= b2.y <= RY):                  # pantat di luar bingkai: hanya cek fisik
            if abs(logical_z - top) > 0.02:
                V["pantat_tidak_di_dudukan"].append((f, r, None, round((logical_z - top) * 100, 1)))
            tested["dudukan"] += 1
            continue
        tested["dudukan"] += 1
        stats["dudukan_selisih_kanvas_px"].append(abs(d_c))
        if abs(logical_z - top) > 0.02 or abs(d_c) > 25:
            V["pantat_tidak_di_dudukan"].append((f, r, round(d_c, 1), round((logical_z - top) * 100, 1)))
    # tembus volume tubuh: silinder badan (jari-jari ~0.15 m, dari lutut s/d bahu) vs verteks objek 3D
    if f % 10 == 0 or f == frames[0]:
        for r in rigs:
            root = O[r]
            cdef = [c for c in plan["characters"] if c["name"] == r][0]
            meta = json.loads(open(bpy.path.abspath(f"//chars/{r}/rig.json")).read())
            u = cdef["height"] / meta["canvas"][1]
            M = O[f"cermin_{r}"].matrix_world
            z_sh = (M @ Vector((0, 0, (meta["canvas"][1] - 760) * u))).z
            z_lo = (M @ Vector((0, 0, (meta["canvas"][1] - 1040) * u))).z
            c = root.matrix_world.translation
            rad = 0.15 * cdef["height"] / 1.75
            for o in O:
                if o.type != "MESH" or not visible(o) or o.name.startswith(tuple(rigs)) or o.name.startswith(("benda_", "dingklik", "bayangan", "hujan", "uap", "daun", "ngengat", "genangan")):
                    continue
                if o.parent and (o.parent.name.startswith(("benda_", "dingklik")) or (o.parent.parent and o.parent.parent.name.startswith("benda_"))):
                    continue
                bb = [o.matrix_world @ Vector(v) for v in o.bound_box]
                if min(v.x for v in bb) > c.x + rad or max(v.x for v in bb) < c.x - rad or min(v.y for v in bb) > c.y + rad \
                        or max(v.y for v in bb) < c.y - rad or min(v.z for v in bb) > z_sh or max(v.z for v in bb) < z_lo:
                    continue
                me = o.data; n = len(me.vertices)
                co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
                Mw = np.array(o.matrix_world)
                w = co @ Mw[:3, :3].T + Mw[:3, 3]
                inside = (np.hypot(w[:, 0] - c.x, w[:, 1] - c.y) < rad) & (w[:, 2] > z_lo) & (w[:, 2] < z_sh)
                # kotak besar (sedikit verteks) -> uji juga titik tengah sisi lewat bbox lokal
                if not inside.any() and n <= 64:
                    lb = [Vector(v) for v in o.bound_box]
                    g = [Mw[:3, :3] @ np.array([x, y, z]) + Mw[:3, 3] for x in np.linspace(lb[0].x, lb[6].x, 9)
                         for y in np.linspace(lb[0].y, lb[6].y, 9) for z in np.linspace(lb[0].z, lb[6].z, 5)]
                    g = np.array(g)
                    inside = (np.hypot(g[:, 0] - c.x, g[:, 1] - c.y) < rad) & (g[:, 2] > z_lo) & (g[:, 2] < z_sh)
                if inside.any():
                    V["tembus_tubuh"].append((f, r, o.name, int(inside.sum())))
            tested["tembus"] += 1
    # arah pandang saat memasak/makan
    for r in rigs:
        acts = [a for a in cdefs[r].get("rig_acts", []) if a["type"] in ("cook", "eat") and a["f0"] <= f < a.get("f1", 10 ** 9)]
        if any(a["type"] == "look" and a["f0"] <= f < a.get("f1", 10 ** 9) for a in cdefs[r].get("rig_acts", [])):
            continue                                                  # aksi 'lihat' eksplisit dari cerita: arah pandang sah
        eyes = O.get(f"mata_{r}")
        if not acts or eyes is None or "rest" not in eyes or not visible(O.get(f"{r}_kepala", O[f"cermin_{r}"])):
            continue
        if any(visible(o) for n, o in O.items() if n.startswith(f"{r}_belakang")):
            continue
        a = acts[0]
        if a["type"] == "eat":
            continue                                                  # makan: pandang ke piring hanya di fase ambil (dicatat di laporan)
        off = Vector(eyes.location[:]) - Vector((eyes["rest"][0], 0, eyes["rest"][1]))
        down = any(visible(o) for n, o in O.items() if n.startswith(f"{r}_mata_bawah"))
        tested["pandang"] += 1
        ok = down or off.z < -1e-4
        stats["pandang_ke_bawah_saat_masak"].append(1.0 if ok else 0.0)
        if not ok:
            V["pandang_ke_kamera_saat_masak"].append((f, r, round(off.x, 4), round(off.z, 4)))
    # efek di depan wajah subjek
    s0 = shot_of(f)
    if s0 and s0["subjek"] in rigs and (f % 5 == 0 or step >= 5):
        r = s0["subjek"]; meta = metas[r]; u = U[r]
        M = O[f"cermin_{r}"].matrix_world
        fc = M @ Vector((0, -0.02, (meta["canvas"][1] - meta.get("eye", [500, 455])[1]) * u))
        fpx, fz = px(fc); edge, _ = px(M @ Vector((190 * u, -0.02, (meta["canvas"][1] - meta.get("eye", [500, 455])[1]) * u)))
        rr = abs(edge.x - fpx.x)
        dc = (fc - cam.matrix_world.translation).length
        tested["efek_wajah"] += 1
        for o in O:
            if not (o.name.startswith("daun") and not o.name.startswith("daun_") or o.name.startswith("uap")) or not visible(o):
                continue
            if o.get("jaga_wajah", 1.0) < 0.5:
                continue
            P = o.matrix_world.translation
            if (P - cam.matrix_world.translation).length >= dc:
                continue
            q, z = px(P)
            if z > 0 and (q - fpx).length < rr:
                V["efek_menutupi_wajah"].append((f, r, o.name))
    # wajah subjek terhalang (per shot, setiap 5 frame)
    s = shot_of(f)
    if s and s["subjek"] in rigs and (f % 5 == 0 or step >= 5):
        r = s["subjek"]
        if visible(O[f"{r}_wajah"]) or visible(O.get(f"{r}_wajah_q", O[f"{r}_wajah"])) or visible(O.get(f"{r}_wajah_s", O[f"{r}_wajah"])):
            meta = json.loads(open(bpy.path.abspath(f"//chars/{r}/rig.json")).read())
            u = [c for c in plan["characters"] if c["name"] == r][0]["height"] / meta["canvas"][1]
            M = O[f"cermin_{r}"].matrix_world
            W, H = meta["canvas"]
            blocked, n = [], 0
            for cx in (380, 500, 620):
                for cy in (380, 470, 590):
                    p = M @ Vector(((cx - W / 2) * u, -0.02, (H - cy) * u))
                    v = world_to_camera_view(sc, cam, p)
                    if not (0 <= v.x <= 1 and 0 <= v.y <= 1 and v.z > 0):
                        continue
                    n += 1
                    hit = ray_opaque(cam.matrix_world.translation, p, r + "_")
                    if hit:
                        blocked.append(hit)
            if n:
                frac = len(blocked) / n
                stats[f"wajah_terhalang_shot{s['n']}"].append(frac); tested["wajah"] += 1
                if frac > 0.12:
                    V["wajah_terhalang"].append((f, s["n"], r, round(frac, 2), sorted(set(blocked))[:4]))

# --- cek statis rencana (plan.json): mulut & kedip
for d in plan.get("dialogue", []):
    tested["rencana_mulut"] += 1
    if not d.get("n_event_buka"):
        V["dialog_tanpa_gerak_mulut"].append((d["baris"], d["tokoh"], d["f0"], d["f1"]))
for c in plan["characters"]:
    pf = c.get("perf")
    if not pf:
        continue
    ev = sorted(c.get("events", []))
    var = metas.get(c["name"], {}).get("variants", {})
    for (fa, v), nxt in zip(ev, ev[1:] + [(plan.get("end", 10 ** 6) + 1, None)]):
        fb = nxt[0]
        eyes_v = (var.get(v) or {}).get("eyes") if isinstance(var, dict) else None
        if eyes_v in ("open", "wide") and fb - fa > 120:
            tested["kedip"] += 1
            n = sum(1 for ff, val in pf.get("mata", []) if val == "closed" and fa <= ff < fb)
            if n == 0:
                V["emosi_tanpa_kedip"].append((c["name"], v, fa, fb))

RULES = [  # (cek, kunci pelanggaran, kategori, ambang WARN (jumlah), ambang FAIL (jumlah))
    ("lapisan", ["lapisan", "lapisan_belakang"], "geometri", 1, 6),
    ("melayang", ["melayang"], "layar", 1, 6),
    ("genggam", ["genggam_meleset", "telapak_genggam_tersembunyi"], "layar", 1, 10),
    ("lapisan", ["lengan_tersembunyi_saat_memegang"], "layar", 1, 10),
    ("sutil", ["sutil_di_luar_wajan"], "geometri", 1, 5),
    ("dudukan", ["pantat_tidak_di_dudukan", "dingklik_memotong_tokoh"], "geometri", 1, 6),
    ("tembus", ["tembus_tubuh"], "geometri", 1, 4),
    ("wajah", ["wajah_terhalang"], "layar", 1, 3),
    ("pandang", ["pandang_ke_kamera_saat_masak"], "performa", 3, 15),
    ("efek_wajah", ["efek_menutupi_wajah"], "layar", 1, 4),
    ("temporal", ["lompatan_benda"], "temporal", 1, 3),
    ("rencana_mulut", ["dialog_tanpa_gerak_mulut"], "rencana", 1, 1),
    ("kedip", ["emosi_tanpa_kedip"], "rencana", 1, 2),
]
status = {}
for chk, keys, cat, w, fl in RULES:
    n = sum(len(V.get(k, [])) for k in keys)
    name = f"{chk}:{'+'.join(keys)}"
    if not tested.get(chk):
        if chk == "temporal" and step > 1:
            status[name] = {"status": "NOT_TESTED", "kategori": cat, "alasan": "butuh frame berurutan (langkah 1)"}
        else:
            status[name] = {"status": "NOT_APPLICABLE", "kategori": cat, "alasan": "tidak ada sampel yang relevan di rentang frame ini"}
    else:
        st_ = "FAIL" if n >= fl else ("WARN" if n >= w else "PASS")
        status[name] = {"status": st_, "kategori": cat, "pelanggaran": n, "sampel": tested[chk]}
# Phase 4.1-A4: genggam semantik dari interaksi.json, hanya frame yang benda-nya TERLIHAT saat dipegang
full = step == 1 and f_a <= 1 and f_b >= plan.get("end", f_b)
for n, pr in rep.get("props", {}).items():
    rows = rep.get("per_frame", {}).get(n, [])
    fr = vis.get("benda_" + n, set())
    if not full:
        status[f"orientasi_genggam:{n}"] = {"status": "NOT_TESTED", "kategori": "genggam", "alasan": "butuh semua frame (langkah 1)"}
        continue
    for key, res_ in (("orientasi_genggam", QA.orientation(rows, pr.get("toleransi_orientasi_derajat") or 15, fr)),
                      ("skala_fisik_benda", QA.physical_scale(rows, pr.get("skala_min_profil", 0.9), fr)),
                      ("tekuk_pergelangan", QA.wrist(pr.get("tekuk_pergelangan_per_frame", {}), fr)),
                      # Phase 4.2-A: inversi bertanda, kontak mulut, geser presentasi, tabrakan dunia, pergelangan kontak
                      ("inversi_genggam", QA.grip_inversion(pr.get("terbalik_tanpa_izin_frame", []), fr)),
                      ("kontak_mulut", QA.mouth_contact(pr.get("kontak_mulut_per_frame", {}), fr)),
                      ("geser_presentasi", QA.presentation_shift(pr.get("geser_presentasi_per_frame", {}),
                                                                 pr.get("geser_maks_profil_m"), fr)),
                      ("tabrakan_dunia", QA.world_collision(pr.get("tabrakan_dunia_per_frame", {}), fr)),
                      ("pergelangan_fase_kontak", QA.contact_wrist(pr.get("tekuk_pergelangan_per_frame", {}),
                                                                    pr.get("kontak_mulut_per_frame", {}), frames=fr))):
        status[f"{key}:{n}"] = {**res_, "kategori": "genggam"}
if full:
    allvis = set().union(*vis.values()) if vis else set()
    status["serah_terima"] = {**QA.handover(rep.get("serah_terima", [])), "kategori": "genggam"}
    status["serah_terima_tabrakan"] = {**QA.handover_collision(rep.get("serah_terima", [])), "kategori": "genggam"}
    status["cabang_siku"] = {**QA.elbow_branch(rep.get("baur_cabang_siku", []), allvis), "kategori": "temporal"}
    status["transisi_kepemilikan"] = {**QA.transitions(rep.get("transisi_kepemilikan", []), allvis), "kategori": "temporal"}
for chk in ("render_crush", "render_alpha", "audio_sinkron"):
    status[chk] = {"status": "NOT_TESTED", "kategori": "render", "alasan": "diuji di luar Blender: scripts/dev/qa_render.py"}

summary = {}
for k, v in stats.items():
    summary[k] = {"min": round(min(v), 4), "maks": round(max(v), 4), "rata2": round(sum(v) / len(v), 4), "n": len(v)}
res = {"frame": [f_a, f_b, step], "ringkasan": summary,
       "jumlah_pelanggaran": {k: len(v) for k, v in V.items()},
       "pelanggaran": {k: v[:60] for k, v in V.items()},
       "lompatan_benda_di_potongan_kamera_m": rep.get("lompatan_di_potongan_kamera_m"),
       "ik_meleset": len(rep.get("ik_miss", [])),
       "status": status,
       "status_ringkas": QA.summarize(status),
       "efek_jaga_wajah_build": rep.get("efek_jaga_wajah"), "build_id": rep.get("build_id"),
       "catatan": "PASS validator bukan bukti visual: lihat still diagnostik dengan build_id yang sama."}
open(out_path, "w").write(json.dumps(res, indent=1, default=str))
print("VALIDASI", json.dumps(res["jumlah_pelanggaran"]), json.dumps(res["status_ringkas"]))
