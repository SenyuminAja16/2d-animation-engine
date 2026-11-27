"""Primitif aksi makan & minum (Phase 4.2-A3) — murni Python (tanpa bpy), dipakai bl_interact & diuji unit.

Satu siklus suapan/tegukan dinormalisasi ke templat 48 frame (schedule.cycle_at -> k). Fase EKSPLISIT:

  makan (sendok):  sendok -> angkat -> dekat_mulut -> kontak -> tarik -> kembali -> istirahat
  minum (gelas):   angkat -> dekat_mulut -> kontak (teguk) -> kembali -> istirahat

Tiap fase memberi:
  s      0 = di alas (piring/meja), 1 = di mulut   (posisi UJUNG/cekung sendok atau bibir gelas)
  level  0 = orientasi 'di piring' (gagang miring naik ke tangan), 1 = orientasi 'di mulut' (gagang mendatar,
         cekung datar -> makanan tidak tumpah). Orientasi berubah LEBIH DULU daripada posisi (sendok didatarkan
         sebelum diangkat) sehingga tangan tidak pernah mendahului cekung sendok ke wajah (akar masalah f240 Phase 4.1).
  maju   0..1 seberapa jauh ujung masih di DEPAN mulut (pendekatan terakhir lurus dari depan, bukan dari bawah dagu)
  lihat  'alas' | 'mulut' | None (arah pandang)
  mulut  'buka' | 'kunyah' | None (sinkron dengan animasi mulut; bl_interact.MOUTH_OPEN / CHEW)
Titik mulut dihitung pemanggil dari ANCHOR semantik kepala (tampak, anggukan, duduk) — modul ini hanya waktu & bentuk."""
import math

CYCLE = 48

# (nama, k_awal, k_akhir)
EAT_PHASES = (("sendok", 0, 6), ("angkat", 6, 14), ("dekat_mulut", 14, 18), ("kontak", 18, 23),
              ("tarik", 23, 26), ("kembali", 26, 36), ("istirahat", 36, 48))
DRINK_PHASES = (("angkat", 0, 12), ("dekat_mulut", 12, 17), ("kontak", 17, 30), ("kembali", 30, 40),
                ("istirahat", 40, 48))
MOUTH_OPEN = (17, 23)            # mulut terbuka (frame templat) — sama dengan bl_interact.MOUTH_OPEN
CHEW = (23, 38)                  # mengunyah


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def phase_of(k, phases=EAT_PHASES):
    """-> (nama fase, t 0..1 di dalam fase)"""
    k = k % CYCLE
    for name, a, b in phases:
        if a <= k < b:
            return name, (k - a) / float(b - a)
    return phases[-1][0], 1.0


def eat(k):
    """state primitif makan pada frame templat k (0..48)"""
    name, t = phase_of(k, EAT_PHASES)
    st = {"fase": name, "t": t, "s": 0.0, "level": 0.0, "maju": 0.0, "lihat": None, "mulut": None, "sendok": 0.0}
    if name == "sendok":                                     # cekung menyusur nasi (maju-mundur kecil), mata ke piring
        st.update(sendok=math.sin(math.pi * t), lihat="alas")
    elif name == "angkat":                                   # datarkan dulu (level cepat), lalu naik
        st.update(level=smooth(t * 1.8), s=0.82 * smooth(t), maju=1.0, lihat="alas" if t < 0.4 else None)
    elif name == "dekat_mulut":                              # dari depan mulut lurus masuk
        st.update(level=1.0, s=0.82 + 0.18 * smooth(t), maju=1.0 - smooth(t))
    elif name == "kontak":
        st.update(level=1.0, s=1.0, maju=0.0)
    elif name == "tarik":                                    # bibir menutup, sendok ditarik ke depan
        st.update(level=1.0, s=1.0 - 0.1 * smooth(t), maju=0.6 * smooth(t))
    elif name == "kembali":
        st.update(level=1.0 - smooth(t), s=0.9 * (1.0 - smooth(t)), maju=1.0, lihat="alas" if t > 0.6 else None)
    else:                                                    # istirahat: cekung di nasi, mata ke piring
        st.update(lihat="alas")
    if MOUTH_OPEN[0] <= k < MOUTH_OPEN[1]:
        st["mulut"] = "buka"
    elif CHEW[0] <= k < CHEW[1]:
        st["mulut"] = "kunyah"
    return st


def drink(k):
    """state primitif minum: s = posisi bibir gelas (0 alas, 1 mulut), tilt = kemiringan gelas 0..1"""
    name, t = phase_of(k, DRINK_PHASES)
    st = {"fase": name, "t": t, "s": 0.0, "tilt": 0.0, "maju": 0.0, "lihat": None, "mulut": None}
    if name == "angkat":
        st.update(s=0.85 * smooth(t), maju=1.0, lihat="alas" if t < 0.3 else None)
    elif name == "dekat_mulut":
        st.update(s=0.85 + 0.15 * smooth(t), maju=1.0 - smooth(t), tilt=0.3 * smooth(t))
    elif name == "kontak":                                   # teguk: gelas dimiringkan lalu sedikit kembali
        st.update(s=1.0, tilt=0.3 + 0.7 * math.sin(math.pi * min(1.0, t * 1.2)), mulut="teguk")
    elif name == "kembali":
        st.update(s=1.0 - smooth(t), tilt=0.3 * (1 - smooth(t)), maju=smooth(t))
    else:
        st.update(lihat="alas")
    return st


def contact_frames(cycles, phases=EAT_PHASES):
    """frame absolut fase 'kontak' dari daftar siklus [[awal, panjang], ...]"""
    a, b = next((a, b) for n, a, b in phases if n == "kontak")
    out = []
    for c0, L in cycles:
        for f in range(c0, c0 + L):
            k = (f - c0) * CYCLE / L
            if a <= k < b:
                out.append(f)
    return out


def slerp_dir(a, b, t):
    """interpolasi arah (tuple 3) di bola satuan"""
    la = math.sqrt(sum(x * x for x in a)) or 1.0
    lb = math.sqrt(sum(x * x for x in b)) or 1.0
    a = [x / la for x in a]; b = [x / lb for x in b]
    d = max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b))))
    w = math.acos(d)
    if w < 1e-5:
        return tuple(a)
    sa, sb = math.sin((1 - t) * w) / math.sin(w), math.sin(t * w) / math.sin(w)
    return tuple(x * sa + y * sb for x, y in zip(a, b))
