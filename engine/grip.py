"""Grip Profile (Phase 4B-B1): cara memegang ditentukan TIPE BENDA (atau metadata aset), bukan nama tokoh.

Tiap profil mendeskripsikan:
  kelas        plate | utensil | cup | flat | box | helmet | bag
  gaya         gaya tangan 2D berlapis (sprite rig2d):  power | pinch | wrap | palm | hook
               - lapisan BELAKANG (telapak/jari di balik benda) menempel di pergelangan, di belakang benda
               - lapisan DEPAN (ibu jari / jari melingkar) disajikan di DEPAN benda (presentasi sadar-kamera)
  titik        titik genggam semantik di ruang lokal benda (m): 'rim' (tepi piring), 'handle' (gagang), 'body', ...
  sumbu_tangan arah lokal benda yang harus sejajar sumbu tangan di layar:
               power -> sumbu gagang melintang kepalan; pinch -> dari tepi ke pusat piring (jari di bawah piring)
  kontak       palm | fingers | thumb_over | wrap  (dokumentasi + validator)
  dims         ukuran benda (m), dipakai jangkauan & batas presentasi
  tangan_pref  'dominant' | 'nondominant' | 'any' (tangan bebas bila tangan dominan sibuk)
  jarak        posisi pegang ideal relatif badan: fwd (m, ke depan), lat (m, ke sisi tangan), py (y kanvas setinggi)
  maju_min     jarak minimum benda di depan bidang tokoh (arah kamera) sebelum skala presentasi dipakai
  presentasi   batas koreksi visual: skala_min (Phase 4.1: piring 1,0 = ukuran fisik tidak boleh berubah; di bawah
               batas -> FAIL validator), lompat_maks (m per frame)
  presentasi.geser_maks (Phase 4.2-A2) jarak MAKSIMUM (m) geser presentasi sepanjang sinar kamera (pengganti skala
               untuk benda berukuran tetap). Di atas batas -> WARN validator (pose/blocking harus diperbaiki, bukan
               geser tak terbatas). 4 cm = sekitar sepertiga jari-jari piring makan.
  toleransi_orientasi  (Phase 4.1) galat orientasi tangan maksimum (derajat) terhadap sumbu benda di layar.
               Benda kaku (utensil) 10° = target engineering; piring/gelas lebih longgar karena simetris.
  dof          (Phase 4.1) derajat kebebasan genggam yang boleh dipilih solver agar orientasi tangan tercapai tanpa
               menekuk pergelangan berlebihan: 'arah_gagang' (utensil, ujung tetap), 'sudut_tepi' (piring, pusat
               tetap), 'sudut_badan' (gelas), None (titik genggam tetap)
  rotasi_lengan (Phase 4.2-A1) varian rotasi lengan bawah yang sah untuk genggam power: ["pronasi"] dan/atau
               "supinasi". Ujung alat SELALU keluar di sisi ibu jari. Pada sprite 2D, supinasi = lapisan tangan
               DICERMINKAN pada sumbu lengan bawah (ibu jari pindah sisi) sehingga target sudut tangan berputar 180
               derajat SECARA KONSISTEN dengan gambar. Membalik target TANPA mencerminkan tangan (Phase 4.1) = inversi
               tidak sah -> dilaporkan 'terbalik_tanpa_izin' (FAIL validator). Galat orientasi diukur (a) terhadap
               varian yang dirender (ibu jari sprite) dan (b) terhadap genggam pronasi yang dimaksud desain.
Metadata aset (aset.json 'grip': {...}) boleh menimpa kunci mana pun -> aset baru tidak butuh kode baru."""
import json
import math
from pathlib import Path

STYLES = ("power", "pinch", "wrap", "palm", "hook")

_BASE = {
    "plate":   {"gaya": "pinch", "titik": "rim", "kontak": "thumb_over", "tangan_pref": "nondominant",
                "jarak": {"fwd": 0.20, "lat": 0.10, "py": 905}, "maju_min": 0.05,
                "toleransi_orientasi": 20, "dof": "sudut_tepi",
                "presentasi": {"skala_min": 1.0, "lompat_maks": 0.02, "geser_maks": 0.04}},
    "utensil": {"gaya": "power", "titik": "handle", "kontak": "wrap", "tangan_pref": "dominant",
                "jarak": {"fwd": 0.10, "lat": 0.09, "py": 905}, "maju_min": 0.03,
                "toleransi_orientasi": 10, "dof": "arah_gagang", "rotasi_lengan": ["pronasi", "supinasi"],
                "presentasi": {"skala_min": 0.9, "lompat_maks": 0.02}},
    "cup":     {"gaya": "wrap", "titik": "body", "kontak": "wrap", "tangan_pref": "dominant",
                "jarak": {"fwd": 0.10, "lat": 0.10, "py": 880}, "maju_min": 0.04,
                "toleransi_orientasi": 25, "dof": "sudut_badan",
                "presentasi": {"skala_min": 1.0, "lompat_maks": 0.02}},
    "flat":    {"gaya": "palm", "titik": "body", "kontak": "palm", "tangan_pref": "dominant",
                "jarak": {"fwd": 0.12, "lat": 0.06, "py": 860}, "maju_min": 0.03,
                "toleransi_orientasi": 15, "dof": None,
                "presentasi": {"skala_min": 0.9, "lompat_maks": 0.02}},
    "box":     {"gaya": "palm", "titik": "body", "kontak": "palm", "tangan_pref": "any",
                "jarak": {"fwd": 0.14, "lat": 0.08, "py": 905}, "maju_min": 0.05,
                "toleransi_orientasi": 20, "dof": None,
                "presentasi": {"skala_min": 0.85, "lompat_maks": 0.02}},
    "helmet":  {"gaya": "hook", "titik": "rim", "kontak": "fingers", "tangan_pref": "any",
                "jarak": {"fwd": 0.08, "lat": 0.16, "py": 960}, "maju_min": 0.05,
                "toleransi_orientasi": 30, "dof": None,
                "presentasi": {"skala_min": 0.85, "lompat_maks": 0.02}},
    "bag":     {"gaya": "hook", "titik": "handle", "kontak": "fingers", "tangan_pref": "any",
                "jarak": {"fwd": 0.06, "lat": 0.14, "py": 960}, "maju_min": 0.05,
                "toleransi_orientasi": 30, "dof": None,
                "presentasi": {"skala_min": 0.85, "lompat_maks": 0.02}},
}

# tipe benda -> kelas + dimensi + titik genggam lokal + sumbu (koordinat lokal benda; lihat bl_rig.held_prop)
PROPS = {
    "piring":      {"kelas": "plate", "dims": {"r": 0.13, "h": 0.012}},
    "nasi_goreng": {"kelas": "plate", "dims": {"r": 0.13, "h": 0.012}},
    "mangkok":     {"kelas": "plate", "dims": {"r": 0.09, "h": 0.06}},
    "sendok":      {"kelas": "utensil", "dims": {"panjang": 0.17, "gagang": 0.115}, "titik_lokal": [0, 0, 0], "sumbu": [0, 0, 1]},
    "sutil":       {"kelas": "utensil", "dims": {"panjang": 0.30, "gagang": 0.19}, "titik_lokal": [0, 0, 0], "sumbu": [0, 0, 1]},
    "gelas":       {"kelas": "cup", "dims": {"r": 0.04, "h": 0.12}},
    "teh":         {"kelas": "cup", "dims": {"r": 0.04, "h": 0.12}},
    "kopi":        {"kelas": "cup", "dims": {"r": 0.04, "h": 0.12}},
    "hp":          {"kelas": "flat", "dims": {"w": 0.075, "h": 0.15, "t": 0.012}},
    "bungkus":     {"kelas": "box", "dims": {"w": 0.14, "d": 0.10, "h": 0.07}},
    "kardus":      {"kelas": "box", "dims": {"w": 0.34, "d": 0.26, "h": 0.22}, "dua_tangan": True,
                    "jarak": {"fwd": 0.2, "lat": 0.0, "py": 930}},
    "helm":        {"kelas": "helmet", "dims": {"r": 0.15}},
    "kantong":     {"kelas": "bag", "dims": {"r": 0.13}},
}

_ASSET_GRIPS = None


def _asset_grips():
    """aset.json: {"<id>": {..., "grip": {"kelas": "box", "dims": {...}, ...}}}"""
    global _ASSET_GRIPS
    if _ASSET_GRIPS is None:
        _ASSET_GRIPS = {}
        f = Path(__file__).resolve().parent.parent / "assets" / "external" / "aset.json"
        try:
            for k, v in json.loads(f.read_text()).items():
                if isinstance(v, dict) and isinstance(v.get("grip"), dict):
                    _ASSET_GRIPS[k] = v["grip"]
        except Exception:
            pass
    return _ASSET_GRIPS


def profile(kind):
    """profil lengkap untuk tipe benda 'kind' (tipe bawaan atau id aset ber-metadata 'grip')"""
    spec = dict(PROPS.get(kind) or _asset_grips().get(kind) or {"kelas": "flat", "dims": {}})
    base = _BASE[spec["kelas"]]
    out = json.loads(json.dumps(base))
    for k, v in spec.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = {**out[k], **v}
        else:
            out[k] = v
    out["tipe"] = kind
    return out


def style_of(kind):
    return profile(kind)["gaya"]


def hand_angle(axis_screen, style, side=None):
    """sudut tangan (derajat, konvensi rotasi Y Blender pada bidang sprite: + = searah jarum jam di layar)
    agar sumbu tangan sesuai sumbu benda di layar.
      axis_screen: (dx, dy) arah di kanvas (y ke bawah)
      power: gagang melintang kepalan -> sumbu-x tangan sejajar gagang (tangan tegak lurus gagang);
             dengan 'side' (sisi sprite) bertanda: axis_screen = arah ke UJUNG alat, keluar di sisi ibu jari
      pinch: jari menunjuk dari tepi ke pusat piring -> sumbu-y tangan (ke bawah) sejajar axis
      wrap:  (Phase 4.2) axis = sumbu badan gelas; sumbu-y tangan sejajar (tanda dipilih bl_interact._grip_ik)"""
    # rotasi kanvas (y ke bawah) sebesar t searah jarum jam: (x, y) -> (x cos t - y sin t, x sin t + y cos t)
    dx, dy = axis_screen
    if abs(dx) + abs(dy) < 1e-9:
        return 0.0
    if style == "power":                              # sumbu-x tangan (1, 0) -> (cos t, sin t) sejajar gagang
        a = math.degrees(math.atan2(dy, dx))
        if side is not None:                          # Phase 4.1: BERTANDA - ujung alat keluar di sisi ibu jari
            return wrap_deg(a if side < 0 else a + 180)   # ibu jari sprite di x = -side (sisi dalam)
        return (a + 90) % 180 - 90                    # tanpa sisi: gagang tanpa arah -> [-90, 90)
    return math.degrees(math.atan2(-dx, dy))          # sumbu-y tangan (0, 1) -> (-sin t, cos t) = arah ke benda


def thumb_dir(theta, side, supinated=False):
    """Phase 4.2-A1: arah sisi IBU JARI tangan sprite di layar (kanvas, y ke bawah) untuk sudut tangan theta.
    Ibu jari sprite di x lokal = -side; supinasi (tangan dicerminkan) memindahkannya ke +side."""
    return rot_canvas((side if supinated else -side, 0.0), theta)


def rot_canvas(v, deg):
    t = math.radians(deg)
    return (v[0] * math.cos(t) - v[1] * math.sin(t), v[0] * math.sin(t) + v[1] * math.cos(t))


def wrap_deg(a):
    return (a + 180) % 360 - 180


WRIST_LIMIT = 75.0                                    # batas tekuk pergelangan relatif lengan bawah (derajat)
WRIST_COMFORT = 30.0                                  # Phase 4.1: tekuk di atas ini dihindari solver (kepalan 'menempel' di samping lengan)
