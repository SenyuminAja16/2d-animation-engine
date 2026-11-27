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
