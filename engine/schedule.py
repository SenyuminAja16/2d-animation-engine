"""Penjadwalan aksi (Phase 4B-B6 + 4C). Murni Python (dipakai plan.py; hasilnya dibaca bl_rig & bl_interact).

Prinsip: perpindahan benda TIDAK boleh disembunyikan potongan kamera. Fase reach / grip / lift / carry / place /
release / retract dijadwalkan agar seluruhnya terlihat di satu shot (dengan jarak 'margin' frame dari potongan).
Bila fase menabrak potongan, digeser lebih awal (bila shot sebelumnya cukup panjang) atau sesudah potongan.

Siklus makan: panjang tiap suapan bervariasi (+-VAR, ber-seed, reproducible) dan disesuaikan agar suapan terakhir
selesai tepat sebelum fase 'taruh sendok'."""
import random

EAT_BASE = 48
EAT_VAR = 0.15
PLACE = 14          # sendok/benda turun ke tempatnya (frame)
RETRACT = 10        # lengan kembali
MARGIN = 4          # jarak minimum fase ke potongan kamera
REACH = 0.30        # jangkauan horizontal tangan dari pusat badan, x tinggi tokoh (rig 2D: bahu->tangan ~0.16 H + lebar bahu)


def shot_bounds(cuts, f, end):
    """(awal, akhir) shot yang memuat frame f; cuts = frame awal tiap shot"""
    cs = sorted(set(cuts) | {1})
    a = max(c for c in cs if c <= f)
    nxt = [c for c in cs if c > f]
    return a, (nxt[0] - 1 if nxt else end)


def place_window(f_end, dur, cuts, end, margin=MARGIN):
    """fase berdurasi 'dur' yang IDEALNYA selesai di f_end. -> (f0, f1, catatan). Tidak memotong / menyentuh potongan."""
    f0 = f_end - dur
    s0, s1 = shot_bounds(cuts, max(1, f0), end)
    if f0 >= s0 + margin and f_end <= s1 + 1 - margin:
        return f0, f_end, "tetap"
    # geser lebih awal di shot yang memuat f0
    nf1 = min(f_end, s1 + 1 - margin)
    nf0 = nf1 - dur
    if nf0 >= s0 + margin:
        return nf0, nf1, f"digeser {nf1 - f_end:+d} f (sebelum potongan f{s1 + 1})"
    # tidak muat: setelah potongan berikutnya
    nf0 = s1 + 1 + margin
    return nf0, nf0 + dur, f"digeser {nf0 + dur - f_end:+d} f (sesudah potongan f{s1 + 1})"


def eat_cycles(f0, f_end, seed, base=EAT_BASE, var=EAT_VAR):
    """-> [[awal, panjang], ...] menutup [f0, f_end) persis; panjang bervariasi +-var (ber-seed)"""
    span = max(1, f_end - f0)
    rnd = random.Random(seed)
    n = max(1, round(span / base))
    raw = [base * (1 + rnd.uniform(-var, var)) for _ in range(n)]
    k = span / sum(raw)
    L = [max(24, int(round(x * k))) for x in raw]
    L[-1] = span - sum(L[:-1])
    if L[-1] < 24 and len(L) > 1:                     # gabung sisa pendek ke siklus sebelumnya
        L[-2] += L[-1]; L.pop()
    out, c = [], f0
    for x in L:
        out.append([c, x]); c += x
    return out


CONTACT_K = (18, 23)          # fase 'kontak' pada templat 48 frame (sama dengan actions.EAT_PHASES)


def contact_in(cycles, a, b):
    """True bila ada frame fase kontak di [a, b]"""
    for c0, L in cycles:
        for f in range(max(a, c0), min(b, c0 + L - 1) + 1):
            k = (f - c0) * EAT_BASE / L
            if CONTACT_K[0] <= k < CONTACT_K[1]:
                return True
    return False


def eat_cycles_visible(f0, f_end, seed, windows, margin=6):
    """Phase 4.2: siklus makan sadar-shot. windows = [(a, b)] rentang shot yang MEMBINGKAI pemakan; bila sebuah shot
    tidak memuat fase kontak (suapan tak terlihat di shot makan), satu siklus dijangkarkan agar kontaknya jatuh di
    tengah shot. Sisa siklus tetap bervariasi (ber-seed). -> (siklus, catatan)"""
    cyc = eat_cycles(f0, f_end, seed)
    breaks, notes = [], []
    for a, b in sorted(windows):
        a2, b2 = max(a + margin, f0), min(b - margin, f_end - 1)
        if b2 - a2 < 12 or contact_in(cyc, a2, b2):
            continue
        t = (a2 + b2) // 2
        cs = int(round(t - (CONTACT_K[0] + CONTACT_K[1]) / 2))   # awal siklus ~48 frame -> kontak di t
        if cs > f_end - EAT_BASE:
            # tidak ada ruang untuk siklus penuh sebelum f_end: siklus TERAKHIR dipendekkan (>= 32 frame) agar kontaknya
            # jatuh sedini mungkin di dalam shot
            km = (CONTACT_K[0] + CONTACT_K[1]) / 2 / EAT_BASE
            for t2 in range(a2 + 2, b2 + 1):
                c2 = int(round((t2 - km * f_end) / (1 - km)))
                if f_end - c2 >= 32 and contact_in([[c2, f_end - c2]], a2, b2):
                    cs = c2
                    break
        if f0 + 24 <= cs <= f_end - 32 and all(abs(cs - x) >= 24 for x in breaks):
            breaks.append(cs)
            pts = [f0] + sorted(breaks) + [f_end]
            cyc = []
            for j, (u, v) in enumerate(zip(pts, pts[1:])):
                cyc += eat_cycles(u, v, seed + 17 * j)
            notes.append(f"kontak dijangkarkan ke shot f{a}-{b} (siklus mulai f{cs})")
        else:
            notes.append(f"shot f{a}-{b}: tidak ada ruang untuk menjangkarkan kontak")
    return cyc, notes


def cycle_at(f, cycles):
    """-> (k48, panjang): fase siklus dinormalisasi ke templat 48 frame, atau None di luar siklus"""
    for c0, L in cycles:
        if c0 <= f < c0 + L:
            return (f - c0) * EAT_BASE / L, L
    return None


def fit_phase(f0, dur, cuts, end, margin=MARGIN):
    """fase [f0, f0+dur] yang dimulai di f0 (waktu dari cerita). Bila menabrak potongan: mulai sesudah potongan bila
    potongan dekat awal fase, selain itu selesai sebelum potongan. -> (f0 baru, catatan)"""
    cs = sorted(c for c in set(cuts) if c > 1)
    hit = [c for c in cs if f0 - margin < c <= f0 + dur + margin]
    if not hit:
        return f0, "tetap"
    c = hit[0]
    if c - f0 < dur / 2 or c - dur - margin < 1:
        nf = c + margin
        return nf, f"digeser {nf - f0:+d} f (sesudah potongan f{c})"
    nf = c - margin - dur
    prev = max([x for x in cs if x <= nf] or [1])
    if nf < prev + margin:
        nf = c + margin
        return nf, f"digeser {nf - f0:+d} f (sesudah potongan f{c})"
    return nf, f"digeser {nf - f0:+d} f (sebelum potongan f{c})"
