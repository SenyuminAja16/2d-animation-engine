"""Sistem interaksi dunia (Phase 3). Dipanggil blender_build.py setelah semua rig dibangun & dianimasikan.

Lapisan yang dipisahkan per frame:
  akar (posisi)             c['loc'] -> objek akar
  orientasi badan (dunia)   F = arah hadap horizontal dari c['facing'], Lat = Z x F  (TIDAK ikut kamera)
  tampilan sprite           bidang 'cermin' (selalu menghadap kamera), tampak depan / 3/4 / belakang, cermin +-1
  kepala & arah mata        target dunia (lawan bicara, piring, wajan) diproyeksikan ke bidang sprite
  titik tangan              titik genggam benda di dunia -> IK dua ruas pada bidang tangan
  benda                     timeline keadaan: tangan(pemilik, sisi) | dunia | di_atas(benda lain) | bawa(antar pose)
  jangkar                   kit_anchors (wajan, meja, serah) untuk masak, taruh, serahkan

Sisi tangan 'hs' adalah sisi badan di dunia (+1 = sisi Lat). Lengan sprite yang dipakai = hs * cermin, sehingga
tangan yang sama tetap memegang benda yang sama walau tampak berganti (cermin) saat pindah kamera.

Phase 4B — tiga transform benda yang DIPISAH dan dicatat per frame:
  logis       pose ideal dari aksi + Grip Profile (engine/grip.py): titik genggam semantik (tepi piring, gagang, ...)
  fisik       logis digeser ke titik genggam tangan SEBENARNYA (hasil IK ke pergelangan). Sisa jarak = residual
              genggam (m & px), DICATAT (bukan disembunyikan). Sutil kaku: tidak diregang; sisa ujung dicatat.
  presentasi  skala seragam terhadap pusat kamera (gambar di layar identik) agar benda berada di lapisan kedalaman
              yang benar. Batas per profil (skala_min) -> di luar batas dicatat WARN.
Tangan genggam berlapis: lapisan belakang (telapak) di belakang benda, lapisan DEPAN (ibu jari / jari melingkar)
disajikan di depan titik benda terdekat ke kamera -> gagang terlihat di dalam kepalan, ibu jari di atas tepi piring.
Pergelangan berputar mengikuti sumbu benda di layar (batas grip.WRIST_LIMIT).
Tokoh duduk: badan disajikan di depan dudukan dunia (bl_rig.Rig._seat); Body memakai matriks LOGIS (tanpa
presentasi) untuk pose dunia dan matriks TERSAJI untuk proyeksi layar."""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

import bl_utils as B
import actions as ACT
import grip as G
import schedule as SCH

Z = Vector((0, 0, 1))
EAT_CYCLE = 48                  # satu suapan (frame)
MOUTH_OPEN = (17, 23)           # frame relatif siklus: mulut terbuka saat sendok tiba
CHEW = (23, 38)                 # mengunyah
SPOON_L, SUTIL_L = 0.115, 0.19  # jarak genggam -> ujung (m)
BLEND = 6                       # frame transisi lengan IK <-> pose biasa (bukan pada potongan kamera)
PLATES = ("piring", "nasi_goreng", "mangkok")
CUPS = ("gelas", "teh", "kopi")

# titik sampel benda (koordinat lokal) untuk batas lapisan, dan jarak minimum ke bidang badan (m)
SAMPLES = {"plate": [(0, 0, 0), (0.13, 0, 0), (-0.13, 0, 0), (0, 0.13, 0), (0, -0.13, 0)],
           "sendok": [(0, 0, 0), (0, 0, SPOON_L)], "sutil": [(0, 0, 0)],
           "_": [(0, 0, 0), (0.05, 0, 0), (-0.05, 0, 0), (0, 0.05, 0), (0, -0.05, 0)]}
FRONT_M, BACK_M = 0.035, 0.03
PLATE_FWD, PLATE_PY = 0.09, 885  # piring makan: 9 cm di depan perut, setinggi y kanvas 885 (dalam jangkauan lengan kartun)


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def eat_s(k):
    """0 = di piring, 1 = di mulut; k = frame relatif siklus"""
    if k < 10:
        return 0.0
    if k < 20:
        return smooth((k - 10) / 10)
    if k < 30:
        return 1.0
    if k < 40:
        return 1 - smooth((k - 30) / 10)
    return 0.0


def _samples(kind):
    return SAMPLES["plate" if kind in PLATES else kind if kind in SAMPLES else "_"]


def _fk(meta, side, ang, shoulder):
    """kebalikan bl_rig._ik: [sudut_bahu, tekuk_siku] (derajat) -> titik tangan di kanvas"""
    sx, sy = shoulder
    E, Hd = meta["elbow"], meta["hand"]
    e0 = (side * E[0], -E[1]); h0 = (side * Hd[0], -Hd[1])
    f0 = (h0[0] - e0[0], h0[1] - e0[1])
    L1, L2 = math.hypot(*e0), math.hypot(*f0)
    r1, r2 = -math.radians(ang[0]), -math.radians(ang[1])
    a1 = r1 + math.atan2(e0[1], e0[0])
    a2 = r2 + a1 + (math.atan2(f0[1], f0[0]) - math.atan2(e0[1], e0[0]))
    ex, ez = L1 * math.cos(a1), L1 * math.sin(a1)
    hx, hz = ex + L2 * math.cos(a2), ez + L2 * math.sin(a2)
    return (sx + hx, sy - hz)


def _track(axis_vec, up="Y"):
    return axis_vec.normalized().to_track_quat("Z", up).to_matrix().to_4x4()


def _yaw(F):
    return F.to_track_quat("Y", "Z").to_matrix().to_4x4()


def _lerp_m(Ma, Mb, t):
    la, ra, sa = Ma.decompose(); lb, rb, sb = Mb.decompose()
    return Matrix.LocRotScale(la.lerp(lb, t), ra.slerp(rb, t), sa.lerp(sb, t))


# ------------------------------------------------------------------ kerangka badan per frame
def _shoulder_key(r, b):
    """tabel bahu sesuai tampak: depan / 3/4 / profil (Phase 4.1-B)"""
    if b.view != "q":
        return "shoulder"
    return "shoulder_s" if (getattr(b, "profile", False) and "shoulder_s" in r.meta) else "shoulder_q"


def _shoulder_pt(r, b, side):
    """canvas shoulder of canvas arm 'side' for body b: the rig's own value (interpolated during a directional turn,
    bl_rig.shoulder_for) so world grips aim from the shoulder the rig actually keys"""
    if hasattr(r, "shoulder_at") and getattr(b, "f", None) is not None:
        return r.shoulder_at(b.f, side)
    return r.meta[_shoulder_key(r, b)][str(side)]


def _turn_yaw(b):
    """0 front .. 1 3/4 (intermediate directional drawings in between; profile counts as 1)"""
    return getattr(b, "yaw", 1.0 if b.view == "q" else 0.0)


class Body:
    def __init__(self, rig, f):
        r = rig
        self.r = r
        self.P = r.root.matrix_world.translation.copy()
        self.M = getattr(r, "waist", r.mirror).matrix_world.copy()   # tersaji: upper-body frame (arms ride the waist)
        self.Minv = self.M.inverted()
        self.C = r.cam.matrix_world.translation.copy()
        k = getattr(r, "pres_k", {}).get(f, 1.0)                   # presentasi duduk (bl_rig._seat)
        self.pres_k = k
        self.Ml = self.M if abs(k - 1) < 1e-6 else (Matrix.Translation(self.C) @ Matrix.Scale(1 / k, 4)
                                                     @ Matrix.Translation(-self.C) @ self.M)   # logis (dunia)
        tgt = r.facing_at(f)
        F = Vector((tgt[0] - self.P.x, tgt[1] - self.P.y, 0)) if tgt else Vector((self.C.x - self.P.x, self.C.y - self.P.y, 0))
        if F.length < 1e-4:
            F = Vector((self.C.x - self.P.x, self.C.y - self.P.y, 0))
        self.F = F.normalized()
        self.Lat = Z.cross(self.F)
        self.view, self.mirror = r.view_at(f)
        self.f = f
        self.yaw = r.yaw_at(f) if hasattr(r, "yaw_at") else (1.0 if self.view == "q" else 0.0)
        self.profile = r.profile_at(f) if hasattr(r, "profile_at") else False
        self.hidden = r.hidden_at(f)
        self.D = -(self.Minv @ self.C).y                          # jarak kamera ke bidang sprite

    def zc(self, py):
        """tinggi dunia dari y kanvas (ikut turun saat duduk)"""
        return (self.Ml @ Vector((0, 0, (self.r.H - py) * self.r.u))).z

    def tz(self, py):
        """world height of a CLASSIC torso canvas y (hold / carry heights are authored on the classic torso) mapped
        through the character's proportion profile, so a cup held 'at the belly' stays at the belly on every preset"""
        hy, lift, k = self.r.meta.get("torso_map", [1050, 0, 1.0])
        return self.zc(hy - lift + (py - hy) * k)

    def at(self, fwd, lat, py, dz=0.0):
        p = Vector((self.P.x, self.P.y, 0)) + self.F * fwd + self.Lat * lat
        p.z = self.tz(py) + dz
        return p

    def depth(self, p):
        return -(self.Minv @ p).y

    def to_canvas(self, p, plane_y):
        """proyeksi titik dunia sepanjang sinar kamera ke bidang lokal y=plane_y -> (px, py) kanvas"""
        Cl, Ql = self.Minv @ self.C, self.Minv @ p
        dy = Ql.y - Cl.y
        if abs(dy) < 1e-6:
            return None
        t = (plane_y - Cl.y) / dy
        if t <= 0:
            return None
        h = Cl + (Ql - Cl) * t
        return (h.x / self.r.u + self.r.W / 2, self.r.H - h.z / self.r.u)

    def from_canvas(self, c, plane_y):
        return self.M @ Vector(((c[0] - self.r.W / 2) * self.r.u, plane_y, (self.r.H - c[1]) * self.r.u))

    def block_shift(self, pts, anchor, margin=None):
        """Phase 4.1-A2 BLOCKING: geser (TANPA skala) sepanjang sinar kamera melalui 'anchor' hingga semua titik dunia
        'pts' berada >= margin di depan bidang sprite (tampak belakang: >= margin di belakangnya). Ukuran fisik benda
        tetap; benda benar-benar dipegang di depan badan. -> Vector geser (dunia)"""
        back = self.view == "back"
        margin = (BACK_M if back else FRONT_M) if margin is None else margin
        u = self.C - anchor
        if u.length < 1e-6:
            return Vector((0, 0, 0))
        u = u.normalized() * (-1 if back else 1)
        a = -(self.Minv.to_3x3() @ u).y                               # laju perubahan 'depth' per meter geser
        if abs(a) < 1e-4:
            return Vector((0, 0, 0))
        need = 0.0
        for q in pts:
            dq = self.depth(q)
            need = max(need, (margin - dq) / a if not back else (dq + margin) / -a)
        return u * max(0.0, need)

    def on_ray_at_depth(self, through, depth):
        Cl, Hl = self.Minv @ self.C, self.Minv @ through
        dy = Hl.y - Cl.y
        s = (-depth - Cl.y) / dy if abs(dy) > 1e-6 else 1.0
        return self.M @ (Cl + (Hl - Cl) * s)


# ------------------------------------------------------------------ benda
class Prop:
    def __init__(self, kind, name, obj):
        self.kind, self.name, self.obj = kind, name, obj
        self.segs = []                    # (f0, f1, mode, data)
        self.bbox = None
        self.body_pos = {}                # f -> posisi di ruang badan pemegang (sebelum presentasi)
        self.final = None                 # matriks dunia frame terakhir
        self.log = []

    def seg_at(self, f):
        for s in self.segs:
            if s[0] <= f < s[1]:
                return s
        return None


class Director:
    """Membangun timeline benda dari aksi semua tokoh, lalu memanggang (bake) per frame:
    IK lengan ke pergelangan, sudut tangan dari Grip Profile, transform benda logis -> fisik -> presentasi,
    lapisan jari depan, arah mata, anggukan kepala. Semua residual & fase dicatat di self.report."""

    def __init__(self, rigs, end, cuts=()):
        import bl_rig
        import kit_anchors
        self.rigs, self.end, self.cuts = rigs, end, set(cuts)
        self.anchors = kit_anchors
        self.props = []
        self.hand_tasks = []              # (rig, hs, f0, f1, 'reach'|'retract', prop)
        self.handovers = []               # Phase 4.1-A3: serah-terima (titik dicari saat bake)
        self.report = {"frames": 0, "props": {}, "ik_miss": [], "notes": [], "fase": [], "jadwal": []}
        by_name = {r.c["name"]: r for r in rigs}
        holding = {}                      # (nama tokoh, benda) -> sisi tangan yang sedang memegang
        cutl = sorted(self.cuts)

        def fit(f0, dur, what):
            nf, note = SCH.fit_phase(f0, dur, cutl, end)
            if nf != f0:
                self.report["jadwal"].append(f"{what}: {note}")
            return nf

        def phase(p, r, name, a, b):
            self.report["fase"].append({"benda": p.name, "tokoh": r.c["name"] if r else None, "fase": name, "f0": a, "f1": b})

        # semua aksi SEMUA tokoh diproses urut waktu (serah-terima antar tokoh: penerima bisa menaruh/minum sesudahnya)
        per, order_ = {}, []
        for ri, r in enumerate(rigs):
            r.director = self
            acts = sorted(r.c.get("rig_acts", []), key=lambda a: a["f0"])
            per[r] = (acts, set())
            order_ += [(a["f0"], ri, i) for i, a in enumerate(acts)]
        for _, ri, i in sorted(order_):
            r = rigs[ri]
            acts, used = per[r]
            a = acts[i]
            if i in used or a["type"] not in ("hold", "eat", "cook", "pick", "put", "give", "release"):
                continue
            b = a.get("benda")
            if not b:
                continue
            f0, f1, hs = a["f0"], min(a.get("f1", end + 1), end + 1), a["side"]
            auto = not a.get("tangan_eksplisit", True)
            if auto and a["type"] in ("put", "give", "release", "hold") and (r.c["name"], b) in holding:
                hs = a["side"] = holding[(r.c["name"], b)]          # tangan yang sedang memegang benda ini
            elif auto and a["type"] in ("pick", "hold") and a.get("tempat") and self._anchor(a["tempat"]):
                hs = a["side"] = self._side_to(r, f0, self._anchor(a["tempat"])["pos"], hs)   # tangan yang dekat benda
            if a["type"] in ("pick", "hold"):
                holding[(r.c["name"], b)] = hs
            if a["type"] == "cook":
                if not a.get("tangan_eksplisit"):               # tanpa 'tangan': aduk dengan tangan yang paling dekat ke wajan
                    hs = a["side"] = self._near_side(r, f0, "wajan", hs)
                p = self._new(r, b)
                p.segs += [(f0, f1, "hand", dict(rig=r, hs=hs, pose="cook")), (f1, end + 1, "world", {})]
                phase(p, r, "grip+aduk", f0, f1)
                continue
            if a["type"] == "eat" and b in PLATES:
                plate, spoon = self._new(r, b), self._new(r, "sendok")
                holding[(r.c["name"], b)] = -hs                  # Phase 4.2-D: tangan piring tercatat sibuk
                cyc = a.get("siklus") or [[f0, max(1, f1 - f0)]]
                tr = a.get("taruh")                              # [mulai turun, lepas, lengan kembali selesai]
                p0 = tr[0] if tr else f1
                plate.segs.append((f0, p0, "hand", dict(rig=r, hs=-hs, pose="plate_eat", cyc=cyc)))
                spoon.segs.append((f0, p0, "hand", dict(rig=r, hs=hs, pose="spoon_eat", cyc=cyc)))
                phase(spoon, r, "grip+suap", f0, p0)
                nxt = next((j for j, h in enumerate(acts) if h["type"] == "hold" and h.get("benda") == b
                            and abs(h["f0"] - f1) <= 2), None)
                h1 = f1
                if nxt is not None:                                  # makan selesai -> piring tetap dipegang
                    used.add(nxt)
                    h1 = min(acts[nxt].get("f1", end + 1), end + 1)
                if tr:
                    plate.segs.append((p0, h1, "hand", dict(rig=r, hs=-hs, pose="plate_hold")))
                    spoon.segs.append((p0, tr[1], "place", dict(rig=r, hs=hs, pose="spoon_eat", cyc=cyc, base=plate,
                                                                t0=p0, t1=tr[1], f_hold=p0 - 1)))
                    spoon.segs.append((tr[1], h1, "on", dict(base=plate)))
                    self.hand_tasks.append((r, hs, tr[1], tr[2], "retract", spoon))
                    phase(spoon, r, "place", p0, tr[1]); phase(spoon, r, "release", tr[1], tr[1] + 1)
                    phase(spoon, r, "retract", tr[1], tr[2])
                elif nxt is not None:
                    plate.segs.append((f1, h1, "hand", dict(rig=r, hs=-hs, pose="plate_hold")))
                    spoon.segs.append((f1, h1, "on", dict(base=plate)))
                    self.hand_tasks.append((r, hs, f1, f1 + 10, "retract", spoon))
                phase(plate, r, "grip+pegang", f0, h1)
                continue
            if a["type"] == "eat":                                    # minum / makan benda kecil
                p = self._find(b, f0)
                sg = p.seg_at(f0) if p is not None else None
                cyc = a.get("siklus") or [[f0, max(1, f1 - f0)]]
                if sg is not None and sg[3].get("rig") is r:            # benda yang SEDANG dipegang tokoh ini (mis. hasil serah-terima)
                    hs = a["side"] = sg[3]["hs"]
                    self._cut(p, f0)
                    p.segs += [(f0, f1, "hand", dict(rig=r, hs=hs, pose="drink", cyc=cyc)),
                               (f1, end + 1, "hand", dict(rig=r, hs=hs, pose="hold"))]
                    holding[(r.c["name"], b)] = hs
                else:
                    p = self._new(r, b)
                    p.segs.append((f0, f1, "hand", dict(rig=r, hs=hs, pose="drink", cyc=cyc)))
                phase(p, r, "grip+minum", f0, f1)
                continue
            if a["type"] in ("hold", "pick"):
                p = self._find(b, f0) or self._new(r, b)
                src = a.get("tempat")
                anchor = self._anchor(src) if src else None
                if a["type"] == "pick" or anchor:
                    A = self._anchor_m(anchor, b) if anchor else None
                    if A is None:
                        raise RuntimeError(f"ambil: jangkar '{src}' tidak ada")
                    f0 = fit(f0, 24, f"{r.c['name']} ambil {b}")
                    p.segs += [(1, f0, "world", dict(M=A)), (f0, f0 + 12, "world", dict(M=A))]
                    self.hand_tasks.append((r, hs, f0, f0 + 12, "reach", p))
                    p.segs += [(f0 + 12, f0 + 24, "carry", dict(rig=r, hs=hs, A=A, pose="hold", t0=f0 + 12, t1=f0 + 24)),
                               (f0 + 24, f1, "hand", dict(rig=r, hs=hs, pose="hold"))]
                    phase(p, r, "reach", f0, f0 + 12); phase(p, r, "grip", f0 + 12, f0 + 13)
                    phase(p, r, "lift", f0 + 12, f0 + 24); phase(p, r, "carry", f0 + 24, f1)
                else:
                    p.segs.append((f0, f1, "hand", dict(rig=r, hs=hs, pose="plate_hold" if b in PLATES else "hold")))
                    phase(p, r, "grip+pegang", f0, f1)
                continue
            if a["type"] == "put":
                p = self._find(b, f0)
                anchor = self._anchor(a.get("tempat"))
                if p is None or anchor is None:
                    raise RuntimeError(f"taruh: benda '{b}' tidak sedang dipegang atau tempat '{a.get('tempat')}' tidak ada")
                f0 = fit(f0, 22, f"{r.c['name']} taruh {b}")
                self._cut(p, f0)
                A = self._anchor_m(anchor, b)
                p.segs += [(f0, f0 + 12, "carry", dict(rig=r, hs=hs, A=A, pose="hold", t0=f0, t1=f0 + 12, rev=True)),
                           (f0 + 12, end + 1, "world", dict(M=A))]
                self.hand_tasks.append((r, hs, f0 + 12, f0 + 22, "retract", p))
                phase(p, r, "place", f0, f0 + 12); phase(p, r, "release", f0 + 12, f0 + 13); phase(p, r, "retract", f0 + 12, f0 + 22)
                continue
            if a["type"] == "give":
                p = self._find(b, f0)
                other = by_name.get(a.get("ke"))
                if p is None or other is None:
                    raise RuntimeError(f"serahkan: benda '{b}' tidak dipegang atau tokoh '{a.get('ke')}' tidak ada")
                f0 = fit(f0, 26, f"{r.c['name']} serahkan {b}")
                self._cut(p, f0)
                hs2 = a.get("side_ke", 1)
                if not a.get("tangan_ke_eksplisit", True):              # penerima: tangan yang menghadap pemberi
                    hs2 = self._side_to(other, f0, self._xy(r, f0), hs2)
                    # Phase 4.2-D: tangan penerima yang sedang memegang benda lain tidak dipakai (bukan 'tangan ketiga')
                    def _held(bb):
                        q = self._find(bb, f0)
                        sg = q.seg_at(f0) if q is not None else None
                        return sg is not None and sg[3].get("rig") is other
                    busy = {v for (nm, bb), v in holding.items() if nm == other.c["name"] and bb != b and _held(bb)}
                    if hs2 in busy and -hs2 not in busy:
                        hs2 = -hs2
                        a["_penerima_tangan_lain"] = True
                if auto:                                                  # pemberi: tangan yang menghadap penerima
                    hs_new = self._side_to(r, f0, self._xy(other, f0), hs)
                    if hs_new != hs and (r.c["name"], b) not in holding:
                        hs = a["side"] = hs_new
                    else:
                        # Phase 4.1: pada tampak 3/4 tokoh berbelok ke arah yang dihadapi; lengan yang menjangkau ke
                        # depan (ke penerima) = lengan sprite sisi +1. Benda di tangan lain -> PINDAH TANGAN dulu
                        # (10 frame), dicatat sebagai fase. Jangkauan sebenarnya diperiksa lagi saat bake (diagnosa).
                        # 2026-11-28: also in FRONT view when the object is in the hand away from the receiver (the
                        # far arm cannot reach across the body; measured: near hand 0 px residual, far hand 8-38 px)
                        vw, mr = self._view_at(r, f0 + 14)
                        far = (vw == "q" and hs * mr == -1) or (vw == "front" and hs_new != hs)
                        if far and (r.c["name"], b) in holding:
                            self._switch_hand(p, r, hs, -hs, f0)
                            hs = a["side"] = -hs
                            a["_pindah"] = True
                            holding[(r.c["name"], b)] = hs

                holding[(other.c["name"], b)] = hs2
                hk = len(self.handovers)
                self.handovers.append(dict(giver=r, receiver=other, hs_g=hs, hs_r=hs2, prop=p, fx=f0 + 14, f0=f0,
                                           pindah=bool(a.get("_pindah"))))
                p.segs += [(f0, f0 + 14, "carry", dict(rig=r, hs=hs, B=("serah", hk), pose="hold", t0=f0, t1=f0 + 14, rev=True)),
                           (f0 + 14, f0 + 26, "carry", dict(rig=other, hs=hs2, A=("serah", hk), pose="hold", t0=f0 + 14, t1=f0 + 26)),
                           (f0 + 26, end + 1, "hand", dict(rig=other, hs=hs2, pose="hold"))]
                self.hand_tasks += [(other, hs2, f0 + 4, f0 + 14, "reach", p), (r, hs, f0 + 14, f0 + 24, "retract", p)]
                phase(p, r, "carry(serah)", f0, f0 + 14); phase(p, other, "reach", f0 + 4, f0 + 14)
                phase(p, other, "grip(terima)", f0 + 14, f0 + 15); phase(p, r, "release", f0 + 14, f0 + 15)
                phase(p, r, "retract", f0 + 14, f0 + 24); phase(p, other, "carry", f0 + 14, f0 + 26)
                continue
            if a["type"] == "release":
                p = self._find(b, f0)
                if p is not None:
                    self._cut(p, f0)
                    p.segs += [(f0, f0 + 9, "fall", dict(t0=f0)), (f0 + 9, end + 1, "world", {})]
                    self.hand_tasks.append((r, hs, f0, f0 + 10, "retract", p))
                    phase(p, r, "release", f0, f0 + 1); phase(p, r, "retract", f0, f0 + 10)

    # ---------------------------------------------------------- pembantu timeline
    def _new(self, rig, kind):
        import bl_rig
        name = f"{kind}_{rig.c['name']}_{len(self.props)}"
        obj = bl_rig.held_prop(kind, None, (0, 0, 0))
        obj.name = f"benda_{name}"
        obj.rotation_mode = "QUATERNION"
        p = Prop(kind, name, obj)
        p.bbox = self._local_bbox(obj)
        p.prof = G.profile(kind)
        self.props.append(p)
        return p

    @staticmethod
    def _local_bbox(root):
        """8 sudut kotak batas seluruh benda (semua anak) di ruang lokal benda -> titik uji lapisan"""
        bpy.context.view_layer.update()
        inv = root.matrix_world.inverted()
        xs, ys, zs = [], [], []
        for ob in root.children_recursive:
            if ob.type != "MESH":
                continue
            for v in ob.bound_box:
                q = inv @ (ob.matrix_world @ Vector(v))
                xs.append(q.x); ys.append(q.y); zs.append(q.z)
        if not xs:
            return None
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        if abs((x1 - x0) - (y1 - y0)) < 0.15 * max(1e-6, x1 - x0) and (x1 - x0) > 0.05:
            # Phase 4.2-A2: benda BUNDAR (piring/mangkok/gelas): sampel lingkaran tepi, bukan sudut kotak — sudut bbox
            # berjarak r*sqrt(2) dan membuat blocking/presentasi mendorong benda ~5 cm lebih jauh dari perlu
            cx, cy, rr = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2
            ring = [(cx + rr * math.cos(t * math.pi / 8), cy + rr * math.sin(t * math.pi / 8)) for t in range(16)]
            return [(x, y, z) for x, y in ring for z in (min(zs), max(zs))]
        return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (min(zs), max(zs))]

    def _find(self, kind, f):
        for p in self.props:
            if p.kind == kind and any(s[0] <= f <= s[1] for s in p.segs):
                return p
        return None

    def _anchor(self, src):
        """nama jangkar (kit_anchors) atau koordinat dunia [x, y, z]"""
        if isinstance(src, (list, tuple)) and len(src) == 3:
            return {"pos": tuple(float(v) for v in src)}
        return self.anchors.get(src) if src else None

    @staticmethod
    def _cut(p, f):
        p.segs = [(a, min(b, f), m, d) for a, b, m, d in p.segs if a < f]

    @staticmethod
    def _anchor_m(anchor, kind):
        z = 0.02 if kind in PLATES else 0.0
        return Matrix.Translation(Vector(anchor["pos"]) + Vector((0, 0, z)))

    @staticmethod
    def _xy(r, f):
        k = [l for l in r.c["loc"] if l[0] <= f] or r.c["loc"][:1]
        return Vector(k[-1][1:3])

    def _near_side(self, r, f, kind, default):
        """sisi badan (+1 = Z x hadap) yang menghadap jangkar terdekat jenis 'kind' pada frame f"""
        P = self._xy(r, f)
        a = self.anchors.nearest(kind, (P.x, P.y))
        return default if a is None else self._side_to(r, f, a["pos"][:2], default)

    def _side_to(self, r, f, xy, default):
        """sisi badan (+1 = Z x hadap) yang menghadap titik dunia xy pada frame f"""
        P = self._xy(r, f)
        tgt = r.facing_at(f)
        C = r.cam.matrix_world.translation
        F = (Vector(tgt[:2]) if tgt else Vector((C.x, C.y))) - P
        if F.length < 1e-4:
            return default
        F.normalize()
        lat = Vector((-F.y, F.x))                                           # Z x F di bidang datar
        d = Vector(xy[:2]) - P
        if abs(d.dot(lat)) < 0.03:                                          # tepat di depan: pakai bawaan
            return default
        return 1 if d.dot(lat) > 0 else -1

    def grip_styles(self, rig, f):
        """{sisi badan hs: gaya genggam} yang sedang menggenggam benda pada frame f"""
        out = {}
        for p in self.props:
            s = p.seg_at(f)
            if s and s[2] in ("hand", "carry", "place") and s[3].get("rig") is rig:
                out[s[3]["hs"]] = p.prof["gaya"]
        return out

    def grip_hs(self, rig, f):
        return set(self.grip_styles(rig, f))

    def change_frames(self, rig):
        fr = set()
        for p in self.props:
            for a, b, m, d in p.segs:
                if d.get("rig") is rig:
                    fr |= {a, b}
        for r, hs, a, b, k, p in self.hand_tasks:
            if r is rig:
                fr |= {a, b}
        return fr

    # ---------------------------------------------------------- pose LOGIS benda di dunia
    def pose(self, p, body, hs, pose, f, d):
        """-> dict(M, g, tip, look, axis): matriks dunia logis, titik genggam semantik (dunia), ujung (sutil/sendok),
        target pandang, sumbu benda (dunia) untuk orientasi tangan (None = tangan mengikuti lengan bawah)"""
        kind = p.kind
        r = body.r
        prof = p.prof
        J = prof["jarak"]
        if pose == "hold" and kind in PLATES:
            pose = "plate_hold"
        if pose == "cook":
            wok = self.anchors.nearest("wajan", (body.P.x, body.P.y))
            if wok is None:
                g = body.at(0.15, hs * 0.15, 905)
                return dict(M=Matrix.Translation(g) @ _yaw(body.F), g=g, tip=None, look=None, axis=None)
            (wx, wy, wz), rr = wok["pos"], wok.get("r", 0.12)
            t = (f - 1) / 20.0 * math.tau                                      # mengaduk melingkar, 20 frame/putaran
            tip = Vector((wx + math.cos(t) * rr * 0.55, wy + math.sin(t) * rr * 0.45, wz + 0.01 + 0.012 * math.sin(t * 2)))
            tc = Vector((body.P.x - tip.x, body.P.y - tip.y, 0))
            tc = tc.normalized() if tc.length > 1e-4 else -body.F
            off = (tc * 0.07 + Z * 0.12).normalized() * SUTIL_L
            g = tip + off
            return dict(M=Matrix.Translation(g) @ _track(tip - g), g=g, tip=tip, look=Vector((wx, wy, wz)), axis=tip - g,
                        dof=("dir", tip, off.normalized(), SUTIL_L))
        if pose in ("plate_eat", "plate_hold"):
            # Phase 4B-B2: piring di depan badan & ke sisi tangan pemegang (tidak menempel jaket); genggam di TEPI piring
            # sisi tangan (ibu jari di atas tepi, jari di bawah) -> tangan terlihat di samping piring.
            rad = prof["dims"].get("r", 0.13)
            lift = 0.0
            if pose == "plate_eat":
                ph = SCH.cycle_at(f, d.get("cyc") or [])
                lift = 0.006 * eat_s(ph[0]) if ph else 0.0
            c = self._plate_c(body, hs, J, rad, lift)
            M = Matrix.Translation(c) @ _yaw(body.F)
            v = body.Lat * hs                                                   # tepi sisi tangan (desain)
            g = c + v * (rad - 0.012) + Z * 0.004
            return dict(M=M, g=g, tip=None, look=None, axis=(c - g), dof=("rim", c, rad - 0.012, v, 0.004))
        if pose == "spoon_eat":
            # Phase 4.2-A3: primitif makan (engine/actions.py): sendok -> angkat -> dekat_mulut -> kontak -> tarik ->
            # kembali -> istirahat. Cekung sendok (= 'tip') menuju ANCHOR MULUT kepala; arah gagang didatarkan SEBELUM
            # diangkat sehingga tangan tidak mendahului cekung ke wajah.
            ph = SCH.cycle_at(f, d.get("cyc") or [])
            st = ACT.eat(ph[0] if ph else 40.0)
            Pp = G.profile("piring")
            pc = self._plate_c(body, -hs, Pp["jarak"], Pp["dims"].get("r", 0.13), 0.0)   # piring di tangan lain (fisik)
            tip_p = pc + body.Lat * hs * 0.03 + Z * 0.028 + body.F * (0.03 * st["sendok"] - 0.01)
            mouth, mcv = self._mouth_anchor(body, f)
            mouth_a = mouth + body.F * 0.035 * st["maju"]                       # pendekatan terakhir lurus dari depan
            tip = tip_p.lerp(mouth_a, st["s"]) + body.F * 0.04 * math.sin(math.pi * st["s"])
            d_plate = (body.Lat * hs * 0.75 - body.F * 0.2 + Z * 0.6).normalized()     # gagang miring naik ke tangan
            d_mouth = (body.Lat * hs * 0.85 + body.F * 0.3 - Z * 0.18).normalized()    # gagang mendatar, di depan wajah
            dv = Vector(ACT.slerp_dir(tuple(d_plate), tuple(d_mouth), st["level"]))
            g = tip + dv * SPOON_L
            look = pc if st["lihat"] == "alas" else None
            return dict(M=Matrix.Translation(g) @ _track(tip - g), g=g, tip=tip, look=look, axis=tip - g,
                        dof=("dir", tip, dv, SPOON_L, 0.3), fase=st["fase"], mulut_cv=mcv)
        if pose == "drink":
            # Phase 4.2-A3: primitif minum — BIBIR gelas (bukan pusatnya) ke anchor mulut
            ph = SCH.cycle_at(f, d.get("cyc") or [])
            st = ACT.drink(ph[0] if ph else 44.0)
            rr = prof["dims"].get("r", 0.04)
            hh = prof["dims"].get("h", 0.12)
            mouth, mcv = self._mouth_anchor(body, f)
            rest = body.at(0.13, hs * 0.1, 880)
            lip_m = mouth + body.F * 0.04 * st["maju"]
            c_m = lip_m + body.F * rr * 0.9 - Z * hh * 0.42                   # pusat gelas: bibir gelas di mulut
            # lintasan melengkung ke DEPAN: tangan tidak melewati bahu (siku tidak terlipat penuh / ganti cabang)
            c = rest.lerp(c_m, st["s"]) + body.F * 0.07 * math.sin(math.pi * st["s"])
            c = self._block(body, p, c)
            g = c + body.Lat * hs * rr                                          # tangan di sisi gelas
            look = rest if st["lihat"] == "alas" else None
            return dict(M=Matrix.Translation(c) @ _yaw(body.F), g=g, tip=None, look=look, axis=c - g,
                        dof=("ring", c, rr, body.Lat * hs, 0.0), fase=st["fase"], mulut_cv=mcv)
        if prof["kelas"] == "cup" and body.view != "back":
            # natural carry (2026-11): the cup sits where a HANGING elbow brings the hand (upper arm down, forearm
            # forward-inward, slightly up), derived from this character's own arm lengths -> no raised "chicken
            # wing" elbow on long (slim / slender) arms; chibi gets the same anatomy at its own scale
            c = self._block(body, p, body.from_canvas(self._hang_hold(body, hs, prof["dims"].get("r", 0.04)), 0.0))
        else:
            c = self._block(body, p, body.at(J["fwd"], hs * J["lat"], J["py"]))     # pegang biasa sesuai profil
        if prof["kelas"] == "cup":
            rr = prof["dims"].get("r", 0.04)
            return dict(M=Matrix.Translation(c) @ _yaw(body.F), g=c + body.Lat * hs * rr, tip=None, look=None,
                        axis=-body.Lat * hs, dof=("ring", c, rr, body.Lat * hs, 0.0))
        return dict(M=Matrix.Translation(c) @ _yaw(body.F), g=c, tip=None, look=None, axis=None)

    @staticmethod
    def _hang_hold(body, hs, rr, lift_deg=25.0):
        """canvas centre of a cup carried with a hanging elbow: elbow under the shoulder (slightly out), forearm
        turned inward and lifted lift_deg, the hand on the cup's outer side"""
        r = body.r
        side = hs * body.mirror
        S = _shoulder_pt(r, body, side)
        E, Hd = r.meta["elbow"], r.meta["hand"]
        L1 = math.hypot(*E)
        L2 = 0.9 * math.hypot(Hd[0] - E[0], Hd[1] - E[1])
        ex, ey = S[0] + side * 0.12 * L1, S[1] + 0.99 * L1
        a = math.radians(lift_deg)
        hx, hy = ex - side * L2 * math.cos(a), ey - L2 * math.sin(a)
        return (hx - side * rr / r.u, hy)

    def _mouth_anchor(self, body, f):
        """Phase 4.2-A3: anchor semantik MULUT dari kepala yang sedang tampil: tampak (depan / 3/4 / profil, cermin),
        anggukan dialog (performance), posisi duduk (matriks tersaji). -> (titik dunia di DEPAN bidang wajah,
        (x, y) kanvas). Titik digeser sepanjang sinar kamera (posisi layar tetap) ke depan bidang tokoh."""
        import bl_rig
        import performance as PF
        r = body.r
        mp = r.meta.get("mouth", [500, 612])
        dx = r.meta.get("profile_mouth_px", 168) if (body.profile and body.view == "q") else r.meta.get("turn_px", 70) * _turn_yaw(body)
        nods = (r.c.get("perf") or {}).get("angguk", [])
        cv = (mp[0] + dx, mp[1] + PF.nod_at(nods, f))
        w = body.from_canvas(cv, bl_rig.DEPTH["mulut"])
        w = w + body.block_shift([w], w, FRONT_M + 0.01)
        return w, cv

    def _block(self, body, p, c):
        """blocking benda yang dipegang di depan bidang tokoh (skala tetap 1) dan bebas tabrakan dunia (Phase 4.2-A4);
        benda kaku berujung tidak lewat sini"""
        Y = _yaw(body.F)
        smp = p.bbox or _samples(p.kind)
        pts = [Matrix.Translation(c) @ Y @ Vector(v) for v in smp]
        c = c + body.block_shift(pts, c)
        c2, mv, nm = self._resolve(lambda cc: [Matrix.Translation(cc) @ Y @ Vector(v) for v in smp], c)
        if mv > 0:
            c2 = c2 + body.block_shift([Matrix.Translation(c2) @ Y @ Vector(v) for v in smp], c2)
            self.report.setdefault("blocking_tabrakan", {}).setdefault(nm, 0)
            self.report["blocking_tabrakan"][nm] += 1
        return c2

    def _plate_c(self, body, hs, J, rad, lift):
        """pusat piring yang dipegang tangan hs: posisi profil, lalu BLOCKING ke depan bidang tokoh (Phase 4.1-A2),
        lalu bebas tabrakan dunia (Phase 4.2-A4: mis. tidak masuk papan meja di samping tokoh)"""
        c = body.at(J["fwd"], hs * J["lat"], J["py"], lift)
        Y = _yaw(body.F)
        ring = [(rad * math.cos(t * math.pi / 8), rad * math.sin(t * math.pi / 8), z) for t in range(16) for z in (0.0, 0.03)]
        pts = [Matrix.Translation(c) @ Y @ Vector(v) for v in ring]
        c = c + body.block_shift(pts, c)
        c2, mv, nm = self._resolve(lambda cc: [Matrix.Translation(cc) @ Y @ Vector(v) for v in ring], c)
        if mv > 0:
            pts2 = [Matrix.Translation(c2) @ Y @ Vector(v) for v in ring]
            c2 = c2 + body.block_shift(pts2, c2)
            self.report.setdefault("blocking_tabrakan", {}).setdefault(nm, 0)
            self.report["blocking_tabrakan"][nm] += 1
        return c2

    def _spoon_rest(self, body, hs, plate_M):
        """pose sendok bersandar di piring (ruang dunia fisik piring): ujung di nasi, gagang di tepi sisi tangan"""
        c = plate_M.translation
        tip = c + body.Lat * hs * 0.025 + Z * 0.03
        g = tip + (body.Lat * hs * 0.85 - body.F * 0.25 + Z * 0.22).normalized() * SPOON_L
        return Matrix.Translation(g) @ _track(tip - g)

    def _flip_mode(self, p, r, side, f, reset):
        """Phase 4.2-A1: izin & histeresis varian supinasi untuk benda p (profil grip.rotasi_lengan)"""
        rot = p.prof.get("rotasi_lengan") or ["pronasi"]
        if "supinasi" not in rot:
            return False
        if "pronasi" not in rot:
            return "paksa"
        pv = None if reset else self._sup_prev.get((p.name, r.c["name"], side))
        if pv is None or pv[0] != f - 1:
            return True                                                  # awal kontak / potongan: pilih terbaik
        return "tetap_sup" if pv[1] else "tetap_pro"                     # di tengah shot: ganti hanya bila sangat perlu

    # ---------------------------------------------------------- tangan: IK ke pergelangan + sudut tangan
    @staticmethod
    def _grip_ik(r, b, side, cv, axis_c, style, S, hint, allow_flip=False, _th=None, tol=0.0):
        """IK lengan sehingga TITIK GENGGAM tangan berlapis jatuh tepat di cv (kanvas).
        Tangan = bagian kaku lengan bawah dengan tekuk pergelangan aw: IK dua ruas eksak ke 'tangan virtual'
        (pergelangan + offset genggam diputar aw), lalu aw diiterasi menuju sudut tangan yang diminta profil
        (dibatasi grip.WRIST_LIMIT). -> (sudut lengan, aw, sudut tangan total, titik genggam, residual px,
        terkunci batas, pergelangan, galat orientasi tangan (derajat))"""
        import bl_rig as _br
        Wr = r.meta["wrist"]
        goff = r.meta["grip_hand"][style]
        meta_w = dict(r.meta); meta_w["hand"] = Wr
        th = G.hand_angle(axis_c, style, side) if axis_c is not None else None
        if _th is not None:
            th = _th
        th_anat = th                                                 # Phase 4.2-A1: target genggam pronasi (desain)
        flip = False
        if th is not None and style == "power" and allow_flip:
            # varian SUPINASI (grip.rotasi_lengan): lapisan tangan dicerminkan pada sumbu lengan bawah -> ibu jari pindah
            # sisi, jadi target sudut tangan +180 KONSISTEN dengan gambar (ujung tetap di sisi ibu jari). allow_flip =
            # None/True: pilih otomatis; 'paksa'/'tolak': histeresis dari frame sebelumnya (tanpa ganti varian tiap frame)
            phi0 = sum(_br._ik(dict(r.meta, hand=Wr), side, cv, S, hint))
            gain = abs(G.wrap_deg(th - phi0)) - abs(G.wrap_deg(th + 180 - phi0))
            if (allow_flip == "paksa" or (allow_flip is True and gain > 0) or (allow_flip == "tetap_sup" and gain > -70)
                    or (allow_flip == "tetap_pro" and gain > 70)):
                th, flip = G.wrap_deg(th + 180), True

        def solve(aw):
            o = G.rot_canvas(goff, aw)                               # offset genggam pada pose istirahat
            mv = dict(r.meta); mv["hand"] = [Wr[0] + side * o[0], Wr[1] + o[1]]
            return _br._ik(mv, side, cv, S, hint), mv
        aw = 0.0
        a_ik, mv = solve(aw)
        clamped = False
        if th is not None:
            for _ in range(8):
                phi = a_ik[0] + a_ik[1]
                want = G.wrap_deg(th - phi)
                # Phase 4.2: tekuk SEMINIMAL mungkin selama galat orientasi <= toleransi profil (tol)
                want = math.copysign(max(0.0, abs(want) - tol), want)
                nw = max(-G.WRIST_LIMIT, min(G.WRIST_LIMIT, want))
                clamped = abs(want) > G.WRIST_LIMIT
                if abs(nw - aw) < 0.25:
                    break
                aw = aw + (nw - aw) * 0.7                                # redam: konvergen walau lengan ikut berputar
                a_ik, mv = solve(aw)
        theta = a_ik[0] + a_ik[1] + aw
        w = _fk(meta_w, side, a_ik, S)
        o = G.rot_canvas(goff, theta)
        gp = (w[0] + o[0], w[1] + o[1])
        ori_err = abs(G.wrap_deg(th - theta)) if th is not None else 0.0              # thd varian yang dipakai
        ori_anat = abs(G.wrap_deg(th_anat - theta)) if th_anat is not None else 0.0   # thd genggam anatomis dimaksud
        return a_ik, aw, theta, gp, math.hypot(gp[0] - cv[0], gp[1] - cv[1]), clamped, w, ori_err, flip, ori_anat

    # ---------------------------------------------------------- Phase 4.1-A1: derajat kebebasan genggam
    def _dof_eval(self, r, b, side, style, S, yh, fk, g, axis, allow_flip=False, tol=0.0):
        cv = b.to_canvas(g, yh)
        if cv is None:
            return None
        c2 = b.to_canvas(g + axis.normalized() * 0.05, yh) if axis.length > 1e-6 else None
        axis_c = (c2[0] - cv[0], c2[1] - cv[1]) if c2 else None
        return self._grip_ik(r, b, side, cv, axis_c, style, S, fk, allow_flip, tol=tol)

    @staticmethod
    def _dof_geom(dof, prm):
        """parameter -> (titik genggam g, matriks benda M atau None (tetap), sumbu benda dunia)"""
        kind = dof[0]
        if kind == "dir":
            tip, _, L = dof[1], dof[2], dof[3]
            az, el = prm[0], prm[1]
            d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
            o = tip + d * L                                             # titik asal objek (genggam desain)
            g = tip + d * L * (prm[2] if len(prm) > 2 else 1.0)          # genggam maju/mundur di gagang
            return g, Matrix.Translation(o) @ _track(tip - o), tip - g
        c, rr, _, dz = dof[1], dof[2], dof[3], dof[4]
        g = c + Vector((math.cos(prm), math.sin(prm), 0)) * rr + Z * dz
        if kind == "ring" and len(dof) > 5 and dof[5] == "tegak":       # Phase 4.2-A3: minum -> sumbu badan gelas
            return g, None, Z.copy()
        return g, None, c - g

    @staticmethod
    def _dof_dist(dof, a, b_):
        """jarak dua parameter (derajat)"""
        if dof[0] == "dir":
            da = Vector((math.cos(a[1]) * math.cos(a[0]), math.cos(a[1]) * math.sin(a[0]), math.sin(a[1])))
            db = Vector((math.cos(b_[1]) * math.cos(b_[0]), math.cos(b_[1]) * math.sin(b_[0]), math.sin(b_[1])))
            sl = abs((a[2] if len(a) > 2 else 1.0) - (b_[2] if len(b_) > 2 else 1.0)) * 100    # 1% geser = 1 derajat
            return math.degrees(da.angle(db, 0.0)) + sl
        return abs(G.wrap_deg(math.degrees(a - b_)))

    def _solve_dof(self, r, b, side, it, p, style, S, yh, fk, f, reset):
        """pilih parameter genggam bebas (arah gagang / sudut tepi / sudut badan) yang membuat sumbu tangan sesuai
        sumbu benda (toleransi profil) TANPA menekuk pergelangan melewati grip.WRIST_COMFORT. Desain pose (ujung di
        wajan/mulut, pusat piring/gelas) tidak berubah. Biaya: galat orientasi + tekuk berlebih + residual
        + perubahan dari frame sebelumnya + deviasi dari desain. Hasil dicatat (bukan disembunyikan)."""
        dof = it["dof"]
        if dof[0] == "dir":
            d0 = dof[2]
            p0 = (math.atan2(d0.y, d0.x), math.asin(max(-1.0, min(1.0, d0.z))))
            lo, hi = math.radians(10), math.radians(84)
            p0 = (p0[0], p0[1], 1.0)
            coarse = [(p0[0] + math.radians(da), max(lo, min(hi, p0[1] + math.radians(de))), sl)
                      for da in range(-120, 121, 20) for de in (-36, -18, 0, 18, 36) for sl in (0.75, 1.0, 1.25)]
            fine = lambda q: [(q[0] + math.radians(da), max(lo, min(hi, q[1] + math.radians(de))), q[2] * sl)
                              for da in (-8, 0, 8) for de in (-8, 0, 8) for sl in (0.92, 1.0, 1.08)]
        else:
            v = dof[3]
            p0 = math.atan2(v.y, v.x)
            span = 80 if dof[0] == "rim" else 90
            coarse = [p0 + math.radians(da) for da in range(-span, span + 1, 10)]
            fine = lambda q: [q + math.radians(da) for da in (-8, -6, -4, -2, 0, 2, 4, 6, 8)]
        key = (p.name, r.c["name"], side)
        prev = None if reset else self._dof_prev.get(key)
        if prev is not None and prev[0] != f - 1:
            prev = None
        tol = p.prof.get("toleransi_orientasi", 15)
        wdev = dof[4] if dof[0] == "dir" and len(dof) > 4 else 0.15
        flip_ok = self._flip_mode(p, r, side, f, reset)

        def cost(q):
            g, M, ax = self._dof_geom(dof, q)
            best_c = None
            for h in ((fk, None) if fk is not None else (None,)):        # cabang siku kontinu DAN cabang bawaan
                sol = self._dof_eval(r, b, side, style, S, yh, h, g, ax, flip_ok, 0.8 * tol)
                if sol is None:
                    continue
                c = cost_sol(q, sol)
                if best_c is None or c < best_c[0]:
                    best_c = (c, q, g, M, ax, sol)
            return best_c

        def cost_sol(q, sol):
            ori, aw, res = sol[7], sol[1], sol[4]
            c = (3.0 * max(0.0, ori - tol) + max(0.0, ori - 0.5 * tol) + 2.0 * max(0.0, abs(aw) - G.WRIST_COMFORT)
                 + 0.15 * abs(aw) + 1.5 * res + (3.0 if sol[8] else 0.0)
                 + wdev * self._dof_dist(dof, q, p0))
            if prev is not None:
                c += 0.6 * self._dof_dist(dof, q, prev[1]) + 0.5 * abs(aw - prev[2])
            if fk is not None:                                           # lengan kontinu (tanpa loncatan siku)
                c += 1.0 * (abs(G.wrap_deg(sol[0][0] - fk[0])) + abs(G.wrap_deg(sol[0][1] - fk[1])))
            # Phase 4.2: siku ANATOMIS — mengarah keluar/bawah, tidak menyilang ke dalam di atas bahu; tekuk siku
            # tidak melewati ~150° (lengan terlipat penuh)
            E = r.meta["elbow"]
            t_ = math.radians(-sol[0][0])
            ex = side * E[0] * math.cos(t_) - E[1] * math.sin(t_) * -1
            ez = side * E[0] * math.sin(t_) + (-E[1]) * math.cos(t_)
            c += 0.4 * max(0.0, -side * ex) + 0.3 * max(0.0, ez) + 2.0 * max(0.0, abs(G.wrap_deg(sol[0][1])) - 150)
            return c

        best = None
        for q in coarse + ([prev[1]] if prev is not None else []):
            e = cost(q)
            if e is not None and (best is None or e[0] < best[0]):
                best = e
        if best is None:
            return self._dof_eval(r, b, side, style, S, yh, fk, it["g"], it["axis"], flip_ok, 0.8 * tol) or \
                self._grip_ik(r, b, side, b.to_canvas(it["g"], yh), None, style, S, fk)
        for q in fine(best[1]):
            e = cost(q)
            if e is not None and e[0] < best[0]:
                best = e
        _, q, g, M, ax, sol = best
        self._dof_prev[key] = (f, q, sol[1])
        it["g"], it["axis"] = g, ax
        if M is not None:
            it["M"] = M
        it["dof_dev"] = round(self._dof_dist(dof, q, p0), 1)
        return sol

    # ---------------------------------------------------------- bake
    def bake(self):
        import bl_rig
        sc = B.scene()
        end = self.end
        R = self.rigs
        ang = {r: {-1: {}, 1: {}} for r in R}                         # sudut lengan per frame
        wrist = {r: {-1: {}, 1: {}} for r in R}                       # tekuk pergelangan per frame
        over = {r: {-1: {}, 1: {}} for r in R}                        # lapisan jari depan: (gaya, matriks lokal) | None
        sup_w = {r: {-1: {}, 1: {}} for r in R}                       # Phase 4.2-A1: tangan dicerminkan (supinasi)
        src = {r: {-1: {}, 1: {}} for r in R}                         # 'ik' | 'fk'
        depth_arm = {r: {-1: {}, 1: {}} for r in R}
        gaze = {r: {} for r in R}
        nod = {r: {} for r in R}
        hidden = {p: {} for p in self.props}
        mats = {p: {} for p in self.props}                            # TERSAJI (ditulis ke Blender)
        phys = {p: {} for p in self.props}                            # FISIK (dunia, sebelum presentasi)
        pk = {p: {} for p in self.props}                              # skala presentasi
        blend = {r: {-1: None, 1: None} for r in R}
        prev_view = {}
        self._dof_prev = {}
        self._sup_prev = {}
        self._ik_prev = {}
        self._held_prev = {}
        self._blend_w = {}
        self._solve_handovers()
        log = self.report.setdefault("per_frame", {})                 # benda -> [[f, residual_m, residual_px, k, ...]]
        order = sorted(self.props, key=lambda q: 1 if any(sg[2] in ("on", "place") for sg in q.segs) else 0)
        for f in range(1, end + 1):
            sc.frame_set(f)
            bodies = {r: Body(r, f) for r in R}
            cut = f in self.cuts
            # 1) pose LOGIS benda + kebutuhan tangan
            ideal, needs = {}, {r: {} for r in R}
            for p in order:                                               # alas (piring) sebelum benda di atasnya
                s = p.seg_at(f)
                if s is None:
                    ideal[p] = None; continue
                mode, d = s[2], s[3]
                if mode in ("hand", "carry", "place"):
                    rig = d["rig"]; b = bodies[rig]
                    P_ = self.pose(p, b, d["hs"], d["pose"], f, d)
                    M, g, tip, look, axis = P_["M"], P_["g"], P_["tip"], P_["look"], P_["axis"]
                    wgeser = 1.0
                    if mode == "carry":
                        t = smooth((f - d["t0"]) / max(1, d["t1"] - d["t0"]))
                        # blocking memudar ke 0 di ujung yang menyentuh dunia (meja): tanpa lompatan saat ambil/taruh
                        # (2026-11) ramps over the first/last 40 % of the move: the shift runs along the camera
                        # ray (screen position unchanged), so the prop clears the body plane soon after leaving the
                        # surface instead of passing behind the torso on its way to a central hold
                        if d.get("rev") and d.get("B") is None and isinstance(d.get("A"), Matrix):
                            wgeser = min(1.0, (1 - t) / 0.4)
                        elif not d.get("rev") and isinstance(d.get("A"), Matrix):
                            wgeser = min(1.0, t / 0.4)
                        A = d.get("A"); Bm = d.get("B")
                        if isinstance(A, tuple) and A[0] == "pegang":            # pindah tangan: dari pose tangan lain
                            A = self.pose(p, bodies[rig], A[1], "hold", f, d)["M"]
                        elif isinstance(A, tuple):
                            A = self.handovers[A[1]]["M"]
                        if isinstance(Bm, tuple):
                            Bm = self.handovers[Bm[1]]["M"]
                        if d.get("rev"):
                            M2 = Bm if Bm is not None else d["A"]
                            M = _lerp_m(M, M2, t)
                        else:
                            M = _lerp_m(A, M, t)
                        # Phase 4.2-A4: lintasan bawa dari/ke DUNIA (meja) melengkung naik: benda terangkat lepas dari
                        # permukaan dulu, tidak terseret menembus tepi meja
                        if wgeser != 1.0:
                            M = Matrix.Translation(Z * 0.05 * math.sin(math.pi * t)) @ M
                        if p.prof["kelas"] != "utensil":                          # dan bebas tabrakan di sepanjang bawa
                            smp = p.bbox or _samples(p.kind)
                            R3 = M.to_3x3().to_4x4()
                            c2, mv, _nm = self._resolve(lambda cc: [Matrix.Translation(cc) @ R3 @ Vector(v) for v in smp],
                                                        M.translation.copy())
                            if mv > 0:
                                # Phase 4.2-D: kontak dgn permukaan sah di UJUNG bawa dari/ke dunia (ambil/letak) ->
                                # dorongan memudar ke 0 di ujung segmen (sebelumnya lompatan 6-20 cm saat ambil/taruh)
                                wr = smooth(min(1.0, wgeser / 0.25))       # wgeser = 0 tepat di ujung yang menyentuh dunia
                                M = Matrix.Translation((c2 - M.translation) * wr) @ M
                        g = M.translation.copy(); tip = None; axis = None if p.prof["gaya"] != "pinch" else axis
                    if mode == "place" and ideal.get(d["base"]) and ideal[d["base"]].get("M") is not None:
                        # Phase 4.1: tangan mengikuti sendok yang turun ke piring (bukan pose suap)
                        t = smooth((f - d["t0"]) / max(1, d["t1"] - d["t0"]))
                        M = _lerp_m(M, self._spoon_rest(b, d["hs"], ideal[d["base"]]["M"]), t)
                        g = M.translation.copy()
                        axis = M.to_3x3() @ Vector((0, 0, 1))
                        tip = g + axis * SPOON_L
                        # arah gagang bebas saat mulai turun, makin terikat ke pose bersandar rancangan menjelang lepas
                        P_["dof"] = ("dir", tip, -axis.normalized(), SPOON_L, 0.15 + 6.0 * t * t)
                    ideal[p] = dict(M=M, g=g, tip=tip, look=look, rig=rig, hs=d["hs"], axis=axis, mode=mode, d=d,
                                    dof=P_.get("dof") if mode in ("hand", "place") else None, wgeser=wgeser,
                                    fase=P_.get("fase"), mulut_cv=P_.get("mulut_cv") if mode == "hand" else None)
                    needs[rig][d["hs"]] = ("prop", p)
                elif mode == "world":
                    if "M" in d:
                        ideal[p] = dict(M=d["M"], rig=None, mode=mode)
                    else:                                                 # dibiarkan di tempat terakhir (fisik)
                        ideal[p] = dict(M=p.final_phys, rig=None, mode=mode) if getattr(p, "final_phys", None) is not None else None
                elif mode == "on":
                    ideal[p] = dict(mode="on", base=d["base"], rig=None)
                elif mode == "fall":
                    M = p.final_phys.copy() if getattr(p, "final_phys", None) is not None else Matrix()
                    t = (f - d["t0"]) / 9.0
                    loc = M.translation.copy()
                    loc.z = max(0.15, loc.z - 9.8 * (t * 0.3) ** 2)
                    M.translation = loc
                    ideal[p] = dict(M=M, rig=None, mode=mode)
            for r, hs, a, b, kind, p in self.hand_tasks:
                if a <= f < b and hs not in needs[r]:
                    needs[r][hs] = (kind, p, a, b)
            # 2) lengan: IK pergelangan (genggam berprofil) / IK tangan (raih, kembali) / pose biasa
            hand_world, grip_res = {}, {}
            for r in R:
                b = bodies[r]
                for side in (-1, 1):
                    # an arm channel with no curve (character seen only from the back: back sprite, no arm keys --
                    # multi-angle az045 / az135 crashed here) holds its rest rotation
                    _ev = lambda o: (B.fc(o, "rotation_euler", 1).evaluate(f) if B.fc(o, "rotation_euler", 1) is not None  # noqa: E731
                                     else o.rotation_euler[1])
                    fk = (math.degrees(_ev(r.arms[side])), math.degrees(_ev(r.elbows[side])))
                    hs = side * b.mirror
                    need = needs[r].get(hs)
                    S = _shoulder_pt(r, b, side)
                    nm = "lengan_kiri" if side < 0 else "lengan_kanan"
                    yh = bl_rig.DEPTH[nm] - 0.0106
                    far = b.view == "q" and side == 1
                    wfc = B.fc(r.wrists[side], "rotation_euler", 1) if getattr(r, "wrists", None) else None
                    aw_fk = math.degrees(wfc.evaluate(f)) if wfc is not None else 0.0      # posed wrist (free hand)
                    target, mode, aw, ov = None, "fk", aw_fk, None
                    cur = fk
                    if need and not b.hidden and b.view != "back":
                        rest = b.from_canvas(_fk(r.meta, side, fk, S), yh)
                        it = ideal.get(need[1]) if need[0] == "prop" else None
                        if need[0] == "prop" and it and it.get("g") is not None:
                            p = need[1]
                            cv = b.to_canvas(it["g"], yh)
                            if cv is not None:
                                style = p.prof["gaya"]
                                reset = cut or prev_view.get(r) not in (None, (b.view, b.mirror))
                                hp = self._ik_prev.get((r, side))
                                hp = self._ik_prev.get((r, side))
                                hint = hp[1] if (hp is not None and hp[0] == f - 1 and not reset) else None   # cabang siku
                                if it.get("dof") is not None:
                                    sol = self._solve_dof(r, b, side, it, p, style, S, yh, hint, f, reset)
                                else:
                                    axis_c = None
                                    if it.get("axis") is not None and it["axis"].length > 1e-5:
                                        c2 = b.to_canvas(it["g"] + it["axis"].normalized() * 0.05, yh)
                                        axis_c = (c2[0] - cv[0], c2[1] - cv[1]) if c2 else None
                                    sol = self._grip_ik(r, b, side, cv, axis_c, style, S, hint,
                                                        self._flip_mode(p, r, side, f, reset),
                                                        tol=0.8 * p.prof.get("toleransi_orientasi", 15))
                                cur, aw, theta, gp, res_px, clamped, wpt, ori, flip_g, ori_anat = sol
                                if flip_g:
                                    p.flip_log = getattr(p, "flip_log", set()); p.flip_log.add(f)
                                p.anat_log = getattr(p, "anat_log", {})
                                p.anat_log[f] = round(ori_anat, 1)
                                p.sup_log = getattr(p, "sup_log", {})
                                p.sup_log[f] = bool(flip_g)
                                self._sup_prev[(p.name, r.c["name"], side)] = (f, bool(flip_g))
                                cv = b.to_canvas(it["g"], yh) or cv
                                mode = "ik"
                                hand_world[(r, hs)] = b.from_canvas(gp, yh)
                                grip_res[p] = (res_px, clamped, ori)
                                p.aw_log = getattr(p, "aw_log", {})
                                p.aw_log[f] = round(aw, 1)
                                p.ik_log = getattr(p, "ik_log", {})
                                p.ik_log[f] = (round(cur[0], 1), round(cur[1], 1), round(theta, 1), round(res_px, 1), it.get("dof_dev"))
                                ov = (style, theta, wpt, bool(flip_g))
                                if res_px > 6:
                                    self.report["ik_miss"].append((r.c["name"], f, side, round(res_px, 1), b.view, b.mirror,
                                                                   [round(v) for v in cv], S))
                        elif need[0] in ("reach", "retract"):
                            p = need[1]
                            pm = phys[p].get(f - 1) if phys[p].get(f - 1) is not None else (
                                ideal[p]["M"] if ideal.get(p) and ideal[p].get("M") is not None else None)
                            if pm is not None:
                                w_ = smooth((f - need[2]) / max(1, need[3] - need[2]))
                                w_ = w_ if need[0] == "reach" else 1 - w_
                                target = rest.lerp(pm.translation, w_)
                                cv = b.to_canvas(target, yh)
                                if cv is not None:
                                    cur = bl_rig._ik(r.meta, side, cv, S); mode = "ik"
                    # transisi halus IK <-> pose biasa (kecuali pada potongan kamera); Phase 4.1: juga saat IK berganti
                    # cabang siku (sudut lengan meloncat > 50°/frame) -> dibaurkan, residual selama baur tetap dicatat
                    prev_mode = src[r][side].get(f - 1)
                    flip = prev_view.get(r) not in (None, (b.view, b.mirror))
                    pa = ang[r][side].get(f - 1)
                    held = need[1] if (need and need[0] == "prop") else None
                    same = held is not None and self._held_prev.get((r, side)) == (f - 1, held)
                    self._held_prev[(r, side)] = (f, held)
                    jumpy = (same and mode == "ik" and prev_mode == "ik" and pa is not None and blend[r][side] is None and
                             max(abs(G.wrap_deg(cur[0] - pa[0])), abs(G.wrap_deg(cur[1] - pa[1]))) > 90)
                    if prev_mode is not None and (prev_mode != mode or jumpy) and not cut and not flip:
                        blend[r][side] = (f, ang[r][side][f - 1])
                        self._blend_w[(r, side)] = wrist[r][side].get(f - 1)
                        if jumpy:
                            self.report.setdefault("baur_cabang_siku", []).append((r.c["name"], f, side))
                    if blend[r][side] is not None:
                        f_b, a_b = blend[r][side]
                        w_ = smooth((f - f_b + 1) / (BLEND + 1))
                        if w_ >= 1 or cut or flip:
                            blend[r][side] = None
                        else:
                            cur = (a_b[0] + G.wrap_deg(cur[0] - a_b[0]) * w_, a_b[1] + G.wrap_deg(cur[1] - a_b[1]) * w_)
                            wb = self._blend_w.get((r, side))
                            if ov is None and wb is not None:                 # free hand: wrist eases too
                                aw = wb + (aw - wb) * w_
                            if ov is not None:                            # selama transisi: titik genggam ikut lengan
                                meta_w = dict(r.meta); meta_w["hand"] = r.meta["wrist"]
                                wpt = _fk(meta_w, side, cur, S)
                                theta = cur[0] + cur[1] + aw
                                o = G.rot_canvas(r.meta["grip_hand"][ov[0]], theta)
                                gp = (wpt[0] + o[0], wpt[1] + o[1])
                                hand_world[(r, hs)] = b.from_canvas(gp, yh)
                                ov = (ov[0], theta, wpt, ov[3])
                    ang[r][side][f] = tuple(cur)
                    if mode == "ik":
                        self._ik_prev[(r, side)] = (f, tuple(cur))
                    wrist[r][side][f] = aw
                    src[r][side][f] = mode
                    acting = mode == "ik" or (need is not None and need[0] == "prop")
                    depth_arm[r][side][f] = (far, acting)
                    over[r][side][f] = (ov, yh) if ov else None
                    if (r, hs) not in hand_world:
                        hand_world[(r, hs)] = b.from_canvas(_fk(r.meta, side, cur, S), yh)
            for r in R:
                prev_view[r] = (bodies[r].view, bodies[r].mirror)
            # 3) benda: FISIK (tempel ke titik genggam tangan sebenarnya; residual dicatat), lalu PRESENTASI
            for p in order:
                it = ideal.get(p)
                if it is None:
                    hidden[p][f] = True; continue
                if it["mode"] == "on":
                    base = it["base"]
                    if f not in phys[base]:
                        hidden[p][f] = True; continue
                    if getattr(p, "rel", None) is None:
                        bm = phys[base].get(f - 1, phys[base][f])
                        p.rel = bm.inverted() @ (p.final_phys if getattr(p, "final_phys", None) is not None else bm)
                    Mph = phys[base][f] @ p.rel
                    hidden[p][f] = hidden[base][f]
                    k = pk[base].get(f, 1.0)
                    phys[p][f] = Mph; p.final_phys = Mph
                    M = self._present(bodies.get(getattr(base, "holder", None)), Mph, p, k_cap=k) if getattr(base, "holder", None) in bodies else Mph
                    mats[p][f] = M; pk[p][f] = k
                    log.setdefault(p.name, []).append([f, 0.0, 0.0, round(k, 4), "on", 0.0])
                    continue
                M, rig = it["M"], it["rig"]
                if M is None:
                    hidden[p][f] = True; continue
                p.rel = None
                if rig is None:                                              # di dunia
                    hidden[p][f] = False; mats[p][f] = M.copy(); phys[p][f] = M.copy(); p.final_phys = M.copy(); pk[p][f] = 1.0
                    p.holder = None
                    continue
                b = bodies[rig]
                p.holder = rig
                if b.hidden:
                    hidden[p][f] = True; continue
                hidden[p][f] = False
                hs, g, tip = it["hs"], it["g"], it.get("tip")
                res_m, res_px, tip_err, ori_err = 0.0, 0.0, None, 0.0
                Mph = M
                if b.view != "back" and (rig, hs) in hand_world and g is not None:
                    gh = b.on_ray_at_depth(hand_world[(rig, hs)], b.depth(g))
                    delta = gh - g
                    res_m = delta.length
                    gr = grip_res.get(p, (0.0, False, 0.0))
                    res_px, ori_err = gr[0], gr[2]
                    if p.kind == "sutil" and tip is not None:              # kaku: ujung diarahkan ke target, TIDAK diregang
                        o2 = M.translation + delta
                        Mph = Matrix.Translation(o2) @ _track(tip - o2)
                        tip_err = ((o2 + (tip - o2).normalized() * SUTIL_L) - tip).length
                    else:
                        Mph = Matrix.Translation(delta) @ M
                # mode 'place': pose turun ke piring sudah dihitung di langkah 1 (tangan mengikuti sendok)
                phys[p][f] = Mph; p.final_phys = Mph
                Fm = Matrix((b.F, b.Lat, Z)).transposed()
                p.body_pos[f] = [round(v, 4) for v in Fm.inverted() @ (Mph.translation - Vector((b.P.x, b.P.y, b.P.z)))]
                k_cap = None
                if it["mode"] == "place" and f in pk[it["d"]["base"]]:
                    k_cap = pk[it["d"]["base"]][f]
                gph = (Mph @ (M.inverted() @ g)) if g is not None else None
                Mp, k = self._present(b, Mph, p, k_cap=k_cap, ret_k=True, anchor=gph, w=it.get("wgeser", 1.0), f=f)
                mats[p][f] = Mp; pk[p][f] = k
                if it.get("mulut_cv") is not None and b.view != "back":           # Phase 4.2-A3: kontak alat <-> mulut
                    import bl_rig as _brm
                    yf = _brm.DEPTH["mulut"]
                    if p.kind in PLATES:
                        pass
                    elif p.prof["kelas"] == "cup":
                        dm = p.prof["dims"]
                        lip = Mp @ Vector((0, -dm.get("r", 0.04) * 0.9, dm.get("h", 0.12) * 0.42))
                        tc, ref = b.to_canvas(lip, yf), 2 * dm.get("r", 0.04)
                    else:
                        tc, ref = b.to_canvas(Mp @ Vector((0, 0, SPOON_L)), yf), 0.044   # pusat cekung, lebar cekung
                    if p.kind not in PLATES and tc is not None:
                        dpx = math.hypot(tc[0] - it["mulut_cv"][0], tc[1] - it["mulut_cv"][1])
                        p.mouth_log = getattr(p, "mouth_log", {})
                        p.mouth_log[f] = (it.get("fase"), round(dpx, 1), round(ref / rig.u, 1))
                log.setdefault(p.name, []).append([f, round(res_m, 4), round(res_px, 1), round(k, 4), it["mode"],
                                                   round(ori_err, 1)] + ([round(tip_err, 4)] if tip_err is not None else []))
            # 3b) lapisan jari depan: di depan titik benda terdekat ke kamera (skala thd kamera -> layar identik)
            for r in R:
                b = bodies[r]
                for side in (-1, 1):
                    o = over[r][side].get(f)
                    if not o:
                        continue
                    (style, theta, wpt, sup), yh = o
                    hs = side * b.mirror
                    p = next((q for q in self.props if ideal.get(q) and ideal[q].get("rig") is r and ideal[q].get("hs") == hs), None)
                    dmax = None
                    if p is not None and f in mats[p]:
                        pts = [b.Minv @ (mats[p][f] @ Vector(v)) for v in (p.bbox or _samples(p.kind))]
                        dmax = max(-q.y for q in pts)
                    Cl = b.Minv @ b.C
                    wl = Vector(((wpt[0] - r.W / 2) * r.u, yh, (r.H - wpt[1]) * r.u))
                    k = 1.0
                    if dmax is not None:
                        y_t = -(dmax + 0.008)
                        if abs(yh - Cl.y) > 1e-6:
                            k = max(0.2, min(1.0, (y_t - Cl.y) / (yh - Cl.y)))
                    L = (Matrix.Translation(Cl) @ Matrix.Scale(k, 4) @ Matrix.Translation(-Cl)
                         @ Matrix.Translation(wl) @ Matrix.Rotation(math.radians(theta), 4, "Y"))
                    over[r][side][f] = (style, L)                          # cermin supinasi diterapkan di _write
                    sup_w[r][side][f] = sup
            # 4) arah pandang + anggukan
            for r in R:
                b = bodies[r]
                if b.hidden or b.view == "back":
                    continue
                look = r.look_act_at(f)
                tgt = None
                if look is None:
                    for p in self.props:
                        it = ideal.get(p)
                        if it and it.get("rig") is r and it.get("look") is not None:
                            tgt = it["look"]
                            break
                    down = tgt is not None
                    if tgt is None:
                        tgt = self._face_target(r, b, bodies, f)
                    lx, lz = 0.0, 0.0
                    if tgt is not None:
                        cv = b.to_canvas(tgt, 0.0)
                        if cv is not None:
                            ex, ey = r.meta.get("eye", [500, 455])
                            ex += r.meta.get("profile_px", 175) if (b.profile and b.view == "q") else r.meta.get("turn_px", 70) * _turn_yaw(b)
                            lx = max(-1.0, min(1.0, (cv[0] - ex) / 220))
                            lz = max(-1.0, min(0.6, -(cv[1] - ey) / 260))
                    gaze[r][f] = (lx, lz)
                    nod[r][f] = max(0.0, -lz) if down else 0.0
                else:
                    gaze[r][f] = (look * b.mirror, 0.0)
                    nod[r][f] = 0.0
            self.report["frames"] += 1
        self._src = src
        self._write(ang, wrist, over, depth_arm, gaze, nod, hidden, mats, sup_w)
        trans = self.report.setdefault("transisi_kepemilikan", [])     # Phase 4.1: setiap pergantian pemegang/dunia
        for p in self.props:
            for (a0, a1, m0, d0), (b0, b1, m1, d1) in zip(p.segs, p.segs[1:]):
                own0, own1 = (d0.get("rig").c["name"] if d0.get("rig") else None), (d1.get("rig").c["name"] if d1.get("rig") else None)
                if own0 == own1 and m0 == m1:
                    continue
                fx = b0
                A_, B_ = mats[p].get(fx - 1), mats[p].get(fx)
                if A_ is None or B_ is None or hidden[p].get(fx) or hidden[p].get(fx - 1):
                    continue
                rows = log.get(p.name, [])
                trans.append({"benda": p.name, "frame": fx, "dari": f"{m0}:{own0}", "ke": f"{m1}:{own1}",
                              "lompatan_m": round((B_.translation - A_.translation).length, 4),
                              "residual_maks_m": max([x[1] for x in rows if fx - 3 <= x[0] <= fx + 3 and x[4] in ("hand", "carry", "place")] or [0.0]),
                              "residual_maks_px": max([x[2] for x in rows if fx - 3 <= x[0] <= fx + 3 and x[4] in ("hand", "carry", "place")] or [0.0])})
        for h in self.handovers:                                      # Phase 4.1-A3: kontinuitas kontak di perpindahan
            p, fx, rec = h["prop"], h["fx"], h["rec"]
            a, b_ = mats[p].get(fx - 1), mats[p].get(fx)
            rec["lompatan_m"] = round((b_.translation - a.translation).length, 4) if a is not None and b_ is not None else None
            rows = log.get(p.name, [])
            rec["residual_maks_m"] = max([x[1] for x in rows if fx - 8 <= x[0] <= fx + 8] or [0.0])
        self._collision_audit(phys, log)
        for p in self.props:
            rows = log.get(p.name, [])
            ks = [x[3] for x in rows]
            rm = [x[1] for x in rows if x[4] in ("hand", "carry", "place")]
            rp = [x[2] for x in rows if x[4] in ("hand", "carry", "place")]
            te = [x[6] for x in rows if len(x) > 6]
            oe = [x[5] for x in rows if x[4] in ("hand", "carry", "place")]
            lo = p.prof["presentasi"]["skala_min"]
            self.report["props"][p.name] = {
                "tipe": p.kind, "kelas": p.prof["kelas"], "gaya_genggam": p.prof["gaya"],
                "frames_terlihat": sum(1 for v in hidden[p].values() if not v),
                "skala_presentasi_min_max": [min(ks), max(ks)] if ks else None,
                "frame_skala_di_bawah_batas": [x[0] for x in rows if x[3] < lo][:60],
                "residual_genggam_m_maks": max(rm) if rm else 0.0,
                "residual_genggam_px_maks": max(rp) if rp else 0.0,
                "residual_genggam_m_p95": sorted(rm)[int(0.95 * (len(rm) - 1))] if rm else 0.0,
                "sutil_ujung_meleset_m_maks": max(te) if te else None,
                "galat_orientasi_tangan_derajat_maks": max(oe) if oe else 0.0,
                "galat_orientasi_tangan_derajat_median": sorted(oe)[len(oe) // 2] if oe else 0.0,
                "toleransi_orientasi_derajat": p.prof.get("toleransi_orientasi"),
                "kepalan_terbalik_frame": len(getattr(p, "flip_log", ())),
                # Phase 4.2-A1: galat terhadap genggam ANATOMIS yang dimaksud (bukan varian yang dipilih solver)
                # Phase 4.2-A3: jarak cekung sendok / bibir gelas ke anchor mulut (px kanvas) per frame + lebar acuan
                "kontak_mulut_per_frame": getattr(p, "mouth_log", {}),
                "rotasi_lengan_diizinkan": p.prof.get("rotasi_lengan"),
                "frame_supinasi": sorted(f_ for f_, v in getattr(p, "sup_log", {}).items() if v),
                "galat_orientasi_thd_pronasi_desain_per_frame": getattr(p, "anat_log", {}),
                # inversi tidak sah: ujung alat di sisi kelingking SPRITE yang dirender (galat thd varian > 90°) atau
                # supinasi pada benda yang tidak mengizinkannya
                "terbalik_tanpa_izin_frame": sorted(
                    {x[0] for x in rows if x[4] in ("hand", "carry", "place") and x[5] > 90} |
                    {f_ for f_, v in getattr(p, "sup_log", {}).items()
                     if v and "supinasi" not in (p.prof.get("rotasi_lengan") or [])}) if p.prof["gaya"] == "power" else [],
                "tekuk_pergelangan_derajat_p95": sorted(abs(v) for v in getattr(p, "aw_log", {0: 0}).values())[
                    int(0.95 * (len(getattr(p, "aw_log", {0: 0})) - 1))],
                "tekuk_pergelangan_derajat_maks": max([abs(v) for v in getattr(p, "aw_log", {0: 0}).values()]),
                "tekuk_pergelangan_per_frame": getattr(p, "aw_log", {}),
                "lengan_per_frame": getattr(p, "ik_log", {}),
                "skala_min_profil": p.prof["presentasi"]["skala_min"],
                "geser_blocking_presentasi_maks_m": round(max(getattr(p, "shift_log", []) or [0.0]), 4),
                "geser_presentasi_per_frame": getattr(p, "shift_f", {}),
                "geser_maks_profil_m": p.prof["presentasi"].get("geser_maks"),
                "tabrakan_dunia_per_frame": getattr(p, "coll_log", {}),
                "kontak_permukaan_ambil_letak_per_frame": getattr(p, "contact_log", {}),
                "frame_geser_di_atas_batas": sorted(f_ for f_, v in getattr(p, "shift_f", {}).items()
                                                    if p.prof["presentasi"].get("geser_maks") is not None
                                                    and v[0] > p.prof["presentasi"]["geser_maks"]),
                "frame_residual_besar": [(x[0], x[1], x[2]) for x in rows if x[1] > 0.02][:40]}
        self.report["timeline"] = {p.obj.name: [[a, b, m, d["rig"].c["name"] if d.get("rig") else None, d.get("hs")]
                                                for a, b, m, d in p.segs] for p in self.props}
        cuts = sorted(self.cuts)
        jumps = {}
        for p in self.props:
            js = []
            for c in cuts:
                a, b = p.body_pos.get(c - 1), p.body_pos.get(c)
                if a and b:
                    js.append((c, round(math.dist(a, b), 4)))
            jumps[p.obj.name] = js
        self.report["lompatan_di_potongan_kamera_m"] = jumps
        return self.report

    @staticmethod
    def _present(b, Mph, p, k_cap=None, ret_k=False, anchor=None, w=1.0, f=None):
        """PRESENTASI: skala seragam thd pusat kamera (gambar layar identik) agar benda di depan bidang tokoh
        (tangan terlihat) atau di belakangnya (tampak belakang). k_cap: benda 'di atas' benda lain memakai k <= k alas."""
        C = b.C
        Cl = b.Minv @ C
        Dd = -Cl.y
        pts = [b.Minv @ (Mph @ Vector(v)) for v in (p.bbox or _samples(p.kind))]
        k = 1.0
        if b.view != "back":
            for q in pts:
                den = q.y + Dd
                if den > 1e-4:
                    k = min(k, (Dd - FRONT_M) / den)
        else:
            for q in pts:
                den = q.y + Dd
                if den > 1e-4:
                    k = max(k, (Dd + BACK_M) / den)
        if k_cap is not None:
            k = min(k, k_cap) if b.view != "back" else max(k, k_cap)
        k = 1 + (k - 1) * w
        if abs(k - 1) < 1e-5:
            M = Mph
        elif getattr(p, "prof", {}).get("presentasi", {}).get("skala_min", 0.0) >= 1.0:
            # Phase 4.1-A2: ukuran fisik TIDAK boleh berubah -> geser sepanjang sinar kamera melalui titik genggam
            # (kontak tangan di layar tetap), dicatat sebagai geser blocking, bukan skala
            t = anchor if anchor is not None else Mph.translation
            M = Matrix.Translation((C + (t - C) * k) - t) @ Mph
            if not hasattr(p, "shift_log"):
                p.shift_log = []
            p.shift_log.append(((t - C) * (1 - k)).length)
            if f is not None:
                p.shift_f = getattr(p, "shift_f", {}); p.shift_f[f] = (round(((t - C) * (1 - k)).length, 4), b.view)
            k = 1.0
        else:
            M = Matrix.Translation(C) @ Matrix.Scale(k, 4) @ Matrix.Translation(-C) @ Mph
        return (M, k) if ret_k else M

    @staticmethod
    def _arm_ctx(r, b, hs):
        import bl_rig
        side = hs * b.mirror
        S = _shoulder_pt(r, b, side)
        yh = bl_rig.DEPTH["lengan_kiri" if side < 0 else "lengan_kanan"] - 0.0106
        return side, S, yh

    def _solve_handovers(self):
        """Phase 4.1-A3: titik serah-terima = kandidat (posisi antar-tokoh x tinggi x lateral) yang meminimalkan residual
        MAKSIMUM tangan pemberi & penerima pada frame perpindahan. Tak terjangkau -> dicatat 'tidak_terjangkau'
        (validator FAIL), tidak disembunyikan."""
        sc = B.scene()
        out = self.report.setdefault("serah_terima", [])
        for h in self.handovers:
            fx = h["fx"]
            sc.frame_set(fx)
            r1, r2 = h["giver"], h["receiver"]
            b1, b2 = Body(r1, fx), Body(r2, fx)
            p = h["prop"]
            style = p.prof["gaya"]
            rr = p.prof["dims"].get("r", 0.04)
            n = Z.cross(b2.P - b1.P)
            n = n.normalized() if n.length > 1e-6 else Vector((0, 0, 0))
            zs = sorted({round(b.tz(py), 3) for b in (b1, b2) for py in range(760, 1001, 40)})
            best = self._handover_search(h, p, b1, b2, r1, r2, h["hs_g"], style, rr, n, zs)
            alt = self._handover_search(h, p, b1, b2, r1, r2, -h["hs_g"], style, rr, n, zs)
            h["alt"] = {"tangan_pemberi_lain_px": [round(v, 1) for v in alt[2]], "titik_lain": [round(v, 3) for v in alt[1]],
                        "tampak": [b1.view, b1.mirror, b2.view, b2.mirror]}
            _, H, res, cl, pc = best
            h["M"] = Matrix.Translation(H) @ _yaw(b1.F)
            st = "ok" if max(res) <= 6.0 else "tidak_terjangkau"
            nearest = self._prop_clear(p, h["M"], h["_prox"])[1]
            rec = {"benda": p.name, "frame": fx, "pemberi": r1.c["name"], "penerima": r2.c["name"],
                   "titik": [round(v, 3) for v in H], "residual_pemberi_px": round(res[0], 1),
                   "jarak_bebas_titik_m": round(cl, 4), "jarak_bebas_lintasan_m": round(pc, 4),
                   "proxy_terdekat": nearest, "jumlah_proxy": len(h["_prox"]),
                   "status_tabrakan": "ok" if min(cl, pc) >= 0.005 else ("tembus" if min(cl, pc) < 0 else "mepet"),
                   "residual_penerima_px": round(res[1], 1), "status_jangkauan": st,
                   "pindah_tangan": bool(h.get("pindah")), "diagnosa": h.get("alt"), "diagnosa_tabrakan": h.get("_diag")}
            out.append(rec)
            h["rec"] = rec
            if st != "ok":
                self.report["notes"].append(f"serah-terima {p.name} f{fx}: tidak terjangkau (residual {res[0]:.1f}/{res[1]:.1f} px)")

    def _view_at(self, r, f):
        vk = getattr(r, "_views_cache", None)
        if vk is None:
            vk = r._views_cache = r.views(self.end)
        cur = ("front", 1)
        for kf, v in sorted(vk.items()):
            if kf <= f:
                cur = (v[0], v[1])
        return cur

    def _switch_hand(self, p, r, hs_old, hs_new, f0):
        """Phase 4.1: pindahkan benda ke tangan lain sebelum f0: tangan baru meraih (8 frame), lalu benda dibawa ke
        tangan baru (10 frame) sementara tangan lama kembali; segmen & tugas tangan sesudahnya ikut berganti"""
        start = max([a for a, b_, m, d in p.segs if a < f0] or [1])
        fsw = max(f0 - 10, start + 9)
        self.hand_tasks.append((r, hs_new, max(start + 1, fsw - 8), fsw, "reach", p))
        segs = []
        for a, b_, m, d in p.segs:
            if a < fsw:
                segs.append((a, min(b_, fsw), m, d))
            elif d.get("rig") is r and d.get("hs") == hs_old:
                segs.append((a, b_, m, dict(d, hs=hs_new)))
            else:
                segs.append((a, b_, m, d))
        segs.append((fsw, f0, "carry", dict(rig=r, hs=hs_new, A=("pegang", hs_old), pose="hold", t0=fsw, t1=f0)))
        p.segs = sorted(segs, key=lambda x: x[0])
        self.hand_tasks = [(rr_, hs_new if (rr_ is r and hs_ == hs_old and a >= f0 and q is p) else hs_, a, b_, k, q)
                           for rr_, hs_, a, b_, k, q in self.hand_tasks]
        self.hand_tasks.append((r, hs_old, fsw, fsw + 10, "retract", p))
        self.report["fase"].append({"benda": p.name, "tokoh": r.c["name"], "fase": "raih(pindah_tangan)", "f0": fsw - 8, "f1": fsw})
        self.report["fase"].append({"benda": p.name, "tokoh": r.c["name"], "fase": "pindah_tangan", "f0": fsw, "f1": f0})
        for h in self.handovers:
            if h["prop"] is p and h["giver"] is r:
                h["pindah"] = True

    # ---------------------------------------------------------- Phase 4.2-A4: proxy tabrakan dunia
    def _proxies(self, center, radius=2.2):
        """kotak terarah (OBB) objek dunia STATIS di sekitar 'center': (matriks invers, setengah ukuran, pusat lokal,
        nama). Tokoh & benda yang dipegang dikecualikan; lantai/dinding/bangunan besar (> 3 m) dilewati."""
        excl = set()
        for r in self.rigs:
            excl |= {o.name for o in r.root.children_recursive} | {r.root.name}
        for q in self.props:
            excl |= {o.name for o in q.obj.children_recursive} | {q.obj.name}
        out = []
        for ob in bpy.context.scene.objects:
            if ob.type != "MESH" or ob.name in excl or ob.hide_render:
                continue
            bb = [ob.matrix_world @ Vector(v) for v in ob.bound_box]
            lo = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
            hi = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
            size = hi - lo
            if max(size.x, size.y) > 3.0 or size.z > 3.0 or hi.z < 0.15:
                continue
            c = (lo + hi) / 2
            if (Vector((c.x, c.y, 0)) - Vector((center.x, center.y, 0))).length > radius + max(size.x, size.y) / 2:
                continue
            lb = [Vector(v) for v in ob.bound_box]
            llo = Vector((min(v.x for v in lb), min(v.y for v in lb), min(v.z for v in lb)))
            lhi = Vector((max(v.x for v in lb), max(v.y for v in lb), max(v.z for v in lb)))
            M = ob.matrix_world
            out.append((M.inverted(), M.to_scale(), (lhi - llo) / 2, (lhi + llo) / 2, ob.name, hi.z, c))
        return out

    def _prox_near(self, pt):
        key = (round(pt.x * 2), round(pt.y * 2))                      # sel 0,5 m
        cache = self.__dict__.setdefault("_prox_cache", {})
        if key not in cache:
            cache[key] = self._proxies(pt, radius=1.2)
        return cache[key]

    def _resolve(self, pts_fn, c, margin=0.01):
        """Phase 4.2-A4: perpindahan TERKECIL (naik di atas permukaan atau menjauh mendatar) agar titik sampel benda
        pts_fn(c) bebas >= margin dari proxy dunia. -> (c baru, perpindahan m, nama proxy | None)"""
        prox = self._prox_near(c)
        if not prox:
            return c, 0.0, None
        d0, nm = min((self._clearance(q, prox) for q in pts_fn(c)), key=lambda x: x[0])
        if d0 >= margin:
            return c, 0.0, None
        hit = next(x for x in prox if x[4] == nm)
        cands = []
        zmin = min(q.z for q in pts_fn(c))
        dz = hit[5] + margin + 0.002 - zmin
        if 0 < dz <= 0.15:
            cands.append(Z * dz)
        h = Vector((c.x - hit[6].x, c.y - hit[6].y, 0))
        h = h.normalized() if h.length > 1e-6 else Vector((1, 0, 0))
        cands += [h * k for k in (0.02, 0.04, 0.06, 0.09, 0.12, 0.16, 0.2)]
        for v in sorted(cands, key=lambda v: v.length):
            if min(self._clearance(q, prox)[0] for q in pts_fn(c + v)) >= margin:
                return c + v, v.length, nm
        return c, 0.0, nm

    def _collision_audit(self, phys, log):
        """Phase 4.2-A4: benda berbadan (piring/gelas/kotak/datar) yang DIPEGANG/DIBAWA tidak menembus proxy dunia.
        Alat berujung (sendok/sutil) dikecualikan: ujungnya memang menyentuh wajan/nasi. -> p.coll_log {f: jarak}"""
        for p in self.props:
            if p.prof["kelas"] in ("utensil",):
                continue
            fr = sorted(x[0] for x in log.get(p.name, []) if x[4] in ("hand", "carry"))
            if not fr:
                continue
            p.coll_log = {}
            prox_cache = {}
            for f in fr:
                M = phys[p].get(f)
                if M is None:
                    continue
                key = (round(M.translation.x, 0), round(M.translation.y, 0))
                if key not in prox_cache:
                    prox_cache[key] = self._proxies(M.translation, radius=1.0)
                d, nm = self._prop_clear(p, M, prox_cache[key])
                if d < 0.005:
                    if self._world_end_w(p, f) < 0.25 and d > -0.025:
                        # Phase 4.2-D: benda baru diangkat dari / sedang diletakkan ke permukaan: kontak sah,
                        # dicatat TERPISAH (bukan disembunyikan); penetrasi > 2,5 cm tetap tabrakan
                        p.contact_log = getattr(p, "contact_log", {})
                        p.contact_log[f] = (round(d, 4), nm)
                    else:
                        p.coll_log[f] = (round(d, 4), nm)

    @staticmethod
    def _world_end_w(p, f):
        """bobot jarak ke ujung bawa yang menyentuh dunia (0 = tepat di permukaan, 1 = jauh / bukan bawa dari-ke dunia)"""
        for a, b, mode, d in p.segs:
            if mode == "carry" and a <= f < b:
                t = smooth((f - d["t0"]) / max(1, d["t1"] - d["t0"]))
                if d.get("rev") and d.get("B") is None and isinstance(d.get("A"), Matrix):
                    return 1 - t
                if not d.get("rev") and isinstance(d.get("A"), Matrix):
                    return t
        return 1.0

    @staticmethod
    def _clearance(pt, proxies):
        """jarak (m, dunia, perkiraan) titik ke proxy terdekat; negatif = di dalam -> (jarak, nama)"""
        best = (9.0, None)
        for Minv, scl, half, c, name, *_ in proxies:
            q = Minv @ pt - c
            dx, dy, dz = abs(q.x) - half.x, abs(q.y) - half.y, abs(q.z) - half.z
            if dx <= 0 and dy <= 0 and dz <= 0:
                d = max(dx * abs(scl.x), dy * abs(scl.y), dz * abs(scl.z))
            else:
                d = Vector((max(dx, 0) * abs(scl.x), max(dy, 0) * abs(scl.y), max(dz, 0) * abs(scl.z))).length
            if d < best[0]:
                best = (d, name)
        return best

    def _prop_clear(self, p, M, proxies):
        """jarak bebas minimum benda (titik sampel) pada matriks M ke proxy dunia"""
        return min((self._clearance(M @ Vector(v), proxies) for v in (p.bbox or _samples(p.kind))),
                   key=lambda x: x[0], default=(9.0, None))

    def _handover_search(self, h, p, b1, b2, r1, r2, hs_g, style, rr, n, zs):
        best = best0 = None
        prox = h.get("_prox")
        if prox is None:
            prox = h["_prox"] = self._proxies((b1.P + b2.P) / 2)
        hold1 = b1.at(p.prof["jarak"]["fwd"], hs_g * p.prof["jarak"]["lat"], p.prof["jarak"]["py"])
        hold2 = b2.at(p.prof["jarak"]["fwd"], h["hs_r"] * p.prof["jarak"]["lat"], p.prof["jarak"]["py"])
        for t in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
                base = b1.P.lerp(b2.P, t)
                for z in zs:
                    for o in (-0.1, -0.05, 0.0, 0.05, 0.1):
                        H = Vector((base.x, base.y, z)) + n * o
                        pts = [Matrix.Translation(H) @ _yaw(b1.F) @ Vector(v) for v in (p.bbox or _samples(p.kind))]
                        sh = [b.block_shift(pts, H) for b in (b1, b2) if not b.hidden]
                        H = H + max(sh, key=lambda v: v.length, default=Vector((0, 0, 0)))   # di depan KEDUA tokoh
                        res = []
                        for r, b, hs in ((r1, b1, hs_g), (r2, b2, h["hs_r"])):
                            side, S, yh = self._arm_ctx(r, b, hs)
                            g = H + b.Lat * hs * rr
                            cv = b.to_canvas(g, yh)
                            res.append(1e3 if cv is None or b.hidden else self._grip_ik(r, b, side, cv, None, style, S, None)[4])
                        c = max(res) + 0.2 * sum(res) + 2.0 * abs(t - 0.5)
                        # Phase 4.2-A4: benda di titik serah & di sepanjang lintasan pemberi->titik->penerima bebas
                        # tabrakan proxy dunia (jarak bebas 1 cm)
                        Y = _yaw(b1.F)
                        cl = self._prop_clear(p, Matrix.Translation(H) @ Y, prox)[0]
                        # lintasan: hanya ujung pendekatan (titik pegang generik bukan lintasan nyata; lintasan aktual
                        # per frame diaudit _collision_audit)
                        pc = min(self._prop_clear(p, Matrix.Translation(a_.lerp(H, u)) @ Y, prox)[0]
                                 for a_ in (hold1, hold2) for u in (0.8, 0.9))
                        c0 = c
                        c += 1000.0 * max(0.0, 0.005 - cl) * 100 + 300.0 * max(0.0, -0.005 - pc) * 100
                        if best is None or c < best[0]:
                            best = (c, H, res, cl, pc)
                        if best0 is None or c0 < best0[0]:
                            best0 = (c0, H, res, cl, pc)
        h.setdefault("_diag", []).append({"tanpa_uji_tabrakan": {"titik": [round(v, 3) for v in best0[1]],
                                                                 "residual_px": [round(v, 1) for v in best0[2]],
                                                                 "jarak_bebas_titik_m": round(best0[3], 4),
                                                                 "jarak_bebas_lintasan_m": round(best0[4], 4)}})
        return best

    def _face_target(self, r, b, bodies, f):
        tgt = r.facing_at(f)
        if tgt is None:
            return None
        for o, bo in bodies.items():
            if o is not r and (Vector((tgt[0], tgt[1], 0)) - Vector((bo.P.x, bo.P.y, 0))).length < 0.5:
                ey = o.meta.get("eye", [500, 455])[1]
                return Vector((bo.P.x, bo.P.y, bo.zc(ey)))
        return Vector((tgt[0], tgt[1], b.zc(r.meta.get("eye", [500, 455])[1])))

    @staticmethod
    def _eyes_down(r, down, end, thresh=0.38):
        """Phase 4C/4.1-B: saat pandangan menunduk ke target (wajan, piring): mata 'open' -> 'bawah' (FOKUS: terbuka,
        kilau bawah; bukan 'ngantuk') dan alis 'calm' -> 'fokus' (bila lapisan ada). Visibilitas SEMUA lapisan
        mata & alis dikunci ulang dari keadaan per frame (state_list) + kanal menunduk. Tampak profil -> sufiks _s."""
        groups = {"mata": {n: o for n, o in r.L.items() if n.startswith("mata_")},
                  "alis": {n: o for n, o in r.L.items() if n.startswith("alis_")}}
        if not any(n.startswith("mata_bawah") for n in groups["mata"]):
            return
        has_fokus = any(n.startswith("alis_fokus") for n in groups["alis"])
        prev = {"mata": None, "alis": None}
        keys = {"mata": [], "alis": []}
        for f in range(1, end + 1):
            st = r._state_at(f)
            if st.get("hidden") or st.get("view") == "back":
                want = {"mata": None, "alis": None}
            else:
                sfx = r.layer_sfx(st)[1] if hasattr(r, "layer_sfx") else (("_s" if st.get("profil") else "_q") if st.get("view") == "q" else "")
                e, b_ = st.get("eyes", "open"), st.get("brows", "calm")
                if down.get(f, 0.0) > thresh:
                    if e == "open":
                        e = "bawah"
                        if b_ == "calm" and has_fokus:
                            b_ = "fokus"
                want = {"mata": f"mata_{e}{sfx}", "alis": f"alis_{b_}{sfx}"}
            for g in ("mata", "alis"):
                if want[g] != prev[g]:
                    keys[g].append((f, want[g])); prev[g] = want[g]
        for g, layers in groups.items():
            for n, o in layers.items():
                for fcu in B.fcurves(o):
                    if fcu.data_path in ("hide_render", "hide_viewport"):
                        fcu.keyframe_points.clear()
                for f, want in keys[g]:
                    o.hide_render = o.hide_viewport = (n != want)
                    o.keyframe_insert("hide_render", frame=f); o.keyframe_insert("hide_viewport", frame=f)
                for fcu in B.fcurves(o):
                    if fcu.data_path.startswith("hide"):
                        for kp in fcu.keyframe_points:
                            kp.interpolation = "CONSTANT"
        r.report_eyes_down = sum(1 for f in down if down[f] > thresh)

    # ---------------------------------------------------------- tulis keyframe
    def _mirror_track(self, sw, r, side, ramp=4):
        """Phase 4.2-A1: skala-x tangan per frame dari bendera supinasi. Pergantian varian DI TENGAH shot = rotasi
        lengan bawah: skala melewati ~0 selama 'ramp' frame (tangan menipis seperti berputar), bukan cermin mendadak.
        Pada potongan kamera: langsung. Peristiwa dicatat di laporan."""
        out = {f: (-1.0 if v else 1.0) for f, v in sw.items()}
        fs_all = sorted(f for f in sw if (f - 1) in sw and sw[f] != sw[f - 1])
        log = self.report.setdefault("rotasi_lengan_bawah", [])
        cuts = set(self.cuts)
        for fs in fs_all:
            if fs in cuts or any(c in cuts for c in range(fs - ramp // 2, fs + ramp // 2 + 1)):
                log.append({"tokoh": r.c["name"], "sisi": side, "frame": fs, "jenis": "potongan_kamera"})
                continue
            s0 = -1.0 if sw[fs - 1] else 1.0
            for i, f in enumerate(range(fs - ramp // 2, fs + ramp // 2)):
                if f in sw:
                    m = s0 * math.cos(math.pi * (i + 0.5) / ramp)
                    out[f] = m if abs(m) > 0.2 else math.copysign(0.2, m)
            log.append({"tokoh": r.c["name"], "sisi": side, "frame": fs, "jenis": "rotasi_bertahap", "frame_transisi": ramp})
        return out

    LIFT_PX = 14                                                      # shoulder rise (canvas px) for a raised arm

    def _shoulder_lift(self, r, side, fr):
        """shoulder contribution: a raised FREE arm lifts its shoulder up to LIFT_PX (smoothed). Frames solved by IK
        (grips, reach) keep the rest shoulder the solver assumed, so contact accuracy is unchanged."""
        src = getattr(self, "_src", {}).get(r, {}).get(side, {})
        sx, sz = r.to_local(*r.meta["shoulder"][str(side)])
        raw = {}
        for f, a in fr.items():
            t = max(0.0, min(1.0, (abs(a[0]) - 30.0) / 60.0))
            raw[f] = 0.0 if src.get(f) == "ik" else self.LIFT_PX * t * t * (3 - 2 * t)
        frames = sorted(raw)
        if not frames:
            return
        co = []
        for i, f in enumerate(frames):
            win = [raw[g] for g in frames[max(0, i - 2):i + 3]]
            v = 0.0 if src.get(f) == "ik" else sum(win) / len(win)
            co += [f, sz + v * r.u]
        r.arms[side].keyframe_insert("location", index=2, frame=frames[0])
        fc = B.fc(r.arms[side], "location", 2)
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(frames))
        fc.keyframe_points.foreach_set("co", co)
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.update()
        r.arms[side].location.z = sz

    ROLL_ON, ROLL_OFF = -0.3, 0.3

    def _free_roll(self, ang, wrist, sup_w):
        """Free (non-grip) hands are drawn for a hanging arm, thumb toward the body. When the forearm rises past
        horizontal the rigid rotation turns the thumb downward (reads as a reversed / twisted hand). Roll the forearm
        instead: the hand is mirrored on its axis (the same gradual 4-frame roll as grip supination) while the drawn
        thumb side would face down, with hysteresis; reset at camera cuts. Grip frames keep their own supination."""
        cuts = set(self.cuts)
        for r, sides in ang.items():
            for side, fr in sides.items():
                sw = sup_w.setdefault(r, {}).setdefault(side, {})
                grip = set(sw)
                flag = False
                for f in sorted(fr):
                    if f in grip:
                        flag = False
                        continue
                    if f in cuts:
                        flag = False
                    th = math.radians(fr[f][0] + fr[f][1])
                    v = math.cos(th) + side * math.sin(th)                   # thumb-side normal . (inward, up)
                    if not flag and v < self.ROLL_ON:
                        flag = True
                    elif flag and v > self.ROLL_OFF:
                        flag = False
                    sw[f] = flag
                    if flag and f in wrist.get(r, {}).get(side, {}):
                        wrist[r][side][f] = -wrist[r][side][f]              # flexion stays toward the palm

    def _write(self, ang, wrist, over, depth_arm, gaze, nod, hidden, mats, sup_w=None):
        import bl_rig
        end = self.end
        sup_w = sup_w if sup_w is not None else {}
        self._free_roll(ang, wrist, sup_w)
        mirror_x = {r: {s_: self._mirror_track((sup_w or {}).get(r, {}).get(s_, {}), r, s_) for s_ in (-1, 1)}
                    for r in ang}
        for r, sides in ang.items():
            for side in (-1, 1):
                for o in (r.arms[side], r.elbows[side]):
                    fc = B.fc(o, "location", 1)
                    if fc is not None:
                        fc.keyframe_points.clear()
            for side, fr in sides.items():
                for o, idx in ((r.arms[side], 0), (r.elbows[side], 1)):
                    fc = B.fc(o, "rotation_euler", 1)
                    if fc is None:
                        o.keyframe_insert("rotation_euler", index=1, frame=1); fc = B.fc(o, "rotation_euler", 1)
                    fc.keyframe_points.clear()
                    frames = sorted(fr)
                    fc.keyframe_points.add(len(frames))
                    co = []
                    for f in frames:
                        co += [f, math.radians(fr[f][idx])]
                    fc.keyframe_points.foreach_set("co", co)
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"
                    fc.update()
                self._shoulder_lift(r, side, fr)
                wo = r.wrists.get(side) if hasattr(r, "wrists") else None
                if wo is not None:                                         # tekuk pergelangan
                    wo.rotation_euler = (0, 0, 0); wo.keyframe_insert("rotation_euler", index=1, frame=1)
                    fc = B.fc(wo, "rotation_euler", 1)
                    fc.keyframe_points.clear()
                    frames = sorted(wrist[r][side])
                    fc.keyframe_points.add(len(frames))
                    co = []
                    for f in frames:
                        co += [f, math.radians(wrist[r][side][f])]
                    fc.keyframe_points.foreach_set("co", co)
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"
                    fc.update()
                    # Phase 4.2-A1: supinasi = lapisan tangan belakang dicerminkan pada sumbu lengan bawah (skala x -1)
                    mx = mirror_x[r][side]
                    last_s = None
                    for f in range(1, end + 1):
                        sx = mx.get(f, 1.0)
                        if sx != last_s:
                            wo.scale.x = sx; wo.keyframe_insert("scale", index=0, frame=f)
                            last_s = sx
                    fcs = B.fc(wo, "scale", 0)
                    if fcs is not None:
                        for kp in fcs.keyframe_points:
                            kp.interpolation = "LINEAR" if abs(kp.co[1]) < 0.999 else "CONSTANT"
                    wo.scale.x = 1.0
                nm = "lengan_kiri" if side < 0 else "lengan_kanan"
                last = None
                for f in sorted(depth_arm[r][side]):
                    far, acting = depth_arm[r][side][f]
                    v = (bl_rig.FAR_ARM if far else bl_rig.DEPTH[nm],
                         (bl_rig.DEPTH[nm] - bl_rig.FAR_ARM - 0.0006) if (far and acting) else -0.0006)
                    if v != last:
                        bl_rig.Rig._key_const(r.arms[side], "location", 1, f, v[0])
                        bl_rig.Rig._key_const(r.elbows[side], "location", 1, f, v[1])
                        last = v
                # lapisan jari depan (satu objek per gaya): matriks lokal (anak 'cermin') per frame + visibilitas
                for (style, sd), ob in getattr(r, "overlay", {}).items():
                    if sd != side:
                        continue
                    last_h = None
                    ob.rotation_mode = "QUATERNION"
                    for f in range(1, end + 1):
                        o = over[r][side].get(f)
                        show = bool(o) and o[0] == style and isinstance(o[1], Matrix)
                        if show:
                            Lm = o[1]
                            if mirror_x[r][side].get(f, 1.0) != 1.0:
                                Lm = Lm @ Matrix.Diagonal((mirror_x[r][side][f], 1.0, 1.0, 1.0))
                            loc, rot, scl = Lm.decompose()
                            ob.location, ob.rotation_quaternion, ob.scale = loc, rot, scl
                            for path in ("location", "rotation_quaternion", "scale"):
                                ob.keyframe_insert(path, frame=f)
                        h = not show
                        if h != last_h:
                            ob.hide_render = ob.hide_viewport = h
                            ob.keyframe_insert("hide_render", frame=f); ob.keyframe_insert("hide_viewport", frame=f)
                            last_h = h
                    for fcu in B.fcurves(ob):
                        for kp in fcu.keyframe_points:
                            kp.interpolation = "CONSTANT" if fcu.data_path.startswith("hide") else "LINEAR"
            import performance as PF
            lp = r.meta["look_px"] * r.u
            ex0, ez0 = r.eyes.location.x, r.eyes.location.z
            hz0 = r.head.location.z
            fz0 = r.fitur.location.z if hasattr(r, "fitur") else 0.0
            nods = (r.c.get("perf") or {}).get("angguk", [])
            sm = None
            down = {}
            for f in range(1, end + 1):
                if f not in gaze[r]:
                    continue
                g = gaze[r][f]
                if sm is None or f in self.cuts:
                    sm = g
                else:
                    sm = (sm[0] + (g[0] - sm[0]) * 0.45, sm[1] + (g[1] - sm[1]) * 0.45)
                dn = max(0.0, -sm[1])                                      # 0..1: seberapa menunduk
                down[f] = dn
                r.eyes.location.x = ex0 + sm[0] * lp
                r.eyes.location.z = ez0 + sm[1] * lp * 0.6
                r.eyes.keyframe_insert("location", index=0, frame=f); r.eyes.keyframe_insert("location", index=2, frame=f)
                r.head.location.z = hz0 - (nod[r][f] * 10 + PF.nod_at(nods, f)) * r.u
                r.head.keyframe_insert("location", index=2, frame=f)
                if hasattr(r, "fitur"):                                    # pitch 2D: fitur wajah turun saat menunduk
                    r.fitur.location.z = fz0 - dn * 16 * r.u
                    r.fitur.keyframe_insert("location", index=2, frame=f)
            r.eyes.location.x, r.eyes.location.z, r.head.location.z = ex0, ez0, hz0
            r.eyes["rest"] = (ex0, ez0)                                    # dipakai validator (arah pandang)
            if hasattr(r, "fitur"):
                r.fitur.location.z = fz0
            self._eyes_down(r, down, end)
        for p in self.props:
            o = p.obj
            last_h = None
            for f in range(1, end + 1):
                h = hidden[p].get(f, True)
                if h != last_h:
                    for ob in [o] + list(o.children_recursive):
                        ob.hide_render = ob.hide_viewport = h
                        ob.keyframe_insert("hide_render", frame=f); ob.keyframe_insert("hide_viewport", frame=f)
                    last_h = h
                if f in mats[p]:
                    loc, rot, scl = mats[p][f].decompose()
                    o.location, o.rotation_quaternion, o.scale = loc, rot, scl
                    for path in ("location", "rotation_quaternion", "scale"):
                        o.keyframe_insert(path, frame=f)
            B.interp(o, "LINEAR")
            for fc in B.fcurves(o):
                if fc.data_path.startswith("hide"):
                    for kp in fc.keyframe_points:
                        kp.interpolation = "CONSTANT"
