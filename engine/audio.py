"""Campur narasi + musik + suara latar + efek suara -> build/audio/mix.wav
Semua bunyi selain narasi disintesis sendiri (bebas hak cipta)."""
import json
import subprocess
import wave

import numpy as np
from scipy.signal import lfilter

from .common import Cues, StoryError

SR = 48000
MOODS = {  # akor (nomor MIDI), panjang per akor (detik), melodi
    "haru": ([[57, 60, 64, 69], [53, 57, 60, 65], [48, 55, 60, 64], [55, 59, 62, 67]], 4.8, [76, 72, 72, 74, 76, 77, 72, 71]),
    "ceria": ([[48, 55, 60, 64], [55, 59, 62, 67], [57, 60, 64, 69], [53, 57, 60, 65]], 2.4, [72, 76, 79, 76, 74, 77, 81, 79]),
    "tegang": ([[50, 57, 62, 65], [50, 57, 62, 65], [46, 53, 58, 62], [45, 52, 57, 61]], 3.2, [74, 0, 77, 0, 73, 0, 76, 0]),
    "misteri": ([[45, 52, 57, 60], [40, 47, 52, 55], [41, 48, 53, 57], [40, 47, 52, 56]], 4.0, [69, 0, 72, 71, 0, 0, 68, 0]),
}


def note(m):
    return 440 * 2 ** ((m - 69) / 12)


def lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    return lfilter([1 - a], [1, -a], x)


class Track:
    def __init__(self, seconds):
        self.n = int(seconds * SR)
        self.buf = np.zeros(self.n)

    def place(self, clip, t, gain=1.0):
        i = int(t * SR)
        if i >= self.n or i + len(clip) <= 0:
            return
        c = clip[max(0, -i):]; i = max(0, i)
        j = min(self.n, i + len(c)); self.buf[i:j] += gain * c[: j - i]


def load(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"])
    return np.frombuffer(raw, np.float32).astype(np.float64)


# ------------------------------------------------------------------ efek suara sintetis
rng = np.random.default_rng(3)


def sfx_peluit(dur=0.8):
    tt = np.arange(int(dur * SR)) / SR
    trill = 1 + 0.035 * np.sign(np.sin(2 * np.pi * 34 * tt))
    ph = 2 * np.cumsum(np.pi * 2850 * trill) / SR
    env = np.minimum(1, tt / 0.03) * np.minimum(1, (dur - tt) / 0.08)
    return (np.sin(ph) * (0.8 + 0.2 * np.sin(2 * np.pi * 34 * tt)) + 0.05 * rng.standard_normal(len(tt))) * env


def sfx_bip(dur=0.4):
    out = np.zeros(int(dur * SR)); tt = np.arange(int(0.09 * SR)) / SR
    b = np.sign(np.sin(2 * np.pi * 2000 * tt)) * 0.25 * np.minimum(1, (0.09 - tt) / 0.01)
    for t in (0, 0.25):
        i = int(t * SR); out[i:i + len(b)] += b[: len(out) - i]
    return out


def sfx_meong(dur=0.6):
    tt = np.arange(int(dur * SR)) / SR
    f = 520 + 380 * np.sin(np.pi * tt / dur) ** 0.7
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(np.pi * tt / dur) ** 1.5 * (np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3 * ph)) * 0.5


def _whoosh(dur, up):
    n = int(dur * SR); tt = np.arange(n) / SR
    nz = rng.standard_normal(n + 1); out = np.zeros(n); seg = n // 24
    for k in range(24):
        c = 200 + 2500 * (k / 23 if up else 1 - k / 23)
        out[k * seg:(k + 1) * seg] = lowpass(nz[k * seg:(k + 1) * seg + 1], c)[:seg]
    return out * np.sin(np.pi * tt / dur) ** 2 * 2


def sfx_whoosh_naik(dur=2.0):
    return _whoosh(dur, True)


def sfx_whoosh_turun(dur=1.4):
    return _whoosh(dur, False)


def sfx_klakson(dur=0.6):
    tt = np.arange(int(dur * SR)) / SR
    s = np.sign(np.sin(2 * np.pi * 400 * tt)) + np.sign(np.sin(2 * np.pi * 500 * tt))
    return lowpass(s, 2500) * 0.3 * np.minimum(1, tt / 0.01) * np.minimum(1, (dur - tt) / 0.03)


def sfx_langkah(dur=2.0, interval=0.45):
    out = np.zeros(int(dur * SR)); n = int(0.06 * SR)
    for k, t in enumerate(np.arange(0, dur - 0.06, interval)):
        hit = lowpass(rng.standard_normal(n), 900) * np.exp(-np.arange(n) / SR * 60) * (1.0 if k % 2 else 0.8)
        i = int(t * SR); out[i:i + n] += hit * 3
    return out


def sfx_ketuk(dur=1.0):
    out = np.zeros(int(dur * SR)); n = int(0.08 * SR); tt = np.arange(n) / SR
    for t in (0, 0.22, 0.44):
        hit = (np.sin(2 * np.pi * 180 * tt) + lowpass(rng.standard_normal(n), 1500)) * np.exp(-tt * 45)
        i = int(t * SR); out[i:i + n] += hit * 0.8
    return out


def sfx_motor(dur=3.0):
    tt = np.arange(int(dur * SR)) / SR
    base = 55 + 10 * np.sin(2 * np.pi * 0.3 * tt)
    ph = 2 * np.pi * np.cumsum(base) / SR
    s = np.sign(np.sin(ph)) * 0.3 + lowpass(rng.standard_normal(len(tt)), 300) * 2
    return lowpass(s, 600) * np.minimum(1, tt / 0.3) * np.minimum(1, (dur - tt) / 0.5)


SFX = {k[4:]: v for k, v in globals().items() if k.startswith("sfx_")}


def run(story, plan, log=print):
    d = story.data
    tl = story.timeline
    cue = Cues(tl)
    total = tl["total"] + 0.5
    voice, music, amb, fx = Track(total), Track(total), Track(total), Track(total)
    for line in tl["lines"]:
        voice.place(load(line["audio"]), line["start"] + 0.15)

    # --- musik
    m = d.get("musik", {"suasana": "haru"})
    if isinstance(m, str):
        m = {"suasana": m}
    mood = m.get("suasana", "haru")
    if mood not in ("tidak", "none", False):
        if mood not in MOODS:
            raise StoryError(f"musik suasana '{mood}' tidak dikenal. Pilihan: {', '.join(MOODS)}, tidak")
        chords, seg, mel = MOODS[mood]
        for i in range(int(total / seg) + 2):
            n = int((seg + 1.5) * SR); tt = np.arange(n) / SR
            env = np.minimum(1, tt / min(1.6, seg / 2)) * np.minimum(1, np.maximum(0, (seg + 1.5 - tt) / 1.5))
            sig = sum(np.sin(2 * np.pi * note(x) * tt * dt) for x in chords[i % 4] for dt in (1.0, 1.003))
            music.place(sig * env / 8, i * seg)
        music.buf = lowpass(music.buf, 900)
        for i in range(int(total / (seg / 2)) + 1):
            mm = mel[i % len(mel)]
            if mm:
                tt = np.arange(int(2.0 * SR)) / SR
                music.place(0.12 * np.sin(2 * np.pi * note(mm) * tt) * np.exp(-tt * 2.2), 0.6 + i * seg / 2)
    mvol = float(m.get("volume", 0.07))

    # --- suara latar (bawaan dipilih dari waktu, cuaca & lokasi)
    latar = d.get("latar", {})
    waktu, cuaca = latar.get("waktu", "malam"), latar.get("cuaca", "cerah")
    lokasi = latar.get("lokasi", latar.get("jenis", "jalan_kota"))
    default = (["jangkrik"] if waktu in ("malam", "senja") else ["burung"])
    default += {"desa_sawah": ["kodok"] if waktu == "malam" else [], "pasar": ["keramaian"],
                "dalam_rumah": []}.get(lokasi, ["kota"])
    if lokasi in ("modern_apartment", "city_street"):           # studio Style 01: no crickets/birds downtown
        default = ["kota"]
    if cuaca == "hujan":
        default = ["hujan"] + [x for x in default if x not in ("jangkrik", "burung")]
    for a in d.get("suara_latar", default):
        if a == "jangkrik":
            for f0, vol in ((4300, 1.0), (4700, 0.6), (3900, 0.4)):
                t = rng.uniform(0, 0.7)
                while t < total:
                    n = int(0.12 * SR); tt = np.arange(n) / SR
                    amb.place(0.010 * vol * np.sin(2 * np.pi * f0 * tt) * (0.5 + 0.5 * np.sin(2 * np.pi * 28 * tt)) * np.hanning(n), t)
                    t += rng.uniform(0.45, 0.9)
        elif a == "kota":
            amb.buf += lowpass(rng.standard_normal(amb.n), 120) * 0.06
        elif a == "hujan":
            amb.buf += lowpass(rng.standard_normal(amb.n), 3000) * 0.03 + lowpass(rng.standard_normal(amb.n), 400) * 0.06
        elif a == "burung":
            t = rng.uniform(0, 1)
            while t < total:
                f0 = rng.uniform(2500, 4200)
                for k in range(rng.integers(2, 5)):
                    n = int(0.09 * SR); tt = np.arange(n) / SR
                    sweep = f0 * (1 + 0.25 * np.sin(np.pi * tt / 0.09))
                    amb.place(0.012 * np.sin(2 * np.pi * np.cumsum(sweep) / SR) * np.hanning(n), t + k * 0.13)
                t += rng.uniform(0.8, 2.5)
        elif a == "kodok":
            t = rng.uniform(0, 1)
            while t < total:
                n = int(0.18 * SR); tt = np.arange(n) / SR
                croak = np.sign(np.sin(2 * np.pi * 180 * tt)) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 22 * tt)))
                amb.place(0.008 * lowpass(croak, 800) * np.hanning(n) * 4, t)
                t += rng.uniform(0.4, 1.4)
        elif a == "keramaian":
            amb.buf += lowpass(rng.standard_normal(amb.n), 700) * 0.05 * (1 + 0.5 * np.sin(np.arange(amb.n) / SR * 0.7))
        else:
            raise StoryError(f"suara_latar '{a}' tidak dikenal. Pilihan: jangkrik, kota, hujan, burung, kodok, keramaian")

    # --- efek suara: otomatis (dari kamera & aksi) + yang ditulis di story.yaml
    events = []
    if d.get("efek_otomatis", True):
        for s in plan["shots"]:
            t = (s["f0"] - 1) / plan["fps"]
            if s["kamera"] == "establishing":
                events.append(("whoosh_turun", t, 1.4, 1.0))
            elif s["kamera"] == "ending":
                events.append(("whoosh_naik", t, 2.0, 1.0))
        for a in d.get("aksi", []):
            if a.get("lakukan") in ("meniup", "whistle", "meniup_peluit") and a.get("suara", True):
                t0 = cue(a["dari"]); t1 = cue(a["sampai"]) if "sampai" in a else t0 + 1.5
                events.append(("peluit", t0 + 0.05, min(1.8, max(0.4, t1 - t0)), 1.0))
    for e in d.get("efek_suara", []):
        if e["jenis"] not in SFX:
            raise StoryError(f"efek_suara '{e['jenis']}' tidak dikenal. Pilihan: {', '.join(SFX)}")
        fn = SFX[e["jenis"]]
        dur = e.get("durasi")
        events.append((e["jenis"], cue(e["saat"]), dur, float(e.get("volume", 1.0))))
    for kind, t, dur, vol in events:
        clip = SFX[kind](dur) if dur else SFX[kind]()
        fx.place(clip, t, vol)

    mix = voice.buf + music.buf * mvol + amb.buf + fx.buf * 0.10
    fade = int(1.2 * SR); mix[-fade:] *= np.linspace(1, 0, fade)
    mix = mix / max(1e-6, np.abs(mix).max()) * 0.9
    with wave.open(str(story.path("audio", "mix.wav")), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype("<i2").tobytes())
    log(f"  audio: musik '{mood}', {len(events)} efek suara")
