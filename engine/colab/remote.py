"""Render di GPU Google Colab lewat Colab CLI (`colab`, sudah login di mesin ini).

Alur: scene.blend lokal -> salinan ter-pack (semua gambar di dalam file) -> unggah -> Blender 4.5.16 di VM
(EGL diarahkan ke driver NVIDIA) -> frame dikemas tar.gz -> unduh -> ekstrak ke folder lokal.

Sesi VM sengaja dibiarkan hidup antar perintah (Blender & cache shader sudah siap, render berikutnya cepat).
Hentikan dengan:  make.py --colab-stop   (VM menganggur tetap memakai compute unit)."""
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SESSION = os.environ.get("COLAB_SESSION", "anim2d")
GPUS = tuple(os.environ.get("COLAB_GPUS", "G4,L4,A100,T4").split(","))   # terbaik -> terendah untuk Eevee (raster); H100 minim unit grafis
REMOTE = "/content/job"
BLENDER = "/content/blender/blender"
NV_ENV = {"__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/10_nvidia.json",
          "LD_LIBRARY_PATH": "/usr/lib64-nvidia"}


class ColabError(RuntimeError):
    pass


def _colab():
    exe = shutil.which("colab") or str(Path.home() / ".local/bin/colab")
    if not Path(exe).exists():
        raise ColabError("Colab CLI tidak ditemukan (uv tool install google-colab-cli)")
    return exe


# jupyter_kernel_client (dipakai 'colab exec') menunggu websocket kernel siap hanya REQUEST_TIMEOUT (bawaan 10 dtk),
# lalu tetap mengirim perintah. Jabat tangan proxy Colab bisa 19-37 dtk (terutama VM baru): 52 dari 60 koneksi
# lambat di colab.log berakhir macet selamanya. 60 dtk = klien menunggu socket benar-benar terbuka.
_CLI_ENV = {**os.environ, "REQUEST_TIMEOUT": os.environ.get("REQUEST_TIMEOUT", "60")}


def _cli(*args, stdin=None, timeout=None):
    try:
        r = subprocess.run([_colab(), *args], input=stdin, capture_output=True, text=True, timeout=timeout, cwd="/tmp",
                           env=_CLI_ENV)
    except subprocess.TimeoutExpired as e:                 # jangan crash: pemanggil memutuskan (ensure -> stop sesi)
        r = subprocess.CompletedProcess(e.cmd, 124, (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""),
                                        f"timeout {timeout} dtk")
    r.out = "\n".join(l for l in (r.stdout + r.stderr).splitlines()
                      if "new version" not in l and "colab update" not in l and "silence this" not in l)
    return r


def _py(code, timeout=600, what="perintah", retries=0):
    """jalankan kode Python di kernel VM; kode harus mencetak '@@OK@@' bila berhasil.
    retries: ulangi bila 'colab exec' macet (hanya untuk perintah idempoten)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
    try:
        for k in range(retries + 1):
            r = _cli("exec", "-s", SESSION, "--timeout", str(timeout), "-f", f.name, timeout=timeout + 60)
            if "@@OK@@" in r.out or r.returncode != 124:
                break
    finally:
        os.unlink(f.name)
    if "@@OK@@" not in r.out:
        raise ColabError(f"{what} di Colab gagal:\n{r.out[-2500:]}")
    return r.out


def _py_bg(code, timeout, what="perintah", poll=20):
    """jalankan kode panjang sebagai proses LATAR di VM lalu pantau dengan exec singkat.
    ('colab exec' bisa tidak pernah kembali bila eksekusinya lama tanpa keluaran, walau VM sudah selesai.)"""
    import base64
    import hashlib
    b64 = base64.b64encode(code.encode()).decode()
    key = hashlib.sha256(code.encode()).hexdigest()[:16]
    # idempoten: bila 'mulai' sebelumnya sampai ke VM tapi balasannya hilang (exec macet), percobaan ulang tidak
    # menyalakan job yang SAMA dua kali selama job itu masih berjalan. Job yang sudah selesai boleh diulang.
    _py(f"import base64, subprocess, os\n"
        f"R = '{REMOTE}'\n"
        f"def hidup(pid):\n    try:\n        os.kill(pid, 0); return True\n    except Exception:\n        return False\n"
        f"kunci = open(R + '/bg.key').read() if os.path.exists(R + '/bg.key') else ''\n"
        f"pid = int(open(R + '/bg.pid').read() or 0) if os.path.exists(R + '/bg.pid') else 0\n"
        f"if kunci == '{key}' and not os.path.exists(R + '/bg.done') and pid and hidup(pid):\n"
        f"    print('@@OK@@ job sudah berjalan')\n"
        f"else:\n"
        f"    for p in (R + '/bg.done', R + '/bg.log'):\n        os.path.exists(p) and os.remove(p)\n"
        f"    open(R + '/bg.py', 'w').write(base64.b64decode('{b64}').decode())\n"
        f"    open(R + '/bg.key', 'w').write('{key}')\n"
        f"    j = subprocess.Popen(['bash', '-c', 'python3 ' + R + '/bg.py > ' + R + '/bg.log 2>&1; touch ' + R + '/bg.done'],\n"
        f"                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
        f"    open(R + '/bg.pid', 'w').write(str(j.pid))\n"
        f"    print('@@OK@@')", 60, what + " (mulai)", retries=2)   # cuma menulis berkas + Popen: macet -> cepat diulang
    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(poll)
        try:
            out = _py(f"import os\nif os.path.exists('{REMOTE}/bg.done'):\n    print('@@DONE@@'); print(open('{REMOTE}/bg.log').read()[-3000:])\n"
                      f"print('@@OK@@')", 60, what + " (cek)")
        except ColabError:
            continue                                    # cek gagal sesaat: coba lagi
        if "@@DONE@@" in out:
            body = out.split("@@DONE@@", 1)[1].rsplit("@@OK@@", 1)[0]    # buang penanda milik skrip cek
            if "@@OK@@" not in body:
                raise ColabError(f"{what} di Colab gagal:\n{body[-2500:]}")
            return body
    raise ColabError(f"{what}: lewat batas waktu {timeout} dtk")


def alive():
    r = _cli("status", "-s", SESSION, timeout=120)
    return "Status:" in r.out and "not found" not in r.out


_HW = {"hw": None}                                         # perangkat keras sesi (dicatat di provenance)


def ensure(log=print):
    """pastikan sesi GPU hidup & Blender terpasang"""
    if not alive():
        for g in GPUS:
            log(f"  [colab] meminta GPU {g} ...")
            r = _cli("new", "-s", SESSION, "--gpu", g, timeout=900)
            if alive():
                break
            log(f"  [colab] {g} tidak tersedia ({(r.out.strip().splitlines() or ['?'])[-1][:90]})")
            _cli("stop", "-s", SESSION, timeout=120)        # lepas alokasi yang mungkin datang terlambat (cegah VM yatim)
        else:
            raise ColabError("tidak ada GPU Colab yang tersedia saat ini; coba lagi nanti atau render lokal")
    st = _cli("status", "-s", SESSION, timeout=120).out
    hw = next((l for l in st.splitlines() if "Hardware" in l), "")
    if "BUSY" in st:                                       # sisa perintah lama (mis. render yang dihentikan dari laptop)
        log("  [colab] kernel masih sibuk perintah lama -> restart kernel")
        _cli("restart-kernel", "-s", SESSION, timeout=300)
    try:                                                   # kernel bisa IDLE tapi tidak menerima exec lagi
        _py("print('@@OK@@')", 45, "ping", retries=1)
    except ColabError:
        log("  [colab] kernel tidak merespons -> restart kernel")
        _cli("restart-kernel", "-s", SESSION, timeout=300)
        _py("print('@@OK@@')", 60, "ping setelah restart", retries=2)
    _py(f"import os; os.makedirs('{REMOTE}', exist_ok=True)\n"
        f"if os.path.exists('{BLENDER}') and os.path.exists('/usr/share/glvnd/egl_vendor.d/10_nvidia.json'):\n"
        f"    print('@@OK@@'); raise SystemExit\n" +
        (HERE / "setup_vm.py").read_text().replace("@@SETUP_OK@@", "@@OK@@"), 900, "persiapan VM")
    _HW["hw"] = hw.split('|')[1].strip() if '|' in hw else hw.strip()
    log(f"  [colab] siap: {_HW['hw']}")


def stop(log=print):
    r = _cli("stop", "-s", SESSION, timeout=300)
    log(f"  [colab] sesi '{SESSION}' dihentikan" if r.returncode == 0 else f"  [colab] stop: {r.out[-300:]}")


def _packed_copy(blend, blender_bin, env):
    """salinan .blend dengan semua gambar ter-pack (diperlukan di VM)"""
    dst = blend.with_name(blend.stem + "_packed.blend")
    expr = (f"import bpy; bpy.ops.file.pack_all(); "
            f"bpy.ops.wm.save_as_mainfile(filepath=r'{dst}', copy=True, compress=True)")
    r = subprocess.run([blender_bin, "-b", str(blend), "--python-expr", expr], capture_output=True, text=True, env=env)
    if not dst.exists():
        raise ColabError("gagal mem-pack scene.blend:\n" + (r.stdout + r.stderr)[-1500:])
    return dst


def _upload(local, remote):
    for k in range(3):
        r = _cli("upload", "-s", SESSION, str(local), remote, timeout=1800)
        if r.returncode == 0 and "Upload failed" not in r.out:
            return
        time.sleep(5)
    raise ColabError(f"unggah {local.name} gagal: {r.out[-400:]}")


def _download(remote, local):
    for k in range(3):
        r = _cli("download", "-s", SESSION, remote, str(local), timeout=3600)
        if Path(local).exists() and Path(local).stat().st_size > 0:
            return
        time.sleep(5)
    raise ColabError(f"unduh {remote} gagal: {r.out[-400:]}")


def render(blend, out_dir, frames, pct, samples, blender_bin, local_env, prefix="f_", names=None, log=print,
           chunk=None, workers=None):
    """render 'frames' (daftar nomor frame) di Colab -> out_dir/<prefix><nomor 4 digit>.png
    (atau out_dir/<names[i]> bila 'names' diberikan). Dikerjakan per potongan (chunk) agar progres terlihat
    dan kegagalan di tengah tidak mengulang semuanya; frame yang sudah ada di out_dir dilewati."""
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    # beberapa proses Blender sekaligus di satu GPU: Eevee tidak memenuhi GPU sendirian (sinkron adegan, simpan PNG)
    workers = int(workers or os.environ.get("COLAB_WORKERS", 3))
    chunk = int(chunk or 40 * workers)
    names = names or [f"{prefix}{f:04d}.png" for f in frames]
    todo = [(f, n) for f, n in zip(frames, names) if not (out_dir / n).exists() or (out_dir / n).stat().st_size == 0]
    if not todo:
        return
    ensure(log)
    t0 = time.time()
    packed = _packed_copy(Path(blend), blender_bin, local_env)
    log(f"  [colab] unggah adegan ({packed.stat().st_size / 1e6:.1f} MB)")
    _py(f"import shutil, os, subprocess; subprocess.run(['pkill', '-f', '{BLENDER}']); "    # sisa render lama di VM
        f"shutil.rmtree('{REMOTE}/out', ignore_errors=True); os.makedirs('{REMOTE}/out'); print('@@OK@@')", 90, "bersihkan VM", retries=3)
    _upload(packed, f"{REMOTE}/scene.blend")
    packed.unlink()
    done = 0
    have = lambda n: (out_dir / n).exists() and (out_dir / n).stat().st_size > 0
    for i in range(0, len(todo), chunk):
        part = [(f, n) for f, n in todo[i:i + chunk] if not have(n)]   # bisa sudah dibuat render lokal paralel
        if not part:
            done += len(todo[i:i + chunk]); continue
        job = [[f, n] for f, n in part]
        code = f'''
import subprocess, os, json, tarfile, glob
env = {{**os.environ, **{json.dumps(NV_ENV)}}}
env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH"] + ":" + os.environ.get("LD_LIBRARY_PATH", "")
job = {json.dumps(job)}
for p in glob.glob("{REMOTE}/out/*") + glob.glob("{REMOTE}/out.tar"):   # out.tar lama tidak boleh tertukar
    os.remove(p)
def expr(sub):
    return ("import bpy, json; s=bpy.context.scene; s.render.resolution_percentage={pct}; s.eevee.taa_render_samples={samples}\\n"
            "for f, n in json.loads(%r):\\n    s.frame_set(f); s.render.filepath='{REMOTE}/out/'+n; bpy.ops.render.render(write_still=True)" % json.dumps(sub))
W = {workers}
ps = [subprocess.Popen(["{BLENDER}", "-b", "{REMOTE}/scene.blend", "--python-expr", expr(job[k::W])],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env) for k in range(W) if job[k::W]]
logs = [p.communicate()[0] for p in ps]
got = sorted(os.listdir("{REMOTE}/out"))
if len(got) < len(job):
    print("\\n".join(l[-1500:] for l in logs))
else:
    with tarfile.open("{REMOTE}/out.tar", "w") as t:
        for n in got:
            t.add("{REMOTE}/out/" + n, arcname=n)
    print("@@OK@@", len(got))
'''
        tar = out_dir / ".colab_part.tar"
        for attempt in range(2):                           # exec kadang macet walau VM sudah IDLE: ambil hasil yg sudah jadi / ulang
            try:
                _py_bg(code, timeout=max(900, len(part) * 30), what=f"render frame {part[0][0]}-{part[-1][0]}")
                _download(f"{REMOTE}/out.tar", tar)
                break
            except Exception as e:                         # noqa: BLE001
                log(f"    [colab] potongan {part[0][0]}-{part[-1][0]} bermasalah ({str(e).strip().splitlines()[-1][:80] if str(e).strip() else e}); coba ambil hasil")
                try:
                    _download(f"{REMOTE}/out.tar", tar)
                    with tarfile.open(tar) as t:
                        if {m.name for m in t.getmembers()} >= {n for _, n in part}:   # isi harus frame potongan ini
                            break
                except Exception:                          # noqa: BLE001
                    pass
                if attempt == 1:
                    raise
        with tarfile.open(tar) as t:
            mem = [m for m in t.getmembers() if not have(m.name)]
            t.extractall(out_dir, members=mem, filter="data")
        tar.unlink()
        try:                                               # Phase 4.1-E: metadata provenance potongan ini
            from engine import provenance as PV
            got = {m.name for m in mem}
            PV.record_chunk(out_dir, blend, [(f, n) for f, n in part if n in got],
                            {"engine": "EEVEE", "resolution": [1080 * pct // 100, 1920 * pct // 100], "samples": samples,
                             "alpha_tokoh": local_env.get("ANIM_ALPHA", "scene") if hasattr(local_env, "get") else "scene",
                             "glare": local_env.get("ANIM_GLARE", "scene") if hasattr(local_env, "get") else "scene",
                             "colab": True},
                            f"colab:{os.environ.get('COLAB_SESSION', 'utama')}",
                            {"gpu": _HW.get("hw"), "blender_remote": BLENDER, "workers": workers,
                             "catatan": "scene.blend lokal di-pack (packed copy) sebelum diunggah; checksum = berkas lokal"})
        except Exception as e:                             # noqa: BLE001
            log(f"    [colab] PERINGATAN: metadata provenance gagal ditulis ({e})")
        done += len(todo[i:i + chunk])
        el = time.time() - t0
        log(f"    [colab] {done}/{len(todo)} frame, {el / done:.1f} dtk/frame, sisa ~{(len(todo) - done) * el / done / 60:.0f} menit")
