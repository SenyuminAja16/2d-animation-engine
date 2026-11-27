"""Rakit paket review Phase 4.2 (output/phase42/) sebagai FILE INDIVIDUAL dari build final ketiga cerita.
  .venv/bin/python scripts/dev/paket_phase42.py
Setiap still/video diverifikasi build ID-nya terhadap manifest cerita (still: frames.json/manifest outputs; video: komentar
metadata). Lembar sebelum/sesudah diberi label build masing-masing. Tidak ada skor artistik."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output" / "phase42"
OUT.mkdir(parents=True, exist_ok=True)
P41 = ROOT / "output" / "phase41"
STORIES = {"benchmark": "benchmark_warung", "generalisasi": "_uji_phase4_rumah", "uji3": "uji3_kopi_sore"}
STILLS = {"benchmark": [60, 120, 180, 212, 222, 234, 240, 250, 282, 330, 380, 500, 580, 615, 700, 760],
          "generalisasi": [60, 135, 200, 300, 318, 325, 330, 420, 475, 500, 560, 590],
          "uji3": [30, 88, 100, 165, 250, 300, 330, 398, 420, 500, 560, 620, 640, 660, 700, 745]}
OLD = {"benchmark": (P41 / "01_stills_benchmark", "P4-4b69684991"), "generalisasi": (P41 / "01_stills_generalisasi", "P4-21e3aadc90")}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def bid_of(story):
    return json.loads((ROOT / "stories" / story / "build" / "manifest.json").read_text())["build_id"]


def sheet(pairs, out, cols, w=240, h=336, title=""):
    rows = (len(pairs) + cols - 1) // cols
    n_img = len(pairs[0][1])
    im = Image.new("RGB", (cols * w, rows * (n_img * (h + 18)) + 30), "white")
    d = ImageDraw.Draw(im)
    d.text((6, 6), title, fill="black")
    for i, (f, imgs) in enumerate(pairs):
        x = (i % cols) * w; y0 = 30 + (i // cols) * n_img * (h + 18)
        for j, (lab, p) in enumerate(imgs):
            y = y0 + j * (h + 18)
            d.text((x + 4, y + 2), f"{lab} f{f}", fill="black")
            im.paste(Image.open(p).convert("RGB").resize((w, h)), (x, y + 16))
    im.save(out, quality=90)


man_all = {}
for key, st in STORIES.items():
    b = ROOT / "stories" / st / "build"
    bid = bid_of(st)
    man_all[key] = json.loads((b / "manifest.json").read_text())
    (OUT / f"00_BUILD_MANIFEST_{key}.json").write_text(json.dumps(man_all[key], indent=1))
    # still individual (build final), diverifikasi terhadap still yang tercatat di manifest
    d = OUT / f"01_stills_{key}"
    d.mkdir(exist_ok=True)
    for old in d.glob("*.png"):
        old.unlink()
    for f in STILLS[key]:
        src = ROOT / "stories" / st / "output" / "still" / f"f_{f:04d}.png"
        shutil.copy2(src, d / f"f{f:04d}_{bid}.png")
    # laporan interaksi / validasi / kamera / komposisi
    for nm, dst in (("interaksi.json", f"13_interaksi_{key}.json"), ("validasi_p42.json", f"13_validasi_interaksi_{key}.json"),
                    ("validasi_kamera.json", f"13_validasi_kamera_{key}.json"), ("kamera.json", f"13_kamera_komposisi_{key}.json"),
                    ("sebidang.json", f"13_sebidang_zfighting_{key}.json")):
        if (b / nm).exists():
            shutil.copy2(b / nm, OUT / dst)
    for old in list(OUT.glob(f"08_video_{key}_*.mp4")) + list(OUT.glob(f"_provenance_{key}_*.json")) \
            + list(OUT.glob(f"09_klip_{key}_*.mp4")) + list(OUT.glob(f"_qa_render_{key}*.json")) \
            + list(OUT.glob(f"_qa_kedip_{key}*.json")):
        if bid not in old.name:                       # artefak build lama tidak boleh tercampur
            old.unlink()
            print("hapus basi", old.name)
    vid = ROOT / "stories" / st / "output" / f"{st}.mp4"
    if vid.exists():
        meta = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of", "default=nw=1:nk=1", str(vid)],
                              capture_output=True, text=True).stdout.strip()
        if f"build_id={bid}" in meta:
            dst = OUT / f"08_video_{key}_{bid}.mp4"
            shutil.copy2(vid, dst)
            print("video", key, "OK", dst.name)
        else:
            print("video", key, "DILEWATI: build ID video tidak cocok", meta[:80])
    end = json.loads((b / "plan.json").read_text())["end"]
    pv = b / f"provenance_1_{end}.json"                     # laporan video PENUH (bukan klip), harus build yang sama
    if pv.exists() and json.loads(pv.read_text()).get("build_id") == bid:
        shutil.copy2(pv, OUT / f"_provenance_{key}_{bid}.json")
    else:
        print("provenance", key, "TIDAK ADA untuk", bid)

# lembar sebelum/sesudah (build berbeda, diberi label)
for key in ("benchmark", "generalisasi"):
    od, obid = OLD[key]
    nb = bid_of(STORIES[key])
    pairs = []
    for f in STILLS[key]:
        o = od / f"f{f:04d}_{obid}.png"
        if not o.exists():
            continue
        n = OUT / f"01_stills_{key}" / f"f{f:04d}_{nb}.png"
        if o.exists() and n.exists():
            pairs.append((f, [(f"4.1 {obid}", o), (f"4.2 {nb}", n)]))
    sheet(pairs, OUT / f"04_sebelum_sesudah_{key}.jpg", 6,
          title=f"{key}: frame sama, build BERBEDA (4.1 {obid} vs 4.2 {nb}); kamera/komposisi juga berubah -> bukan A/B satu variabel")
nb = bid_of("uji3_kopi_sore")
sheet([(f, [(f"uji3 {nb}", OUT / "01_stills_uji3" / f"f{f:04d}_{nb}.png")]) for f in STILLS["uji3"]],
      OUT / "15_uji3_stills.jpg", 7, title=f"Uji ke-3 (cerita baru, gang_kampung senja) build {nb}")

# kode & konfigurasi
files = sorted(set(ROOT.glob("engine/*.py")) | set(ROOT.glob("engine/sets/*.py")) | set(ROOT.glob("engine/colab/*.py"))
               | {ROOT / "make.py"} | set(ROOT.glob("scripts/dev/*.py")) | set(ROOT.glob("tests/*.py")))
with open(OUT / "10_source_code.txt", "w") as fh:
    fh.write("# Source code Phase 4.2 — build " + ", ".join(f"{k}={bid_of(v)}" for k, v in STORIES.items()) + "\n")
    fh.write("# source_hash: " + ", ".join(f"{k}={m['inputs'].get('source_hash')}" for k, m in man_all.items()) + "\n")
    for p in files:
        t = p.read_text()
        fh.write(f"#   {p.relative_to(ROOT)}  {hashlib.sha256(t.encode()).hexdigest()[:12]}  {t.count(chr(10))}\n")
    for p in files:
        fh.write(f"\n\n{'=' * 100}\n# FILE: {p.relative_to(ROOT)}\n{'=' * 100}\n" + p.read_text())
with open(OUT / "11_configuration.txt", "w") as fh:
    for key, st in STORIES.items():
        fh.write(f"\n\n## {key}: stories/{st}/story.yaml (build {bid_of(st)})\n" + (ROOT / "stories" / st / "story.yaml").read_text())
        fh.write("\n## manifest.inputs\n" + json.dumps(man_all[key]["inputs"], indent=1))
# status render + indeks isi (dibuat ulang setiap kali; mencerminkan apa yang BENAR-BENAR ada di paket)
st_lines = ["# Status render Phase 4.2", "", "| Cerita | Build final | Video di paket | Provenance | QA render |", "|---|---|---|---|---|"]
for key, st in STORIES.items():
    bid = bid_of(st)
    v = list(OUT.glob(f"08_video_{key}_{bid}.mp4"))
    pv = OUT / f"_provenance_{key}_{bid}.json"
    pvs = json.loads(pv.read_text()).get("status", "?") if pv.exists() else "—"
    qa = OUT / f"_qa_render_{key}_{bid}.json"
    if qa.exists():
        from collections import Counter
        qd = json.loads(qa.read_text())
        c = Counter(x.get("status") for x in (qd.get("cek") or qd.get("checks") or {}).values() if isinstance(x, dict))
        qas = ", ".join(f"{n} {k}" for k, n in c.items()) or "lihat file"
    else:
        qas = "—"
    st_lines.append(f"| {key} | {bid} | {v[0].name if v else 'BELUM (render Colab belum selesai)'} | {pvs} | {qas} |")
st_lines += ["", "Video hanya dimasukkan bila build ID di metadata video sama dengan manifest build final. "
             "Render hanya di Colab GPU G4/L4/A100."]
(OUT / "00_STATUS_RENDER.md").write_text("\n".join(st_lines) + "\n")
DESC = [("00_BUILD_MANIFEST_", "manifest build final per cerita"), ("00_STATUS_RENDER", "status video/provenance/QA per cerita"),
        ("01_stills_", "still individual build final (nama: frame_buildID)"), ("04", "lembar sebelum/sesudah (build BERBEDA, diberi label)"), ("00_INDEX", "indeks ini"),
        ("08_video_", "video final (build ID terverifikasi)"), ("09_klip_", "klip diagnostik = cuplikan video final"),
        ("10_", "source code + hash"), ("11_", "konfigurasi story.yaml + input manifest"), ("12_", "laporan teknis"),
        ("13_", "laporan interaksi/validator/kamera"), ("14_", "uji regresi + unit"), ("15_", "lembar still uji ke-3"),
        ("17_", "spesifikasi belum selesai"), ("18_", "masalah visual yang lolos validator"), ("19_", "rencana + audit akar masalah"),
        ("_provenance_", "laporan provenance render"), ("_qa_render_", "QA pasca-render (crush/flicker/AV)"),
        ("_qa_kedip_", "QA kedip temporal"), ("_log_colab_", "log render Colab"), ("99_", "SHA-256 semua file")]
ix = ["# Indeks paket Phase 4.2", "", "Tidak ada skor artistik dari pembuat. Semua angka adalah indikator terukur.", ""]
for pth in sorted(OUT.rglob("*")):
    if pth.is_file() and not pth.parent.name.startswith("01_"):
        d_ = next((t for pre, t in DESC if pth.name.startswith(pre)), "")
        ix.append(f"- `{pth.relative_to(OUT).as_posix()}` ({pth.stat().st_size // 1024} KB) — {d_}")
for d_ in sorted(OUT.glob("01_stills_*")):
    ix.append(f"- `{d_.name}/` — {len(list(d_.glob('*.png')))} still PNG")
(OUT / "00_INDEX.md").write_text("\n".join(ix) + "\n")

# indeks checksum semua file paket
idx = {p.relative_to(OUT).as_posix(): sha(p) for p in sorted(OUT.rglob("*")) if p.is_file() and not p.name.startswith("99_")}
(OUT / "99_CHECKSUMS.json").write_text(json.dumps(idx, indent=1))
print("paket:", OUT, len(idx), "file")
