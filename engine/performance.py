"""Sistem performa tokoh (Phase 4C). Murni Python, dipanggil plan.py setelah event & dialog diketahui.

Kanal yang DIPISAH (tidak lagi dikendalikan satu nama sprite ekspresi):
  emosi        dari events (neutral/smile/surprised/...; tetap kompatibel dengan story.yaml lama)
  mata         override bentuk mata: kedip otomatis di SEMUA emosi bermata terbuka; senyum bervariasi
               mata tertutup (happy) <-> terbuka (open) pada tahan panjang
  alis         micro-expression: alis naik singkat saat mendengar awal kalimat lawan bicara / kaget kecil
  kepala_miring sudut kepala (derajat): pembicara berganti per frasa, pendengar condong ke pembicara
  angguk       impuls anggukan (amplitudo px kanvas): pendengar di jeda frasa pembicara, pembicara di tekanan kata
  gestur       tangan BEBAS (tidak memegang/beraksi) saat bicara: dada | terbuka | angkat_kecil per frasa
Semua variasi ber-seed (reproducible). Keluaran: plan.characters[i]['perf']."""
import random

FPS = 30
OPEN_EYES = {"open", "wide"}
PHRASE_GAP = 0.22          # jeda antar kata (detik) yang dianggap batas frasa


def _variant_runs(events, end):
    """[(f0, f1, varian)] dari daftar event terurut"""
    out = []
    for (f, v), nxt in zip(events, events[1:] + [(end + 1, None)]):
        if nxt[0] > f:
            out.append((f, nxt[0], v))
    return out


# speaker gestures by the line's emotion (natural articulation, 2026-11): the same underlying pose is no longer used
# for every mood. One rnd.choice per phrase as before, so the other random channels keep their timing.
GESTURES = {"angry": ["kepal", "kepal", "terbuka"], "sad": ["dada", "dada", "angkat_kecil"],
            "smile": ["terbuka", "angkat_kecil", "terbuka"], "surprised": ["terbuka", "tanya", "tanya"],
            "sleepy": ["dada", "angkat_kecil", "dada"], "point": ["terbuka", "angkat_kecil", "dada"]}


def _gesture_set(open_variant):
    mood = str(open_variant or "talk").replace("talk", "")
    return GESTURES.get(mood, ["dada", "terbuka", "angkat_kecil"])


def _phrases(d):
    """kata dialog -> frasa [(f0, f1, [kata])], dipisah jeda > PHRASE_GAP"""
    ws = d["kata"]
    out, cur = [], []
    for i, (w, w0, w1) in enumerate(ws):
        if cur and (w0 - cur[-1][2]) / FPS > PHRASE_GAP:
            out.append(cur); cur = []
        cur.append((w, w0, w1))
    if cur:
        out.append(cur)
    return [(p[0][1], p[-1][2], [w for w, _, _ in p]) for p in out]


def build(chars, dialogue, variants, end, seed, busy_hands=None):
    """chars: [{name, events, rig, cat}]; variants: {nama_tokoh: {varian: {eyes, brows, mouth}}}
    busy_hands: {nama_tokoh: [(f0, f1, hs)]} rentang tangan sibuk (memegang/aksi) -> tidak digestur"""
    busy_hands = busy_hands or {}
    out = {}
    for ci, c in enumerate(chars):
        if not c.get("rig") or c.get("cat"):
            continue
        rnd = random.Random(seed * 7919 + ci * 104729 + sum(map(ord, c["name"])))
        V = variants.get(c["name"], {})
        runs = _variant_runs(sorted(c["events"]), end)
        mata, alis, tilt, angguk, gestur = [], [], [], [], []
        # --- mata: kedip di semua emosi bermata terbuka + variasi senyum
        for f0, f1, v in runs:
            if v in ("none", "back") or v not in V:
                continue
            eyes = V[v].get("eyes")
            if eyes in OPEN_EYES:
                f = f0 + rnd.randint(25, 75)
                while f + 4 < f1:
                    mata += [[f, "closed"], [f + 3, None]]
                    if rnd.random() < 0.15 and f + 9 < f1:                 # kedip ganda sesekali
                        mata += [[f + 6, "closed"], [f + 9, None]]
                    f += rnd.randint(60, 135)
            elif eyes == "happy" and f1 - f0 > 75:                         # senyum panjang: mata terbuka bergantian
                f = f0 + rnd.randint(35, 60)
                while f + 20 < f1:
                    dur = rnd.randint(28, 55)
                    g1 = min(f + dur, f1 - 1)
                    mata += [[f, "open"], [g1, None]]
                    b = f + rnd.randint(8, max(9, g1 - f - 6))                # kedip di tengah fase mata terbuka
                    if b + 3 < g1:
                        mata += [[b, "closed"], [b + 3, "open"]]
                    f = g1 + rnd.randint(40, 80)
        # --- dialog: pembicara (miring per frasa, angguk tekanan, gestur) & pendengar (alis, angguk, condong)
        for d in dialogue:
            phr = _phrases(d)
            if d["tokoh"] == c["name"]:
                for i, (p0, p1, words) in enumerate(phr):
                    tilt.append([p0, round(rnd.uniform(-5, 5), 1)])
                    if i > 0 or rnd.random() < 0.5:
                        angguk.append([p0 + 2, round(rnd.uniform(4, 8), 1)])
                    sides = [hs for hs in (-1, 1) if not any(a <= p0 and p1 <= b and h == hs for a, b, h in busy_hands.get(c["name"], []))]
                    if sides and p1 - p0 >= 18:
                        hs = rnd.choice(sides)
                        g = rnd.choice(_gesture_set(d.get("buka", "talk")))
                        gestur.append([p0, min(p1 + 6, end), hs, g])
                tilt.append([d["f1"] + 4, 0.0])
            else:
                alis += [[d["f0"] + 4, "raised"], [d["f0"] + 22, None]]
                tilt.append([d["f0"] + 6, round(rnd.choice([-1, 1]) * rnd.uniform(3, 6), 1)])
                for p0, p1, _ in phr[:-1]:
                    if rnd.random() < 0.7:
                        angguk.append([p1 + 3, round(rnd.uniform(3, 6), 1)])
                angguk.append([d["f1"] + 3, round(rnd.uniform(5, 8), 1)])
                tilt.append([d["f1"] + 12, 0.0])
        out[c["name"]] = {"mata": sorted(mata, key=lambda x: x[0]), "alis": sorted(alis, key=lambda x: x[0]),
                          "kepala_miring": sorted(tilt, key=lambda x: x[0]), "angguk": sorted(angguk, key=lambda x: x[0]),
                          "gestur": sorted(gestur, key=lambda x: x[0]), "seed": seed}
    return out


def override_at(track, f):
    """nilai override terakhir <= f pada track [[f, v|None], ...] (None = tanpa override)"""
    cur = None
    for ff, v in track:
        if ff <= f:
            cur = v
        else:
            break
    return cur


def nod_at(track, f, dur=9):
    """amplitudo anggukan (px kanvas) pada frame f: tiap impuls = lengkung turun-naik selama 'dur' frame"""
    import math
    a = 0.0
    for f0, amp in track:
        if f0 <= f < f0 + dur:
            a = max(a, amp * math.sin(math.pi * (f - f0) / dur))
    return a
