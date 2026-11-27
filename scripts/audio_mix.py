"""Gabungkan narasi + musik pad + jangkrik + efek peluit -> build/audio/mix.wav
Semua bunyi selain narasi disintesis sendiri (bebas hak cipta)."""
import json, re, subprocess, wave
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
A = ROOT / "build" / "audio"
SR = 48000
TL = json.loads((A / "timeline.json").read_text())
N = int((TL["total"] + 0.5) * SR)
rng = np.random.default_rng(3)
t_all = np.arange(N) / SR

def load(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"])
    return np.frombuffer(raw, np.float32)

def place(buf, clip, t):
    i = int(t * SR)
    if i >= N:
        return
    j = min(N, i + len(clip)); buf[i:j] += clip[: j - i]

def word_time(sid, word):
    s = next(s for s in TL["shots"] if s["id"] == sid)
    return next(w for w in s["words"] if re.sub(r"\W", "", w["w"]).lower() == word)["t1"]

def lowpass(x, cutoff):
    """filter low-pass satu kutub"""
    try:
        from scipy.signal import lfilter
    except ImportError:  # tanpa scipy: rata-rata bergerak
        k = max(1, int(SR / cutoff / 2)); return np.convolve(x, np.ones(k) / k, mode="same")
    a = np.exp(-2 * np.pi * cutoff / SR)
    return lfilter([1 - a], [1, -a], x)

# --- narasi
voice = np.zeros(N, np.float32)
for s in TL["shots"]:
    place(voice, load(s["audio"]), s["start"] + 0.15)

# --- pad musik: Am - F - C - G, lembut dan pelan
def note(f): return 440 * 2 ** ((f - 69) / 12)
chords = [[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]]
pad = np.zeros(N); seg = 4.8
for i in range(int(TL["total"] / seg) + 2):
    t0 = i * seg; n = int((seg + 1.5) * SR); tt = np.arange(n) / SR
    env = np.minimum(1, tt / 1.6) * np.minimum(1, np.maximum(0, (seg + 1.5 - tt) / 1.5))
    sig = sum(np.sin(2 * np.pi * note(m) * tt * d) for m in chords[i % 4] for d in (1.0, 1.003))
    place(pad, (sig * env / 8).astype(np.float64), t0)
pad = lowpass(pad, 900)
# nada piano sederhana tiap awal akor (melodi tipis)
mel = [76, 72, 72, 74, 76, 77, 72, 71]
for i in range(int(TL["total"] / (seg / 2)) + 1):
    tt = np.arange(int(2.0 * SR)) / SR
    place(pad, 0.12 * np.sin(2 * np.pi * note(mel[i % len(mel)]) * tt) * np.exp(-tt * 2.2), 0.6 + i * seg / 2)

# --- jangkrik (beberapa ekor, jarak berbeda)
crick = np.zeros(N)
for f0, vol in ((4300, 1.0), (4700, 0.6), (3900, 0.4)):
    t = rng.uniform(0, 0.7)
    while t < TL["total"]:
        n = int(0.12 * SR); tt = np.arange(n) / SR
        chirp = np.sin(2 * np.pi * f0 * tt) * (0.5 + 0.5 * np.sin(2 * np.pi * 28 * tt)) * np.hanning(n)
        place(crick, vol * chirp, t); t += rng.uniform(0.45, 0.9)

# --- efek peluit: nada tinggi bergetar (bola di dalam peluit)
def whistle(dur):
    tt = np.arange(int(dur * SR)) / SR
    trill = 1 + 0.035 * np.sign(np.sin(2 * np.pi * 34 * tt))
    ph = 2 * np.cumsum(np.pi * 2850 * trill) / SR
    env = np.minimum(1, tt / 0.03) * np.minimum(1, (dur - tt) / 0.08)
    return np.sin(ph) * env * (0.8 + 0.2 * np.sin(2 * np.pi * 34 * tt)) + 0.05 * rng.standard_normal(len(tt)) * env
sfx = np.zeros(N)
place(sfx, whistle(0.7), word_time("s1", "peluit") + 0.05)
place(sfx, whistle(1.6), word_time("s2", "panjang") + 0.05)
place(sfx, 0.5 * whistle(0.9), word_time("s5", "peluit") + 0.1)

# --- efek tambahan: bip jam, meong kucing, whoosh kamera
def shot_start(sid):
    return next(s for s in TL["shots"] if s["id"] == sid)["start"]
def word_t0(sid, w, nth=0):
    s = next(s for s in TL["shots"] if s["id"] == sid)
    return [x for x in s["words"] if re.sub(r"\W", "", x["w"]).lower() == w][nth]["t0"]
def beep():
    tt = np.arange(int(0.09 * SR)) / SR
    return np.sign(np.sin(2 * np.pi * 2000 * tt)) * 0.25 * np.minimum(1, (0.09 - tt) / 0.01)
def meow():
    tt = np.arange(int(0.6 * SR)) / SR
    f = 520 + 380 * np.sin(np.pi * tt / 0.6) ** 0.7
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = np.sin(np.pi * tt / 0.6) ** 1.5
    return env * (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * 0.5
def whoosh(dur, up=True):
    n = int(dur * SR); tt = np.arange(n) / SR
    nz = rng.standard_normal(n); out = np.zeros(n); seg = n // 24
    for k in range(24):                                        # sapuan filter: rendah -> tinggi (atau sebaliknya)
        c = 200 + 2500 * (k / 23 if up else 1 - k / 23)
        out[k * seg:(k + 1) * seg] = lowpass(nz[k * seg:(k + 1) * seg + 1], c)[:seg]
    return out * np.sin(np.pi * tt / dur) ** 2 * 2
d0 = shot_start("s2")
place(sfx, beep(), d0 + 0.1); place(sfx, beep(), d0 + 0.35)
place(sfx, 0.8 * meow(), word_t0("s3", "tidak", 1) + 0.5)
place(sfx, whoosh(1.4, up=False), 0.0)
place(sfx, whoosh(2.0, up=True), word_t0("s6", "sampai") - 0.2)

# --- dengung kota jauh
hum = lowpass(rng.standard_normal(N), 120) * 3

mix = voice * 1.0 + pad * 0.07 + crick * 0.010 + sfx * 0.10 + hum * 0.02
fade = int(1.2 * SR); mix[-fade:] *= np.linspace(1, 0, fade)
mix = mix / max(1e-6, np.abs(mix).max()) * 0.9
with wave.open(str(A / "mix.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype("<i2").tobytes())
print("mix.wav", round(N / SR, 2), "s")
