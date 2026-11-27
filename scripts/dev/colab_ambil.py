"""ambil frame yang sudah jadi di VM Colab (render dihentikan) -> frames_penuh + metadata provenance.
   COLAB_SESSION=<sesi> .venv/bin/python scripts/dev/colab_ambil.py <story>"""
import os, sys, tarfile, json
from pathlib import Path
ROOT = Path("/home/ahmad-mafaza-afnani/Documents/2d-animation"); sys.path.insert(0, str(ROOT))
from engine.colab import remote as R
from engine import provenance as PV
story = ROOT / sys.argv[1]; out = story / "build" / "frames_penuh"; out.mkdir(parents=True, exist_ok=True)
code = f'''
import subprocess, os, tarfile, struct, zlib
subprocess.run(["pkill", "-f", "{R.BLENDER}"])          # hentikan render: file yang sedang ditulis dibuang di bawah
import time; time.sleep(3)
def ok(p):                                              # PNG utuh: berakhir dengan chunk IEND
    try:
        b = open(p, "rb").read()
        return b[:8] == b"\\x89PNG\\r\\n\\x1a\\n" and b[-12:-8] == b"\\x00\\x00\\x00\\x00" and b[-8:-4] == b"IEND"
    except Exception:
        return False
d = "{R.REMOTE}/out"
got = sorted(n for n in (os.listdir(d) if os.path.isdir(d) else []) if n.endswith(".png") and ok(os.path.join(d, n)))
bad = sorted(n for n in (os.listdir(d) if os.path.isdir(d) else []) if n.endswith(".png") and n not in got)
with tarfile.open("{R.REMOTE}/ambil.tar", "w") as t:
    for n in got: t.add(os.path.join(d, n), arcname=n)
print("UTUH", len(got), "RUSAK", bad)
print("@@OK@@")
'''
print(R._py(code, 300, "kumpulkan frame").strip().splitlines()[-2])
tar = out / ".ambil.tar"
R._download(f"{R.REMOTE}/ambil.tar", tar)
with tarfile.open(tar) as t:
    mem = [m for m in t.getmembers() if not (out / m.name).exists()]
    t.extractall(out, members=mem, filter="data")
tar.unlink()
names = sorted(m.name for m in mem)
print("diekstrak", len(names), names[:1], names[-1:])
if names:
    p = PV.record_chunk(out, story / "build" / "scene.blend", [(int(n[2:6]), n) for n in names],
        {"engine": "EEVEE", "resolution": [1080, 1920], "samples": 32, "alpha_tokoh": "scene", "glare": "scene", "colab": True},
        f"colab:{os.environ.get('COLAB_SESSION', 'utama')}",
        {"gpu": "T4", "blender_remote": R.BLENDER, "workers": 3,
         "peristiwa": "pemulihan_manual",
         "catatan": "render dihentikan atas permintaan pengguna; frame utuh (PNG berakhir IEND) diunduh manual dari VM "
                    "sebelum potongan selesai. scene.blend lokal di-pack sebelum diunggah; checksum = berkas lokal"})
    print("provenance:", p.name)
    bid = json.loads((story / "build" / "manifest.json").read_text())["build_id"]
    PV.write_index(out, [int(n[2:6]) for n in names], bid)
