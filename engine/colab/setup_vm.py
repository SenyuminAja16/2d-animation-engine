# dijalankan DI VM Colab (colab exec -f): pasang Blender 4.5.16 sekali per sesi
import os, subprocess, pathlib, time
VER = "4.5.16"
DST = pathlib.Path("/content/blender")
t = time.time()
if not (DST / "blender").exists():
    subprocess.run("apt-get -qq update && apt-get -qq install -y libxi6 libxkbcommon0 libxkbcommon-x11-0 libsm6 libxrender1 "
                   "libxxf86vm1 libxfixes3 libgl1 libegl1 libglx-mesa0 xz-utils > /dev/null", shell=True, check=True)
    url = f"https://download.blender.org/release/Blender{VER.rsplit('.', 1)[0]}/blender-{VER}-linux-x64.tar.xz"
    subprocess.run(f"wget -q {url} -O /content/b.tar.xz && tar xf /content/b.tar.xz -C /content && rm /content/b.tar.xz "
                   f"&& mv /content/blender-{VER}-linux-x64 {DST}", shell=True, check=True)
# Eevee butuh OpenGL: arahkan EGL (glvnd) ke driver NVIDIA, bukan Mesa llvmpipe (CPU, sangat lambat)
vend = pathlib.Path("/usr/share/glvnd/egl_vendor.d/10_nvidia.json")
vend.parent.mkdir(parents=True, exist_ok=True)
vend.write_text('{"file_format_version": "1.0.0", "ICD": {"library_path": "/usr/lib64-nvidia/libEGL_nvidia.so.0"}}')
r = subprocess.run([str(DST / "blender"), "--version"], capture_output=True, text=True)
print(r.stdout.splitlines()[0] if r.stdout else r.stderr[-500:])
print(subprocess.run("nvidia-smi --query-gpu=name,driver_version --format=csv,noheader", shell=True, capture_output=True, text=True).stdout)
print(f"@@SETUP_OK@@ {time.time() - t:.0f}s")
