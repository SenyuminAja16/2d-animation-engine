"""Phase 4.1-E: provenance render per potongan (chunk) + validasi sebelum perakitan video.

Setiap potongan render (lokal atau Colab, termasuk sesi Colab tambahan) menulis satu berkas
    build/frames_<mode>/chunks/<a>-<b>_<waktu>_<lokasi>.json
berisi: build ID, checksum scene.blend yang dirender, source hash, config hash, rentang & daftar frame,
setelan render, lokasi/GPU, versi Blender (bila diketahui) dan SHA-256 setiap PNG keluaran.

Indeks frame (frames.json, skema 2) menyimpan per frame: build_id, status, chunk, sha256, dan catatan.
Status:
  terverifikasi_chunk  : frame ditulis oleh potongan bermetadata; checksum cocok saat diindeks
  warisan_tanpa_bukti  : indeks lama (sebelum Phase 4.1) / dibuat manual -> TIDAK ada bukti identitas build
Validasi (`validate`) dijalankan sebelum perakitan klip/video; FAIL menghentikan perakitan kecuali
ANIM_IZINKAN_TANPA_PROVENANCE=1 (hasilnya tetap dicatat sebagai FAIL di laporan & manifest)."""
import hashlib
import json
import os
import time
from pathlib import Path

SKEMA = 2


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def _build_dir(frames_dir):
    return Path(frames_dir).parent


def _manifest(build):
    p = Path(build) / "manifest.json"
    return json.loads(p.read_text()) if p.exists() else {}


def config_hash(build, settings):
    """hash konfigurasi: story.yaml + plan.json + setelan render"""
    build = Path(build)
    h = hashlib.sha256()
    for p in (build.parent / "story.yaml", build / "plan.json"):
        h.update(p.read_bytes() if p.exists() else b"-")
    h.update(json.dumps(settings, sort_keys=True).encode())
    return h.hexdigest()


def record_chunk(frames_dir, blend, files, settings, lokasi, extra=None):
    """files = [(frame, nama_png)] yang BARU ditulis potongan ini (yang ada di disk)"""
    frames_dir = Path(frames_dir)
    build = _build_dir(frames_dir)
    man = _manifest(build)
    files = [(int(f), n) for f, n in files if (frames_dir / n).exists() and (frames_dir / n).stat().st_size > 0]
    if not files:
        return None
    fr = sorted(f for f, _ in files)
    rec = {
        "skema": SKEMA,
        "build_id": man.get("build_id"),
        "scene_blend": str(blend),
        "scene_blend_sha256": sha256_file(blend) if Path(blend).exists() else None,
        "scene_blend_sha256_manifest": (man.get("scene_build") or {}).get("scene_blend_sha256"),
        "source_hash": (man.get("inputs") or {}).get("source_hash"),
        "config_hash": config_hash(build, settings),
        "rentang": [fr[0], fr[-1]],
        "frames": fr,
        "setelan_render": settings,
        "lokasi": lokasi,
        "dibuat": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "keluaran_sha256": {str(f): sha256_file(frames_dir / n) for f, n in files},
        **(extra or {}),
    }
    d = frames_dir / "chunks"
    d.mkdir(exist_ok=True)
    p = d / f"{fr[0]:04d}-{fr[-1]:04d}_{time.strftime('%Y%m%d%H%M%S')}_{lokasi.split(':')[0]}_{os.getpid()}.json"
    p.write_text(json.dumps(rec, indent=1))
    return p


def load_chunks(frames_dir, overlaps=None):
    """frame -> (berkas chunk, rekaman) yang DIPILIH. Phase 4.2: bila beberapa potongan menulis frame yang sama, dipilih
    potongan yang checksum-nya cocok dengan PNG di disk (bila ada), selain itu yang terbaru; semua kandidat dicatat di
    'overlaps' {frame: [nama chunk ...]} bila diberikan."""
    out, cand = {}, {}
    d = Path(frames_dir) / "chunks"
    if not d.exists():
        return out
    for p in sorted(d.glob("*.json"), key=lambda q: q.stat().st_mtime):
        try:
            rec = json.loads(p.read_text())
        except Exception:                                   # noqa: BLE001
            continue
        for f in rec.get("frames", []):
            cand.setdefault(int(f), []).append((p.name, rec))
    sums = {}
    for f, lst in cand.items():
        if len(lst) > 1:
            png = Path(frames_dir) / f"f_{f:04d}.png"
            sh = sums.get(f) or (sha256_file(png) if png.exists() else None)
            match = [c for c in lst if c[1].get("keluaran_sha256", {}).get(str(f)) == sh]
            out[f] = (match or lst)[-1]
            if overlaps is not None:
                overlaps[f] = {"kandidat": [c[0] for c in lst], "dipilih": out[f][0],
                               "alasan": "checksum cocok" if match else "terbaru (tidak ada yang cocok)"}
        else:
            out[f] = lst[0]
    return out


def read_index(frames_dir):
    """frames.json -> {frame(str): {build_id, status, ...}} (skema lama datar = warisan_tanpa_bukti)"""
    p = Path(frames_dir) / "frames.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    if isinstance(d, dict) and d.get("skema") == SKEMA:
        return d.get("frame", {})
    return {k: {"build_id": v, "status": "warisan_tanpa_bukti",
                "catatan": "indeks skema lama (sebelum Phase 4.1): hanya label build ID, tanpa checksum/metadata potongan"}
            for k, v in d.items()}


def write_index(frames_dir, frames, bid):
    """perbarui indeks untuk 'frames' yang ada di disk; status dari bukti chunk (bukan klaim)"""
    frames_dir = Path(frames_dir)
    idx = read_index(frames_dir)
    ch = load_chunks(frames_dir)
    for f in frames:
        png = frames_dir / f"f_{f:04d}.png"
        if not png.exists():
            continue
        c = ch.get(f)
        if c and c[1].get("build_id") == bid and c[1]["keluaran_sha256"].get(str(f)) == sha256_file(png):
            idx[str(f)] = {"build_id": bid, "status": "terverifikasi_chunk", "chunk": c[0],
                           "sha256": c[1]["keluaran_sha256"][str(f)]}
        elif str(f) not in idx or idx[str(f)].get("build_id") != bid:
            idx[str(f)] = {"build_id": bid, "status": "warisan_tanpa_bukti",
                           "catatan": "frame ada di disk tanpa metadata potongan yang cocok; build ID = label, bukan bukti"}
    (frames_dir / "frames.json").write_text(json.dumps(
        {"skema": SKEMA, "catatan": "status per frame: terverifikasi_chunk = checksum cocok dgn metadata potongan; "
                                    "warisan_tanpa_bukti = tidak ada bukti identitas build",
         "frame": idx}, sort_keys=True, indent=0))
    return idx


def build_ids(frames_dir, a, b):
    idx = read_index(frames_dir)
    return sorted({(idx.get(str(f)) or {}).get("build_id", "TANPA_ID") for f in range(a, b + 1)})


def validate(frames_dir, a, b, bid=None):
    """validasi provenance frame a..b sebelum perakitan -> laporan (status PASS/FAIL per cek)"""
    frames_dir = Path(frames_dir)
    build = _build_dir(frames_dir)
    man = _manifest(build)
    bid = bid or man.get("build_id")
    scene_sha = (man.get("scene_build") or {}).get("scene_blend_sha256")
    src = (man.get("inputs") or {}).get("source_hash")
    ov = {}
    ch = load_chunks(frames_dir, ov)
    miss, nometa, badsum, wrong_bid, wrong_scene, wrong_src = [], [], [], [], [], []
    wrong_cfg, noid = [], []
    cfg_cache = {}
    settings = set()
    for f in range(a, b + 1):
        png = frames_dir / f"f_{f:04d}.png"
        if not png.exists() or png.stat().st_size == 0:
            miss.append(f); continue
        c = ch.get(f)
        if not c:
            nometa.append(f); continue
        rec = c[1]
        if rec["keluaran_sha256"].get(str(f)) != sha256_file(png):
            badsum.append(f)
        if rec.get("build_id") != bid:
            wrong_bid.append(f)
        if scene_sha and rec.get("scene_blend_sha256") != scene_sha:
            wrong_scene.append(f)
        if src and rec.get("source_hash") != src:
            wrong_src.append(f)
        if not rec.get("build_id") or not rec.get("config_hash") or not rec.get("scene_blend_sha256"):
            noid.append(f)                                  # Phase 4.2: identitas kritis hilang -> FAIL
        key = json.dumps(rec.get("setelan_render", {}), sort_keys=True)
        if key not in cfg_cache:
            cfg_cache[key] = config_hash(build, rec.get("setelan_render", {}))
        if rec.get("config_hash") and rec["config_hash"] != cfg_cache[key]:
            wrong_cfg.append(f)                             # story.yaml / plan.json berubah sesudah frame dirender
        s = rec.get("setelan_render", {})
        settings.add(json.dumps({k: s.get(k) for k in ("resolution", "samples", "engine", "alpha_tokoh", "glare")}, sort_keys=True))

    def st(lst):
        return {"status": "PASS" if not lst else "FAIL", "jumlah": len(lst), "contoh": lst[:10]}
    cek = {"frame_lengkap": st(miss), "metadata_potongan": st(nometa), "checksum_keluaran": st(badsum),
           "build_id_sama": st(wrong_bid), "checksum_adegan_sama": st(wrong_scene), "source_hash_sama": st(wrong_src),
           "setelan_render_seragam": {"status": "PASS" if len(settings) <= 1 else "FAIL", "varian": sorted(settings)}}
    cek["config_hash_sama"] = st(wrong_cfg)
    cek["identitas_potongan_lengkap"] = st(noid)
    # Phase 4.2: identitas build kritis yang HILANG = FAIL (bukan NOT_TESTED/PASS tanpa syarat)
    for k_, v_, why in (("checksum_adegan_sama", scene_sha, "manifest tanpa scene_blend_sha256"),
                        ("source_hash_sama", src, "manifest tanpa source_hash"),
                        ("build_id_sama", bid, "build ID tidak diketahui")):
        if not v_:
            cek[k_] = {"status": "FAIL", "alasan": why + " (identitas kritis hilang)"}
    ok = all(v["status"] == "PASS" for v in cek.values())
    used = sorted({ch[f][0] for f in range(a, b + 1) if f in ch})
    recov = []
    d = frames_dir / "chunks"
    for nm in used:
        try:
            r_ = json.loads((d / nm).read_text())
        except Exception:                                   # noqa: BLE001
            continue
        if r_.get("peristiwa") or "manual" in str(r_.get("catatan", "")):
            recov.append({"chunk": nm, "peristiwa": r_.get("peristiwa") or "pemulihan_manual (dari catatan)",
                          "catatan": r_.get("catatan"), "frames": r_.get("rentang")})
    rep = {"rentang": [a, b], "build_id": bid, "status": "PASS" if ok else "FAIL", "cek": cek,
           "chunks": used, "potongan_tumpang_tindih": {str(k): v for k, v in sorted(ov.items()) if a <= k <= b},
           "pemulihan_manual": recov,
           "catatan": "PASS hanya bila SEMUA cek PASS; pemulihan manual tidak menggagalkan bila checksum & identitas cocok, "
                      "tetapi selalu dilaporkan."}
    (build / f"provenance_{a}_{b}.json").write_text(json.dumps(rep, indent=1))
    return rep


def record_video(build, path, jenis, sumber=None, catatan=None):
    """Phase 4.2: checksum video ASLI (hasil rakit) dan DISTRIBUSI (re-encode / salinan paket) -> build/video_checksum.json"""
    build = Path(build)
    p = build / "video_checksum.json"
    d = json.loads(p.read_text()) if p.exists() else {"video": []}
    man = _manifest(build)
    d["video"].append({"jenis": jenis, "berkas": str(path), "sha256": sha256_file(path), "ukuran": Path(path).stat().st_size,
                       "build_id": man.get("build_id"), "sumber_sha256": sha256_file(sumber) if sumber else None,
                       "sumber": str(sumber) if sumber else None, "catatan": catatan,
                       "dibuat": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    p.write_text(json.dumps(d, indent=1))
    return d["video"][-1]
