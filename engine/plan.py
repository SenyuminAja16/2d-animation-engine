"""Menerjemahkan story.yaml + timeline narasi -> build/plan.json (semua dalam frame & koordinat).
plan.json kemudian dibaca blender_build.py di dalam Blender."""
import json
import math
import random

from .chars import uses_rig, variant_names
from . import locations, performance, safe_area, schedule, seats
from .common import FPS, Cues, StoryError, frame, to_ms

STEP_OUT = (21, 24, 0.30)   # after an anchored sit: step starts f1+21 (after the 18-frame rise), lasts 24 frames, clears the seat by 0.30 m
# Stand-up (2026-11-29): the hips travel forward over the feet WHILE rising (a non-walking glide over the 18-frame rise),
# ending RISE_CLEAR m past the seat's front edge; before, the root stayed at the seat centre until the step-out
# (standing inside the chair footprint for ~13 frames, review f233-245).
RISE_FRAMES, RISE_CLEAR = 18, 0.14
from .locations import PROP_ANCHOR_Z, PROP_SIZE

# --------------------------------------------------------------- nama-nama yang boleh dipakai di story.yaml
DO = {"diam": "neutral", "netral": "neutral", "senyum": "smile", "sedih": "sad", "marah": "angry", "kaget": "surprised", "ngantuk": "sleepy",
      "menoleh": "look", "menunjuk": "point", "melambai": "wave", "meniup": "whistle", "meniup_peluit": "whistle",
      "bicara": "talk", "jalan": "walk", "sembunyi": "hide", "muncul": "show", "kedip": "blink",
      # khusus rig berlapis (bisa bersamaan dengan bicara/ekspresi)
      "duduk": "sit", "pegang": "hold", "memegang": "hold", "makan": "eat", "minum": "eat", "masak": "cook",
      "memasak": "cook", "mengaduk": "cook", "melirik": "glance",
      # interaksi benda (Phase 3): ambil dari jangkar, taruh ke jangkar, serahkan ke tokoh lain, lepas (jatuh)
      "ambil": "pick", "mengambil": "pick", "taruh": "put", "menaruh": "put", "letakkan": "put",
      "serahkan": "give", "memberikan": "give", "lepas": "release", "melepas": "release"}
RIG_ACTS = {"sit", "hold", "eat", "cook", "glance", "pick", "put", "give", "release"}
HOLDABLE = ["gelas", "teh", "kopi", "piring", "nasi_goreng", "sutil", "hp", "kantong", "mangkok", "helm", "bungkus", "sendok"]
TALK = {"normal": ("talk", "neutral"), "senyum": ("smiletalk", "smile"), "sedih": ("sadtalk", "sad"),
        "ngantuk": ("sleepytalk", "sleepy"),
        "marah": ("angrytalk", "angry"), "kaget": ("surprisedtalk", "surprised"),
        "menunjuk": ("pointtalk", "point"), "melambai": ("wavetalk", "wave")}
CAM = {"pembuka": "establishing", "penutup": "ending", "dekat": "closeup", "sedang": "medium", "penuh": "full",
       "lebar": "wide", "bawah": "low", "atas": "high", "detail": "insert", "lewat_bahu": "ots", "bebas": "custom",
       "sedang_dekat": "mcu", "sangat_dekat": "ecu", "ikuti": "tracking", "dolly": "dolly"}
# sisi tangan internal: +1 = arah Z x hadap = sisi KIRI tokoh (= sprite sisi +1 pada tampak depan tanpa cermin).
# (sebelum Phase 3 'kanan' dipetakan ke +1 sehingga semua aksi "tangan kanan" memakai tangan kiri tokoh)
HAND_SIDE = {"kanan": -1, "kiri": 1}
MOVE = {"maju": "push", "mundur": "pull", "geser_kiri": "pan_left", "geser_kanan": "pan_right", "naik": "rise",
        "diam": "static", "guncang": "shake", "crane_naik": "crane_up", "crane_turun": "crane_down"}
DEFAULT_MOVE = {"closeup": ["push"], "medium": ["push"], "full": ["push"], "wide": ["pan_right"], "low": ["rise"],
                "high": ["static"], "insert": ["push"], "ots": ["push"], "mcu": ["push"], "ecu": ["static"],
                "tracking": [], "dolly": []}
LOC = locations.get("jalan_kota")                               # diisi ulang di build_plan()
OTS_WARN = []


def ground_z(x):
    return LOC["lantai"](x)


# --------------------------------------------------------------- vektor kecil (tanpa numpy)
def add(a, b): return tuple(x + y for x, y in zip(a, b))
def sub(a, b): return tuple(x - y for x, y in zip(a, b))
def mul(a, k): return tuple(x * k for x in a)
def length(a): return math.sqrt(sum(x * x for x in a))
def lerp(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))


class Subject:
    """Sesuatu yang bisa dibidik kamera: tokoh atau properti."""
    def __init__(self, name, xy_fn, head_h, mid_h, size=1.0):
        self.name, self._xy, self.head_h, self.mid_h, self.size = name, xy_fn, head_h, mid_h, size
        self.facing = []                                            # [[frame, [x, y] | None]] (tokoh ber-rig)

    def facing_at(self, f):
        t = None
        for kf, v in self.facing:
            if kf <= f:
                t = v
        return t

    def xy(self, f):
        return self._xy(f)

    def ground(self, f):
        return ground_z(self.xy(f)[0])

    def head(self, f):
        x, y = self.xy(f); return (x, y, self.ground(f) + self.head_h)

    def mid(self, f):
        x, y = self.xy(f); return (x, y, self.ground(f) + self.mid_h)


class Char:
    def __init__(self, name, cdef):
        if "posisi" not in cdef:
            raise StoryError(f"Tokoh '{name}' belum punya 'posisi: [x, y]'")
        self.name, self.cdef = name, cdef
        self.kind = cdef.get("jenis", "manusia")
        self.cat = self.kind == "kucing"
        self.height = float(cdef.get("tinggi", 1.1 if self.cat else 1.75))
        self.base = tuple(cdef["posisi"][:2])
        self.valid = set(variant_names(cdef))
        self.rig = uses_rig(cdef)
        self.idle = "walkB" if self.cat else DO.get(cdef.get("diam", "neutral"), cdef.get("diam", "neutral"))
        self.walks, self.events, self.pops, self.shakes, self.rig_acts = [], [], [], [], []
        self.glides = []                                    # non-walking root moves (the stand-up rise)
        # arah badan (dunia): [(frame, target)]; target = nama tokoh/properti, [x, y], sudut (derajat), atau 'kamera'
        self.facing = [(1, cdef["hadap"])] if "hadap" in cdef else []

        self.frame_k = 1.0
        hh, mh = (0.33, 0.2) if self.cat else ((0.645, 0.41) if self.rig else (0.69, 0.45))   # rig: kaki menapak tanah
        prof = (cdef.get("rupa") or {}).get("proporsi")
        if self.rig and not self.cat and prof in ("slim", "slender", "balanced"):     # rig2d.PROFILES: the head sits higher
            from .rig2d import subject_heights, PROFILES
            hh, mh = subject_heights(prof)
            self.frame_k = PROFILES[prof]["head"]             # face shots: smaller head -> camera proportionally closer
        self.subject = Subject(name, self.pos, self.height * hh, self.height * mh)
        self.subject.frame_k = self.frame_k

    def pos(self, f):
        cur = self.base
        for f0, f1, a, b in sorted(self.walks + self.glides):
            if f < f0:
                return cur
            if f <= f1:
                return lerp(a, b, (f - f0) / max(1, f1 - f0))
            cur = b
        return cur

    def check(self, v):
        if v != "none" and v not in self.valid:
            raise StoryError(f"Tokoh '{self.name}' tidak punya varian '{v}'. Yang ada: {', '.join(sorted(self.valid))}")
        return v


def vibrate(f0, f1, a, b, step):
    return [(f, a if ((f - f0) // step) % 2 == 0 else b) for f in range(f0, f1, step)]


def build_plan(story, mode="full", seed=7):
    global LOC, COMPOSITION
    d = story.data
    COMPOSITION = d.get("komposisi_kamera", True)
    tl = story.timeline
    latar = d.get("latar", {})
    try:
        LOC = locations.get(locations.location_name(latar))
    except KeyError as e:
        raise StoryError(str(e))
    for key, allowed in (("waktu", locations.TIMES), ("cuaca", locations.WEATHERS)):
        if latar.get(key) and latar[key] not in allowed:
            raise StoryError(f"latar {key} '{latar[key]}' tidak dikenal. Pilihan: {', '.join(allowed)}")
    cue = Cues(tl)
    END = frame(tl["total"])
    rnd = random.Random(seed)

    # ---------------------------------------------------------- tokoh & aksi
    chars = {n: Char(n, c) for n, c in d.get("tokoh", {}).items()}
    dialogue = []                                               # Phase 4A: rentang bicara per tokoh (untuk validasi)
    acts = []
    for a in d.get("aksi", []):
        if a.get("tokoh") not in chars:
            raise StoryError(f"Aksi {a}: tokoh '{a.get('tokoh')}' tidak ada di bagian 'tokoh'")
        acts.append((cue(a.get("dari", 0)), a))
    acts.sort(key=lambda x: x[0])
    for ch in chars.values():
        ch.events.append((1, ch.idle))
    for t0, a in acts:
        ch = chars[a["tokoh"]]
        f0 = frame(t0)
        if "hadap" in a:
            ch.facing.append((f0, a["hadap"]))
        if a["lakukan"] in ("hadap", "menghadap"):
            continue
        do = DO.get(a["lakukan"], a["lakukan"])
        t1 = cue(a["sampai"]) if "sampai" in a else None
        f1 = frame(t1) if t1 is not None else None
        after = DO.get(a.get("lalu"), a.get("lalu"))
        if do in RIG_ACTS:
            if not ch.rig:
                raise StoryError(f"Aksi '{a['lakukan']}' butuh tokoh ber-rig (hapus 'rig: false' pada '{ch.name}')")
            side = HAND_SIDE.get(a.get("tangan", "kanan"))
            if side is None:
                raise StoryError(f"tangan '{a.get('tangan')}' tidak dikenal. Pilihan: kanan, kiri")
            benda = a.get("benda", {"minum": "gelas"}.get(a["lakukan"]))
            if benda and benda not in HOLDABLE:
                raise StoryError(f"benda '{benda}' tidak dikenal. Pilihan: {', '.join(HOLDABLE)}")
            ra = {"type": "look" if do == "glance" else do, "f0": f0, "f1": f1 or END + 1, "side": side, "tangan_eksplisit": "tangan" in a,
                  "dir": -1 if a.get("arah") == "kiri" else 1}
            if benda and do != "glance":
                ra["benda"] = benda
            if do in ("pick", "put", "give", "release") and not benda:
                raise StoryError(f"Aksi '{a['lakukan']}' butuh 'benda'")
            if do == "give":
                tgt = a.get("ke")
                if tgt not in chars:
                    raise StoryError(f"serahkan: 'ke' harus nama tokoh. Pilihan: {', '.join(chars)}")
                ra["side_ke"] = HAND_SIDE.get(a.get("tangan_ke", "kanan"), -1)
                ra["tangan_ke_eksplisit"] = "tangan_ke" in a
            for k_src, k_dst in (("kursi", "kursi"), ("warna_kursi", "warna_kursi"), ("tempat", "tempat"), ("ke", "ke")):
                if k_src in a:
                    ra[k_dst] = a[k_src]
            if do == "sit" and isinstance(a.get("kursi"), str) and a["kursi"] not in ("dingklik", "tidak"):
                # Phase 4B-B5: duduk di jangkar dudukan dunia ('<properti>.duduk[k]'); tokoh menyesuaikan diri ke kursi
                seat = seats.find(latar.get("properti", []), a["kursi"], ground_z)
                if seat is None:
                    names = [s["name"] for p in latar.get("properti", []) for s in seats.anchors_for(p)]
                    raise StoryError(f"kursi '{a['kursi']}' tidak ada. Jangkar dudukan: {', '.join(names) or '(tidak ada)'}")
                ra["kursi_jangkar"] = seat
                if ch.walks:
                    raise StoryError(f"'{ch.name}' berjalan lalu duduk di jangkar: belum didukung (letakkan 'posisi' di kursi)")
                ch.base = tuple(seat["pos"][:2])
                if not ch.facing and seat["maju"]:
                    ch.facing = [(1, [seat["pos"][0] + seat["maju"][0], seat["pos"][1] + seat["maju"][1]])]
                if f1 and seat["maju"] and f1 + STEP_OUT[0] + STEP_OUT[1] <= END:
                    # stand up = rise, then step forward out of the seat footprint along the seat's facing vector
                    # (bl_rig keeps the character presented in front of the seat until it is clear)
                    step_d = float(seat.get("lebar") or 0.2) + STEP_OUT[2]
                    a00 = tuple(seat["pos"][:2])
                    rise_d = min(step_d, float(seat.get("lebar") or 0.2) + RISE_CLEAR)   # 'lebar' = seat half-depth
                    a0 = (a00[0] + seat["maju"][0] * rise_d, a00[1] + seat["maju"][1] * rise_d)
                    ch.glides.append((f1, f1 + RISE_FRAMES, a00, a0))
                    ch.walks.append((f1 + STEP_OUT[0], f1 + STEP_OUT[0] + STEP_OUT[1], a0,
                                     (a00[0] + seat["maju"][0] * step_d, a00[1] + seat["maju"][1] * step_d)))
                    ch.walks.sort()
                    ra["langkah_keluar"] = [f1 + STEP_OUT[0], f1 + STEP_OUT[0] + STEP_OUT[1]]
                    e1 = next(w[3] for w in ch.walks if w[0] == f1 + STEP_OUT[0])
                    ch.facing.append((f1 + STEP_OUT[0] - 2, [e1[0] + seat["maju"][0], e1[1] + seat["maju"][1]]))
                    ch.facing.append((f1 + STEP_OUT[0] + STEP_OUT[1] + 4, "_sebelum_langkah"))   # turn back
            ch.rig_acts.append(ra)
            continue
        if do == "point" and ch.rig:
            # natural articulation (2026-11): pointing is an arm act aimed at a target ('ke': tokoh/properti/[x, y])
            # or a screen direction ('arah': kiri/kanan); the rig picks the arm on the target's side of the screen.
            # It composes with talk/emotion (no expression variant), so a character can point while speaking.
            ra = {"type": "point", "f0": f0, "f1": f1 or min(END + 1, f0 + 60), "dir": -1 if a.get("arah") == "kiri" else 1}
            if a.get("ke") is not None:
                ra["ke_nama"] = a["ke"]
            ch.rig_acts.append(ra)
            continue
        if do == "talk":
            mood = a.get("ekspresi", "normal")
            if mood not in TALK:
                raise StoryError(f"ekspresi bicara '{mood}' tidak dikenal. Pilihan: {', '.join(TALK)}")
            op, cl = TALK[mood]
            # Phase 4A: baris dialog ditentukan dari ID pada cue 'dari' (n4, n4:kata), BUKAN dengan mencari interval
            # float (bug Phase 3: 9.38 + 5.854 = 15.234000000000002 -> n4 terbaca sebagai n3, tanpa event mulut).
            line_id = cue.line_of(a.get("dari"))
            if line_id is None:
                ln = cue.line_at(t0)
                line_id = ln["id"] if ln else None
            if t1 is None:
                if line_id is None:
                    raise StoryError(f"Aksi bicara {a}: tidak ada baris narasi pada t={t0:.3f}s; beri 'sampai'")
                t1 = cue.line_end(line_id); f1 = frame(t1)
            if not t1 > t0:
                raise StoryError(f"Aksi bicara '{ch.name}' dari {a.get('dari')}: akhir dialog ({t1:.3f}s) tidak setelah "
                                 f"awal ({t0:.3f}s). Periksa 'dari'/'sampai'.")
            words = cue.words_between(t0, t1)
            if not words:
                raise StoryError(f"Aksi bicara '{ch.name}' dari {a.get('dari')} ({t0:.3f}-{t1:.3f}s): tidak ada kata diucapkan")
            ch.events.append((f0, ch.check(cl)))
            n_open = 0
            spans = []
            for w in words:
                w0 = frame(w["t0"]); w1 = max(frame(w["t1"]), w0 + 4)
                vib = vibrate(w0, w1, ch.check(op), cl, 4)
                n_open += sum(1 for _, v in vib if v == op)
                ch.events += vib + [(w1, cl)]
                spans.append([w["w"], w0, w1])
            ch.events.append((f1, ch.check(after or cl)))
            ch.pops.append(f0)
            dialogue.append({"tokoh": ch.name, "baris": line_id, "f0": f0, "f1": f1, "t0_ms": to_ms(t0), "t1_ms": to_ms(t1),
                             "buka": op, "tutup": cl, "lalu": after or cl, "kata": spans, "n_event_buka": n_open})
        elif do == "whistle":
            f1 = f1 or f0 + 45
            ch.events += vibrate(f0, f1, ch.check("whistle"), ch.check("whistle2"), 3)
            ch.events.append((f1, ch.check(after or ch.idle)))
            ch.pops.append(f0); ch.shakes.append((f0, f1))
        elif do == "walk":
            if "ke" not in a:
                raise StoryError(f"Aksi jalan untuk '{ch.name}' butuh 'ke: [x, y]'")
            f1 = f1 or END
            start = ch.pos(f0)
            ch.walks.append((f0, f1, start, tuple(a["ke"][:2])))
            ch.walks.sort()
            if ch.cat:
                cyc, step = ["walkA", "walkB"], 5
            else:
                back = a.get("arah", "depan") in ("belakang", "back")
                cyc, step = (["back_walk" + l for l in "ABCD"] if back else ["walk" + l for l in "ABCD"]), 6
            ch.events += [(f, ch.check(cyc[((f - f0) // step) % len(cyc)])) for f in range(f0, f1, step)]
            default_after = "walkB" if ch.cat else ("back" if a.get("arah") in ("belakang", "back") else ch.idle)
            ch.events.append((f1, ch.check(after or default_after)))
        elif do == "hide":
            ch.events.append((f0, "none"))
            if f1:
                ch.events.append((f1, ch.check(after or ch.idle)))
        elif do == "show":
            ch.events.append((f0, ch.check(after or ch.idle)))
        else:
            ch.events.append((f0, ch.check(do)))
            if f1:
                ch.events.append((f1, ch.check(after or ch.idle)))
            ch.pops.append(f0)

    prop_pos = {p.get("nama", p["jenis"]): tuple(p["posisi"][:2]) for p in latar.get("properti", [])}
    prop_kind = {p.get("nama", p["jenis"]): p["jenis"] for p in latar.get("properti", [])}

    def resolve_facing(ch):
        out = []
        for f, t in sorted(ch.facing, key=lambda k: k[0]):
            px, py = ch.pos(f)
            if t == "_sebelum_langkah":                             # after a step-out: the facing in effect before it
                out.append([f, out[-2][1] if len(out) >= 2 else None])
            elif t in (None, "kamera", "depan"):
                out.append([f, None])
            elif isinstance(t, (int, float)):                       # sudut: 0 = ke arah -Y (kamera bawaan)
                out.append([f, [px + math.sin(math.radians(t)), py - math.cos(math.radians(t))]])
            elif isinstance(t, (list, tuple)):
                out.append([f, [float(t[0]), float(t[1])]])
            elif t in chars:
                out.append([f, list(chars[t].pos(f))])
            elif t in prop_pos:
                out.append([f, list(prop_pos[t])])
            else:
                raise StoryError(f"hadap '{t}' untuk '{ch.name}' tidak dikenal (nama tokoh/properti, [x, y], sudut, atau 'kamera')")
        return out

    out_chars = []
    for ch in chars.values():
        ev = sorted(ch.events, key=lambda e: e[0])                # urutan stabil: aksi belakangan menang
        if "tampil" in ch.cdef:                                    # hanya terlihat di rentang waktu tertentu
            r0, r1 = (frame(cue(x)) for x in ch.cdef["tampil"])
            s0 = ch.idle
            for fe, v in ev:
                if fe <= r0:
                    s0 = v
            ev = [(1, "none"), (r0, s0)] + [(f, v) for f, v in ev if r0 < f < r1] + [(r1, "none")]
        # kedip otomatis: tokoh ber-rig -> kanal mata terpisah (performance.py, semua emosi); tanpa rig -> cara lama
        if "blink" in ch.valid and not ch.rig:
            extra = []
            for (fa, v), (fb, _) in zip(ev, ev[1:] + [(END + 1, None)]):
                if v == "neutral":
                    f = fa + rnd.randint(20, 85)
                    while f + 4 < fb:
                        extra += [(f, "blink"), (f + 4, "neutral")]
                        f += 85 + rnd.randint(-25, 25)
            ev = sorted(ev + extra, key=lambda e: e[0])
        final = {}
        for f, v in ev:
            final[max(1, f)] = v
        for ra in ch.rig_acts:                                      # point target -> world [x, y, z]
            t = ra.pop("ke_nama", None) if ra["type"] == "point" else None
            if t is None:
                continue
            if isinstance(t, (list, tuple)):
                x, y = float(t[0]), float(t[1]); z = float(t[2]) if len(t) > 2 else ground_z(x) + 1.0
            elif t in chars:
                x, y = chars[t].pos(ra["f0"]); z = ground_z(x) + chars[t].height * 0.8
            elif t in prop_pos:
                x, y = prop_pos[t]; z = ground_z(x) + locations.PROP_ANCHOR_Z.get(prop_kind.get(t), 0.9)
            else:
                raise StoryError(f"menunjuk 'ke' '{t}' untuk '{ch.name}' tidak dikenal (nama tokoh/properti atau [x, y])")
            ra["ke"] = [round(x, 3), round(y, 3), round(z, 3)]
        loc_keys = [(1, *ch.base)]
        for f0, f1, a, b in sorted(ch.walks + ch.glides):
            loc_keys += [(f0, *a), (f1, *b)]
        out_chars.append({"name": ch.name, "height": ch.height, "cat": ch.cat, "rig": ch.rig, "rig_acts": ch.rig_acts,
                          "variants": sorted({v for v in final.values() if v != "none"}),
                          "events": sorted(final.items()), "loc": [(f, x, y, ground_z(x)) for f, x, y in loc_keys],
                          "pops": ch.pops, "shakes": ch.shakes, "walking": [(f0, f1) for f0, f1, _, _ in ch.walks],
                          "glides": [(f0, f1) for f0, f1, _, _ in ch.glides],
                          "facing": resolve_facing(ch) if ch.rig else []})
        ch.subject.facing = out_chars[-1]["facing"]

    # ---------------------------------------------------------- properti (subjek kamera)
    subjects = {n: c.subject for n, c in chars.items()}
    for i, p in enumerate(latar.get("properti", [])):
        name = p.get("nama", p["jenis"] if p["jenis"] not in subjects else f"{p['jenis']}{i}")
        x, y = p["posisi"][:2]
        hz = PROP_ANCHOR_Z.get(p["jenis"], 0.8)
        side = -1 if x > 0 else 1                                  # muka gerobak menghadap jalan
        off = side * 0.4 if p["jenis"] == "gerobak" else 0.0
        subjects[name] = Subject(name, lambda f, x=x + off, y=y: (x, y), hz, hz * 0.6, PROP_SIZE.get(p["jenis"], 1.0))
        subjects[name].prop = True
        if p["jenis"] == "gerobak_makan":                          # titik wajan untuk shot detail
            rz = math.radians(p.get("arah", 0)) + (0 if side == -1 else math.pi)
            lx, ly = float(p.get("kompor_x", 0.12)), -0.5               # sama dengan kit.gerobak_makan (kompor di sisi penjual)
            wx, wy = x + lx * math.cos(rz) - ly * math.sin(rz), y + lx * math.sin(rz) + ly * math.cos(rz)
            hh = float(p.get("tinggi_meja", 0.45)) + 0.15
            subjects[name + ".wajan"] = Subject(name + ".wajan", lambda f, wx=wx, wy=wy: (wx, wy), hh, hh, 0.55)
        if p["jenis"] == "gerobak" and p.get("jam"):
            subjects[name + ".jam"] = Subject(name + ".jam", lambda f, x=x + side * 0.43, y=y + side * 0.35: (x, y), 0.47, 0.47)

    # ---------------------------------------------------------- kamera per shot
    shots = d.get("shot", [])
    if not shots:
        shots = [{"mulai": 0, "kamera": "establishing"}]
    starts = [cue(s.get("mulai", 0)) for s in shots]
    order = sorted(range(len(shots)), key=lambda i: starts[i])
    shots = [shots[i] for i in order]; starts = [starts[i] for i in order]
    starts[0] = 0.0
    cam_keys, zoom_keys, cam_shakes, shot_list, warnings = [], [], [], [], []
    poles = LOC["tiang"](latar)
    for k, s in enumerate(shots):
        f0 = frame(starts[k])
        f1 = (frame(starts[k + 1]) - 1) if k + 1 < len(shots) else END
        if f1 <= f0:
            raise StoryError(f"Shot ke-{k + 1} ({s.get('mulai')}) terlalu pendek / bertabrakan dengan shot berikutnya")
        typ = CAM.get(s.get("kamera", "medium"), s.get("kamera", "medium"))
        if typ not in set(CAM.values()):
            raise StoryError(f"kamera '{s.get('kamera')}' tidak dikenal. Pilihan: {', '.join(sorted(CAM))}")
        moves = s.get("gerak", DEFAULT_MOVE.get(typ, []))
        moves = [MOVE.get(m, m) for m in (moves if isinstance(moves, list) else [moves])]
        subj = subjects.get(s["subjek"]) if s.get("subjek") else None
        if s.get("subjek") and subj is None:
            raise StoryError(f"Shot ke-{k + 1}: subjek '{s['subjek']}' tidak ada. Pilihan: {', '.join(subjects)}")
        if typ not in ("establishing", "ending", "custom") and subj is None:
            raise StoryError(f"Shot ke-{k + 1}: kamera '{typ}' butuh 'subjek'")
        OTS_WARN.clear()
        keys = camera_shot(typ, moves, subj, subjects.get(s.get("ke_arah")) if s.get("ke_arah") else None, f0, f1, s)
        lens = s.get("lensa")
        if lens is not None:
            l0, l1 = (lens, lens) if not isinstance(lens, list) else lens
            keys[0][3], keys[-1][3] = l0, l1
        if s.get("fstop"):
            for kk in keys:
                kk[4] = s["fstop"]
        warnings += [f"Shot ke-{k + 1} ({s.get('mulai')}): {w}" for w in OTS_WARN]
        cam_keys += [[f, list(p), list(t), l, fs] for f, p, t, l, fs in keys]
        for f, p, t, l, fs in keys:
            for pole in poles:
                if blocks(p, t, pole):
                    warnings.append(f"Shot ke-{k + 1} ({s.get('mulai')}): tiang di {pole} menghalangi kamera. "
                                    f"Geser tokoh/subjek atau atur 'sudut'.")
                    break
        if "zoom" in moves:
            zoom_keys.append((f0 + 8, keys[-1][3]))
        if "shake" in moves:
            cam_shakes.append((f0, f1))
        shot_list.append({"n": k + 1, "f0": f0, "f1": f1, "kamera": typ, "subjek": s.get("subjek"), "mulai": s.get("mulai"),
                          "ke_arah": s.get("ke_arah"), **({"warna": s["warna"]} if s.get("warna") else {}),
                          # an object the shot is about (toward: <prop>) is framed with the subject by bl_camsolve
                          **({"ke_arah_titik": [*subjects[s["ke_arah"]].xy(f0), subjects[s["ke_arah"]].head_h]}
                             if getattr(subjects.get(s.get("ke_arah")), "prop", False) else {}),
                          **({"komposisi": s["komposisi"]} if s.get("komposisi") is not None else {}),
                          **({"latar_depan": s["latar_depan"]} if s.get("latar_depan") else {})})

    # Phase 4B-B6/4C: jadwal aksi sadar-potongan. Makan: siklus bervariasi (ber-seed) yang berakhir tepat sebelum fase
    # 'taruh sendok' (PLACE + RETRACT), dan fase itu seluruhnya terlihat di satu shot (tidak disembunyikan oleh cut).
    cuts = [s["f0"] for s in shot_list]
    sched_notes = []
    for c in out_chars:
        for i, a in enumerate(c["rig_acts"]):
            if a["type"] != "eat":
                continue
            f_end = min(a["f1"], END + 1)
            if a.get("benda") in ("piring", "nasi_goreng", "mangkok") and a["f1"] <= END:
                p0, p1, note = schedule.place_window(f_end, schedule.PLACE + schedule.RETRACT, cuts, END)
                a["taruh"] = [p0, p0 + schedule.PLACE, p1]           # turun, lepas, lengan kembali selesai
                sched_notes.append(f"{c['name']} taruh sendok f{p0}-{p1} ({note})")
                f_eat = p0
            else:
                f_eat = f_end
            # Phase 4.2: suapan/tegukan harus terlihat di shot yang membingkai pemakan (keterlihatan aksi)
            wins = [(s_["f0"], s_["f1"]) for s_ in shot_list
                    if c["name"] in (s_.get("subjek"), s_.get("ke_arah")) and s_["kamera"] in ("medium", "mcu", "closeup", "full")
                    and s_["f1"] > a["f0"] and s_["f0"] < f_eat]
            a["siklus"], nts = schedule.eat_cycles_visible(a["f0"], f_eat, seed * 1000 + i + sum(map(ord, c["name"])), wins)
            sched_notes += [f"{c['name']} {a.get('benda')}: {n_}" for n_ in nts]

    # Phase 4B: jangkauan lengan untuk ambil/taruh di koordinat dunia. Engine TIDAK memindahkan tokoh diam-diam;
    # di luar jangkauan -> peringatan (benda akan 'melompat' ke tangan; residual tercatat di interaksi.json).
    reach_warn = []
    for c in out_chars:
        for a in c["rig_acts"]:
            t = a.get("tempat")
            if a["type"] in ("pick", "put") and isinstance(t, str):   # Phase 4.2-D: jangkar bernama '<properti>.x'
                pr = next((q for q in latar.get("properti", []) or [] if q.get("nama") == t.split(".")[0]), None)
                if pr and "posisi" in pr:
                    t = (pr["posisi"][0], pr["posisi"][1], 0.0)   # pusat properti (perkiraan; residual tetap dicatat)
            if a["type"] in ("pick", "put") and isinstance(t, (list, tuple)) and len(t) == 3:
                loc = [l for l in c["loc"] if l[0] <= a["f0"]] or c["loc"][:1]
                d = ((t[0] - loc[-1][1]) ** 2 + (t[1] - loc[-1][2]) ** 2) ** 0.5
                lim = schedule.REACH * c["height"]
                if d > lim:
                    reach_warn.append(f"{c['name']} {a['type']} f{a['f0']}: tempat {d:.2f} m dari badan > jangkauan {lim:.2f} m")
    for w in reach_warn:
        print("  PERINGATAN jangkauan:", w)
    sched_notes += [f"PERINGATAN jangkauan: {w}" for w in reach_warn]

    # lewat bahu: pemilik bahu terlihat dari belakang selama shot itu
    by_name = {c["name"]: c for c in out_chars}
    for sh in shot_list:
        c = by_name.get(sh["subjek"]) if sh["kamera"] == "ots" else None
        if c is None or c["cat"] or "back" not in chars[c["name"]].valid:
            continue
        ev = c["events"]
        at_end = next((v for f, v in reversed(ev) if f <= sh["f1"] + 1), ev[0][1])
        hidden = next((v for f, v in reversed(ev) if f <= sh["f0"]), ev[0][1]) == "none"
        if hidden:
            continue
        c["events"] = [e for e in ev if not (sh["f0"] <= e[0] <= sh["f1"] + 1)] + [(sh["f0"], "back"), (sh["f1"] + 1, at_end)]
        c["events"].sort(key=lambda e: e[0])
        if "back" not in c["variants"]:
            c["variants"] = sorted(set(c["variants"]) | {"back"})

    # Phase 4C: kanal performa terpisah (mata, alis, kepala, angguk, gestur) per tokoh ber-rig
    from .rig2d import decode_variants
    from .chars import normalize
    variants = {c["name"]: decode_variants(normalize(chars[c["name"]].cdef.get("rupa", {}))) for c in out_chars if c["rig"]}
    busy = {}
    for c in out_chars:
        for a in c["rig_acts"]:                                  # sama dengan bl_rig._normalize_acts: pegang piring
            if a["type"] == "hold" and a.get("benda") in ("piring", "nasi_goreng", "mangkok"):   # setelah makan
                e = next((e for e in c["rig_acts"] if e["type"] == "eat" and e.get("benda") == a["benda"]
                          and abs(e["f1"] - a["f0"]) <= 2), None)
                if e:
                    a["side"] = -e["side"]
        for a in c["rig_acts"]:
            if a["type"] in ("hold", "pick", "put", "give", "release", "eat", "cook"):
                f1 = a.get("taruh", [0, a["f1"]])[1] if a["type"] == "eat" else a["f1"]
                sides = (-1, 1) if a["type"] in ("eat", "cook") else (a["side"],)
                for hs in sides:
                    busy.setdefault(c["name"], []).append((a["f0"], f1, hs))
                if a["type"] == "eat" and a.get("benda") in ("piring", "nasi_goreng", "mangkok"):
                    busy[c["name"]].append((a["f0"], END + 1, -a["side"]))       # tangan piring
    perf = performance.build(out_chars, dialogue, variants, END, seed, busy)
    for c in out_chars:
        if c["name"] in perf:
            c["perf"] = perf[c["name"]]

    # guncangan kamera otomatis saat tokoh meniup peluit lama
    for c in out_chars:
        cam_shakes += [(a, b) for a, b in c["shakes"] if b - a > 30]

    return {"fps": FPS, "end": END, "total": tl["total"], "mode": mode, "seed": seed,
            "latar": latar, "characters": out_chars, "camera": cam_keys, "zoom": zoom_keys,
            "cam_shakes": cam_shakes, "shots": shot_list, "dialogue": dialogue, "jadwal": sched_notes,
            "chars_dir": str(story.build / "chars"), "warnings": sorted(set(warnings)),
            # production flags read by blender_build (they were never propagated before 2026-11-28)
            **{k: story.data[k] for k in ("solver_kamera", "komposisi_kamera") if k in story.data},
            # mobile adaptive composition (2026-11-29): platform safe area for the camera director (story 'platform';
            # absent = legacy framing)
            **({"safe_area": safe_area.plan_safe(story.data["platform"])} if story.data.get("platform") else {})}


def blocks(p, t, pole, r=0.3):
    """apakah tiang (x, y) berada di antara kamera p dan target t (dilihat dari atas)?"""
    px, py = p[0], p[1]; dx, dy = t[0] - px, t[1] - py
    L2 = dx * dx + dy * dy
    if L2 < 1e-6:
        return False
    u = ((pole[0] - px) * dx + (pole[1] - py) * dy) / L2
    if not (0.05 < u < 0.9):
        return False
    cx, cy = px + u * dx, py + u * dy
    return math.hypot(pole[0] - cx, pole[1] - cy) < r


def view_dir(xy, angle=0.0, back=False, lateral=0.55):
    """arah dari subjek ke kamera: condong ke tengah jalan & ke belakang (y negatif)"""
    t = LOC["tepi"]
    s = 1 if xy[0] < -t else (-1 if xy[0] > t else 0.35)
    dx, dy = lateral * s, (1.0 if back else -1.0)
    a = math.radians(angle)
    dx, dy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
    n = math.hypot(dx, dy)
    return dx / n, dy / n


def clamp_cam(p):
    b = LOC["batas_x"]
    return (max(-b, min(b, p[0])), max(LOC["y_min"], p[1]), max(0.15, min(LOC["z_max"], p[2])))


def facing_dir(subj, f, extra=0.0, base_off=None):
    """arah subjek->kamera untuk tokoh yang menghadap sesuatu: di depan wajahnya, digeser base_off derajat ke sisi
    'penonton' (sisi tengah jalan / depan ruangan) sehingga semua shot tetap di satu sisi garis aksi (aturan 180 derajat)"""
    if base_off is None:                                    # 'balanced' composition: a clearer three-quarter view
        base_off = 34.0 if COMPOSITION == "balanced" else 24.0
    if subj is None or not getattr(subj, "facing", None):
        return None
    tgt = subj.facing_at(f)
    if tgt is None:
        return None
    x, y = subj.xy(f)
    vx, vy = tgt[0] - x, tgt[1] - y
    n = math.hypot(vx, vy)
    if n < 1e-3:
        return None
    vx, vy = vx / n, vy / n
    ref = (x, y - 5.0) if LOC["dalam"] else (0.0, y - 1.0)
    side = 1 if vx * (ref[1] - y) - vy * (ref[0] - x) >= 0 else -1
    a = math.radians(side * (base_off + extra))                  # 'sudut' positif = makin ke sisi penonton
    return vx * math.cos(a) - vy * math.sin(a), vx * math.sin(a) + vy * math.cos(a)


def two_shot(typ, moves, a, b, f0, f1, s):
    """dua subjek dalam satu bingkai: kamera tegak lurus garis a-b di sisi penonton (aturan 180 derajat),
    bidik titik tengah; keduanya terlihat seimbang (tidak ada kepala raksasa di latar depan)"""
    keys = []
    dist0 = {"full": 3.6, "medium": 2.8, "wide": 6.5, "ending": 3.2}[typ] * float(s.get("jarak", 1.0))
    for i, f in enumerate((f0, f1)):
        (ax, ay), (bx, by) = a.xy(f), b.xy(f)
        mx, my = (ax + bx) / 2, (ay + by) / 2
        vx, vy = bx - ax, by - ay; sep = math.hypot(vx, vy) or 1.0; vx, vy = vx / sep, vy / sep
        nx, ny = -vy, vx
        ref = (mx, my - 5.0) if LOC["dalam"] else (0.0, my - 1.0)
        if nx * (ref[0] - mx) + ny * (ref[1] - my) < 0:
            nx, ny = -nx, -ny
        # serong: kedua tokoh bertumpuk kedalaman (9:16); with an object (sign, stall) only slightly oblique, so the
        # object is not hidden behind the character
        ang = math.radians(float(s.get("sudut", 12 if getattr(b, "prop", False) else 40)))
        nx, ny = nx * math.cos(ang) - ny * math.sin(ang), nx * math.sin(ang) + ny * math.cos(ang)
        dist = max(dist0, sep * 1.8)
        hz = (a.head(f)[2] + b.head(f)[2]) / 2
        tz = hz - (0.25 if typ != "medium" else 0.12)
        lens = 32 if typ != "wide" else 24
        if typ == "ending" and i == 1:                       # penutup: tahan, lalu mundur & naik pelan
            fh = f0 + int((f1 - f0) * float(s.get("tahan", 0.6)))
            keys.append([fh, keys[0][1], keys[0][2], lens, 3.2])
            dist *= 2.4
            keys.append([f, clamp_cam((mx + nx * dist, my + ny * dist, hz + 2.2)), (mx, my, tz), 30, 4.0])
            break
        k = {"push": (1.1, 0.95), "pull": (0.95, 1.1)}.get(next((m for m in moves if m in ("push", "pull")), ""), (1.0, 0.97))[i]
        pos = (mx + nx * dist * k, my + ny * dist * k, hz + float(s.get("tinggi", 0)) - 0.05)
        keys.append([f, clamp_cam(pos), (mx, my, tz), lens, 2.8])
    return keys


def camera_shot(typ, moves, subj, other, f0, f1, s):
    """-> [[frame, pos, target, lens, fstop], [..akhir..]]"""
    if typ == "custom":
        pos, tgt = s["posisi_kamera"], s["target"]
        pos = pos if isinstance(pos[0], list) else [pos, pos]
        tgt = tgt if isinstance(tgt[0], list) else [tgt, tgt]
        return [[f0, tuple(pos[0]), tuple(tgt[0]), 35, 2.8], [f1, tuple(pos[1]), tuple(tgt[1]), 35, 2.8]]
    if typ == "establishing" and LOC["dalam"]:
        sx, sy = subj.xy(f1) if subj else (0.0, 2.0)
        t1 = subj.head(f1) if subj else (0, 2, 1.2)
        # visual overhaul: eye-level (not looking down on an empty floor), closer; a slow push toward the subject
        return [[f0, clamp_cam((-sx * 0.3, sy - 8.0, 1.75)), (0.0, sy + 3.0, 1.35), 24, 5.6],
                [f1, clamp_cam((sx * 0.5 + 0.6, sy - 4.8, 1.55)), t1, 28, 4.0]]
    if typ == "ending" and LOC["dalam"]:
        sx, sy = subj.xy(f0) if subj else (0.0, 2.0)
        t0 = subj.head(f0) if subj else (0, 2, 1.2)
        return [[f0, clamp_cam((sx + 0.8, sy - 3.2, 1.35)), t0, 40, 2.8],
                [f1, clamp_cam((0.0, sy - 9.5, 2.6)), (sx * 0.5, sy, 1.0), 24, 5.6]]
    if typ == "establishing" and COMPOSITION == "balanced" and subj is not None:
        # balanced (Style 01): eye level in front of the subject (walkers are met, not followed), the street around them
        # dominant; a slow push closes in. The legacy crane-down from above the street read as top-down.
        g, ang, k = subj.ground(f1), float(s.get("sudut", 0)), float(s.get("jarak", 1.0))
        keys = []
        for f, dist, z, lens, fs in ((f0, 7.0, 1.5, 26, 5.6), (f1, 5.2, 1.42, 28, 4.0)):
            (x, y) = subj.xy(f)
            d = facing_dir(subj, f, ang) or view_dir((x, y), ang)
            keys.append([f, clamp_cam((x + d[0] * dist * k, y + d[1] * dist * k, g + z)), add(subj.mid(f), (0, 0, 0.3)), lens, fs])
        return keys
    if typ == "establishing":                                   # dari atas jalan, turun & mendarat menatap subjek
        sx, sy = subj.xy(f1) if subj else (-4.9, 1.2)
        tgt = subj.mid(f1) if subj else (sx * 0.2, sy + 8.8, 1.6)
        d = view_dir((sx, sy), float(s.get("sudut", 0)))
        end = clamp_cam((sx + d[0] * 6.5, sy + d[1] * 6.5, (subj.ground(f1) if subj else 0) + 2.2))
        return [[f0, clamp_cam((sx * 0.25, sy - 11.0, 4.2)), (sx * 0.7, sy + 4.0, 1.6), 26, 5.6],
                [f1, end, tgt, 30, 4.0]]
    if other is not None and typ in ("ending", "full", "medium", "wide"):
        return two_shot(typ, moves, subj, other, f0, f1, s)
    if typ == "ending":
        sx, sy = subj.xy(f0) if subj else (0.0, 0.0)
        d = view_dir((sx, sy), float(s.get("sudut", 0)))
        g = subj.ground(f0) if subj else 0
        p0 = (sx + d[0] * 3.4, sy + d[1] * 3.4, g + 1.25)
        p1 = (sx + d[0] * 3.1, sy + d[1] * 3.1, g + 1.22)                        # tahan pada kedua tokoh, dorong pelan
        t0 = subj.mid(f0) if subj else (0, 10, 1.5)
        fh = f0 + int((f1 - f0) * float(s.get("tahan", 0.6)))
        p2 = clamp_cam((sx + d[0] * 9.0, sy + d[1] * 9.0 - 2.0, g + 4.0))      # lalu menjauh & naik (tidak sampai langit)
        return [[f0, clamp_cam(p0), t0, 38, 3.2], [fh, clamp_cam(p1), t0, 38, 3.2], [f1, p2, add(t0, (0, 1.0, 0.2)), 30, 4.0]]
    if typ == "ots":
        if other is None:
            raise StoryError("Kamera lewat_bahu (ots) butuh 'ke_arah: <tokoh/properti>'")
        # kamera di belakang bahu 'subjek', menatap 'ke_arah'; subjek tampil membelakangi kamera (lihat build_plan)
        ax, ay = subj.xy(f0); bx, by = other.xy(f0)
        vx, vy = bx - ax, by - ay; n = math.hypot(vx, vy) or 1.0; vx, vy = vx / n, vy / n
        side = float(s.get("bahu", 1))                            # 1 = bahu kanan (dari sudut kamera), -1 = kiri
        px, py = -vy * side, vx * side
        back = 1.9 * float(s.get("jarak", 1.0))
        hz = subj.head(f0)[2]
        lat = float(s.get("geser", 1.05))                         # makin besar: kepala depan makin ke tepi bingkai
        p0 = (ax - vx * back + px * lat, ay - vy * back + py * lat, hz + 0.18)
        p1 = (ax - vx * (back - 0.3) + px * lat, ay - vy * (back - 0.3) + py * lat, hz + 0.18) if "push" in moves else p0
        if length(sub(clamp_cam(p0), p0)) > 0.3:
            OTS_WARN.append(f"kamera lewat_bahu di belakang '{subj.name}' terjepit tembok/batas lokasi; "
                            f"coba 'bahu: {-int(side)}' atau tukar subjek & ke_arah")
        return [[f0, clamp_cam(p0), add(other.head(f0), (0, 0, -0.1)), 40, 2.2], [f1, clamp_cam(p1), add(other.head(f1), (0, 0, -0.1)), 40, 2.2]]

    # preset umum: jarak, tinggi kamera, titik bidik, lensa, f-stop
    def spec(f):
        g = subj.ground(f); hd = subj.head(f); md = subj.mid(f)
        return {"closeup": (1.75, hd[2] - 0.05, add(hd, (0, 0, -0.1)), 45, 1.6),   # kepala + dada, ada konteks
                "medium": (2.9, hd[2] - 0.05, hd, 40, 1.6),
                "full": (4.5, g + 1.3, md, 35, 2.0),
                "wide": (8.0, g + 0.6, add(md, (0, 0, 0.4)), 24, 3.2),
                "low": (2.2, g + 0.3, add(hd, (0, 0, 1.2)), 22, 2.8),
                "high": (5.5, g + 4.0, (md[0], md[1], g + 0.2), 30, 4.0),
                "insert": (1.3, hd[2] + 0.1, hd, 45, 2.0),
                "mcu": (2.0, hd[2] - 0.12, add(hd, (0, 0, -0.16)), 45, 1.6),        # kepala + dada
                "ecu": (0.95, hd[2], hd, 60, 1.4),                                  # wajah memenuhi layar
                "tracking": (3.4, hd[2] - 0.2, md, 35, 2.0),
                "dolly": (2.8, hd[2] - 0.1, add(hd, (0, 0, -0.1)), 40, 1.8)}[typ]

    angle = float(s.get("sudut", 0)); back = s.get("dari_belakang", False)
    fk = getattr(subj, "frame_k", 1.0)                          # head-size scale of the subject's proportion profile
    dist_k = fk if typ in ("closeup", "mcu", "ecu") else ((1 + fk) / 2 if typ in ("medium", "dolly") else 1.0)
    distk = {"push": (1.2, 0.92), "pull": (0.92, 1.2), "static": (1.03, 1.0)}
    dk = next((distk[m] for m in moves if m in distk), (1.0, 1.0))
    lat = (-0.6, 0.6) if "pan_right" in moves else ((0.6, -0.6) if "pan_left" in moves else (0, 0))
    dz = (0, 0.45) if "rise" in moves else (0, 0)
    if typ == "tracking":                                       # kamera mengikuti subjek yang bergerak
        keys = []
        frames = list(range(f0, f1, 12)) + [f1]
        for f in frames:
            dist, cz, tgt, lens, fs = spec(f)
            x, y = subj.xy(f)
            dx, dy = (not s.get("dari_belakang") and facing_dir(subj, f, float(s.get("sudut", 0)), 70)) or \
                view_dir((x, y), float(s.get("sudut", 0)), s.get("dari_belakang", False))
            dist *= float(s.get("jarak", 1.0))
            keys.append([f, clamp_cam((x + dx * dist, y + dy * dist, cz + float(s.get("tinggi", 0)))), tgt, lens, fs])
        return keys
    if typ == "dolly":                                          # kamera bergeser menyamping sejajar subjek
        lat = (-1.0, 1.0) if s.get("arah", "kanan") == "kanan" else (1.0, -1.0)
    keys = []
    for i, f in enumerate((f0, f1)):
        dist, cz, tgt, lens, fs = spec(f)
        dist *= float(s.get("jarak", 1.0)) * (subj.size if typ == "insert" else 1.0) * dist_k
        x, y = subj.xy(f)
        fd = None if (back or typ == "insert") else facing_dir(subj, f, angle)
        dx, dy = fd or view_dir((x, y), angle, back, 1.6 if typ == "insert" else 0.55)
        px, py = -dy, dx
        pos = (x + dx * dist * dk[i] + px * lat[i], y + dy * dist * dk[i] + py * lat[i], cz + dz[i] + float(s.get("tinggi", 0)))
        keys.append([f, clamp_cam(pos), tgt, lens, fs])
    if "crane_up" in moves:
        sx, sy = subj.xy(f1)
        keys[1][1], keys[1][2], keys[1][3] = (0.0, sy - 12.0, 7.5), (-1.0, sy + 19.0, 5.0), 30
    if "crane_down" in moves:
        sx, sy = subj.xy(f0)
        keys[0][1], keys[0][2] = (0.0, sy - 15.0, 9.0), (3.0, sy + 58.0, 16.0)
    return keys


COMPOSITION = True                     # story 'komposisi_kamera': True (classic bands) | 'balanced' | False


def run(story, mode="full", log=print):
    plan = build_plan(story, mode)
    story.path("plan.json").write_text(json.dumps(plan, indent=1))
    log(f"  {len(plan['shots'])} shot, {len(plan['characters'])} tokoh, {plan['end']} frame")
    for w in plan["warnings"]:
        log(f"  PERINGATAN: {w}")
    return plan
