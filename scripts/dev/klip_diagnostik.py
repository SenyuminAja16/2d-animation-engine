"""Klip diagnostik Phase 4.2: CUPLIKAN dari video final (bukan render terpisah), diberi label cerita/build/rentang frame
dan nomor frame terbakar di pojok. Rentang diambil dari data build (interaksi.json/plan.json), bukan nomor tetap.
  .venv/bin/python scripts/dev/klip_diagnostik.py
Hanya video yang build ID-nya (komentar metadata) cocok dengan manifest cerita yang diproses."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "phase42"
FONT = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
STORIES = {"benchmark": "benchmark_warung", "generalisasi": "_uji_phase4_rumah", "uji3": "uji3_kopi_sore"}
FPS = 30


EXTRA = {"benchmark_warung": [("kedip_meja_gerobak_shot7", 458, 540)],     # titik kedip yang ditemukan QA video 4.2
         "uji3_kopi_sore": [("kedip_jendela_shot2", 61, 145)]}


def ranges(st):
    """-> [(nama, f0, f1)] dari data build: shot makan/minum (kontak mulut) dan serah-terima"""
    b = ROOT / "stories" / st / "build"
    inter = json.loads((b / "interaksi.json").read_text())
    plan = json.loads((b / "plan.json").read_text())
    out = []
    for h in inter.get("serah_terima", []):
        out.append((f"serah_terima_f{h['frame']}", max(1, h["frame"] - 45), min(plan["end"], h["frame"] + 30)))
    for n, p in inter.get("props", {}).items():
        k = sorted(int(f) for f, v in p.get("kontak_mulut_per_frame", {}).items() if v[0] == "kontak")
        if not k:
            continue
        # shot yang memuat kontak terakhir (suapan/tegukan di dalam shot pemakan), dipotong ke ≤ 3 detik di sekitarnya
        s = next(x for x in plan["shots"] if x["f0"] <= k[-1] <= x["f1"])
        f0, f1 = max(s["f0"], k[-1] - 50), min(s["f1"], k[-1] + 40)
        out.append((f"{n.rsplit('_', 2)[0]}_mulut_shot{s['n']}", f0, f1))
    return out + EXTRA.get(st, [])


def main():
    for key, st in STORIES.items():
        bid = json.loads((ROOT / "stories" / st / "build" / "manifest.json").read_text())["build_id"]
        vid = ROOT / "stories" / st / "output" / f"{st}.mp4"
        if not vid.exists():
            print(key, "tidak ada video"); continue
        meta = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of",
                               "default=nw=1:nk=1", str(vid)], capture_output=True, text=True).stdout
        if f"build_id={bid}" not in meta:
            print(key, "DILEWATI: video bukan build", bid); continue
        for nm, f0, f1 in ranges(st):
            dst = OUT / f"09_klip_{key}_{nm}_f{f0}-{f1}_{bid}.mp4"
            lab = f"CUPLIKAN video final {key} {bid}  f{f0}-{f1}  ({nm})".replace(":", r"\:")
            vf = (f"select='between(n\\,{f0 - 1}\\,{f1 - 1})',setpts=N/{FPS}/TB,"
                  f"drawtext=fontfile={FONT}:text='{lab}':x=20:y=20:fontsize=30:fontcolor=white:box=1:boxcolor=black@0.6,"
                  f"drawtext=fontfile={FONT}:text='f%{{eif\\:n+{f0}\\:d}}':x=20:y=64:fontsize=40:fontcolor=yellow:box=1:boxcolor=black@0.6")
            r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(vid), "-vf", vf, "-an", "-c:v", "libx264",
                                "-crf", "20", "-pix_fmt", "yuv420p", str(dst)], capture_output=True, text=True)
            print(key, dst.name, "OK" if r.returncode == 0 else r.stderr[-300:])


if __name__ == "__main__":
    main()
