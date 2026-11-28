"""Provenance build (Phase 4A-A2).

Setiap build adegan mendapat BUILD ID = hash dari semua masukan yang menentukan gambar:
  source (engine/**/*.py, make.py, validator), story.yaml, timeline narasi, tokoh (VERSION + rig.json + semua PNG
  lapisan), manifest aset eksternal (aset.json), plan.json.
build/manifest.json mencatat masukan, build ID, waktu, dan semua keluaran (still, video, laporan, validator) dengan
frame, shot, pengaturan render, dan checksum SHA-256. PNG distempel metadata teks (build_id, frame, shot), MP4 lewat
tag 'comment'. Paket review hanya menerima berkas yang build ID-nya sama (verify()).

Proyek bukan repo git: 'git_commit' diisi bila ada, selain itu None dan source_hash dipakai."""
import hashlib
import json
import platform
import subprocess
import time
from pathlib import Path

from .common import ROOT

SOURCE_GLOBS = ["engine/*.py", "engine/sets/*.py", "engine/colab/*.py", "make.py"]     # menentukan adegan/render -> build ID
TOOL_GLOBS = ["scripts/dev/*.py", "tests/*.py"]   # alat analisis (validator, paket, uji): dicatat, TIDAK mengubah build ID


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def _hash_files(files, base):
    h = hashlib.sha256()
    for f in sorted(files):
        h.update(str(Path(f).relative_to(base)).encode()); h.update(b"\0")
        h.update(sha256_file(f).encode())
    return h.hexdigest()


def source_hash(globs=None):
    files = [p for g in (globs or SOURCE_GLOBS) for p in ROOT.glob(g) if p.is_file()]
    return _hash_files(files, ROOT), len(files)


def git_commit():
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def char_info(story):
    from . import chars as C
    out = {}
    for name, cdef in story.data.get("tokoh", {}).items():
        d = story.build / "chars" / name
        files = [p for p in d.glob("*") if p.suffix in (".png", ".json")] if d.exists() else \
            list((story.build / "chars").glob(f"{name}_*.png"))
        out[name] = {"chars_version": C.VERSION, "spec_hash": hashlib.sha256(json.dumps(cdef, sort_keys=True).encode()).hexdigest()[:16],
                     "rig_hash": _hash_files(files, story.build)[:16] if files else None, "n_files": len(files)}
    return out


def inputs(story):
    src, n_src = source_hash()
    asset_f = ROOT / "assets" / "external" / "aset.json"
    plan_f = story.build / "plan.json"
    tl_f = story.build / "audio" / "timeline.json"
    return {"git_commit": git_commit(), "source_hash": src, "source_files": n_src,
            "story_hash": sha256_file(story.dir / "story.yaml"),
            "timeline_hash": sha256_file(tl_f) if tl_f.exists() else None,
            "characters": char_info(story),
            "asset_manifest_hash": sha256_file(asset_f) if asset_f.exists() else None,
            "plan_hash": sha256_file(plan_f) if plan_f.exists() else None,
            "tools_hash": source_hash(TOOL_GLOBS)[0]}


def build_id_of(inp):
    # git_commit is RECORDED but not hashed (studio migration): source_hash already covers every source file, and a
    # commit that only touches docs/studio must not invalidate rendered frames. Hashed as None so IDs of builds made
    # before the repo had git (all Phase 4.x builds) are unchanged.
    key = json.dumps({k: (None if k == "git_commit" else v) for k, v in inp.items()
                      if k not in ("source_files", "tools_hash")}, sort_keys=True)
    return "P4-" + hashlib.sha256(key.encode()).hexdigest()[:10]


def _path(story):
    return story.build / "manifest.json"


def load(story):
    p = _path(story)
    return json.loads(p.read_text()) if p.exists() else None


def begin_scene(story):
    """dipanggil SEBELUM Blender membangun adegan: hitung build ID dari masukan saat ini"""
    inp = inputs(story)
    bid = build_id_of(inp)
    old = load(story)
    doc = {"build_id": bid, "story": story.slug, "inputs": inp,
           "scene_build": {"dimulai": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "blender": None, "selesai": None},
           "host": {"python": platform.python_version(), "os": platform.platform()},
           "outputs": [o for o in (old or {}).get("outputs", []) if o.get("build_id") == bid]}
    _path(story).write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    return bid


def end_scene(story, blender_version=None, seconds=None):
    doc = load(story)
    doc["scene_build"].update({"selesai": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "blender": blender_version,
                               "durasi_dtk": round(seconds, 1) if seconds else None})
    blend = story.build / "scene.blend"
    if blend.exists():
        doc["scene_build"]["scene_blend_sha256"] = sha256_file(blend)
    _path(story).write_text(json.dumps(doc, indent=1, ensure_ascii=False))


def current_id(story):
    doc = load(story)
    return doc["build_id"] if doc else None


def stamp_png(path, meta):
    """tulis metadata teks ke PNG (tanpa mengubah piksel)"""
    from PIL import Image, PngImagePlugin
    im = Image.open(path)
    im.load()
    info = PngImagePlugin.PngInfo()
    for k, v in (im.text or {}).items():
        if k not in meta:
            info.add_text(k, str(v))
    for k, v in meta.items():
        info.add_text(k, json.dumps(v) if not isinstance(v, str) else v)
    im.save(path, pnginfo=info)


def read_png_meta(path):
    from PIL import Image
    try:
        return dict(Image.open(path).text or {})
    except Exception:
        return {}


def shot_of(plan, f):
    for s in plan.get("shots", []):
        if s["f0"] <= f <= s["f1"]:
            return f"shot{s['n']:02d}_{s['kamera']}" + (f"_{s['subjek']}" if s.get("subjek") else "")
    return None


def register(story, path, kind, frame=None, shot=None, settings=None, stamp=True, extra=None):
    """catat keluaran ke manifest (+ stempel PNG). kind: still_raw | still_graded | video | klip | laporan | validasi | ..."""
    doc = load(story)
    if doc is None:
        raise RuntimeError("manifest.json belum ada: jalankan langkah 'adegan' dulu")
    path = Path(path)
    if stamp and path.suffix.lower() == ".png":
        meta = {"build_id": doc["build_id"], "kind": kind}
        if frame is not None:
            meta["frame"] = str(frame)
        if shot:
            meta["shot"] = shot
        stamp_png(path, meta)
    rec = {"file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path), "kind": kind,
           "build_id": doc["build_id"], "frame": frame, "shot": shot, "settings": settings or {},
           "sha256": sha256_file(path), "dibuat": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **(extra or {})}
    doc["outputs"] = [o for o in doc["outputs"] if o["file"] != rec["file"]] + [rec]
    _path(story).write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    return rec


def verify(story, paths):
    """-> [(berkas, status, build_id_berkas)]; status: OK | BEDA_BUILD | TIDAK_TERCATAT | CHECKSUM_BEDA"""
    doc = load(story) or {}
    bid = doc.get("build_id")
    recs = {o["file"]: o for o in doc.get("outputs", [])}
    out = []
    for p in paths:
        p = Path(p)
        key = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
        r = recs.get(key)
        if r is None:
            fb = read_png_meta(p).get("build_id") if p.suffix.lower() == ".png" else None
            out.append((key, "TIDAK_TERCATAT" if fb != bid else "OK_STEMPEL", fb)); continue
        if r["build_id"] != bid:
            out.append((key, "BEDA_BUILD", r["build_id"])); continue
        out.append((key, "OK" if sha256_file(p) == r["sha256"] else "CHECKSUM_BEDA", r["build_id"]))
    return out
