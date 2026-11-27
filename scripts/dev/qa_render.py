"""Phase 4.1-D: QA PASCA-RENDER (tanpa Blender; numpy + FFmpeg).

Pakai:
  .venv/bin/python scripts/dev/qa_render.py <story_dir> [--video out.mp4] [--frames a-b] [--keluar laporan.json]
    --video  : video hasil (default: output/<slug>.mp4). Bila tidak ada, cek video dilewati (NOT_TESTED).
    --frames : rentang frame mentah build/frames_penuh yang diperiksa (default: seluruh plan bila lengkap).

Cek (status PASS / WARN / FAIL / NOT_TESTED / NOT_APPLICABLE):
  frame_lengkap        : frame mentah ada, terbaca, ukuran seragam; jumlah frame video = rentang yang diharapkan
  frame_kembar         : frame berurutan identik (render macet) -> WARN
  black_crush          : fraksi piksel luma <= 4 (8-bit) pada video ter-grading (fade awal/akhir dikecualikan)
  highlight_clipping   : fraksi piksel kanal maks >= 253
  flicker_temporal     : turunan kedua luma rata-rata (global & 4x4 ubin) di DALAM shot (frame potongan dikecualikan)
  artefak_alpha_outline: HEURISTIK pada frame mentah: piksel terang terisolasi di dalam tinta (bintik HASHED alpha),
                         dan piksel magenta tekstur hilang. Angka heuristik -> hanya WARN, bukan bukti visual.
  durasi_av            : durasi aliran video vs audio vs plan
  sinkron_dialog_timestamp : (a) event kata animasi (plan.dialogue.kata, frame) vs timestamp kata TTS (timeline.json);
                         (b) onset energi suara di audio video di sekitar awal tiap baris vs timestamp baris.
  lip_sync_perseptual  : NOT_TESTED -- kecocokan bentuk mulut dgn bunyi butuh penilaian manusia (dipisah dari (a)/(b)).
Tidak ada klaim visual dari angka: laporan menyebut ini indikator, bukan penilaian artistik."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

QW, QH = 270, 480                       # resolusi analisis (1/4)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine.tts import PAD_BEFORE  # noqa: E402  (jeda sebelum suara; timestamp kata sudah memuatnya)


def status_of(v, warn, fail, higher_bad=True):
    if v is None:
        return "NOT_TESTED"
    if higher_bad:
        return "FAIL" if v > fail else ("WARN" if v > warn else "PASS")
    return "FAIL" if v < fail else ("WARN" if v < warn else "PASS")


def ffprobe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration,nb_frames,r_frame_rate",
                          "-show_entries", "format_tags=comment", "-of", "json", str(path)], capture_output=True, text=True).stdout
    return json.loads(out or "{}")


def decode_video(path, n_expected):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={QW}:{QH}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (QW * QH * 3)
    return np.frombuffer(raw[:n * QW * QH * 3], np.uint8).reshape(n, QH, QW, 3)


def decode_audio(path, sr=16000):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0, sr


def luma(rgb):
    rgb = rgb.astype(np.float32)
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def speech_env(x, sr, hop=0.01):
    """energi pita bicara (~300-3400 Hz) per 10 ms (FFT per jendela)"""
    h = int(sr * hop); w = h * 2
    n = max(0, (len(x) - w) // h)
    if n == 0:
        return np.zeros(0), hop
    idx = np.arange(w)[None, :] + h * np.arange(n)[:, None]
    seg = x[idx] * np.hanning(w)[None, :]
    spec = np.abs(np.fft.rfft(seg, axis=1)) ** 2
    fr = np.fft.rfftfreq(w, 1 / sr)
    band = (fr >= 300) & (fr <= 3400)
    return spec[:, band].sum(axis=1), hop


def check_dialogue(story, plan, video):
    fps = plan["fps"]
    tl_p = story / "build" / "audio" / "timeline.json"
    res = {}
    if not tl_p.exists():
        return {"status": "NOT_TESTED", "alasan": "timeline.json tidak ada"}
    tl = json.loads(tl_p.read_text())
    words = {l["id"]: l["words"] for l in tl["lines"]}
    # (a) event kata animasi (frame) vs timestamp kata TTS
    devs = []
    for d in plan.get("dialogue", []):
        ws = [w for w in words.get(d["baris"], []) if w["w"].strip(".,!?")]
        for k, (txt, f0, f1) in enumerate(d.get("kata", [])):
            cand = [w for w in ws if w["w"].strip(".,!?\"'").lower() == txt.strip(".,!?\"'").lower()]
            if not cand:
                continue
            t = min(cand, key=lambda w: abs(w["t0"] * fps + 1 - f0))["t0"]
            devs.append({"baris": d["baris"], "kata": txt, "frame_event": f0, "frame_audio": round(t * fps + 1, 2),
                         "selisih_frame": round(f0 - (t * fps + 1), 2)})
    a_max = max((abs(x["selisih_frame"]) for x in devs), default=None)
    res["event_kata_vs_timestamp_tts"] = {"status": status_of(a_max, 1.0, 2.0) if devs else "NOT_APPLICABLE",
                                          "selisih_maks_frame": a_max, "n_kata": len(devs), "rincian": devs[:40],
                                          "toleransi": "PASS <=1 frame, WARN <=2, FAIL >2"}
    # (b) pergeseran suara: korelasi silang amplop suara BERSIH tiap baris (nX.mp3, ditempatkan di start_ms) dengan
    #     audio di dalam VIDEO (dan mix.wav sebelum encode, untuk memisahkan efek mixing vs encode AAC).
    def lags(x_all, sr):
        env, hop = speech_env(x_all, sr)
        le = np.log(env + 1e-8)
        rows = []
        for l in tl["lines"]:
            src = Path(l.get("audio", ""))
            if not src.exists():
                src = story / "build" / "audio" / f"{l['id']}.mp3"
            if not src.exists():
                continue
            xc, _ = decode_audio(src)
            ec, _ = speech_env(xc, sr)
            if len(ec) < 20:
                continue
            lc = np.log(ec + 1e-8)
            i0 = int((l["start_ms"] / 1000 + PAD_BEFORE) / hop)    # mixer menempatkan suara di start + PAD_BEFORE
            best, bl = -2.0, None
            for lag in range(-40, 41):
                j = i0 + lag
                if j < 0 or j + len(lc) > len(le):
                    continue
                seg = le[j:j + len(lc)]
                c = np.corrcoef(seg, lc)[0, 1]
                if np.isfinite(c) and c > best:
                    best, bl = c, lag
            if bl is not None:
                rows.append({"baris": l["id"], "geser_ms": round(bl * hop * 1000, 1), "korelasi": round(float(best), 3)})
        return rows
    mixp = story / "build" / "audio" / "mix.wav"
    mix_rows = lags(*decode_audio(mixp)) if mixp.exists() else []
    if video is None:
        res["geser_audio_vs_timestamp"] = {"status": "NOT_TESTED", "alasan": "tidak ada video", "mix_wav": mix_rows}
    else:
        vid_rows = lags(*decode_audio(video))
        good = [abs(r["geser_ms"]) for r in vid_rows if r["korelasi"] >= 0.5]
        m = max(good, default=None)
        res["geser_audio_vs_timestamp"] = {
            "status": status_of(m, 1000 / fps * 1, 1000 / fps * 2) if good else "NOT_TESTED",
            "geser_maks_ms": m, "video": vid_rows, "mix_wav_sebelum_encode": mix_rows,
            "toleransi": "korelasi silang amplop pita bicara (resolusi 10 ms), baris dgn korelasi >=0.5: "
                         "PASS <=1 frame (33 ms), WARN <=2 frame, FAIL >2 frame"}
    sts = [v["status"] for v in res.values()]
    res["status"] = "FAIL" if "FAIL" in sts else ("WARN" if "WARN" in sts else ("PASS" if "PASS" in sts else "NOT_TESTED"))
    return res


def check_raw_frames(story, plan, a, b):
    fr = story / "build" / "frames_penuh"
    missing, bad, sizes, dups, specks, magenta = [], [], set(), [], {}, {}
    prev = None
    for f in range(a, b + 1):
        p = fr / f"f_{f:04d}.png"
        if not p.exists() or p.stat().st_size == 0:
            missing.append(f); prev = None; continue
        try:
            im = Image.open(p); im.load()
        except Exception:                                   # noqa: BLE001
            bad.append(f); prev = None; continue
        sizes.add(im.size)
        h = hashlib.sha1(im.tobytes()).hexdigest()
        if prev == h:
            dups.append(f)
        prev = h
        if (f - a) % 3 == 0:                                 # heuristik artefak: tiap 3 frame, resolusi penuh
            arr = np.asarray(im.convert("RGB"))
            L = luma(arr)
            dark = L < 50
            nb = np.ones_like(dark)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy or dx:
                        nb &= np.roll(np.roll(dark, dy, 0), dx, 1)
            iso = (L > 120) & nb
            iso[0, :] = iso[-1, :] = False; iso[:, 0] = iso[:, -1] = False
            specks[f] = int(iso.sum())
            mg = (arr[..., 0] > 240) & (arr[..., 1] < 20) & (arr[..., 2] > 240)
            magenta[f] = int(mg.sum())
    sp = np.array(list(specks.values())) if specks else np.zeros(0)
    out = {
        "frame_lengkap": {"status": "FAIL" if (missing or bad or len(sizes) > 1) else "PASS", "rentang": [a, b],
                          "hilang": missing[:20], "n_hilang": len(missing), "rusak": bad[:20], "ukuran": sorted(sizes)},
        "frame_kembar": {"status": "WARN" if dups else "PASS", "n": len(dups), "contoh": dups[:20],
                         "catatan": "frame identik berurutan; bisa sah (tahan diam tanpa efek) atau render macet"},
        "artefak_alpha_outline": {
            "status": ("FAIL" if any(v > 0 for v in magenta.values()) else
                       ("WARN" if len(sp) and np.percentile(sp, 95) > 40 else "PASS")),
            "heuristik": True,
            "bintik_terang_terisolasi_p95": float(np.percentile(sp, 95)) if len(sp) else None,
            "bintik_maks": int(sp.max()) if len(sp) else None,
            "frame_bintik_terbanyak": sorted(specks, key=specks.get, reverse=True)[:5],
            "piksel_magenta_maks": max(magenta.values(), default=0),
            "catatan": "bintik = piksel terang (luma>120) yang SEMUA 8 tetangganya gelap (luma<50): pola khas alpha "
                       "HASHED/dither di garis tinta. Ambang WARN p95>40/frame. Heuristik, perlu dicek visual."}}
    return out


def check_video(story, plan, video, a, b):
    fps = plan["fps"]
    info = ffprobe(video)
    st = {s["codec_type"]: s for s in info.get("streams", [])}
    v_dur = float(st.get("video", {}).get("duration", 0) or 0)
    a_dur = float(st.get("audio", {}).get("duration", 0) or 0)
    n_exp = b - a + 1
    frames = decode_video(video, n_exp)
    n = len(frames)
    exp_dur = n_exp / fps
    out = {"durasi_av": {
        "status": "FAIL" if (abs(v_dur - a_dur) > 1.5 / fps or abs(v_dur - exp_dur) > 1.5 / fps) else
                  ("WARN" if abs(v_dur - a_dur) > 0.5 / fps else "PASS"),
        "video_dtk": v_dur, "audio_dtk": a_dur, "harapan_dtk": round(exp_dur, 4), "frame_video": n, "frame_harapan": n_exp,
        "komentar_build": (info.get("format", {}).get("tags") or {}).get("comment")}}
    # fade awal/akhir pada video penuh dikecualikan dari crush/flicker
    fade_in = int(0.5 * fps) + 3 if a == 1 else 0                  # + margin: batas fade memicu turunan kedua
    fade_out = int(0.9 * fps) + 3 if b == plan["end"] else 0
    sel = list(range(fade_in, max(fade_in, n - fade_out)))
    Ls = luma(frames)
    crush = np.array([(Ls[i] <= 4).mean() for i in sel])          # absolut: termasuk garis tinta & rambut hitam (gaya)
    raw_dir = story / "build" / "frames_penuh"
    by_grade, bg_frames = [], []
    for i in sel[::5]:
        rp = raw_dir / f"f_{a + i:04d}.png"
        if rp.exists():
            r = luma(np.asarray(Image.open(rp).convert("RGB").resize((QW, QH), Image.BILINEAR)))
            m = (r >= 10)
            by_grade.append(float(((Ls[i] <= 4) & m).mean())); bg_frames.append(a + i)
    by_grade = np.array(by_grade)
    clip = np.array([(frames[i].max(axis=2) >= 253).mean() for i in sel])
    out["black_crush"] = {"status": status_of(float(np.percentile(by_grade, 95)) if len(by_grade) else None, 0.01, 0.04),
                          "hilang_detail_oleh_grading_p95": round(float(np.percentile(by_grade, 95)), 4) if len(by_grade) else None,
                          "hilang_detail_oleh_grading_maks": round(float(by_grade.max()), 4) if len(by_grade) else None,
                          "frame_terburuk_grading": bg_frames[int(by_grade.argmax())] if len(by_grade) else None,
                          "hitam_absolut_p95_info": round(float(np.percentile(crush, 95)), 4) if len(crush) else None,
                          "hitam_absolut_frame_maks_info": int(a + sel[int(crush.argmax())]) if len(crush) else None,
                          "toleransi": "status = fraksi piksel yang di render mentah luma>=10 tetapi <=4 setelah grading "
                                       "(detail bayangan hilang): WARN >1%, FAIL >4% (p95, tiap 5 frame). Hitam absolut "
                                       "(termasuk garis tinta/rambut hitam = gaya) hanya informasi."}
    out["highlight_clipping"] = {"status": status_of(float(np.percentile(clip, 95)) if len(clip) else None, 0.01, 0.05),
                                 "fraksi_p95": round(float(np.percentile(clip, 95)), 4) if len(clip) else None,
                                 "fraksi_maks": round(float(clip.max()), 4) if len(clip) else None,
                                 "frame_terburuk": int(a + sel[int(clip.argmax())]) if len(clip) else None,
                                 "toleransi": "fraksi kanal>=253: WARN >1%, FAIL >5% (p95); lampu praktis memang boleh terang"}
    cuts = {s["f0"] for s in plan.get("shots", [])}
    g = Ls.mean(axis=(1, 2))
    th, tw = QH // 4, QW // 4
    tiles = Ls[:, :th * 4, :tw * 4].reshape(n, 4, th, 4, tw).mean(axis=(2, 4))
    worst, worst_t, rows = 0.0, 0.0, []
    for i in sel:
        f = a + i
        if i - 1 < 0 or i + 1 >= n or any(c in (f - 1, f, f + 1, f + 2) for c in cuts):
            continue
        d2 = abs(2 * g[i] - g[i - 1] - g[i + 1]) / 2
        d2t = float(np.abs(2 * tiles[i] - tiles[i - 1] - tiles[i + 1]).max() / 2)
        if d2 > worst:
            worst = float(d2)
        if d2t > worst_t:
            worst_t = d2t
        if d2 > 1.5 or d2t > 6:
            rows.append([f, round(float(d2), 2), round(d2t, 2)])
    s1 = status_of(worst, 1.5, 3.0)
    s2 = status_of(worst_t, 6.0, 12.0)
    out["flicker_temporal"] = {"status": "FAIL" if "FAIL" in (s1, s2) else ("WARN" if "WARN" in (s1, s2) else "PASS"),
                               "global_maks": round(worst, 2), "ubin_maks": round(worst_t, 2), "frame_mencurigakan": rows[:30],
                               "toleransi": "|2L[t]-L[t-1]-L[t+1]|/2 global WARN>1.5 FAIL>3; ubin 4x4 WARN>6 FAIL>12 "
                                            "(gerak cepat/kilat juga bisa memicu -> periksa frame yang disebut)"}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("story")
    ap.add_argument("--video")
    ap.add_argument("--frames")
    ap.add_argument("--keluar")
    args = ap.parse_args()
    story = Path(args.story)
    plan = json.loads((story / "build" / "plan.json").read_text())
    a, b = (map(int, args.frames.split("-")) if args.frames else (1, plan["end"]))
    video = Path(args.video) if args.video else story / "output" / f"{story.name}.mp4"
    video = video if video.exists() else None
    man = story / "build" / "manifest.json"
    bid = json.loads(man.read_text()).get("build_id") if man.exists() else None
    rep = {"story": story.name, "build_id_adegan": bid, "rentang": [a, b], "video": str(video) if video else None,
           "catatan": "indikator numerik pasca-render; BUKAN penilaian artistik. Frame yang disebut perlu dilihat langsung."}
    cek = {}
    cek.update(check_raw_frames(story, plan, a, b))
    if video:
        cek.update(check_video(story, plan, video, a, b))
        cek["sinkron_dialog_timestamp"] = check_dialogue(story, plan, video) if (a, b) == (1, plan["end"]) else \
            {"status": "NOT_APPLICABLE", "alasan": "klip parsial; uji dialog pada video penuh"}
    else:
        for k in ("durasi_av", "black_crush", "highlight_clipping", "flicker_temporal"):
            cek[k] = {"status": "NOT_TESTED", "alasan": "video tidak ada"}
        cek["sinkron_dialog_timestamp"] = check_dialogue(story, plan, None)
    cek["lip_sync_perseptual"] = {"status": "NOT_TESTED",
                                  "alasan": "kecocokan bentuk mulut dengan bunyi memerlukan penilaian manusia; "
                                            "tidak disimpulkan dari uji timestamp"}
    rep["cek"] = cek
    cnt = {}
    for v in cek.values():
        cnt[v["status"]] = cnt.get(v["status"], 0) + 1
    rep["ringkas"] = cnt
    out = Path(args.keluar) if args.keluar else story / "build" / f"qa_render_{a}_{b}.json"
    out.write_text(json.dumps(rep, indent=1, default=float))
    print("QA_RENDER", json.dumps({k: v["status"] for k, v in cek.items()}), cnt, "->", out)


if __name__ == "__main__":
    sys.exit(main())
