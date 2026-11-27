#!/usr/bin/env python3
"""Pembuat video animasi 2.5D dari story.yaml.

Pemakaian (jalankan dengan .venv/bin/python):
  make.py baru <nama>               buat cerita baru dari template di stories/<nama>/
  make.py stories/<nama>            buat video lengkap (1080x1920)  -> stories/<nama>/output/<nama>.mp4
  make.py stories/<nama> --cek      periksa story.yaml + buat contact sheet 1 frame per shot (cepat, ~1 menit)
  make.py stories/<nama> --pratinjau video cepat (540x960, kualitas rendah) untuk cek gerak & timing
  make.py stories/<nama> --langkah audio,subtitle,video   jalankan langkah tertentu saja
  make.py stories/<nama> --frame 120,300,450              render still frame tertentu (graded) -> output/still/
  tambahkan --colab agar render VIDEO dikerjakan GPU Google Colab (still/--cek tetap lokal);
  make.py --colab-stop  untuk mematikan VM-nya

Langkah: suara -> tokoh -> rencana -> adegan -> render -> audio -> subtitle -> video
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from engine import audio, captions, chars, manifest, plan as planner, tts  # noqa: E402
from engine.common import Story, StoryError, digest  # noqa: E402

USE_COLAB = False

STEPS = ["suara", "tokoh", "rencana", "adegan", "render", "audio", "subtitle", "video"]
GPU_ENV = {**os.environ, "__NV_PRIME_RENDER_OFFLOAD": "1", "__GLX_VENDOR_LIBRARY_NAME": "nvidia"}


def log(msg):
    print(msg, flush=True)


def blender():
    b = shutil.which("blender")
    if not b:
        raise StoryError("Blender tidak ditemukan di PATH")
    return b


def build_scene(story):
    blend = story.path("scene.blend")
    bid = manifest.begin_scene(story)                          # Phase 4A-A2: build ID dari semua masukan
    t0 = time.time()
    r = subprocess.run([blender(), "-b", "-P", str(ROOT / "engine" / "blender_build.py"), "--",
                        str(story.path("plan.json")), str(blend), bid], capture_output=True, text=True, env=GPU_ENV)
    if "SCENE_OK" not in r.stdout:
        err = [l for l in (r.stdout + r.stderr).splitlines() if "Error" in l or "Traceback" in l or "line " in l or "raise" in l]
        raise StoryError("Gagal membangun adegan di Blender:\n" + "\n".join(err[-15:] or (r.stdout + r.stderr).splitlines()[-15:]))
    ver = next((l for l in r.stdout.splitlines() if l.startswith("Blender ")), None)
    manifest.end_scene(story, ver, time.time() - t0)
    log(f"  adegan Blender tersimpan  [build {bid}, {time.time() - t0:.0f} dtk]")
    return blend


def render_settings(pct, samples):
    """pengaturan render yang dicatat di manifest (selain yang tersimpan di scene.blend)"""
    return {"engine": "EEVEE", "resolution": [1080 * pct // 100, 1920 * pct // 100], "samples": samples,
            "alpha_tokoh": os.environ.get("ANIM_ALPHA", "scene"), "glare": os.environ.get("ANIM_GLARE", "scene"),
            "colab": USE_COLAB}


def render(story, plan, mode, only=None):
    """only = daftar frame (tes animasi pendek); None = semua frame"""
    frames = story.build / f"frames_{mode}"
    bid = manifest.current_id(story) or digest([story.path("plan.json").read_text(), mode])
    # Phase 4A: cache per frame -> build ID (frames.json). Frame dari build lain dihapus HANYA bila diminta dirender
    # ulang (semua frame, atau satu shot via --shot), sehingga render ulang per shot tidak membuang shot lain.
    frames.mkdir(parents=True, exist_ok=True)
    from engine import provenance as PV
    idx = PV.read_index(frames)
    (frames / ".versi").unlink(missing_ok=True)
    pct, samples = (50, 12) if mode == "pratinjau" else (100, int(os.environ.get("ANIM_SAMPLES", 32)))
    want0 = list(only) if only else list(range(1, plan["end"] + 1))
    stale = [f for f in want0 if (idx.get(str(f)) or {}).get("build_id") not in (bid,)]
    for f in stale:
        (frames / f"f_{f:04d}.png").unlink(missing_ok=True)
    if stale:
        log(f"  {len(stale)} frame perlu dirender (build {bid})")
    expr = ("import bpy; s=bpy.context.scene; s.render.use_overwrite=False; s.render.use_placeholder=True; "
            f"s.render.resolution_percentage={pct}; s.eevee.taa_render_samples={samples}; "
            f"s.render.filepath=r'{frames}/f_'")
    want = list(only) if only else list(range(1, plan["end"] + 1))
    done = len(list(frames.glob("f_*.png")))
    if only:
        log(f"  render klip frame {want[0]}-{want[-1]} ({len(want)} frame)" + (" [GPU Colab]" if USE_COLAB else ""))
    else:
        log(f"  render {plan['end']} frame ({'pratinjau' if mode == 'pratinjau' else 'penuh'}), sudah ada {done}"
            + (" [GPU Colab]" if USE_COLAB else ""))
    def _index():
        PV.write_index(frames, want, bid)
    if USE_COLAB:
        from engine.colab import remote
        try:
            remote.render(story.build / "scene.blend", frames, want, pct, samples, blender(), GPU_ENV,
                          prefix="f_", log=log)
        except remote.ColabError as e:
            _index()
            raise StoryError(str(e))
        _index()
        return frames
    t0 = time.time()
    if only:
        expr += f"; s.frame_start={want[0]}; s.frame_end={want[-1]}"
    p = subprocess.Popen([blender(), "-b", str(story.build / "scene.blend"), "--python", str(ROOT / "engine" / "bl_render_opts.py"),
                          "--python-expr", expr, "-a"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=GPU_ENV)
    n = 0
    saved, bver = [], None
    for line in p.stdout:
        if line.startswith("Blender ") and bver is None:
            bver = line.strip()
        if line.startswith("Saved:"):
            nm = Path(line.split("'")[1] if "'" in line else line.split()[-1]).name
            if nm.startswith("f_"):
                saved.append((int(nm[2:6]), nm))
            n += 1
            if n % 60 == 0:
                el = time.time() - t0
                left = (plan["end"] - done - n) * el / n
                log(f"    {done + n}/{plan['end']} frame, sisa ~{left / 60:.0f} menit")
    rc = p.wait()
    if saved:                                                         # Phase 4.1-E: metadata potongan render lokal
        PV.record_chunk(frames, story.build / "scene.blend", saved, render_settings(pct, samples),
                        "lokal", {"blender": bver})
    if rc != 0:
        _index()
        raise StoryError("Render Blender gagal")
    _index()
    return frames


def frames_build_ids(story, mode, a, b):
    from engine import provenance as PV
    return PV.build_ids(story.build / f"frames_{mode}", a, b)


def check_provenance(story, frames, a, b):
    """Phase 4.1-E: validasi provenance sebelum merakit klip/video"""
    from engine import provenance as PV
    rep = PV.validate(frames, a, b, manifest.current_id(story))
    bad = {k: v for k, v in rep["cek"].items() if v["status"] == "FAIL"}
    if bad:
        msg = "; ".join(f"{k} ({v.get('jumlah', len(v.get('varian', [])))})" for k, v in bad.items())
        if os.environ.get("ANIM_IZINKAN_TANPA_PROVENANCE") == "1":
            log(f"  PERINGATAN provenance FAIL (diizinkan lewat ANIM_IZINKAN_TANPA_PROVENANCE=1): {msg}")
        else:
            raise StoryError(f"Provenance frame {a}-{b} gagal divalidasi: {msg} (laporan: build/provenance_{a}_{b}.json)")
    else:
        log(f"  provenance frame {a}-{b}: PASS ({len(rep['chunks'])} potongan bermetadata)")
    return rep


def render_stills(story, picks, out, pct, samples):
    """picks = [(nama_file, frame)] -> out/nama_file (lokal atau Colab)"""
    out.mkdir(parents=True, exist_ok=True)
    for n, _ in picks:
        (out / n).unlink(missing_ok=True)
    expr = (f"import bpy; s=bpy.context.scene; s.render.resolution_percentage={pct}; s.eevee.taa_render_samples={samples}\n"
            f"for n,f in {picks}:\n"
            f"    s.frame_set(f); s.render.filepath=r'{out}/'+n; bpy.ops.render.render(write_still=True)")
    r = subprocess.run([blender(), "-b", str(story.build / "scene.blend"), "--python", str(ROOT / "engine" / "bl_render_opts.py"),
                        "--python-expr", expr], capture_output=True, text=True, env=GPU_ENV)
    if r.returncode:
        raise StoryError("Render still gagal:\n" + r.stdout[-1500:])


def grade_still(story, src, dst, f=None, plan=None):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", ",".join(grade_filters(story, frame=f, plan=plan, src=src)),
                    "-frames:v", "1", "-update", "1", str(dst)], check=True)


def frame_stills(story, frames, pct=100, samples=64, plan=None):
    raw = story.build / "still_raw"
    picks = [(f"f_{f:04d}.png", f) for f in frames]
    t0 = time.time()
    render_stills(story, picks, raw, pct, samples)
    dt = (time.time() - t0) / max(1, len(picks))
    out = story.out / "still"; out.mkdir(parents=True, exist_ok=True)
    plan = plan or json.loads(story.path("plan.json").read_text())
    st = render_settings(pct, samples) | {"detik_per_still_rata2": round(dt, 1)}
    for n, f in picks:
        grade_still(story, raw / n, out / n, f, plan)
        shot = manifest.shot_of(plan, f)
        manifest.register(story, raw / n, "still_raw", f, shot, st)
        manifest.register(story, out / n, "still_graded", f, shot, st | {"grading": grade_filters(story, frame=f, plan=plan)})
    log(f"  still: {out} ({len(picks)} frame, ~{dt:.0f} dtk/still, build {manifest.current_id(story)})")


def stills(story, plan):
    out = story.build / "cek"
    picks = [(f"shot_{s['n']:02d}.png", (s["f0"] + s["f1"]) // 2) for s in plan["shots"]]
    render_stills(story, picks, out, 50, 16)
    from PIL import Image, ImageDraw, ImageFont
    for s in plan["shots"]:                                     # grading sama seperti video
        f = out / f"shot_{s['n']:02d}.png"
        g = out / f"graded_{s['n']:02d}.png"
        grade_still(story, f, g, (s["f0"] + s["f1"]) // 2, plan)
    font = ImageFont.truetype(str(ROOT / "assets/fonts/Poppins-Bold.ttf"), 22)
    tw, th, cols = 270, 480, 8
    ims = []
    for s in plan["shots"]:
        im = Image.open(out / f"graded_{s['n']:02d}.png").convert("RGB").resize((tw, th))
        d = ImageDraw.Draw(im)
        label = f"{s['n']}. {s['kamera']}" + (f" {s['subjek']}" if s["subjek"] else "")
        d.rectangle((0, 0, tw, 56), fill=(0, 0, 0))
        d.text((8, 4), label, font=font, fill=(255, 212, 0))
        d.text((8, 30), f"{(s['f0'] - 1) / 30:.1f}s  {s['mulai']}", font=ImageFont.truetype(str(ROOT / "assets/fonts/Poppins-Bold.ttf"), 16), fill=(255, 255, 255))
        ims.append(im)
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (tw * min(cols, len(ims)), th * rows), (20, 20, 20))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    story.out.mkdir(parents=True, exist_ok=True)
    f = story.out / f"{story.slug}_cek.png"
    sheet.save(f)
    log(f"  contact sheet: {f}")


def shot_at(plan, f):
    return next((s for s in plan.get("shots", []) if s["f0"] <= f <= s["f1"]), None) if plan and f else None


def shot_override(story, plan, f=None, src=None, shot=None):
    """Phase 4D-D3: koreksi grading untuk shot yang memuat frame f = otomatis (metrik crush) + manual (shot.warna).
    Koreksi otomatis dihitung sekali per build & shot dari gambar RAW 'src' (frame tengah shot untuk video)."""
    from engine import grade as G
    s = shot or shot_at(plan, f)
    if s is None:
        return {}
    cache = G.ShotGrades(story, manifest.current_id(story) or "tanpa_build")
    auto = cache.get(s["n"])
    if auto is None and src is not None and Path(src).exists():
        auto, rep = G.auto_correct(src, lambda ov: grade_filters(story, {**ov, **(s.get("warna") or {})}))
        cache.put(s["n"], auto, rep, src)
        log(f"  grading shot {s['n']}: hitam RAW {rep['raw']['hitam']:.1%} -> graded {rep['akhir']['hitam']:.1%}"
            + (f" (koreksi {auto})" if auto else ""))
    return {**(auto or {}), **(s.get("warna") or {})}


def grade_filters(story, override=None, frame=None, plan=None, src=None):
    """grading warna akhir (dipakai video, contact sheet, dan still). Kunci warna: saturasi, kontras, terang,
    tajam (unsharp 0..1), vinyet (sudut, radian; 0 = mati), oranye_teal (0..1 kekuatan pergeseran warna), grain.
    frame + plan -> ditambah koreksi per shot (shot_override)."""
    if frame is not None and plan is not None:
        override = {**shot_override(story, plan, frame, src), **(override or {})}
    grade = {**story.data.get("warna", {}), **(override or {})}
    waktu = story.data.get("latar", {}).get("waktu", "malam")
    sat = grade.get("saturasi", 1.1 if waktu == "malam" else 1.08)
    k = float(grade.get("oranye_teal", 0.7))
    # oranye-teal: bayangan kebiruan, highlight hangat
    base = {"malam": (-0.05, -0.01, 0.07, 0.06, 0.02, -0.05), "senja": (-0.02, 0, 0.05, 0.07, 0.02, -0.06),
            "pagi": (-0.02, 0, 0.04, 0.05, 0.02, -0.04), "siang": (-0.02, 0, 0.03, 0.03, 0.01, -0.03)}[waktu]
    bal = ":".join(f"{n}={v * k:.3f}" for n, v in zip(("rs", "gs", "bs", "rh", "gh", "bh"), base))
    f = [f"colorbalance={bal},eq=saturation={sat}:brightness={grade.get('terang', 0.0)}:contrast={grade.get('kontras', 1.05)}:gamma=0.98"]
    toe = float(grade.get("angkat_hitam", 0.025 if waktu == "malam" else 0.0))   # angkat titik hitam (bukan eksposur): cegah black crush
    if toe:
        f.append(f"curves=all='0/{toe:.3f} 0.1/{0.1 + toe * 0.6:.3f} 0.5/0.5 1/1'")
    if grade.get("tajam", 0.35):
        f.append(f"unsharp=5:5:{grade.get('tajam', 0.35)}:5:5:0.0")
    vin = grade.get("vinyet", 0.3 if waktu == "malam" else 0.45)   # malam: vinyet lebih ringan (sudut sudah gelap)
    if vin:
        f.append(f"vignette={vin}")
    return f


def graded_chain(story, plan, frames, a, b, label="v"):
    """filter_complex: frame a..b dipotong per shot, tiap potongan digrading dengan koreksi shot-nya, lalu disambung.
    Input 0 harus dimulai di frame a. -> (teks filter, nama label keluaran)"""
    parts, n = [], 0
    for s in plan["shots"]:
        s0, s1 = max(a, s["f0"]), min(b, s["f1"])
        if s0 > s1:
            continue
        mid = frames / f"f_{(s['f0'] + s['f1']) // 2:04d}.png"
        ov = shot_override(story, plan, shot=s, src=mid if mid.exists() else frames / f"f_{s0:04d}.png")
        parts.append(f"[0:v]trim=start_frame={s0 - a}:end_frame={s1 - a + 1},setpts=PTS-STARTPTS,"
                     + ",".join(grade_filters(story, ov)) + f"[g{n}]")
        n += 1
    chain = ";".join(parts) + ";" + "".join(f"[g{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[{label}]"
    return chain, label


def assemble(story, plan, mode):
    frames = story.build / f"frames_{mode}"
    if not frames.exists() or len(list(frames.glob("f_*.png"))) < plan["end"]:
        raise StoryError("Frame belum lengkap; jalankan langkah 'render' dulu")
    ids = frames_build_ids(story, mode, 1, plan["end"])
    prov = check_provenance(story, frames, 1, plan["end"])
    if ids != [manifest.current_id(story)]:
        log(f"  PERINGATAN: frame berasal dari build {ids}; build adegan saat ini {manifest.current_id(story)}")
    story.out.mkdir(parents=True, exist_ok=True)
    name = story.slug + ("_pratinjau" if mode == "pratinjau" else "")
    out = story.out / f"{name}.mp4"
    total = plan["total"]
    grade = story.data.get("warna", {})
    chain, lab = graded_chain(story, plan, frames, 1, plan["end"])
    vf = []
    if mode == "pratinjau":
        vf.append("scale=1080:1920")
    ass = story.build / "captions.ass"
    if ass.exists() and ass.stat().st_size > 0:
        vf.append(f"subtitles={ass}:fontsdir={ROOT / 'assets/fonts'}")
    if grade.get("grain", True):
        vf.append("noise=c0s=5:c0f=t")                          # grain film halus seperti contoh
    vf += ["fade=t=in:st=0:d=0.5", f"fade=t=out:st={max(0, total - 0.9):.2f}:d=0.9"]
    fc = chain + f";[{lab}]" + ",".join(vf) + "[out]"
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(plan["fps"]), "-i", str(frames / "f_%04d.png"),
           "-i", str(story.build / "audio" / "mix.wav"), "-filter_complex", fc, "-map", "[out]", "-map", "1:a",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-c:v", "libx264", "-preset", "medium" if mode == "pratinjau" else "slow", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
           "-metadata", f"comment=build_id={manifest.current_id(story)} frames={','.join(ids)}", str(out)]
    subprocess.run(cmd, check=True)
    manifest.register(story, out, "video", settings={"frames_build_ids": ids, "mode": mode,
                                                     "provenance": {"status": prov["status"], "chunks": len(prov["chunks"])}})
    from engine import provenance as PV
    PV.record_video(story.build, out, "asli", catatan=f"rakitan make.py mode={mode}; provenance {prov['status']}")
    log(f"  VIDEO: {out}")
    return out


def assemble_clip(story, plan, a, b):
    """tes animasi pendek: frame a..b + potongan audio & subtitle yang sesuai, grading sama dengan video akhir"""
    frames = story.build / "frames_penuh"
    fps = plan["fps"]; t0 = (a - 1) / fps; dur = (b - a + 1) / fps
    out = story.out / f"{story.slug}_klip_{a}_{b}.mp4"
    ids = frames_build_ids(story, "penuh", a, b)
    prov = check_provenance(story, frames, a, b)
    chain, lab = graded_chain(story, plan, frames, a, b)
    vf = []
    ass = story.build / "captions.ass"
    if ass.exists() and ass.stat().st_size > 0:
        vf += [f"setpts=PTS+{t0:.4f}/TB", f"subtitles={ass}:fontsdir={ROOT / 'assets/fonts'}", "setpts=PTS-STARTPTS"]
    if story.data.get("warna", {}).get("grain", True):
        vf.append("noise=c0s=5:c0f=t")
    fc = chain + f";[{lab}]" + ",".join(vf or ["null"]) + "[out]"
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-start_number", str(a), "-i", str(frames / "f_%04d.png"),
           "-ss", f"{t0:.3f}", "-t", f"{dur:.3f}", "-i", str(story.build / "audio" / "mix.wav"),
           "-filter_complex", fc, "-map", "[out]", "-map", "1:a", "-frames:v", str(b - a + 1),
           "-c:v", "libx264", "-preset", "slow", "-crf", "18",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
           "-metadata", f"comment=build_id={manifest.current_id(story)} frames={','.join(ids)}", str(out)]
    subprocess.run(cmd, check=True)
    manifest.register(story, out, "klip", settings={"frames": [a, b], "frames_build_ids": ids,
                                                    "provenance": {"status": prov["status"], "chunks": len(prov["chunks"])}})
    log(f"  KLIP: {out}")
    return out


def new_story(name):
    dst = ROOT / "stories" / name
    if dst.exists():
        raise StoryError(f"{dst} sudah ada")
    dst.mkdir(parents=True)
    shutil.copy(ROOT / "stories" / "_template" / "story.yaml", dst / "story.yaml")
    log(f"Cerita baru: {dst / 'story.yaml'}\nEdit file itu, lalu jalankan:  .venv/bin/python make.py stories/{name} --cek")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("story", nargs="?", default="-", help="folder cerita (stories/<nama>) atau 'baru'")
    ap.add_argument("nama", nargs="?", help="nama cerita baru (untuk 'baru')")
    ap.add_argument("--cek", action="store_true", help="hanya contact sheet 1 frame per shot")
    ap.add_argument("--pratinjau", action="store_true", help="render cepat resolusi rendah")
    ap.add_argument("--langkah", help="jalankan langkah tertentu, mis. audio,subtitle,video")
    ap.add_argument("--frame", help="render still frame tertentu, mis. 120,300 (100%%, 64 sampel)")
    ap.add_argument("--colab", action="store_true", help="render video di GPU Google Colab (still tetap lokal)")
    ap.add_argument("--klip", help="tes animasi pendek, mis. 159-281 (video; pakai --colab untuk render di Colab)")
    ap.add_argument("--shot", help="render ulang frame shot tertentu saja (mis. 6 atau 6,9), lalu rakit video bila frame lengkap")
    ap.add_argument("--colab-stop", action="store_true", help="matikan VM Colab")
    a = ap.parse_args()
    global USE_COLAB
    USE_COLAB = a.colab
    if a.colab_stop:
        from engine.colab import remote
        remote.stop(log)
        if a.story in ("-", "stop"):
            return
    if a.story == "baru":
        return new_story(a.nama or "cerita_baru")
    story = Story(a.story)
    mode = "pratinjau" if a.pratinjau else "penuh"
    steps = a.langkah.split(",") if a.langkah else (["suara", "tokoh", "rencana", "adegan"] if (a.cek or a.frame or a.shot) else
                                                       (["suara", "tokoh", "rencana", "adegan", "audio", "subtitle"] if a.klip else STEPS))
    for s in steps:
        if s not in STEPS:
            raise StoryError(f"langkah '{s}' tidak dikenal. Pilihan: {', '.join(STEPS)}")
    t0 = time.time()
    log(f"== {story.data.get('judul', story.slug)} ==")
    plan = None
    for s in STEPS:
        if s not in steps:
            continue
        log(f"[{s}]")
        if s == "suara":
            tts.run(story, log)
        elif s == "tokoh":
            chars.run(story, log=log)
        elif s == "rencana":
            plan = planner.run(story, mode, log)
        else:
            plan = plan or planner.build_plan(story, mode)
            if s == "adegan":
                build_scene(story)
            elif s == "render":
                render(story, plan, mode)
            elif s == "audio":
                audio.run(story, plan, log)
            elif s == "subtitle":
                captions.run(story, log)
            elif s == "video":
                assemble(story, plan, mode)
    if a.cek:
        stills(story, plan or planner.build_plan(story, mode))
    if a.frame:
        frame_stills(story, [int(x) for x in a.frame.split(",")], samples=int(os.environ.get("ANIM_STILL_SAMPLES", 64)),
                     plan=plan)
    if a.shot:
        plan = plan or planner.build_plan(story, mode)
        want = sorted({f for n in a.shot.split(",") for s in plan["shots"] if s["n"] == int(n)
                       for f in range(s["f0"], s["f1"] + 1)})
        if not want:
            raise StoryError(f"shot {a.shot} tidak ada (1..{len(plan['shots'])})")
        for f in want:                                           # paksa render ulang walau build sama
            (story.build / f"frames_{mode}" / f"f_{f:04d}.png").unlink(missing_ok=True)
        render(story, plan, mode, want)
    if a.klip:
        k0, k1 = (int(x) for x in a.klip.split("-"))
        plan = plan or planner.build_plan(story, mode)
        render(story, plan, "penuh", range(k0, k1 + 1))
        assemble_clip(story, plan, k0, k1)
    log(f"selesai dalam {(time.time() - t0) / 60:.1f} menit")


if __name__ == "__main__":
    try:
        main()
    except StoryError as e:
        print(f"\nKESALAHAN: {e}", file=sys.stderr)
        sys.exit(1)
