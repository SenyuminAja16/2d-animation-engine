"""Aturan QA murni Python (Phase 4.1-A4), dipakai validator Blender (scripts/dev/validasi_interaksi.py) DAN regression
test, sehingga kasus gagal yang diketahui (orientasi 40°, piring 0,74×, serah-terima 0,148 m) dapat direproduksi tanpa
Blender.

Status:
  PASS            diuji, dalam toleransi
  WARN            diuji, di luar toleransi pada sebagian kecil sampel
  FAIL            diuji, di luar toleransi
  NOT_TESTED      relevan, tetapi BELUM dijalankan (mis. cek render di luar Blender, rentang frame tidak lengkap)
  NOT_APPLICABLE  tidak relevan untuk cerita/rentang ini (mis. tidak ada sutil, tidak ada serah-terima)

Baris per_frame interaksi.json: [f, residual_m, residual_px, k_presentasi, mode, galat_orientasi_derajat, (ujung_m)]"""
STATUSES = ("PASS", "WARN", "FAIL", "NOT_TESTED", "NOT_APPLICABLE")
HELD = ("hand", "carry", "place")


def _pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * (len(v) - 1) + 0.5))] if v else 0.0


def orientation(rows, tol, frames=None):
    """galat orientasi tangan saat benda dipegang (frame terlihat bila 'frames' diberikan).
    FAIL: p95 > tol atau maks > 2*tol;  WARN: maks > tol (p95 masih dalam toleransi)."""
    v = [r[5] for r in rows if r[4] in HELD and (frames is None or r[0] in frames)]
    if not v:
        return {"status": "NOT_APPLICABLE", "alasan": "benda tidak dipegang di frame terlihat"}
    p95, mx = _pct(v, 0.95), max(v)
    st = "FAIL" if (p95 > tol or mx > 2 * tol) else ("WARN" if mx > tol else "PASS")
    return {"status": st, "toleransi_derajat": tol, "p95": round(p95, 1), "maks": round(mx, 1),
            "median": round(_pct(v, 0.5), 1), "di_atas_toleransi": sum(1 for x in v if x > tol), "sampel": len(v)}


def physical_scale(rows, skala_min, frames=None):
    """skala presentasi benda yang dipegang. Ukuran fisik harus konsisten: k < skala_min -> FAIL."""
    v = [(r[0], r[3]) for r in rows if r[4] in HELD and (frames is None or r[0] in frames)]
    if not v:
        return {"status": "NOT_APPLICABLE", "alasan": "benda tidak dipegang di frame terlihat"}
    bad = [f for f, k in v if k < skala_min - 1e-3]
    kmin = min(k for _, k in v)
    return {"status": "FAIL" if bad else "PASS", "skala_min_profil": skala_min, "skala_min_terukur": round(kmin, 4),
            "frame_di_bawah": bad[:40], "jumlah_di_bawah": len(bad), "sampel": len(v)}


def handover(events, tol_px=6.0, tol_jump_m=0.02, tol_res_m=0.02):
    """events: [{'benda', 'frame', 'residual_pemberi_px', 'residual_penerima_px', 'lompatan_m', 'residual_maks_m'}]
    FAIL bila tangan tidak sampai (residual > tol_px) atau benda melompat/lepas kontak (> tol_jump_m / tol_res_m)."""
    if not events:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada serah-terima"}
    out, worst = [], "PASS"
    for e in events:
        why = []
        if max(e.get("residual_pemberi_px", 0), e.get("residual_penerima_px", 0)) > tol_px:
            why.append("tangan tidak menjangkau titik serah")
        if e.get("lompatan_m", 0) > tol_jump_m:
            why.append(f"benda melompat {e['lompatan_m']:.3f} m di frame perpindahan")
        if e.get("residual_maks_m", 0) > tol_res_m:
            why.append(f"kontak hilang {e['residual_maks_m']:.3f} m")
        st = "FAIL" if why else "PASS"
        worst = "FAIL" if st == "FAIL" else worst
        out.append({**e, "status": st, "alasan": why})
    return {"status": worst, "serah": out, "toleransi": {"px": tol_px, "lompatan_m": tol_jump_m, "residual_m": tol_res_m}}


def contact_window(rows, f0, f1):
    """residual genggam maksimum (m) di rentang [f0, f1)"""
    v = [r[1] for r in rows if f0 <= r[0] < f1 and r[4] in HELD]
    return max(v) if v else 0.0


def jump(phys_pos, f):
    """lompatan posisi fisik benda (m) antara f-1 dan f; phys_pos: {f: (x, y, z)}"""
    a, b = phys_pos.get(f - 1), phys_pos.get(f)
    if a is None or b is None:
        return 0.0
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def summarize(status):
    return {k: sum(1 for v in status.values() if v.get("status") == k) for k in STATUSES}


def wrist(aw_by_frame, frames=None, comfort=30.0, limit=45.0):
    """tekuk pergelangan relatif lengan bawah (derajat) saat menggenggam. Di atas 'limit' kepalan tampak terlepas dari
    lengan bawah. FAIL: p95 > limit; WARN: ada frame > limit."""
    v = [abs(a) for f, a in aw_by_frame.items() if frames is None or int(f) in frames]
    if not v:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada genggam di frame terlihat"}
    p95, mx = _pct(v, 0.95), max(v)
    st = "FAIL" if p95 > limit else ("WARN" if mx > limit else "PASS")
    return {"status": st, "nyaman_derajat": comfort, "batas_derajat": limit, "p95": round(p95, 1), "maks": round(mx, 1),
            "di_atas_batas": sum(1 for x in v if x > limit), "sampel": len(v)}


def transitions(events, frames=None, tol_jump_m=0.02, tol_px=6.0):
    """lompatan benda di setiap pergantian pemegang/dunia (ambil, taruh, serah, lepas)"""
    ev = [e for e in events if frames is None or e["frame"] in frames or e["frame"] - 1 in frames]
    if not ev:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada transisi kepemilikan yang terlihat"}
    bad = [e for e in ev if e.get("lompatan_m", 0) > tol_jump_m or e.get("residual_maks_px", 0) > tol_px]
    return {"status": "FAIL" if bad else "PASS", "gagal": bad, "sampel": len(ev),
            "lompatan_maks_m": max(e.get("lompatan_m", 0) for e in ev),
            "toleransi": {"lompatan_m": tol_jump_m, "px": tol_px}}


# ------------------------------------------------------------------ Phase 4.2 (gerbang A)
def grip_inversion(bad_frames, frames=None):
    """inversi genggam TIDAK SAH: ujung alat keluar di sisi kelingking sprite yang dirender, atau supinasi (tangan
    dicerminkan) pada benda yang profilnya tidak mengizinkan. Satu frame pun = FAIL."""
    v = [int(f) for f in bad_frames if frames is None or int(f) in frames]
    return {"status": "FAIL" if v else "PASS", "frame": v[:40], "jumlah": len(v)}


def mouth_contact(by_frame, frames=None, ratio=0.25, fail_ratio=1.0):
    """jarak pusat cekung sendok / bibir gelas ke anchor mulut pada fase 'kontak', relatif lebar acuan benda
    (lebar cekung / diameter gelas). by_frame: {f: [fase, jarak_px, acuan_px]}.
    WARN: ada frame > ratio*acuan; FAIL: ada frame > fail_ratio*acuan (alat tidak sampai mulut)."""
    v = [(int(f), x[1], x[2]) for f, x in by_frame.items() if x[0] == "kontak" and (frames is None or int(f) in frames)]
    if not v:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada fase kontak mulut yang terlihat"}
    rel = [(f, d / max(1e-6, ref)) for f, d, ref in v]
    mx = max(r for _, r in rel)
    st = "FAIL" if mx > fail_ratio else ("WARN" if mx > ratio else "PASS")
    return {"status": st, "rasio_maks_thd_lebar": round(mx, 3), "batas_rasio": ratio,
            "frame_di_atas": [f for f, r in rel if r > ratio][:40], "sampel": len(v)}


def presentation_shift(by_frame, limit, frames=None):
    """geser presentasi sepanjang sinar kamera (pengganti skala benda berukuran tetap). by_frame: {f: [m, tampak]}.
    WARN bila ada frame > limit; FAIL bila p95 > limit (pose/blocking salah secara sistematis)."""
    if limit is None:
        return {"status": "NOT_APPLICABLE", "alasan": "profil tanpa geser_maks"}
    v = [(int(f), x[0]) for f, x in by_frame.items() if frames is None or int(f) in frames]
    if not v:
        return {"status": "PASS", "maks_m": 0.0, "batas_m": limit, "sampel": 0}
    d = [x for _, x in v]
    p95, mx = _pct(d, 0.95), max(d)
    st = "FAIL" if p95 > limit else ("WARN" if mx > limit else "PASS")
    return {"status": st, "batas_m": limit, "p95_m": round(p95, 4), "maks_m": round(mx, 4),
            "frame_di_atas": [f for f, x in v if x > limit][:40], "sampel": len(v)}


def world_collision(by_frame, frames=None, tol_m=0.005):
    """benda dipegang vs proxy dunia. by_frame: {f: [jarak_m, proxy]} (hanya frame < 5 mm dicatat).
    FAIL: tembus > tol_m; WARN: tembus 0..tol_m; mepet (>= 0) = PASS dengan catatan."""
    v = [(int(f), x[0], x[1]) for f, x in by_frame.items() if frames is None or int(f) in frames]
    pen = [x for x in v if x[1] < -tol_m]
    touch = [x for x in v if -tol_m <= x[1] < 0]
    st = "FAIL" if pen else ("WARN" if touch else "PASS")
    return {"status": st, "toleransi_tembus_m": tol_m, "tembus": pen[:20], "sentuh": touch[:20],
            "mepet_frame": len(v) - len(pen) - len(touch), "terdalam_m": round(min([x[1] for x in v] or [0.0]), 4)}


def contact_wrist(aw_by_frame, phase_by_frame, phases=("kontak", "dekat_mulut"), limit=45.0, hard=60.0, frames=None):
    """tekuk pergelangan HANYA di fase kontak kritis (mulut / serah-terima). WARN > limit, FAIL > hard."""
    v = [abs(a) for f, a in aw_by_frame.items()
         if (phase_by_frame.get(f) or phase_by_frame.get(str(f)) or [None])[0] in phases
         and (frames is None or int(f) in frames)]
    if not v:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada fase kontak kritis"}
    mx = max(v)
    return {"status": "FAIL" if mx > hard else ("WARN" if mx > limit else "PASS"), "maks": round(mx, 1),
            "batas_derajat": limit, "batas_keras_derajat": hard, "sampel": len(v)}


def elbow_branch(events, frames=None):
    """pergantian cabang siku (IK meloncat > 90°) selama benda dipegang — dibaurkan, tetapi tetap dilaporkan.
    WARN bila ada yang terlihat; PASS bila tidak ada."""
    v = [e for e in events if frames is None or int(e[1]) in frames]
    return {"status": "WARN" if v else "PASS", "kejadian": v[:20], "jumlah": len(v)}


def handover_collision(events):
    """titik serah & lintasan raih bebas tabrakan proxy dunia (Phase 4.2-A4)"""
    if not events:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada serah-terima"}
    bad = [e for e in events if e.get("status_tabrakan") == "tembus"]
    near = [e for e in events if e.get("status_tabrakan") == "mepet"]
    if any("status_tabrakan" not in e for e in events):
        return {"status": "NOT_TESTED", "alasan": "laporan serah-terima tanpa uji tabrakan (build lama)"}
    return {"status": "FAIL" if bad else ("WARN" if near else "PASS"),
            "serah": [{k: e.get(k) for k in ("benda", "frame", "jarak_bebas_titik_m", "jarak_bebas_lintasan_m",
                                             "proxy_terdekat", "status_tabrakan")} for e in events]}


def temporal_flicker(means, cuts=(), warn=1.0, fail=2.0):
    """Phase 4.2-C: kedip cahaya = komponen frekuensi tinggi luminansi rata-rata per frame (0..255) DI DALAM shot:
    e[i] = |m[i] - (m[i-1] + m[i+1]) / 2|. Ramp halus (gerak kamera, fade) ~0; potongan shot diabaikan.
    means: {frame: luma}; cuts: frame awal tiap shot."""
    fr = sorted(means)
    cut = set(cuts)
    e = {}
    for a, b, c in zip(fr, fr[1:], fr[2:]):
        if c - a != 2 or b in cut or c in cut:
            continue
        e[b] = abs(means[b] - (means[a] + means[c]) / 2)
    if not e:
        return {"status": "NOT_TESTED", "alasan": "kurang dari 3 frame berurutan"}
    worst = max(e, key=e.get)
    n_w = sum(1 for v in e.values() if v > warn)
    st = "FAIL" if e[worst] > fail else ("WARN" if n_w else "PASS")
    return {"status": st, "maks": round(e[worst], 2), "frame_maks": worst, "frame_di_atas_warn": n_w,
            "batas": {"warn": warn, "fail": fail}, "frame_diuji": len(e)}


def composition_bands(comp_rows):
    """Phase 4.2-C: komposisi per kunci kamera (kamera.json -> 'komposisi'): nilai AKHIR di dalam pita tipe shot
    ('pita' dicatat solver). Di luar pita <= 0,05 -> WARN; lebih -> FAIL. Kunci tanpa 'pita' -> NOT_TESTED."""
    out, worst = [], "PASS"
    rank = {"PASS": 0, "NOT_TESTED": 0, "WARN": 1, "FAIL": 2}
    tested = 0
    for r in comp_rows:
        band, m = r.get("pita"), r.get("akhir") or r.get("awal")
        if not band or not m:
            continue
        tested += 1
        for k, (lo, hi) in band.items():
            if k not in m or not isinstance(m[k], (int, float)):
                continue
            dv = max(0.0, lo - m[k], m[k] - hi)
            if dv > 0:
                st = "WARN" if dv <= 0.05 else "FAIL"
                why = None
                xs, hr = m.get("x"), m.get("hr_ndc")
                wtot = r.get("lebar_total_ndc") or ((max(xs) - min(xs) + 2 * hr) if xs and hr is not None else 0.0)
                if k == "tinggi" and m[k] < lo and wtot >= 1.6:
                    # bingkai potret 9:16: kelompok sudah selebar bingkai (semua kepala di dalam tepi aman) -> okupansi
                    # tinggi tidak bisa dinaikkan tanpa memotong tokoh. Dilaporkan sebagai WARN beralasan, bukan lolos.
                    st, why = "WARN", "dibatasi_lebar_kelompok (lebar %.2f NDC, termasuk tokoh lain di bingkai)" % wtot
                out.append({"shot": r["shot"], "frame": r["frame"], "metrik": k, "nilai": round(m[k], 3), "pita": [lo, hi],
                            "status": st, **({"alasan": why} if why else {})})
                worst = st if rank[st] > rank[worst] else worst
    if not tested:
        return {"status": "NOT_TESTED", "alasan": "laporan komposisi tanpa pita"}
    return {"status": worst, "kunci_diuji": tested, "di_luar_pita": out}


def subject_face(shot_rows, face_shots=("medium", "mcu", "closeup"), away_max=110.0, occ_warn=0.1, occ_fail=0.25):
    """Phase 4.2-D: wajah subjek pada shot wajah: berpaling dari kamera (> away_max derajat) -> FAIL;
    tertutup (sinar ke wajah terhalang) > occ_warn -> WARN, > occ_fail -> FAIL."""
    out, worst, tested = [], "PASS", 0
    rank = {"PASS": 0, "WARN": 1, "FAIL": 2}
    for r in shot_rows:
        if r.get("kamera") not in face_shots:
            continue
        a = r.get("akhir") or {}
        tested += 1
        st = "PASS"
        aw = a.get("arah_wajah_thd_kamera_derajat")
        if aw is not None and aw > away_max:
            st = "FAIL"
        occ = a.get("wajah_terhalang", 0.0)
        if occ > occ_fail:
            st = "FAIL"
        elif occ > occ_warn and st == "PASS":
            st = "WARN"
        if st != "PASS":
            out.append({"shot": r["shot"], "subjek": r.get("subjek"), "arah_wajah_derajat": aw, "wajah_terhalang": occ,
                        "penghalang": a.get("penghalang"), "status": st})
            worst = st if rank[st] > rank[worst] else worst
    if not tested:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada shot wajah"}
    if any(r.get("akhir", {}).get("arah_wajah_thd_kamera_derajat") is None for r in shot_rows
           if r.get("kamera") in face_shots):
        return {"status": "NOT_TESTED", "alasan": "laporan kamera tanpa arah wajah (build sebelum Phase 4.2-D)"}
    return {"status": worst, "shot_diuji": tested, "masalah": out}


def action_in_shot(events, shots, wide=("establishing", "wide", "full", "ending")):
    """Phase 4.2-D (heuristik, BUKAN uji proyeksi): aksi dua tokoh (serah-terima) jatuh di shot yang membingkai
    keduanya (tipe lebar, atau subjek + ke_arah = kedua tokoh). Selain itu WARN 'mungkin di luar bingkai'."""
    if not events:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada aksi dua tokoh"}
    out, worst = [], "PASS"
    for ev in events:
        sh = next((s for s in shots if s["f0"] <= ev["frame"] <= s["f1"]), None)
        who = {ev["pemberi"], ev["penerima"]}
        ok = sh is not None and (sh["kamera"] in wide or who <= {sh.get("subjek"), sh.get("ke_arah")})
        st = "PASS" if ok else "WARN"
        out.append({"frame": ev["frame"], "benda": ev.get("benda"), "shot": sh and sh["n"], "kamera": sh and sh["kamera"],
                    "status": st})
        worst = "WARN" if st == "WARN" else worst
    return {"status": worst, "aksi": out, "catatan": "heuristik berbasis daftar shot; bukti visual = still/klip"}


def eat_contact_in_shot(eaters, shots, kinds=("medium", "mcu", "closeup", "full"), margin=3):
    """Phase 4.2: suapan/tegukan TERLIHAT di shot yang membingkai pemakan. eaters = [{nama, f0, f1, kontak:[frame]}].
    Shot ber-subjek pemakan yang tumpang tindih dgn jendela makan >= 24 frame tanpa frame kontak -> WARN."""
    out, tested = [], 0
    for e in eaters:
        for s in shots:
            if e["nama"] not in (s.get("subjek"), s.get("ke_arah")) or s["kamera"] not in kinds:
                continue
            a, b = max(s["f0"] + margin, e["f0"]), min(s["f1"] - margin, e["f1"])
            if b - a < 24:
                continue
            tested += 1
            if not any(a <= f <= b for f in e["kontak"]):
                out.append({"tokoh": e["nama"], "benda": e.get("benda"), "shot": s["n"], "rentang": [a, b]})
    if not tested:
        return {"status": "NOT_APPLICABLE", "alasan": "tidak ada shot pemakan yang tumpang tindih dgn makan/minum"}
    return {"status": "WARN" if out else "PASS", "shot_diuji": tested, "tanpa_kontak": out}


# ------------------------------------------------------------------ local temporal noise (shimmer / crawl / boiling)
# Root-cause lab output/flicker_lab (2026-11-29). The global check above (mean luma per frame at 270x480) cannot see
# local speckle: it averages out. This one works on FULL-RESOLUTION consecutive frames, per 64 px tile:
#   1. motion compensation: each neighbour frame is shifted (+-8 px, per tile, SAD minimum) onto the centre frame, so
#      camera pans/dollies and slow parallax cancel;
#   2. residual r = |I_t - (A_{t-1} + B_{t+1}) / 2| after removing the tile's mean change (smooth light ramps cancel);
#   3. sparkle = share of tile pixels with r > 6 luma levels (sparse dither/sampling speckle -- what reads as shimmer),
#      level = mean of the lowest 90 % of r (uniform low "boiling").
# Exclusions: shot cuts inside the triple, tiles overlapping `exclude` boxes (moving characters, from the preflight
# screen boxes), tiles whose mean luma jumps > 12 levels (a light switch / a cut-in object: global flicker's job).
# Calibration on GRADED frames (production grade incl. unsharp 0.35; full-res; motion_check apartment; 4 triples,
# static and moving camera): share of tiles sparkling > 5 % -- known-good (new 1.5 px filter) 5.1 / 5.9, known-bad
# dithered sheer curtain (pre-8dce6ac) 9.4 / 9.4, known-bad old 0.9 px filter 16.4 / 16.8; worst tile good 16-25 %,
# bad 20-32 %. Thresholds: share WARN > 7 %, FAIL > 9 %; worst tile WARN > 30 %, FAIL > 45 %. Measure graded stills
# (render.still), never raw frames against these limits (grading's unsharp raises the share ~2x).
# A heuristic, never a perceptual PASS: it says nothing about aesthetics.
# Second calibration (same day, after widening the search): good 5.1 % PASS, dithered curtain 9.4 % FAIL, old filter
# 16.5 % FAIL (unchanged ranking). KNOWN LIMIT: a tile holding several depths in a dolly (window grid + backdrop + plant)
# cannot be cancelled by one shift (sub-pixel alignment does not help: measured) -> parallax adds sparkle. motion_check
# f150-152 raw: frozen camera 3.8 %, moving 6.5 % (output/curved/evidence/temporal_diagnosis.json).
# 2026-11-29 (second calibration): +-4 px was too small for near-camera floor / frame-edge tiles in a dolly (measured
# 5 px/frame at 1080x1920): uncompensated motion counted as sparkle (false FAIL). Search +-8 px; a tile whose best match
# lies ON the search boundary is "unaligned": excluded and reported (coverage), never counted as clean or as sparkle.
TN_TILE, TN_SEARCH, TN_SPARK = 64, 8, 6.0
TN_LIMITS = {"share_warn": 7.0, "share_fail": 9.0, "tile_warn": 30.0, "tile_fail": 45.0, "tile_sparkle": 5.0}


def tn_reproject(src, z_dst, cam_dst, cam_src, z_src, tol=0.02):
    """depth-aware reprojection (2026-11-29): warp image `src` (seen by camera cam_src, depth z_src) into the view of
    cam_dst using the destination depth z_dst. cam = (4x4 matrix_world, [xmin, xmax, ymin, ymax] view-frame extents at
    unit depth). Returns (warped, valid): valid = the destination point is in the source frame and visible there (depth
    agrees within tol*z: occluded / disoccluded pixels -- e.g. a window grid in front of the backdrop -- are masked).
    A static world point lands on itself, so camera motion (dolly, pan, multi-depth parallax) cancels exactly."""
    import numpy as np
    H, W = z_dst.shape
    (Md, ed), (Ms, es) = cam_dst, cam_src
    jj, ii = np.mgrid[0:H, 0:W].astype(np.float64)
    xn = ed[0] + (ii + 0.5) / W * (ed[1] - ed[0])
    yn = ed[3] - (jj + 0.5) / H * (ed[3] - ed[2])
    z = z_dst.astype(np.float64)
    P = np.stack([xn * z, yn * z, -z, np.ones_like(z)], axis=-1)            # destination camera space
    Q = P @ (np.linalg.inv(np.asarray(Ms, np.float64)) @ np.asarray(Md, np.float64)).T
    zs = -Q[..., 2]
    ok = zs > 1e-4
    zs_ = np.where(ok, zs, 1.0)
    u = (Q[..., 0] / zs_ - es[0]) / (es[1] - es[0]) * W - 0.5
    v = (es[3] - Q[..., 1] / zs_) / (es[3] - es[2]) * H - 0.5
    ok &= (u >= 0) & (u <= W - 1) & (v >= 0) & (v <= H - 1)
    u, v = np.clip(u, 0, W - 1.001), np.clip(v, 0, H - 1.001)
    i0, j0 = u.astype(int), v.astype(int)

    zsrc = z_src.astype(np.float64)
    # visibility: the four source depths around the sample must all agree (no blending across a depth edge)
    zn = np.stack([zsrc[j0, i0], zsrc[j0, i0 + 1], zsrc[j0 + 1, i0], zsrc[j0 + 1, i0 + 1]])
    ok &= (np.abs(zn - zs[None]) <= tol * zs[None] + 0.005).all(axis=0)
    # NEAREST source pixel (no resampling blur: a bilinear warp softens the neighbours but not the middle frame, and
    # the sharp-vs-soft difference reads as sparkle). Error <= 0.5 px, the same class as the calibrated integer shift.
    # err = first-order bound of that sub-pixel misregistration, |du| |dI/dx| + |dv| |dI/dy| (0 for a static camera):
    # a residual this small is explained by the sampling grid, not by flicker.
    ri, rj = np.rint(u).astype(int), np.rint(v).astype(int)
    S = np.asarray(src, np.float32)
    gy, gx = np.gradient(S)
    err = np.abs(u - ri) * np.abs(gx[rj, ri]) + np.abs(v - rj) * np.abs(gy[rj, ri])
    return S[rj, ri], ok, err.astype(np.float32)


def _tn_align(ref, mov, T, S):
    import numpy as np
    H, W = ref.shape
    th, tw = H // T, W // T
    best = np.full((th, tw), np.inf, np.float32)
    edge = np.zeros((th, tw), bool)
    out = np.zeros((th * T, tw * T), np.float32)
    pad = np.pad(mov, S, mode="edge")
    R = ref[:th * T, :tw * T]
    # smallest shifts first: on ties (flat tiles) the smallest displacement wins, so a flat tile is never "unaligned"
    for dy, dx in sorted(((y, x) for y in range(-S, S + 1) for x in range(-S, S + 1)), key=lambda v: (abs(v[0]) + abs(v[1]), v)):
        if True:
            sh = pad[S + dy:S + dy + H, S + dx:S + dx + W][:th * T, :tw * T]
            sad = np.abs(sh - R).reshape(th, T, tw, T).mean(axis=(1, 3))
            m = sad < best
            best[m] = sad[m]
            edge[m] = abs(dx) == S or abs(dy) == S
            mm = np.repeat(np.repeat(m, T, 0), T, 1)
            out[mm] = sh[mm]
    return out, edge


def local_temporal_noise(frames, cuts=(), exclude=None, tile=TN_TILE, search=TN_SEARCH, spark=TN_SPARK, limits=None,
                         depth=None):
    """frames: {frame: 2-D luma array 0..255 (same size)}; cuts: shot start frames; exclude: {frame: [(x0,y0,x1,y1)]}
    depth: optional {frame: (z array, 4x4 camera matrix_world, view-frame extents)} -> the neighbours are REPROJECTED
    into the middle frame's camera (tn_reproject) instead of tile-shift aligned: parallax of multi-depth tiles cancels
    and occluded pixels are masked, so camera motion never counts as flicker. Same residual, spark and limits.
    -> {status, triples, tiles, share_sparkling_pct, worst: [...], per_triple: [...], batas, method}"""
    import numpy as np
    lim = {**TN_LIMITS, **(limits or {})}
    fr = sorted(frames)
    cut = set(cuts)
    T = tile
    trip = [(a, b, c) for a, b, c in zip(fr, fr[1:], fr[2:]) if c - a == 2 and b not in cut and c not in cut]
    if not trip:
        return {"status": "NOT_TESTED", "alasan": "needs >= 3 consecutive frames inside one shot"}
    acc_sp, acc_lv, acc_n, per = None, None, None, []
    unaligned = 0
    for a, b, c in trip:
        C = np.asarray(frames[b], np.float32)
        H, W = C.shape
        th, tw = H // T, W // T
        tiles = lambda x: x.reshape(th, T, tw, T).transpose(0, 2, 1, 3).reshape(th, tw, T * T)  # noqa: E731
        Cc = C[:th * T, :tw * T]
        cc = tiles(Cc)
        if depth and all(k in depth for k in (a, b, c)):
            zb, Mb, Eb = depth[b]
            A, va, xa = tn_reproject(frames[a], zb, (Mb, Eb), (depth[a][1], depth[a][2]), depth[a][0])
            B, vb, xb = tn_reproject(frames[c], zb, (Mb, Eb), (depth[c][1], depth[c][2]), depth[c][0])
            vm = tiles((va & vb)[:th * T, :tw * T].astype(np.float32))
            avg = tiles(((A + B) / 2)[:th * T, :tw * T])
            eb_ = tiles(((xa + xb) / 2)[:th * T, :tw * T])
            vfrac = vm.mean(axis=2)
            w_ = np.maximum(vm.sum(axis=2), 1.0)
            dc = (cc * vm).sum(axis=2) / w_ - (avg * vm).sum(axis=2) / w_
            r = np.where(vm > 0, np.maximum(0.0, np.abs(cc - avg - dc[..., None]) - eb_), 0.0)
            ea = eb = vfrac < 0.9                                  # tiles mostly occluded / outside: not measurable
            r = np.where(vm > 0, r, np.nan)
        else:
            (A, ea), (B, eb) = _tn_align(C, np.asarray(frames[a], np.float32), T, search), _tn_align(C, np.asarray(frames[c], np.float32), T, search)
            avg = tiles((A + B) / 2)
            dc = cc.mean(axis=2) - avg.mean(axis=2)
            r = np.abs(cc - avg - dc[..., None])
        ok = (np.abs(dc) <= 12.0) & ~ea & ~eb
        unaligned += int((ea | eb).sum())
        for x0, y0, x1, y1 in (exclude or {}).get(b, []):
            ok[max(0, int(y0) // T):min(th, int(y1) // T + 1), max(0, int(x0) // T):min(tw, int(x1) // T + 1)] = False
        fin = np.isfinite(r)                                       # masked (occluded) pixels are NaN in depth mode
        nv = np.maximum(fin.sum(axis=2), 1)
        sp = (np.where(fin, r, 0.0) > spark).sum(axis=2) / nv * 100
        q = np.sort(np.where(fin, r, np.inf), axis=2)
        k90 = np.maximum((nv * 0.9).astype(int), 1)
        cs = np.cumsum(np.where(np.isfinite(q), q, 0.0), axis=2)
        lv = np.take_along_axis(cs, (k90 - 1)[..., None], axis=2)[..., 0] / k90
        if acc_sp is None:
            acc_sp, acc_lv, acc_n = np.zeros_like(sp), np.zeros_like(lv), np.zeros_like(sp)
        acc_sp += np.where(ok, sp, 0)
        acc_lv += np.where(ok, lv, 0)
        acc_n += ok
        per.append({"frame": b, "tiles": int(ok.sum()), "share_sparkling_pct": round(float((sp[ok] > lim["tile_sparkle"]).mean() * 100), 2) if ok.any() else None,
                    "worst_tile_pct": round(float(sp[ok].max()), 2) if ok.any() else None})
    valid = acc_n > 0
    if not valid.any():
        return {"status": "NOT_TESTED", "alasan": "every tile excluded (characters / light changes / unaligned motion)"}
    if valid.mean() < 0.5:
        return {"status": "NOT_TESTED", "alasan": f"only {valid.mean() * 100:.0f} % of tiles measurable (camera motion beyond "
                                                  f"+-{search} px/frame or excluded); use a slower window", "unaligned_tiles": unaligned}
    msp = np.where(valid, acc_sp / np.maximum(acc_n, 1), 0)
    mlv = np.where(valid, acc_lv / np.maximum(acc_n, 1), 0)
    share = float((msp[valid] > lim["tile_sparkle"]).mean() * 100)
    order = np.argsort(-msp, axis=None)[:8]
    worst = []
    for i in order:
        y, x = np.unravel_index(i, msp.shape)
        if valid[y, x]:
            worst.append({"tile_px": [int(x * T), int(y * T), int(x * T + T), int(y * T + T)], "sparkle_pct": round(float(msp[y, x]), 2),
                          "level": round(float(mlv[y, x]), 2)})
    wmax = worst[0]["sparkle_pct"] if worst else 0.0
    st = "FAIL" if (share > lim["share_fail"] or wmax > lim["tile_fail"]) else \
        ("WARN" if (share > lim["share_warn"] or wmax > lim["tile_warn"]) else "PASS")
    return {"status": st, "triples": len(trip), "frames": [trip[0][0], trip[-1][2]], "tiles": int(valid.sum()),
            "share_sparkling_pct": round(share, 2), "worst_tile_pct": round(wmax, 2),
            "mean_level": round(float(mlv[valid].mean()), 3), "worst": worst, "per_triple": per,
            "unaligned_tiles": unaligned, "coverage_pct": round(float(valid.mean() * 100), 1),
            "batas": lim, "kind": "heuristic", "method": "depth_reprojection" if depth else "tile_shift"}


# ------------------------------------------------------------------ geometric + motion preflight (zero render)
# Samples come from scripts/dev/preflight_geom.py (Blender, every frame); these rules are pure Python so regression
# tests replay stored samples of known-bad builds. Units: metres / degrees / frames; screen px at 1080x1920.
# Every finding: check, status (WARN/FAIL), severity, character, object, action, frames [a, b], value, limit,
# kind (measured | heuristic), root_cause. Front-view depth (feet tucked under a seat) is NOT observable in a 2D rig.
GEO = {
    "proportion": {"head": (0.27, 0.31, 0.335), "torso": (0.31, 0.35), "legs": (0.35, 0.39), "head_torso_w": (1.2, 1.5, 1.7)},
    # head/torso width (2026-11-29 user correction): the head is NOT matched to the torso width; the corrected tapered
    # torso puts it at ~1.35 (1.43 with big curly hair). < 1.2 = torso too wide (the first balanced torso, 1.06: WARN);
    # > 1.7 = head dominant (old slim ~2.0: FAIL).
    "limb_len_warn": 0.85, "limb_len_fail": 0.78,          # stroke length / bone length (rubber shortening)
    "bend_warn": 140.0, "bend_fail": 160.0,                # exterior joint angle (hyperflex)
    "cable_turn": 35.0, "cable_frac": 0.75,                # >= 75 % of a >= 35 deg bend inside 20 % of the limb = hinge
    "flip_min": 25.0,                                      # elbow / knee bend sign flips between frames, both > 25 deg
    "speed_warn": 20.0, "speed_fail": 30.0, "accel_warn": 15.0,   # joint deg / frame, deg / frame^2
    # walking legs: a human knee peaks ~13 deg/frame at 30 fps; a stylised walk may double that -> pop above
    "walk_leg_speed_warn": 30.0, "walk_leg_speed_fail": 40.0, "walk_leg_accel_warn": 35.0,
    "contact_r": {"pelvis": 0.14, "chest": 0.14, "head": 0.10, "hand-1": 0.04, "hand+1": 0.04}, "penetrate_frac": 0.6,   # < 60 % of the radius = inside
    "pop_spike_m": 0.03,                                   # curve walk legs: joint speed above its neighbours' mean
    "pop_m": 0.06,                                         # leg silhouette jump in the drawing frame (m / frame)
    "float_warn": 0.025, "float_fail": 0.05,               # lowest sole above / below the ground (m)
    "slide_px_warn": 2.5, "slide_px_fail": 5.0, "planted_z": 0.012,   # planted sole, camera-compensated screen px/frame
    "seat_warn": 0.03, "seat_fail": 0.06,                  # butt line vs seat top while seated (m)
    "pelvis_pop": 0.06,                                    # pelvis height change in one frame (m)
    "support_frac": 0.3,                                   # rising: feet within 0.3 leg lengths of the hip (drawing x)
    "knee_reverse": 6.0, "clear_frames": 6, "clear_r": 0.35,
    "swing_min": 0.015, "arm_swing_min": 6.0,
    "scissor_frac": 0.35, "char_overlap": 0.30,
    "turn_edge_warn": 0.7, "turn_edge_fail": 0.5,         # narrowest card width around a mirror flip
    "turn_wide": 0.5,                                      # |mirror| on both sides of a sign flip = a one-frame turn
    "slide_m_warn": 0.012, "slide_m_fail": 0.025,          # planted foot, world floor point per frame (m)
    "clear_m": 0.05,                                       # standing: feet at least 5 cm outside the seat footprint
    "foot_mismatch_warn": 0.03, "foot_mismatch_fail": 0.06,   # drawn stance foot vs declared plant point (m)
    # camera-aware directional checks (2026-11-29)
    "face_shift_warn": 0.25, "face_shift_fail": 0.40,     # eye centre jump per frame / front inter-eye distance
    "face_size_warn": 0.10, "face_size_fail": 0.20,       # eye width / height change per frame (relative)
    "elev_warn": 35.0, "elev_fail": 55.0,                 # camera elevation over the head (deg): card foreshortening
    "turn_drift_warn": 0.03, "turn_drift_fail": 0.06,     # planted foot drift across a drawing change (m, +-4 frames)
    "swap_m": 0.04,                                       # both hands moved > 2x this and the crossed match is 2x better
    "limb_jump_m": 0.06,                                  # hand jump (minus root travel) on a drawing change (m / frame)
    "sag_frac": 0.06, "reach_frac": 0.8,                  # extended arm: elbow below the shoulder-hand line (x arm length)
    "prop_hold_m": 0.12, "prop_jump_m": 0.04,             # held prop leaves the hand by > 4 cm in one frame
    "hand_deep_frac": 0.25,                               # hand proxy deeper than 25 % of its radius = penetration FAIL
}
SEV_GEO = {"FAIL": "MAJOR", "WARN": "MINOR"}


def _bez(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def _plen(pts):
    import math
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _turns(pts):
    import math
    out = []
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u = (b[0] - a[0], b[1] - a[1]); v = (c[0] - b[0], c[1] - b[1])
        if math.hypot(*u) < 1e-9 or math.hypot(*v) < 1e-9:
            out.append(0.0)
            continue
        out.append(math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])))
    return out


def bend_deg(S, E, W):
    """signed exterior angle at the middle joint (deg; 0 = straight)"""
    import math
    u = (E[0] - S[0], E[1] - S[1]); v = (W[0] - E[0], W[1] - E[1])
    return math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))


def limb_shape(S, E, W, a0=None, a1=None, strip=None):
    """-> {len_ratio, bend, cable_frac, turn_total, inflections} for one limb in one frame.
    curve limbs: the stroke is the cubic Bezier a0 -> (E, E) -> a1 (bl_rig._limb_curve); drawn/skinned limbs: the
    evaluated strip centreline (strip)."""
    import math
    bend = bend_deg(S, E, W)
    if strip and len(strip) >= 5:
        pts = [tuple(p) for p in strip]
        bone = math.dist(pts[0], E) + math.dist(E, pts[-1])
    else:
        a0, a1 = a0 or S, a1 or W
        pts = _bez(a0, E, E, a1)
        bone = math.dist(a0, E) + math.dist(E, a1)
    L = _plen(pts)
    tr = _turns(pts)
    tot = sum(abs(x) for x in tr)
    # turning inside the 20 % of the stroke length closest to the joint
    k = min(range(len(pts)), key=lambda i: math.dist(pts[i], E))
    cum = [0.0]
    for a, b in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(a, b))
    near = sum(abs(tr[i - 1]) for i in range(1, len(pts) - 1) if abs(cum[i] - cum[k]) <= 0.1 * L)
    sg = [1 if x > 0.3 else (-1 if x < -0.3 else 0) for x in tr]
    sg = [s for s in sg if s]
    infl = sum(1 for a, b in zip(sg, sg[1:]) if a != b)
    return {"len_ratio": round(L / bone, 4) if bone > 1e-9 else 1.0, "bend": round(bend, 2),
            "cable_frac": round(near / tot, 3) if tot > 1e-6 else 0.0, "turn_total": round(tot, 1), "inflections": infl}


def planted(so, planted_z):
    """sole record -> planted? The engine's declared walk stance wins (a depth-projected walking foot's height on the
    card says nothing about the floor); otherwise the card sole height."""
    if len(so) > 5 and so[5] is not None:
        return so[5] == 1
    return so[2] <= planted_z


def poly_signed_dist(poly, q):
    """signed distance from 2-D point q to a convex polygon (negative inside)"""
    import math
    inside, dmin, n = True, float("inf"), len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        if (ex * (q[1] - a[1]) - ey * (q[0] - a[0])) < 0:
            inside = False
        L2 = ex * ex + ey * ey or 1e-12
        t = max(0.0, min(1.0, ((q[0] - a[0]) * ex + (q[1] - a[1]) * ey) / L2))
        dmin = min(dmin, math.dist(q, (a[0] + t * ex, a[1] + t * ey)))
    return -dmin if inside else dmin


def segs_cross(p1, p2, p3, p4):
    """2-D segment intersection point or None"""
    d = (p2[0] - p1[0]) * (p4[1] - p3[1]) - (p2[1] - p1[1]) * (p4[0] - p3[0])
    if abs(d) < 1e-12:
        return None
    t = ((p3[0] - p1[0]) * (p4[1] - p3[1]) - (p3[1] - p1[1]) * (p4[0] - p3[0])) / d
    s = ((p3[0] - p1[0]) * (p2[1] - p1[1]) - (p3[1] - p1[1]) * (p2[0] - p1[0])) / d
    if 0 <= t <= 1 and 0 <= s <= 1:
        return (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
    return None


def ranges(frames, gap=1):
    fr = sorted(set(frames))
    out = []
    for f in fr:
        if out and f - out[-1][1] <= gap:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


DRAWING_LADDER = {"front": 0, "y25": 1, "y50": 2, "y75": 3, "q": 4, "s": 5}    # directional drawings in yaw order


def drawing_index(rec):
    """signed ladder index of the visible drawing (mirror sign), None for back / hidden / unknown"""
    d = rec.get("drawing")
    if d not in DRAWING_LADDER:
        return None
    return DRAWING_LADDER[d] * (1 if rec.get("mirror", 1) >= 0 else -1)


def eye_marks(rec, tm):
    """screen-oriented eye blobs [x, y, w, h] of the visible drawing (canvas px, mirror applied), left to right"""
    d = rec.get("drawing")
    e = ((tm or {}).get(d) or {}).get("mata") or {}
    m = rec.get("mirror", 1)
    out = [[500 + (x - 500) * m, y, w * abs(m), h] for x, y, w, h in e.get("eyes") or []]
    return sorted(out)


def phys_soles(r, directional):
    """soles keyed by PHYSICAL leg on camera-aware rigs (canvas side x mirror sign; after a mirror flip canvas leg -1
    draws the other physical leg, a relabel, not a slide); legacy rigs keep canvas keys"""
    so = r.get("soles") or {}
    if not directional:
        return so
    sg = 1 if r.get("mirror", 1) >= 0 else -1
    return {str(int(k) * sg): v for k, v in so.items()}


def arm_sag(J, sag_frac=0.06, reach_frac=0.8):
    """extended, raised arm whose elbow hangs below the shoulder-hand line (U shape) -> sag / arm length, else 0"""
    import math
    S, E, W = J[0], J[1], J[2]
    L = math.dist(S, E) + math.dist(E, W)
    if L < 1e-9 or math.dist(S, W) < reach_frac * L or W[1] < S[1] - 0.35 * L:
        return 0.0
    dx, dz = W[0] - S[0], W[1] - S[1]
    n = math.hypot(dx, dz) or 1.0
    t = ((E[0] - S[0]) * dx + (E[1] - S[1]) * dz) / (n * n)
    lz = S[1] + dz * t                                   # line height at the elbow's projection
    below = lz - E[1]
    return below / L if (below > 0 and E[1] < min(S[1], W[1])) else 0.0


def geometry_findings(samples, ctx, limits=None):
    """samples: {character: [per-frame record]} (preflight_geom.py); ctx: plan context -> {findings, summary,
    not_tested, metrics}. Pure Python."""
    import math
    G = {**GEO, **(limits or {})}
    cuts = set(ctx.get("cuts") or [])
    findings, metrics = [], {}
    viol = {}

    def v(check, ch, obj, f, val, st, action, cause, kind="measured", limit=None):
        viol.setdefault((check, ch, obj, st, action, cause, kind, str(limit)), []).append((f, val))

    for ch, recs in samples.items():
        cx = ctx["characters"].get(ch, {})
        u = cx.get("u", 0.0013)
        sits = cx.get("sits") or []
        walks = [tuple(w) for w in (cx.get("walking") or [])]
        by_f = {r["f"]: r for r in recs}
        SIT_DOWN, STAND_UP = 12, 18

        def action(f):
            for w0, w1 in walks:
                if w0 <= f < w1:
                    return "walk"
            for s in sits:
                if s["f0"] - SIT_DOWN <= f < s["f0"]:
                    return "sit_down"
                if s["f0"] <= f < s["f1"]:
                    return "seated"
                if s["f1"] <= f < s["f1"] + STAND_UP:
                    return "stand_up"
            return "stand"

        m = metrics.setdefault(ch, {"min_len_ratio": 1.0, "max_bend": 0.0, "max_joint_speed": 0.0, "max_slide_m": 0.0,
                                    "max_cable_frac": 0.0, "limbs": cx.get("limbs"), "proportions": cx.get("proportions")})
        # ---- proportions (static)
        hc, bc = cx.get("crop_head"), cx.get("crop_body")
        if hc and bc and cx.get("foot_y") and cx.get("neck_y") and cx.get("hip_y"):
            top, neck, hip, foot = hc[1], cx["neck_y"], cx["hip_y"], cx["foot_y"]
            T = foot - top
            fr = {"head": (neck - top) / T, "torso": (hip - neck) / T, "legs": (foot - hip) / T}
            wr = (hc[2] - hc[0]) / max(1e-6, bc[2] - bc[0])
            m["proportion"] = {k: round(x, 3) for k, x in fr.items()} | {"head_torso_w": round(wr, 3)}
            P = G["proportion"]
            bad = []
            if fr["head"] > P["head"][2] or wr > P["head_torso_w"][2]:
                st = "FAIL"
            elif not (P["head"][0] <= fr["head"] <= P["head"][1]) or not (P["torso"][0] <= fr["torso"] <= P["torso"][1]) \
                    or not (P["legs"][0] <= fr["legs"] <= P["legs"][1]) or not (P["head_torso_w"][0] <= wr <= P["head_torso_w"][1]):
                st = "WARN"
            else:
                st = None
            if st:
                bad = [f"head {fr['head']:.0%}", f"torso {fr['torso']:.0%}", f"legs {fr['legs']:.0%}", f"head/torso width {wr:.2f}"]
                findings.append({"check": "proportions", "status": st, "severity": SEV_GEO[st], "character": ch, "object": "body",
                                 "action": "-", "frames": [], "value": ", ".join(bad),
                                 "limit": "head 27-31 %, torso 31-35 %, legs 35-39 %, head/torso width 1.2-1.5",
                                 "kind": "measured", "root_cause": f"proportion profile '{cx.get('proportions')}' (rig2d.PROFILES)"})
        prev = None
        for r in recs:
            f = r["f"]
            if r["hidden"]:
                prev = None
                continue
            act = action(f)
            cut = f in cuts
            same = prev is not None and not cut and prev["view"] == r["view"] and (prev["mirror"] > 0) == (r["mirror"] > 0)
            # ---- limb shape, cable, flips (front / 3-4 only: the back view is a drawing)
            if r["view"] != "back":
                for key, lname in (("arm-1", "lengan_utuh_kiri"), ("arm+1", "lengan_utuh_kanan"), ("leg-1", "kaki_utuh_kiri"), ("leg+1", "kaki_utuh_kanan")):
                    J = r["j"].get(key)
                    if not J or None in J[:3] or not r["limb_vis"].get(lname):
                        continue
                    strip = (r.get("strip") or {}).get(lname)
                    if cx.get("limbs") != "curve" and not strip:
                        continue
                    sh = limb_shape(J[0], J[1], J[2], J[3], J[4], strip)
                    m["min_len_ratio"] = min(m["min_len_ratio"], sh["len_ratio"])
                    m["max_bend"] = max(m["max_bend"], abs(sh["bend"]))
                    if abs(sh["bend"]) >= G["cable_turn"]:
                        m["max_cable_frac"] = max(m["max_cable_frac"], sh["cable_frac"])
                    if sh["len_ratio"] < G["limb_len_warn"]:
                        st = "FAIL" if sh["len_ratio"] < G["limb_len_fail"] else "WARN"
                        v("limb_length", ch, lname, f, sh["len_ratio"], st, act,
                          "rubber shortening of the curve at a strong bend (pose bends the joint too far)", limit=G["limb_len_warn"])
                    if abs(sh["bend"]) > G["bend_warn"]:
                        st = "FAIL" if abs(sh["bend"]) > G["bend_fail"] else "WARN"
                        v("hyperflex", ch, lname, f, abs(sh["bend"]), st, act, "pose / IK folds the joint", limit=G["bend_warn"])
                    if abs(sh["bend"]) >= G["cable_turn"] and sh["cable_frac"] >= G["cable_frac"]:
                        v("angular_limb", ch, lname, f, sh["cable_frac"], "WARN", act,
                          "two straight segments with the whole bend at the joint (skinned 'cable' limb)", limit=G["cable_frac"])
                    if same:
                        Jp = prev["j"].get(key)
                        if Jp and None not in Jp[:3] and prev["limb_vis"].get(lname):
                            b0, b1 = bend_deg(*Jp[:3]), sh["bend"]
                            if abs(b0) > G["flip_min"] and abs(b1) > G["flip_min"] and (b0 > 0) != (b1 > 0):
                                v("joint_flip", ch, lname, f, round(b1 - b0, 1), "FAIL", act, "IK chose the other elbow/knee branch")
            # ---- joint speed / acceleration (rig rotations)
            if same:
                for key, angs in r["ang"].items():
                    pa = prev["ang"].get(key)
                    if not pa:
                        continue
                    wl = act == "walk" and key.startswith("leg")
                    sw, sf, aw = ((G["walk_leg_speed_warn"], G["walk_leg_speed_fail"], G["walk_leg_accel_warn"]) if wl
                                  else (G["speed_warn"], G["speed_fail"], G["accel_warn"]))
                    for idx, jn in ((0, "root joint"), (1, "middle joint")):
                        sp = abs(angs[idx] - pa[idx])
                        m["max_joint_speed"] = max(m["max_joint_speed"], sp)
                        if sp > sw:
                            st = "FAIL" if sp > sf else "WARN"
                            v("joint_speed", ch, f"{key} {jn}", f, round(sp, 1), st, act, "keys too close / pose pop", limit=sw)
                        pp = by_f.get(f - 2)
                        if pp and not pp["hidden"] and (f - 1) not in cuts and pp["ang"].get(key) and pp["view"] == r["view"] \
                                and (pp["mirror"] > 0) == (r["mirror"] > 0):
                            acc = abs(angs[idx] - 2 * pa[idx] + pp["ang"][key][idx])
                            if acc > aw:
                                v("joint_accel", ch, f"{key} {jn}", f, round(acc, 1), "WARN", act, "abrupt start/stop (no ease)",
                                  kind="heuristic", limit=aw)
            # ---- silhouette pops and drawing/rig swaps (legs)
            squash = abs(abs(prev["mirror"]) - abs(r["mirror"])) > 0.02 if prev else False
            if same and not squash and prev.get("legs_box") and r.get("legs_box"):
                b0, b1 = prev["legs_box"], r["legs_box"]
                jump = max(abs(b1[i] - b0[i]) for i in range(4))
                swap = any(prev["limb_vis"].get(k) != r["limb_vis"].get(k) for k in ("kaki_utuh_kiri", "kaki_sit", "lutut_sit_q"))
                if swap:
                    v("drawing_swap", ch, "legs", f, round(jump, 3), "FAIL" if jump > 0.5 * G["pop_m"] else "WARN", act,
                      "seated drawing <-> rig legs swapped inside a shot", limit=0.5 * G["pop_m"])
                elif act == "walk" and cx.get("limbs") == "curve":
                    # rig-drawn walking legs (2026-11-29): the two-leg BOX edge changes owner (swing leg -> stance leg) and
                    # a real swing foot moves faster than pop_m (2-3x body speed), so the box gave false pops on a smooth
                    # swing. Test each knee/ankle path instead: a pop = a one-frame velocity SPIKE (fast AND not shared
                    # by the neighbouring frames). Sprite / drawn legs keep the box test (their pops are drawing swaps).
                    nx_ = by_f.get(f + 1)
                    pv = by_f.get(f - 2)
                    if nx_ and pv and not nx_["hidden"] and not pv["hidden"]:
                        worst = 0.0
                        for key in ("leg-1", "leg+1"):
                            Js = [x["j"].get(key) for x in (pv, prev, r, nx_)]
                            if any(not J or None in J[:3] for J in Js):
                                continue
                            for i in (1, 2):
                                vs = [math.dist(Js[k + 1][i], Js[k][i]) for k in range(3)]
                                if vs[1] > G["pop_m"]:
                                    worst = max(worst, vs[1] - 0.5 * (vs[0] + vs[2]))
                        if worst > G["pop_spike_m"]:
                            v("limb_pop", ch, "legs", f, round(worst, 3), "FAIL", act,
                              "knee/ankle jumps in one frame (velocity spike, pose pop)", limit=G["pop_spike_m"])
                elif jump > G["pop_m"]:
                    v("limb_pop", ch, "legs", f, round(jump, 3), "FAIL", act, "leg silhouette jumps in one frame (pose pop)",
                      limit=G["pop_m"])
            # ---- one-frame turns (false negative found by the independent review, 2026-11-29): the checks above compare
            # only same-view frames, so a front <-> 3/4 drawing switch with the mirror flipping sign in ONE frame (head,
            # arms and legs all change at once) was never tested. A turn must pass through the squash (|mirror| small)
            # or spread over frames; a sign flip while both sides are >= turn_wide wide is a pop.
            if prev is not None and not cut and (prev["mirror"] > 0) != (r["mirror"] > 0) \
                    and min(abs(prev["mirror"]), abs(r["mirror"])) >= G["turn_wide"] \
                    and not (cx.get("directional") and prev.get("drawing") == r.get("drawing") == "front"):
                # (directional rigs: a sign change ON the symmetric front drawing is invisible -- arm channels step)
                pj = 0.0
                for key in ("arm-1", "arm+1", "leg-1", "leg+1"):
                    a0, a1 = prev["ang"].get(key), r["ang"].get(key)
                    if a0 and a1:
                        pj = max(pj, max(abs(x - y) for x, y in zip(a0, a1)))
                bj = max((abs(x - y) for x, y in zip(prev.get("legs_box") or [], r.get("legs_box") or [])), default=0.0)
                bad = pj > G["speed_fail"] or bj > G["pop_m"]
                v("turn_pop", ch, "body", f, round(min(abs(prev["mirror"]), abs(r["mirror"])), 2), "FAIL" if bad else "WARN", act,
                  "front <-> 3/4 drawing switch in one frame (mirror flips sign at full width)"
                  + ("; the pose jumps with it" if bad else ""), limit=G["turn_wide"])
            # ---- edge-on card turns (false negative found by the independent review of the 2026-11-29 correction):
            # replacing the one-frame switch with a squash through a thin card reads as a paper flip (a sliver of the
            # character for several frames). Flag the narrowest width around every mirror sign flip.
            if prev is not None and not cut and (prev["mirror"] > 0) != (r["mirror"] > 0):
                around = [abs(x["mirror"]) for g in range(f - 4, f + 5) if (x := by_f.get(g)) and not x["hidden"]]
                w_min = min(around) if around else 1.0
                if w_min < G["turn_edge_warn"]:
                    v("turn_edge_on", ch, "body", f, round(w_min, 2), "FAIL" if w_min < G["turn_edge_fail"] else "WARN",
                      act, "card turns edge-on (paper flip): the character reads as a thin sliver during the turn",
                      kind="heuristic", limit=G["turn_edge_warn"])
            # ---- camera-aware directional checks (2026-11-29)
            if cx.get("directional"):
                # sprite pop: the drawing must move through the directional ladder one step per frame at most
                i0, i1 = (drawing_index(prev), drawing_index(r)) if prev is not None else (None, None)
                if prev is not None and not cut and i0 is not None and i1 is not None and abs(i1 - i0) > 1:
                    v("sprite_pop", ch, "drawing", f, f"{prev.get('drawing')}{'-' if prev['mirror'] < 0 else '+'} -> "
                      f"{r.get('drawing')}{'-' if r['mirror'] < 0 else '+'}", "FAIL", act,
                      "drawing switch skips the intermediate directional drawings (turn / camera move too fast)", limit=1)
                if prev is not None and not cut and (prev.get("drawing") == "back") != (r.get("drawing") == "back") \
                        and prev.get("drawing") and r.get("drawing"):
                    v("sprite_pop", ch, "drawing", f, f"{prev.get('drawing')} -> {r.get('drawing')}", "WARN", act,
                      "switch to / from the back drawing: no rear-3/4 drawing (NOT_SUPPORTED direction)", kind="heuristic")
                # abrupt facial-feature change between consecutive frames (same eye expression)
                tm = cx.get("turn_metrics")
                if prev is not None and not cut and tm and prev.get("eyes") and r.get("eyes") \
                        and prev["eyes"].split("_")[1] == r["eyes"].split("_")[1] \
                        and (prev.get("drawing"), prev["mirror"]) != (r.get("drawing"), r["mirror"]):
                    e0, e1 = eye_marks(prev, tm), eye_marks(r, tm)
                    fe = eye_marks({"drawing": "front", "mirror": 1}, tm)
                    ref = abs(fe[-1][0] - fe[0][0]) if len(fe) == 2 else 200.0
                    if e0 and e1 and len(e0) != len(e1):
                        v("face_feature_jump", ch, "eyes", f, f"{len(e0)} -> {len(e1)} eyes", "WARN", act,
                          "eye count changes in one frame (3/4 <-> profile drawing switch)", kind="heuristic")
                    elif e0 and e1:
                        sh = max(abs(a[0] - b[0]) for a, b in zip(e0, e1)) / ref
                        sz = max(max(abs(a[2] - b[2]) / max(a[2], 1e-6), abs(a[3] - b[3]) / max(a[3], 1e-6)) for a, b in zip(e0, e1))
                        if sh > G["face_shift_warn"]:
                            v("face_feature_jump", ch, "eye position", f, round(sh, 3), "FAIL" if sh > G["face_shift_fail"] else "WARN",
                              act, "eyes jump across the face in one frame (drawing change without intermediates)",
                              limit=G["face_shift_warn"])
                        if sz > G["face_size_warn"]:
                            v("face_feature_jump", ch, "eye size", f, round(sz, 3), "FAIL" if sz > G["face_size_fail"] else "WARN",
                              act, "eye size changes in one frame (drawing change / card squash)", limit=G["face_size_warn"])
                # physical orientation vs the drawing shown (engine 'orient': heading, rel angle, class, drawing)
                o = r.get("orient")
                if o and o[1] is not None and r.get("drawing"):
                    cls, dr = o[2], r["drawing"]
                    if cls in ("rear_3q", "back") and dr not in ("back", "s"):
                        v("view_orientation", ch, "drawing", f, f"{cls} shown as {dr}", "FAIL", act,
                          "forced front-facing: the body faces away but a face drawing is shown")
                    elif cls == "back" and dr == "s":
                        v("view_orientation", ch, "drawing", f, f"{cls} shown as {dr}", "FAIL", act,
                          "the body faces away but the profile drawing is shown")
                    # (rear_3q shown as the profile: the NEAREST existing drawing -- no rear-3/4 drawing exists; it is
                    # reported as view_unsupported below, never as PASS)
                    elif cls in ("front", "front_3q") and dr == "back":
                        v("view_orientation", ch, "drawing", f, f"{cls} shown as back", "FAIL", act,
                          "the body faces the camera but the back drawing is shown")
                    elif dr not in ("front", "back") and abs(o[1]) > 15 and (o[1] > 0) != (r["mirror"] > 0):
                        v("view_orientation", ch, "drawing", f, round(o[1], 1), "FAIL", act,
                          "mirrored: the drawing faces the other side of the screen than the body")
                    sup = (cx.get("orient_support") or {}).get(cls, "")
                    if not sup.startswith("supported"):
                        v("view_unsupported", ch, cls, f, round(o[1], 1), "WARN", act,
                          f"direction '{cls}' has no own drawing: {sup or 'unknown'}", kind="heuristic")
                # silhouette width of the drawing actually shown (directional drawings narrow by design, never edge-on)
                if tm and r.get("drawing") in tm and "front" in tm:
                    bw = lambda d: (tm[d].get("badan") or {}).get("box")                          # noqa: E731
                    if bw(r["drawing"]) and bw("front"):
                        w_eff = (bw(r["drawing"])[2] - bw(r["drawing"])[0]) / (bw("front")[2] - bw("front")[0]) * abs(r["mirror"])
                        if w_eff < G["turn_edge_warn"]:
                            v("turn_edge_on", ch, "body", f, round(w_eff, 2), "FAIL" if w_eff < G["turn_edge_fail"] else "WARN",
                              act, "silhouette collapses (drawing width x card scale)", kind="heuristic", limit=G["turn_edge_warn"])
            if r.get("cam_elev") is not None and abs(r["cam_elev"]) > G["elev_warn"]:
                ev = abs(r["cam_elev"])
                v("camera_elevation", ch, "card", f, round(r["cam_elev"], 1), "FAIL" if ev > G["elev_fail"] else "WARN", act,
                  "steep high / low camera: the vertical card foreshortens (paper-thin from above / below; NOT_SUPPORTED "
                  "beyond the fail angle)", limit=G["elev_warn"])
            # limb swap / discontinuity (world hands): hands trading places, or a hand jumping on a drawing change
            # keyed by PHYSICAL arm (canvas side x mirror sign): after a mirror flip canvas arm -1 draws the other physical
            # arm, which is a relabel, not a swap
            phys_arms = lambda rr: {f"arm{int(k[3:]) * (1 if rr['mirror'] >= 0 else -1):+d}": v_ for k, v_ in (rr.get("jw") or {}).items()}  # noqa: E731
            jw0, jw1 = phys_arms(prev) if prev else {}, phys_arms(r)
            if prev is not None and not cut and all(k in jw0 and k in jw1 for k in ("arm-1", "arm+1")):
                A0, B0, A1, B1 = jw0["arm-1"][-1], jw0["arm+1"][-1], jw1["arm-1"][-1], jw1["arm+1"][-1]
                straight = math.dist(A0, A1) + math.dist(B0, B1)
                crossed = math.dist(A0, B1) + math.dist(B0, A1)
                # hands that are close together in both frames (crossing in a profile walk) can't be told apart by
                # position: a swap is two SEPARATED hands trading places
                apart = min(math.dist(A0, B0), math.dist(A1, B1)) > 2 * G["swap_m"]
                if apart and straight > 2 * G["swap_m"] and crossed < 0.5 * straight:
                    v("limb_swap", ch, "hands", f, round(straight, 3), "FAIL", act,
                      "the two hands trade places in one frame (arm channels swapped)", limit=2 * G["swap_m"])
                if not same:
                    rt = math.dist(prev["root"][:3], r["root"][:3]) if prev.get("root") and r.get("root") else 0.0
                    for k in ("arm-1", "arm+1"):
                        jmp = math.dist(jw0[k][-1], jw1[k][-1]) - rt
                        if jmp > G["limb_jump_m"]:
                            v("limb_discontinuity", ch, k, f, round(jmp, 3), "FAIL", act,
                              "hand jumps when the drawing / mirror changes", limit=G["limb_jump_m"])
            # unnatural curvature: extended raised arm sagging into a U
            if r["view"] != "back" and cx.get("limbs") == "curve":
                for key, lname in (("arm-1", "lengan_utuh_kiri"), ("arm+1", "lengan_utuh_kanan")):
                    J = r["j"].get(key)
                    if J and None not in J[:3] and r["limb_vis"].get(lname):
                        sg = arm_sag(J, G["sag_frac"], G["reach_frac"])
                        if sg > G["sag_frac"]:
                            v("arm_sag", ch, lname, f, round(sg, 3), "FAIL" if sg > 2 * G["sag_frac"] else "WARN", act,
                              "extended arm sags into a U (elbow below the shoulder-hand line)", limit=G["sag_frac"])
            # held prop detaching from the hand
            if prev is not None and not cut:
                for pn, d1 in (r.get("prop_d") or {}).items():
                    d0 = (prev.get("prop_d") or {}).get(pn)
                    if d0 is not None and d0 < G["prop_hold_m"] and d1 - d0 > G["prop_jump_m"]:
                        v("prop_detach", ch, pn, f, round(d1 - d0, 3), "FAIL", act,
                          "held prop leaves the hand in one frame", limit=G["prop_jump_m"])
            # ---- ground contact and sliding (standing / walking; feet visible)
            soles = r.get("soles") or {}
            declared = any(len(s) > 5 and s[5] is not None for s in soles.values())
            if declared and r["view"] != "back":
                # walking feet are drawn by projection: compare the drawn floor point with the declared plant point
                for sd, s in soles.items():
                    if s[5] == 1 and s[4] is not None and s[6]:
                        dm = math.dist(s[4], s[6])
                        if dm > G["foot_mismatch_warn"]:
                            v("foot_mismatch", ch, f"foot{sd}", f, round(dm, 3), "FAIL" if dm > G["foot_mismatch_fail"] else "WARN",
                              act, "drawn stance foot is not on its planted floor point (leg out of reach / IK clamp)",
                              limit=G["foot_mismatch_warn"])
            elif act in ("stand", "walk") and soles and r["view"] != "back":
                zs = [s[2] for s in soles.values()]
                lo = min(zs)
                if lo > G["float_warn"]:
                    v("floating", ch, "feet", f, round(lo, 3), "FAIL" if lo > G["float_fail"] else "WARN", act, "no sole on the ground",
                      limit=G["float_warn"])
                if lo < -G["float_warn"]:
                    v("sinking", ch, "feet", f, round(lo, 3), "FAIL" if lo < -G["float_fail"] else "WARN", act, "sole below the ground",
                      limit=-G["float_warn"])
            # world foot lock (primary, 2026-11-29): a planted sole's FLOOR point along the camera ray (where the viewer
            # sees the foot stand) must not move; camera moves change the ray, not the hit point, so camera motion is
            # never mistaken for sliding. Needs samples with the ground point (soles[...][4]).
            if prev is not None and not cut and act in ("stand", "walk") and soles and prev.get("soles") and r["view"] != "back":
                turning = abs(abs(prev["mirror"]) - abs(r["mirror"])) > 0.02 or (prev["mirror"] > 0) != (r["mirror"] > 0)
                psol = phys_soles(prev, cx.get("directional"))
                for sd, s in phys_soles(r, cx.get("directional")).items():
                    p = psol.get(sd)
                    if not p or len(s) < 5 or len(p) < 5 or s[4] is None or p[4] is None:
                        continue
                    if not (planted(s, G["planted_z"]) and planted(p, G["planted_z"])):
                        continue
                    dm = math.dist(p[4], s[4])
                    m["max_slide_world_m"] = max(m.get("max_slide_world_m", 0.0), dm)
                    if dm > G["slide_m_warn"]:
                        v("foot_sliding", ch, f"foot{sd}", f, round(dm, 4),
                          "WARN" if ((turning and not cx.get("directional")) or dm <= G["slide_m_fail"]) else "FAIL", act,
                          "turn squash moves a planted foot" if turning else "planted foot moves on the floor (world foot lock broken)",
                          limit=G["slide_m_warn"])
            # screen-space slide (supplementary evidence, heuristic: px depend on distance to camera)
            if same and act in ("stand", "walk") and soles and prev.get("soles"):
                for sd, s in soles.items():
                    p = prev["soles"].get(sd)
                    if not p or len(s) < 4 or s[3] is None or not (planted(s, G["planted_z"]) and planted(p, G["planted_z"])):
                        continue
                    d = s[3]                                      # screen px, camera-compensated
                    m["max_slide_m"] = max(m["max_slide_m"], math.dist(p[:2], s[:2]))
                    m["max_slide_px"] = max(m.get("max_slide_px", 0.0), d)
                    if d > G["slide_px_warn"]:
                        turning = abs(abs(prev["mirror"]) - abs(r["mirror"])) > 0.02
                        v("foot_sliding_screen", ch, f"foot{sd}", f, d, "WARN", act,
                          "turn squash moves a planted foot" if turning else "planted foot moves on screen",
                          kind="heuristic", limit=G["slide_px_warn"])
            # ---- environment contact (physical proxy) and swept tunnelling
            for part, obj, dist in r.get("env") or []:
                seat = next((s for s in sits if s["f0"] - SIT_DOWN <= f < s["f1"] + STAND_UP), None)
                intended = seat and obj in (seat.get("seat_objects") or []) and part in ("pelvis", "knee-1", "knee+1", "foot-1", "foot+1",
                                                                         "hand-1", "hand+1")   # hands resting on the own seat
                if intended:
                    continue
                if dist < 0:
                    v("tunnelling", ch, f"{part} -> {obj}", f, "swept", "FAIL", act, "body point passed through a surface between frames")
                else:
                    r_ = G["contact_r"].get(part, 0.05)
                    inside = dist < G["penetrate_frac"] * r_
                    deep = part.startswith("hand") and dist < G["hand_deep_frac"] * r_
                    v("env_penetration" if inside else "env_contact", ch, f"{part} -> {obj}", f, dist,
                      "FAIL" if (inside and (part in ("pelvis", "chest", "head") or deep)) else "WARN", act,
                      "body proxy inside an environment object" if inside else "body touching an environment object (no clearance)",
                      limit=round(G["penetrate_frac"] * r_, 3) if inside else r_)
            for other, d in (r.get("near") or {}).items():
                if d < G["char_overlap"]:
                    v("char_overlap", ch, other, f, d, "FAIL", act, "two characters occupy the same space", limit=G["char_overlap"])
            prev = r
        # ---- action-aware: sit / stand phases
        for s in sits:
            f0, f1 = s["f0"], s["f1"]
            seated = [by_f[f] for f in range(f0 + 2, f1 - 2) if f in by_f and not by_f[f]["hidden"]]
            if s.get("seat") and seated and cx.get("seat_y_px") and ctx["characters"][ch].get("rig_meta", {}).get("canvas"):
                Hc = ctx["characters"][ch]["rig_meta"]["canvas"][1]
                errs = []
                for r in seated:
                    butt = r["root"][2] + r["pelvis_z"] - (cx["seat_y_px"] - cx["hip_y"]) * u
                    errs.append((r["f"], butt - s["seat"][2]))
                worst = max(errs, key=lambda e: abs(e[1]))
                m.setdefault("seat_err_m", []).append(round(worst[1], 3))
                for f, e in errs:
                    if abs(e) > G["seat_warn"]:
                        v("seat_contact", ch, s.get("seat_name") or "seat", f, round(e, 3), "FAIL" if abs(e) > G["seat_fail"] else "WARN",
                          "seated", "butt line not on the seat top (seat height / sit drop mismatch)", limit=G["seat_warn"])
            rise = [by_f[f] for f in range(f1, f1 + STAND_UP + 1) if f in by_f and not by_f[f]["hidden"]]
            if len(rise) >= 6:
                pz = [r["pelvis_z"] for r in rise]
                for a, b in zip(rise, rise[1:]):
                    if abs(b["pelvis_z"] - a["pelvis_z"]) > G["pelvis_pop"]:
                        v("pelvis_pop", ch, "pelvis", b["f"], round(b["pelvis_z"] - a["pelvis_z"], 3), "FAIL", "stand_up",
                          "pelvis height jumps in one frame", limit=G["pelvis_pop"])
                z0, z1 = pz[0], max(pz)
                onset = None
                if z1 - z0 > 0.05:
                    onset = next(r["f"] for r in rise if r["pelvis_z"] - z0 > 0.25 * (z1 - z0))
                    lw = [abs(r["waist_deg"]) for r in rise]
                    lead = next((r["f"] for r in rise if abs(r["waist_deg"]) >= 0.5 * max(lw)), onset) if max(lw) > 3 else None
                    if lead is None:
                        v("rise_phase", ch, "waist", onset, 0.0, "WARN", "stand_up", "rises with no forward lean (weight never shifts)",
                          kind="heuristic")
                    elif lead > onset:
                        v("rise_phase", ch, "waist", onset, lead - onset, "WARN", "stand_up", "pelvis rises before the weight shift",
                          kind="heuristic", limit=0)
                    mid = next(r for r in rise if r["pelvis_z"] - z0 > 0.3 * (z1 - z0))
                    if mid["view"] == "q":
                        for sd in ("-1", "+1"):
                            J = mid["j"].get(f"leg{sd}")
                            if J and None not in J[:3]:
                                Lt = math.dist(J[0], J[1]) + math.dist(J[1], J[2])
                                dx = abs(J[2][0] - J[0][0])
                                if dx > G["support_frac"] * Lt:
                                    v("rise_support", ch, f"leg{sd}", mid["f"], round(dx / Lt, 2), "FAIL", "stand_up",
                                      "rising with the feet out in front (no support under the body)", limit=G["support_frac"])
                for sd in (("-1", "+1") if onset else ()):  # after the rise onset (the early foot tuck may bend the knee)
                    ks = [abs(r["ang"].get(f"leg{sd}", [0, 0])[1]) for r in rise if r["view"] != "back" and r["f"] >= onset]
                    lo_ = ks[0] if ks else 0
                    for k_ in ks[1:]:
                        if k_ > lo_ + G["knee_reverse"]:
                            v("knee_reversal", ch, f"leg{sd}", f1, round(k_ - lo_, 1), "WARN", "stand_up", "knee bends again while rising",
                              kind="heuristic", limit=G["knee_reverse"])
                            break
                        lo_ = min(lo_, k_)
                if s.get("footprint") and len(s["footprint"]) >= 3:
                    # 2026-11-29: the seat's real ground footprint (hull of all its parts) vs where the viewer sees each
                    # foot stand (camera-ray floor point) -- every frame from the end of the rise through the step-out,
                    # walking frames INCLUDED, plus the midpoint between frames (subframe). Inside = standing in the
                    # chair (FAIL); outside but closer than clear_m = insufficient clearance (WARN). The seated span is
                    # intended contact and is not tested here.
                    fp = s["footprint"]
                    ws = [w for w in walks if w[0] >= f1]
                    f_end = (ws[0][1] if ws else f1 + STAND_UP + 30) + 6
                    prevg = {}
                    for f in range(f1 + STAND_UP, f_end + 1):
                        r = by_f.get(f)
                        if not r or r["hidden"] or not r.get("soles"):
                            prevg = {}
                            continue
                        for sd, so in r["soles"].items():
                            g = so[4] if len(so) > 4 else None
                            if g is None or not planted(so, G["planted_z"]):   # a lifted foot's ray hits the floor
                                prevg.pop(sd, None)                             # elsewhere: only standing feet count
                                continue
                            pts = [g] + ([((g[0] + prevg[sd][0]) / 2, (g[1] + prevg[sd][1]) / 2)] if sd in prevg else [])
                            prevg[sd] = g
                            dmin = min(poly_signed_dist(fp, q) for q in pts)
                            if dmin < 0:
                                v("step_clear", ch, f"foot{sd} in {s.get('seat_name') or 'seat'}", f, round(dmin, 3), "FAIL",
                                  action(f),
                                  "standing inside the seat footprint after the rise (feet among the chair parts)", limit=0.0)
                            elif dmin < G["clear_m"] and action(f) != "walk":
                                v("seat_clearance", ch, f"foot{sd} near {s.get('seat_name') or 'seat'}", f, round(dmin, 3), "WARN",
                                  "stand_up", "standing closer than the clearance to the seat", limit=G["clear_m"])
                elif s.get("seat"):
                    inside = [r["f"] for f in range(f1 + STAND_UP, f1 + STAND_UP + 60) if (r := by_f.get(f)) and not r["hidden"]
                              and action(f) != "walk" and math.dist(r["root"][:2], s["seat"][:2]) < G["clear_r"]]
                    if len(inside) > G["clear_frames"]:
                        for f in inside:
                            v("step_clear", ch, s.get("seat_name") or "seat", f, len(inside), "WARN", "stand_up",
                              "standing inside the chair footprint after the rise (no step clear)", limit=G["clear_frames"])
        # ---- planted feet across a drawing change (turn / camera move while standing): +-4 frames around the change
        for f, r in by_f.items():
            p = by_f.get(f - 1)
            if not p or r["hidden"] or p["hidden"] or f in cuts or action(f) != "stand" or not cx.get("directional"):
                continue
            if (p.get("drawing"), p["mirror"] > 0) == (r.get("drawing"), r["mirror"] > 0):
                continue
            a_, b_ = by_f.get(f - 4), by_f.get(f + 4)
            if not a_ or not b_ or any(c in cuts for c in range(f - 3, f + 5)):
                continue
            pa = phys_soles(a_, True)
            for sd, so in phys_soles(b_, True).items():
                sa = pa.get(sd)
                if not sa or len(so) < 5 or len(sa) < 5 or so[4] is None or sa[4] is None:
                    continue
                if planted(so, G["planted_z"]) and planted(sa, G["planted_z"]):
                    dd = math.dist(sa[4], so[4])
                    if dd > G["turn_drift_warn"]:
                        v("turn_foot_drift", ch, f"foot{sd}", f, round(dd, 3), "FAIL" if dd > G["turn_drift_fail"] else "WARN",
                          "stand", "planted foot drifts while the body turns / the drawing changes", limit=G["turn_drift_warn"])
        # ---- action-aware: walk
        for w0, w1 in walks:
            wr = [by_f[f] for f in range(w0, w1) if f in by_f and not by_f[f]["hidden"] and by_f[f]["view"] != "back"]
            if len(wr) < 8:
                continue
            for sd in ("-1", "1"):
                zs = [r["soles"].get(sd, [0, 0, 0])[2] for r in wr if r.get("soles")]
                if zs and max(zs) < G["swing_min"]:
                    v("swing_clearance", ch, f"foot{sd}", w0, round(max(zs), 3), "WARN", "walk", "foot never lifts (shuffle)",
                      kind="heuristic", limit=G["swing_min"])
            for key in ("arm-1", "arm+1"):
                a = [r["ang"].get(key, [0, 0])[0] for r in wr]
                if a and max(a) - min(a) < G["arm_swing_min"]:
                    v("arm_swing", ch, key, w0, round(max(a) - min(a), 1), "WARN", "walk", "arms do not swing with the stride",
                      kind="heuristic", limit=G["arm_swing_min"])
            for r in wr:
                if r["view"] != "q":
                    continue
                A, Bj = r["j"].get("leg-1"), r["j"].get("leg+1")
                if not A or not Bj or None in A[:3] or None in Bj[:3]:
                    continue
                Lt = math.dist(A[0], A[1]) + math.dist(A[1], A[2])
                sl = r.get("soles") or {}
                both = len(sl) == 2 and all(x[2] <= G["planted_z"] * 2 for x in sl.values())
                # an X: the THIGHS cross clearly below the hip while both feet are down (shins passing each other at
                # the passing pose is a normal side-view overlap, not a scissor)
                for s1, s2 in (((A[0], A[1]), (Bj[0], Bj[1])),):
                        p = segs_cross(*s1, *s2)
                        if p and both and 0.1 * Lt < (A[0][1] - p[1]) < G["scissor_frac"] * Lt + 0.1 * Lt:
                            v("scissor_walk", ch, "legs", r["f"], round((A[0][1] - p[1]) / Lt, 2), "WARN", "walk",
                              "legs cross into an X below the hips (two hip pivots)", limit=G["scissor_frac"])
    for (check, ch, obj, st, act, cause, kind, lim), lst in viol.items():
        vals = dict(lst)
        for a, b in ranges([f for f, _ in lst]):
            fs = [f for f in vals if a <= f <= b]
            worst = max((vals[f] for f in fs), key=lambda x: abs(x) if isinstance(x, (int, float)) else 0)
            findings.append({"check": check, "status": st, "severity": SEV_GEO[st], "character": ch, "object": obj, "action": act,
                             "frames": [a, b], "value": worst, "limit": None if lim == "None" else lim, "kind": kind,
                             "root_cause": cause})
    findings.sort(key=lambda x: (x["status"] != "FAIL", x["character"], (x["frames"] or [0])[0]))
    checks = ("proportions", "limb_length", "hyperflex", "angular_limb", "joint_flip", "joint_speed", "joint_accel",
              "drawing_swap", "limb_pop", "turn_pop", "turn_edge_on", "floating", "foot_sliding_screen", "seat_clearance", "foot_mismatch", "sinking", "foot_sliding", "env_penetration", "env_contact", "tunnelling",
              "char_overlap", "seat_contact", "pelvis_pop", "rise_phase", "rise_support", "knee_reversal", "step_clear",
              "swing_clearance", "arm_swing", "scissor_walk", "sprite_pop", "face_feature_jump", "view_orientation",
              "view_unsupported", "camera_elevation", "limb_swap", "limb_discontinuity", "turn_foot_drift", "arm_sag",
              "prop_detach")
    summary = {c: worst_qc([x["status"] for x in findings if x["check"] == c] or ["PASS"]) for c in checks}
    summary["status"] = worst_qc(list(summary.values()))
    not_tested = [
        {"check": "front_view_depth", "reason": "a 2D rig has no depth for feet tucked under a seat in front view: chair-rail "
                                                "occlusion of the shins in front views stays a perceptual check"},
        {"check": "self_collision", "reason": "layered 2D limbs are ordered by design (NOT_APPLICABLE as a 3D test)"},
        {"check": "camera_clipping / framing / blink", "reason": "measured by qc.camera_clipping, qc.framing, qc.blink (not duplicated)"},
        {"check": "held_object_continuity / handover", "reason": "measured by qc.grip / qc.interaction (validator)"}]
    return {"findings": findings, "summary": summary, "not_tested": not_tested, "metrics": metrics}


_QC_RANK = {"FAIL": 4, "WARN": 3, "NOT_TESTED": 2, "PASS": 1, "NOT_APPLICABLE": 0}


def worst_qc(statuses):
    """FAIL > WARN > NOT_TESTED > PASS > NOT_APPLICABLE (empty -> NOT_TESTED); same order as studio.core.result"""
    st = [s for s in statuses if s]
    return max(st, key=lambda s: _QC_RANK.get(s, 2)) if st else "NOT_TESTED"
