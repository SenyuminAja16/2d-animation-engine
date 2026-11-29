"""Solver kamera sadar-halangan (Phase 3, bagian 9). Dipanggil blender_build.py SETELAH latar & kunci kamera dibuat,
SEBELUM tokoh dibangun (tampak tokoh bergantung pada posisi kamera).

Untuk setiap shot dengan subjek tokoh, kamera boleh diputar sedikit mengelilingi titik bidik (yaw) dan dinaikkan,
mencari perubahan TERKECIL yang membuat:
  - wajah subjek tidak terhalang geometri (tiang gerobak, kanopi, motor) -> scene.ray_cast
  - wajah subjek tidak tertutup kepala/badan tokoh lain (model analitik: bola kepala + kotak badan)
  - (lewat bahu) kepala tokoh latar depan tidak menutupi lebih dari ~30% lebar layar
Ruang gerak: yaw +-30 derajat, naik 0..0.25 m. Semua perubahan dicatat di laporan."""
import json
import math
from pathlib import Path

import bpy
import kit_anchors
from mathutils import Matrix, Vector

HX, HY, HR = 500, 430, 325           # kepala di kanvas (chars.py); jari-jari termasuk helm/rambut/kopiah
FACE_SHOTS = ("medium", "mcu", "closeup")      # shot yang wajah subjeknya harus terlihat
AWAY_MAX = 110.0                                  # sudut hadap subjek vs arah kamera: 90 = profil (wajah terlihat); >110 = 3/4 belakang
YAWS = [0, 5, -5, 10, -10, 15, -15, 20, -20, 25, -25, 30, -30]
LIFTS = [0.0, 0.1, 0.2]
TRUCKS = [0.0, 0.1, -0.1, 0.2, -0.2, 0.3, -0.3]   # geser kamera + titik bidik ke samping (m)
FG_MIN = 0.12                         # ... dan minimal ~12% agar tetap terbaca sebagai lewat bahu
FG_MAX = 0.30                         # porsi lebar layar maksimum untuk kepala tokoh latar depan (OTS)
# Phase 4D-D6: komposisi
SUB_BAND = (-0.37, -0.15)             # pita subtitle (NDC y; captions.py posisi 640 px dari bawah)
LEAD_X = 0.35                         # wajah lebih jauh dari ini ke arah hadapnya -> ruang depan sempit


def _chars(plan):
    out = []
    for c in plan["characters"]:
        meta_p = Path(plan["chars_dir"]) / c["name"] / "rig.json"
        if not c.get("rig") or not meta_p.exists():
            continue
        meta = json.loads(meta_p.read_text())
        u = c["height"] / meta["canvas"][1]
        sits = [(a["f0"], a.get("f1", 10 ** 9)) for a in c.get("rig_acts", []) if a["type"] == "sit"]
        out.append({"name": c["name"], "loc": c["loc"], "u": u, "meta": meta, "sits": sits, "facing": c.get("facing") or [],
                    "events": c.get("events") or [],
                    "points": [(a["f0"], a.get("f1", a["f0"] + 48), a["ke"]) for a in c.get("rig_acts", [])
                               if a["type"] == "point" and a.get("ke")]})
    return out


def _visible(ch, f):
    """hidden ('hide' action / outside 'tampil') -> state 'none': such a character must not drive the framing"""
    st = [v for fe, v in ch.get("events", []) if fe <= f]
    return not st or st[-1] != "none"


def _pos(ch, f):
    """root position at frame f, LINEAR between loc keys exactly like bl_rig keys it (was: last key = a walking
    character was framed where the walk started)"""
    loc = sorted(ch["loc"], key=lambda l: l[0])
    if f <= loc[0][0]:
        return Vector(loc[0][1:4])
    for (f0, *a), (f1, *b) in zip(loc, loc[1:]):
        if f0 <= f <= f1:
            t = (f - f0) / (f1 - f0) if f1 > f0 else 1.0
            return Vector(a).lerp(Vector(b), t)
    return Vector(loc[-1][1:4])


def _head(ch, f):
    m, u = ch["meta"], ch["u"]
    drop = m["sit_drop"] if any(a <= f < b for a, b in ch["sits"]) else 0
    p = _pos(ch, f)
    hy, hr = (m["head"][1], m["head"][2] * HR / 290.0) if m.get("head") else (HY, HR)   # 325/290: hair/helmet margin
    sh = m.get("shoulder_y", 760)
    return Vector((p.x, p.y, p.z + (m["foot_y"] - hy - drop) * u)), hr * u, p, (m["foot_y"] - sh - drop) * u


def _ray_sphere(o, d, c, r, tmax):
    oc = o - c
    b = oc.dot(d); cc = oc.dot(oc) - r * r
    disc = b * b - cc
    if disc < 0:
        return False
    t = -b - math.sqrt(disc)
    return 0.02 < t < tmax


def _ray_body(o, d, base, top_z, half, tmax):
    """kotak badan tegak (lebar 2*half) di sekitar akar tokoh"""
    tmin_, tmax_ = 0.0, tmax
    lo = Vector((base.x - half, base.y - half, base.z)); hi = Vector((base.x + half, base.y + half, base.z + top_z))
    for i in range(3):
        if abs(d[i]) < 1e-9:
            if o[i] < lo[i] or o[i] > hi[i]:
                return False
            continue
        t1, t2 = (lo[i] - o[i]) / d[i], (hi[i] - o[i]) / d[i]
        if t1 > t2:
            t1, t2 = t2, t1
        tmin_, tmax_ = max(tmin_, t1), min(tmax_, t2)
        if tmin_ > tmax_:
            return False
    return tmin_ > 0.02


def _cam_mat(pos, tgt):
    q = (tgt - pos).to_track_quat("-Z", "Y")
    return Matrix.Translation(pos) @ q.to_matrix().to_4x4()


def _project(cam_d, Mc, p, aspect):
    """-> (x, y) NDC [-1,1], z depan"""
    lp = Mc.inverted() @ p
    if lp.z >= -1e-4:
        return None
    sw = cam_d.sensor_width
    fx = cam_d.lens / sw * 2                 # sensor_fit AUTO, potret: sensor_width memetakan sisi panjang
    x = lp.x / -lp.z * fx
    y = lp.y / -lp.z * fx
    if aspect < 1:                           # potret: sisi panjang = tinggi
        return (x / aspect, y)
    return (x, y * aspect)


def solve(plan, cam, sc):
    chars = _chars(plan)
    byname = {c["name"]: c for c in chars}
    dg = bpy.context.evaluated_depsgraph_get()
    aspect = sc.render.resolution_x / sc.render.resolution_y
    keys = plan["camera"]
    report = []
    changed = {}
    for s in plan.get("shots", []):
        subj = byname.get(s.get("subjek"))
        if subj is None and s.get("kamera") in ("establishing", "ending") and chars:
            subj = chars[0]                                   # pembuka/penutup: lindungi wajah semua tokoh
        if subj is None:
            continue
        idx = [i for i, k in enumerate(keys) if s["f0"] <= k[0] <= s["f1"]]
        if not idx:
            continue
        fg_chars = []
        if s.get("kamera") == "ots" and byname.get(s.get("ke_arah")):    # lewat bahu: wajah = tokoh tujuan, depan = subjek
            fg_chars = [subj]
            subj = byname[s["ke_arah"]]
        faces = [subj] + ([c for c in chars if c is not subj] if s.get("kamera") in ("establishing", "ending", "full", "wide") else [])

        def _xf(pos, tgt, yaw, lift, tr):
            v = Matrix.Rotation(math.radians(yaw), 3, "Z") @ (pos - tgt)
            sd = Vector((0, 0, 1)).cross(v); sd.z = 0
            sd = sd.normalized() * tr if sd.length > 1e-6 else Vector()
            return tgt + v + Vector((0, 0, lift)) + sd, tgt + sd

        samples = [keys[i] for i in idx]
        if len(idx) >= 2:                                         # sampel tengah shot: halangan temporal
            a_, b_ = keys[idx[0]], keys[idx[-1]]
            samples.insert(1, [(a_[0] + b_[0]) // 2, [(x + y) / 2 for x, y in zip(a_[1], b_[1])],
                               [(x + y) / 2 for x, y in zip(a_[2], b_[2])], (a_[3] + b_[3]) / 2, a_[4]])
        comp_shot = s.get("kamera") not in ("establishing", "ending", "insert")

        def comp(P, Mc, f):
            """penalti komposisi: wajah di pita subtitle, ruang depan sempit; + cakupan kepala (metrik)"""
            hc, hr, base, _ = _head(subj, f)
            c0 = _project(cam.data, Mc, hc, aspect)
            if c0 is None:
                return 0.0, 0.0, 0.0, 0.0, 0.0
            side = Vector((0, 0, 1)).cross(P - hc); side.z = 0
            c1 = _project(cam.data, Mc, hc + (side.normalized() * hr if side.length > 1e-6 else Vector()), aspect)
            cov = abs(c1[0] - c0[0]) if c1 else 0.0
            sub_p = 0.6 if SUB_BAND[0] < c0[1] < SUB_BAND[1] else 0.0
            lead = 0.0
            away = 0.0
            fac = [t for kf, t in subj["facing"] if kf <= f]
            if fac and fac[-1]:
                tx, ty = fac[-1]
                vf = Vector((tx - hc.x, ty - hc.y, 0)); vc = Vector((P.x - hc.x, P.y - hc.y, 0))
                if vf.length > 1e-4 and vc.length > 1e-4:          # Phase 4.2-D: sudut hadap subjek vs arah ke kamera
                    away = math.degrees(vf.angle(vc))
                ct = _project(cam.data, Mc, Vector((tx, ty, hc.z)), aspect)
                if ct is not None:
                    dx = ct[0] - c0[0]
                    if dx * c0[0] > 0 and abs(c0[0]) > LEAD_X:       # menghadap ke tepi bingkai yang dekat
                        lead = (abs(c0[0]) - LEAD_X) * 1.5
            return sub_p, lead, cov, c0[1], away

        def cost(yaw, lift, tr=0.0):
            occ_n = occ_t = 0; fg = 0.0; hits = set(); cutp = 0.0; subp = lead = 0.0; covs = []; away_deg = 0.0
            for smp in samples:
                f, pos, tgt, lens, _ = smp
                P, tgt = _xf(Vector(pos), Vector(tgt), yaw, lift, tr)
                cam.data.lens = lens
                Mc = _cam_mat(P, tgt)
                for fc_ in faces:
                    hc, hr, base, _ = _head(fc_, f)
                    fwd = (P - hc); fwd.z = 0; fwd.normalize()
                    side = Vector((0, 0, 1)).cross(fwd)
                    face = hc + fwd * hr * 0.8
                    for a in (-0.55, -0.35, -0.15, 0.0, 0.15, 0.35, 0.55):          # rapat: tiang tipis tetap terdeteksi
                        for b in (-0.62, -0.45, -0.15, 0.1, 0.35):                 # sampai mulut & dagu
                            q = face + side * a * hr + Vector((0, 0, b * hr))
                            d = q - P; dist = d.length; d.normalize()
                            occ_t += 1
                            hit, loc, _, _, ob, _ = sc.ray_cast(dg, P, d, distance=dist - 0.03)
                            if hit and not ob.name.startswith(("hujan", "uap", "ngengat", "daun", "tali")):
                                occ_n += 1; hits.add(ob.name.split(".")[0]); continue
                            for o in [c for c in chars if c is not fc_ and c not in fg_chars] + [c for c in fg_chars if c is not fc_]:
                                oh, orr, ob_, top = _head(o, f)
                                if _ray_sphere(P, d, oh, orr, dist) or _ray_body(P, d, ob_, top, 0.17, dist):
                                    occ_n += 1; hits.add(o["name"]); break
                if comp_shot:
                    sp_, ld_, cv_, _, aw_ = comp(P, Mc, f)
                    subp = max(subp, sp_); lead = max(lead, ld_); covs.append(round(cv_, 3)); away_deg = max(away_deg, aw_)
                if s.get("kamera") not in ("establishing", "ending", "insert"):    # papan nama terpotong tepi bingkai
                    for a_ in kit_anchors.ANCHORS:
                        if a_["kind"] != "papan":
                            continue
                        cs = [_project(cam.data, Mc, Vector(c), aspect) for c in a_["corners"]]
                        if any(c is None for c in cs):
                            continue
                        x0, x1 = min(c[0] for c in cs), max(c[0] for c in cs)
                        y0, y1 = min(c[1] for c in cs), max(c[1] for c in cs)
                        area = max(1e-6, (x1 - x0) * (y1 - y0))
                        vis = max(0, min(1, x1) - max(-1, x0)) * max(0, min(1, y1) - max(-1, y0)) / area
                        if 0.05 < vis < 0.9:
                            cutp = max(cutp, min(vis, 1 - vis))
                if s.get("kamera") == "ots":
                    hc, hr, base, _ = _head(subj, f)
                    fwd = (P - hc); fwd.z = 0; fwd.normalize()
                    side = Vector((0, 0, 1)).cross(fwd)
                    for o in fg_chars:
                        oh, orr, _, _ = _head(o, f)
                        c0 = _project(cam.data, Mc, oh, aspect)
                        c1 = _project(cam.data, Mc, oh + side * orr, aspect)
                        if c0 and c1:
                            r_ = abs(c1[0] - c0[0])                    # jari-jari kepala (NDC)
                            vis = max(0.0, min(1.0, c0[0] + r_) - max(-1.0, c0[0] - r_)) / 2   # porsi lebar layar yang tertutup
                            fg = max(fg, vis)
            occ = occ_n / max(1, occ_t)
            pen = max(0.0, fg - FG_MAX) * 10
            if s.get("kamera") == "ots":                       # bahu depan harus tetap membingkai (bukan hilang)
                pen += max(0.0, FG_MIN - fg) * 8
            pen += 1.0 if occ > 0.02 else 0.0                    # wajah terpotong benda (tiang!) = tidak diterima bila ada opsi bersih
            pen += subp + lead
            if s.get("kamera") in FACE_SHOTS:                    # Phase 4.2-D: wajah subjek berpaling dari kamera
                pen += max(0.0, away_deg - AWAY_MAX) / 30 * 1.5
            return (occ * 10 + pen + cutp * 1.5 + abs(yaw) / 90 + lift / 0.75 + abs(tr) / 0.6, occ, fg, sorted(hits), cutp,
                    {"wajah_di_pita_subtitle": subp > 0, "ruang_depan_penalti": round(lead, 3), "cakupan_kepala_ndc": covs,
                     "arah_wajah_thd_kamera_derajat": round(away_deg, 1)})

        base = cost(0, 0.0)
        grid = []
        best = (base[0], 0, 0.0, 0.0, base)
        ots_bad = s.get("kamera") == "ots" and (base[2] > FG_MAX or base[2] < FG_MIN)   # Phase 4D: juga bila bahu depan terlalu kecil
        if base[1] > 0.02 or base[4] > 0.05 or ots_bad or base[5]["wajah_di_pita_subtitle"] or base[5]["ruang_depan_penalti"] > 0 \
                or (s.get("kamera") in FACE_SHOTS and base[5]["arah_wajah_thd_kamera_derajat"] > AWAY_MAX):
            for tr in (TRUCKS if s.get("kamera") in ("ots", "medium", "mcu", "closeup", "full") else [0.0]):
                for lift in LIFTS:
                    for yaw in YAWS:
                        c = cost(yaw, lift, tr)
                        if s.get("kamera") == "ots" and c[1] < 0.02:
                            grid.append((yaw, lift, tr, round(c[1], 3), round(c[2], 2), round(c[0], 3)))
                        if c[0] < best[0] - 1e-6:
                            best = (c[0], yaw, lift, tr, c)
        _, yaw, lift, tr, c = best
        report.append({"shot": s["n"], "kamera": s["kamera"], "subjek": subj["name"],
                       "awal": {"wajah_terhalang": round(base[1], 2), "kepala_depan_lebar": round(base[2], 2), "penghalang": base[3],
                                "papan_terpotong": round(base[4], 2), **base[5]},
                       "pilih": {"yaw_derajat": yaw, "naik_m": lift, "geser_m": tr},
                       "akhir": {"wajah_terhalang": round(c[1], 2), "kepala_depan_lebar": round(c[2], 2), "penghalang": c[3],
                                 "papan_terpotong": round(c[4], 2), **c[5]}, **({"kisi": grid} if grid else {})})
        if yaw or lift or tr:
            for i in idx:
                f, pos, tgt, lens, fs = keys[i]
                P, T = _xf(Vector(pos), Vector(tgt), yaw, lift, tr)
                keys[i] = [f, list(P), list(T), lens, fs]
                changed[f] = keys[i]
    return report, changed


# ------------------------------------------------------------------ Phase 4.2-C: komposisi per tipe shot
# Target (NDC potret, y +1 = atas bingkai). 'tinggi' = porsi tinggi bingkai yang diisi kelompok subjek (kepala->bawah
# yang relevan), 'pusat_y' = letak vertikal pusat kelompok, 'kepala_y' = puncak kepala (headroom), 'mata_y' = garis
# mata (sepertiga atas). Bawah kelompok: 'kaki' | 'pinggang' | 'dada'. Toleransi: koreksi hanya bila di luar pita.
FRAME_SPEC = {
    "establishing": {"bawah": "kaki", "tinggi": (0.34, 0.60), "pusat_y": (-0.24, 0.05), "kelompok": True},
    "ending":       {"bawah": "kaki", "tinggi": (0.30, 0.60), "pusat_y": (-0.24, 0.05), "kelompok": True},
    "wide":         {"bawah": "kaki", "tinggi": (0.30, 0.55), "pusat_y": (-0.24, 0.05), "kelompok": True},
    "full":         {"bawah": "kaki", "tinggi": (0.55, 0.82), "kepala_y": (0.55, 0.84)},
    "medium":       {"bawah": "pinggang", "tinggi": (0.40, 0.78), "kepala_y": (0.58, 0.86)},
    "mcu":          {"bawah": "dada", "mata_y": (0.22, 0.45)},
    "closeup":      {"bawah": "dada", "mata_y": (0.18, 0.42)},
}
# 'balanced' (Style 01 default with slim characters, 2026-11-28): the environment and the story object share the frame
# -- establishing/wide 20-36 % of frame height, two-shot/medium 50-70 %, full 45-68 %; eyes on the upper third
FRAME_SPEC_BALANCED = {
    "establishing": {"bawah": "kaki", "tinggi": (0.20, 0.36), "pusat_y": (-0.30, 0.0), "kelompok": True},
    "ending":       {"bawah": "kaki", "tinggi": (0.22, 0.42), "pusat_y": (-0.28, 0.02), "kelompok": True},
    "wide":         {"bawah": "kaki", "tinggi": (0.20, 0.38), "pusat_y": (-0.30, 0.0), "kelompok": True},
    "full":         {"bawah": "kaki", "tinggi": (0.45, 0.68), "kepala_y": (0.45, 0.80)},
    "medium":       {"bawah": "pinggang", "tinggi": (0.50, 0.70), "kepala_y": (0.50, 0.80)},
    "mcu":          {"bawah": "dada", "tinggi": (0.65, 0.85), "mata_y": (0.25, 0.45)},     # head + chest fill the frame
    "closeup":      {"bawah": "dada", "tinggi": (0.75, 0.92), "mata_y": (0.20, 0.42)},
}
LENS_RANGE = (20.0, 85.0)
ZOOM_MAX = 1.7                                   # koreksi lensa maksimum (x) agar perspektif shot tetap dikenali
X_SAFE = 0.86                                    # tepi kepala kelompok harus di dalam |x| <= X_SAFE (NDC)
DOLLY_MIN = 1.3                                  # dolly maju berhenti sekian meter dari subjek terdekat


def _safe_x(plan, ys, hr=0.0):
    """horizontal safe band (NDC) for heads whose centres sit at NDC heights ys (mobile adaptive composition,
    2026-11-29): the centre crop of the tallest PROTECTED phone (fill mode) and, for heads at the height of a side
    overlay (YouTube Shorts right rail), its inner edge. Without a platform: the classic symmetric X_SAFE."""
    sa = plan.get("safe_area")
    if not sa:
        return -X_SAFE, X_SAFE
    u0, u1 = sa.get("crop", [0.0, 1.0])
    xl, xr = max(-X_SAFE, 2 * u0 - 1), min(X_SAFE, 2 * u1 - 1)
    for kind, (a, b, c, d) in sa.get("zones") or []:
        y_lo, y_hi = 1 - 2 * d, 1 - 2 * b                       # zone height band in NDC
        if kind == "top_nav":                                   # full-width bands are vertical limits (_safe_top)
            continue
        if any(y_lo - hr <= y <= y_hi + hr for y in ys):
            if a > 0.5:
                xr = min(xr, 2 * a - 1)
            elif c < 0.5:
                xl = max(xl, 2 * c - 1)
    return xl, xr


def _rail_top(plan):
    """highest NDC y reached by a side overlay (YouTube Shorts action rail); None without platform"""
    sa = plan.get("safe_area")
    ys = [1 - 2 * r[1] for kind, r in (sa or {}).get("zones") or [] if kind != "top_nav"]
    return max(ys) if ys else None


def _safe_top(plan):
    """highest NDC y a head top may reach (below the top navigation of every protected view); None without platform"""
    sa = plan.get("safe_area")
    if not sa:
        return None
    v0 = max([r[3] for kind, r in sa.get("zones") or [] if kind == "top_nav"] or [0.0])
    return 1 - 2 * v0


def _group_pts(chars, f, bawah):
    """titik ekstrem kelompok subjek di dunia: puncak kepala, mata (pusat kepala), bawah sesuai tipe shot"""
    out = []
    for ch in chars:
        hc, hr, base, top = _head(ch, f)
        sitting = any(a <= f < b for a, b in ch["sits"])
        foot = base.z
        low = {"kaki": foot, "pinggang": foot + (top * (0.62 if not sitting else 0.45)),
               "dada": hc.z - 2.0 * hr}[bawah]
        out.append({"top": hc + Vector((0, 0, hr)), "eye": hc, "low": Vector((hc.x, hc.y, low)), "c": hc})
    return out


def frame_shots(plan, cam, sc, solved_report=None):
    """koreksi komposisi (zoom lensa + tilt titik bidik) agar okupansi/headroom/garis mata masuk pita per tipe shot.
    Override deklaratif story.yaml per shot: komposisi: {tinggi: [a, b], pusat_y: [a, b], kepala_y: [..], mata_y: [..]}
    atau komposisi: false (lewati). Semua nilai sebelum/sesudah dicatat (kamera.json -> 'komposisi')."""
    chars = _chars(plan)
    byname = {c["name"]: c for c in chars}
    aspect = sc.render.resolution_x / sc.render.resolution_y
    keys = plan["camera"]
    rep = []
    table = FRAME_SPEC_BALANCED if plan.get("komposisi_kamera") == "balanced" else FRAME_SPEC
    for s in plan.get("shots", []):
        typ = s.get("kamera")
        ov = s.get("komposisi")
        if ov is False or typ not in table:
            continue
        spec = dict(table[typ], **({k: tuple(v) for k, v in ov.items()} if isinstance(ov, dict) else {}))
        subj = byname.get(s.get("subjek"))
        grp = [c for c in chars] if (spec.get("kelompok") or subj is None) else \
            [subj] + ([byname[s["ke_arah"]]] if s.get("ke_arah") in byname else [])
        if not grp:
            continue
        idx = [i for i, k in enumerate(keys) if s["f0"] <= k[0] <= s["f1"]]
        for j, i in enumerate(idx):
            f, pos, tgt, lens, fs = keys[i]
            sp_k = dict(spec)
            if len(idx) > 1 and ((typ == "establishing" and j == 0) or (typ == "ending" and j == len(idx) - 1)):
                # kunci pemandangan (pembuka / tarikan mundur penutup): okupansi boleh lebih kecil, tetap tanpa
                # plafon/lantai kosong berlebihan
                sp_k["tinggi"] = (0.20, spec["tinggi"][1])
            spec_k = sp_k
            P, T = Vector(pos), Vector(tgt)
            pts = _group_pts([c for c in grp if _visible(c, f)] or grp, f, spec_k["bawah"])
            if plan.get("safe_area"):                            # mobile safe areas: a pointing hand (and what it
                for ch in grp:                                   # points at) is protected like a face
                    for a0, a1, ke in ch.get("points", []):
                        if a0 <= f < a1:
                            hc, hr, base, sh_z = _head(ch, f)
                            S = Vector((hc.x, hc.y, base.z + sh_z))
                            T_ = Vector(ke)
                            dv = T_ - S
                            E_, Hd_ = ch["meta"]["elbow"], ch["meta"]["hand"]       # arm reach (bl_rig._point_at)
                            reach = 0.95 * (math.hypot(E_[0], E_[1]) + math.hypot(Hd_[0] - E_[0], Hd_[1] - E_[1])) * ch["u"]
                            hand = S + dv.normalized() * min(reach, max(0.0, dv.length - 0.12)) if dv.length > 1e-6 else S
                            for q_ in (hand, T_):
                                pts.append({"top": q_.copy(), "eye": q_.copy(), "low": q_.copy(), "c": q_.copy()})
            if s.get("ke_arah_titik"):                           # the object the shot is about stays in frame
                ox, oy, oz = s["ke_arah_titik"]
                lo = {"kaki": 0.0, "pinggang": oz * 0.45, "dada": oz * 0.7}[spec_k["bawah"]]
                pts.append({"top": Vector((ox, oy, oz + 0.1)), "eye": Vector((ox, oy, oz)),
                            "low": Vector((ox, oy, lo)), "c": Vector((ox, oy, oz))})

            def measure(lens_, T_):
                cam.data.lens = lens_
                Mc = _cam_mat(P, T_)
                pr = lambda v: _project(cam.data, Mc, v, aspect)
                tops = [pr(q["top"]) for q in pts]; lows = [pr(q["low"]) for q in pts]; eyes = [pr(q["eye"]) for q in pts]
                if any(v is None for v in tops + lows + eyes):
                    return None
                yt, yb = max(v[1] for v in tops), min(v[1] for v in lows)
                hr_ndc = max(abs(pr(q["c"] + (Mc.to_3x3() @ Vector((1, 0, 0))).normalized() * (q["top"].z - q["c"].z))[0]
                                 - pr(q["c"])[0]) for q in pts)
                return {"hr_ndc": hr_ndc, "tinggi": (yt - yb) / 2, "pusat_y": (yt + yb) / 2, "kepala_y": yt,
                        "mata_y": sum(v[1] for v in eyes) / len(eyes),
                        "x": [round(v[0], 3) for v in eyes], "y": [round(v[1], 3) for v in eyes],
                        "kosong_atas": round((1 - yt) / 2, 3), "kosong_bawah": round((yb + 1) / 2, 3)}
            def others_x(lens_, T_):
                if typ in ("mcu", "closeup"):                       # closeup: kepala lain di tepi = bingkai depan (sah)
                    return []
                cam.data.lens = lens_
                Mc = _cam_mat(P, T_)
                out_ = []
                for ch in chars:
                    if ch in grp:
                        continue
                    v = _project(cam.data, Mc, _head(ch, f)[0], aspect)
                    if v is not None and abs(v[1]) < 1.05:
                        out_.append(v[0])
                return out_
            m0 = measure(lens, T)
            if m0 is None:
                continue
            lens1, T1 = lens, T.copy()
            # 1) okupansi: DOLLY maju dulu (perspektif lensa lebar tetap; maju = menuju titik bidik di dalam ruang ->
            #    tidak menembus dinding; jarak minimum ke subjek dijaga), sisanya lewat lensa (dibatasi ZOOM_MAX)
            P0 = P.copy()
            if "tinggi" in spec_k:
                lo, hi = spec_k["tinggi"]
                if m0["tinggi"] < lo:
                    need = lo / max(1e-3, m0["tinggi"])
                    D = (T - P).length
                    dmin = min((P - q["c"]).length for q in pts)
                    k_d = max(1 / need, 0.55, 1.0 - (dmin - DOLLY_MIN) / max(1e-6, D))
                    if k_d < 0.98:
                        P = T + (P - T) * k_d
                        mm = measure(lens, T)
                        need = lo / max(1e-3, mm["tinggi"]) if mm else need
                    if need > 1.0:
                        lens1 = max(LENS_RANGE[0], min(LENS_RANGE[1], lens * min(ZOOM_MAX, need)))
                elif m0["tinggi"] > hi:
                    lens1 = max(LENS_RANGE[0], min(LENS_RANGE[1], lens * max(1 / ZOOM_MAX, hi / m0["tinggi"])))
            # 2) SEMUA kepala kelompok di dalam bingkai (keterlihatan multi-tokoh): bila terlalu lebar -> lensa dilebarkan
            #    (aman, tanpa memindah kamera), lalu pan titik bidik agar kelompok di tengah pita horizontal
            tilted = False
            for _ in range(5):
                mh = measure(lens1, T1)
                if mh is None:
                    break
                # intentional close-ups (mcu / closeup) protect the EYES only; wider shots the whole head
                hw = 0.0 if typ in ("mcu", "closeup") else mh["hr_ndc"]
                xs = mh["x"] + [x_ for x_ in others_x(lens1, T1) if abs(x_) < 1.0 + hw]   # kepala tokoh lain terpotong tepi
                xs_l, xs_r = min(xs) - hw, max(xs) + hw
                width = xs_r - xs_l
                sxl, sxr = _safe_x(plan, mh["y"], mh["hr_ndc"])
                yr = _rail_top(plan)
                if width > sxr - sxl and yr is not None and not tilted and typ not in ("mcu", "closeup"):
                    # composition before zoom: raise the heads above the side overlay (tilt, within the shot's head
                    # band and below the top navigation) when that alone frees the width; never zoom out first
                    need = yr + mh["hr_ndc"] + 0.02 - min(mh["y"])
                    hi = min(spec_k.get("kepala_y", (0, 0.84))[1], _safe_top(plan) or 1.0)
                    tilted = True
                    if 0 < need and mh["kepala_y"] + need <= hi:
                        fx = lens1 / cam.data.sensor_width * 2
                        D = (T1 - P).length
                        up = (_cam_mat(P, T1).to_3x3() @ Vector((0, 1, 0))).normalized()
                        T1 = T1 - up * need * D / fx
                        continue
                if width > sxr - sxl:
                    want_l = lens1 * (sxr - sxl) / width
                    if want_l < LENS_RANGE[0] and (P - P0).length > 1e-3:
                        # lensa sudah minimum -> batalkan sebagian dolly (tidak melewati posisi solver asli = bebas oklusi)
                        Dn, D0 = (P - T1).length, (P0 - T1).length
                        P = T1 + (P - T1).normalized() * min(D0, Dn * LENS_RANGE[0] / max(1e-3, want_l) * 1.05)
                        want_l = LENS_RANGE[0]
                    lens1 = max(LENS_RANGE[0], want_l)
                    mh = measure(lens1, T1)
                    hw = 0.0 if typ in ("mcu", "closeup") else mh["hr_ndc"]
                    xs = mh["x"] + [x_ for x_ in others_x(lens1, T1) if abs(x_) < 1.0 + hw]
                    xs_l, xs_r = min(xs) - hw, max(xs) + hw
                    sxl, sxr = _safe_x(plan, mh["y"], mh["hr_ndc"])
                shift = 0.0                                      # pan first (composition kept), never zoom-out first
                if xs_l < sxl:
                    shift = xs_l - sxl
                elif xs_r > sxr:
                    shift = xs_r - sxr
                if abs(shift) < 1e-3:
                    break
                fx = lens1 / cam.data.sensor_width * 2
                D = (T1 - P).length
                Mc = _cam_mat(P, T1)
                right = (Mc.to_3x3() @ Vector((1, 0, 0))).normalized()
                T1 = T1 + right * shift * aspect * D / fx
            # 3) letak vertikal lewat tilt (geser titik bidik sepanjang sumbu atas kamera)
            m1 = measure(lens1, T1)
            top = _safe_top(plan)                            # head tops below the platform's top navigation
            if top is not None and m1 is not None and typ not in ("mcu", "closeup") and m1["kepala_y"] > top:
                fx = lens1 / cam.data.sensor_width * 2
                D = (T1 - P).length
                up = (_cam_mat(P, T1).to_3x3() @ Vector((0, 1, 0))).normalized()
                T1 = T1 + up * (m1["kepala_y"] - top) * D / fx
                m1 = measure(lens1, T1)
            lebar_total = None
            if m1 is not None:                               # lebar kelompok + kepala tokoh lain yang ikut dibingkai
                xs_ = m1["x"] + [x_ for x_ in others_x(lens1, T1) if abs(x_) < 1.0 + m1["hr_ndc"]]
                lebar_total = round(max(xs_) - min(xs_) + 2 * m1["hr_ndc"], 3)
            for key in ("pusat_y", "kepala_y", "mata_y"):
                if key in spec_k and m1 is not None:
                    lo, hi = spec_k[key]
                    v = m1[key]
                    if not lo <= v <= hi:
                        want = lo if v < lo else hi
                        fx = lens1 / cam.data.sensor_width * 2
                        D = (T1 - P).length
                        Mc = _cam_mat(P, T1)
                        up = (Mc.to_3x3() @ Vector((0, 1, 0))).normalized()
                        T1 = T1 + up * (v - want) * D / fx
                        m1 = measure(lens1, T1)
            if m1 is None or (abs(lens1 - lens) < 0.05 and (T1 - T).length < 1e-4 and (P - P0).length < 1e-4):
                rep.append({"shot": s["n"], "kamera": typ, "frame": f, "awal": m0, "koreksi": None,
                            "pita": {k: list(v) for k, v in spec_k.items() if isinstance(v, tuple)}})
                continue
            keys[i] = [f, list(P), list(T1), round(lens1, 2), fs]
            for z in plan.get("zoom", []):                  # zoom 'punch' di shot yang sama ikut diskalakan
                if s["f0"] <= z[0] <= s["f1"]:
                    z[1] = round(max(LENS_RANGE[0], min(LENS_RANGE[1], z[1] * lens1 / lens)), 2)
            rep.append({"shot": s["n"], "kamera": typ, "frame": f, "awal": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in m0.items()},
                        "akhir": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in m1.items()},
                        "koreksi": {"lensa": [lens, round(lens1, 2)], "geser_bidik_m": round((T1 - T).length, 3),
                                    "dolly_maju_m": round((P - P0).length, 3)},
                        "override_cerita": bool(isinstance(ov, dict)), "lebar_total_ndc": lebar_total,
                        "pita": {k: list(v) for k, v in spec_k.items() if isinstance(v, tuple)}})
    cam.data.lens = 35.0
    return rep
