"""Data tata letak tiap lokasi (tanpa Blender) — dipakai plan.py untuk kamera otomatis.

Setiap lokasi menjelaskan:
  batas_x      kamera tidak boleh keluar dari -batas_x..batas_x (supaya tidak menembus tembok)
  y_min        batas belakang kamera (ruangan)
  z_max        batas atas kamera (langit-langit)
  tepi         tokoh dengan |x| > tepi dianggap di pinggir -> kamera condong ke tengah
  dalam        True untuk lokasi dalam ruangan (kamera pembuka/penutup tidak terbang ke langit)
  lantai(x)    tinggi lantai di posisi x
  tiang(cfg)   posisi (x, y) tiang yang bisa menghalangi kamera
  hujan        area (x0, x1, y0, y1) tempat hujan turun; None = sekitar tokoh
"""

def _street_floor(x):
    return 0.15 if abs(x) > 4.0 else 0.0


def _flat(x):
    return 0.0


LOCATIONS = {
    "jalan_kota": dict(batas_x=7.1, y_min=-99, z_max=99, tepi=4.0, dalam=False, lantai=_street_floor,
                       tiang=lambda c: [(-4.3, y) for y in c.get("lampu_kiri", [1.5, 15, 29, 43, 57, 71])] +
                                       [(4.3, y) for y in c.get("lampu_kanan", [8, 22, 36, 50, 64])]),
    "gang_kampung": dict(batas_x=1.6, y_min=-99, z_max=99, tepi=0.5, dalam=False, lantai=_flat,
                         tiang=lambda c: [(1.7, y) for y in range(-6, 80, 14)]),
    "desa_sawah": dict(batas_x=30, y_min=-99, z_max=99, tepi=0.6, dalam=False, lantai=_flat,
                       tiang=lambda c: [(-2.1, y) for y in range(-10, 150, 30)]),
    "pasar": dict(batas_x=2.3, y_min=-99, z_max=3.2, tepi=0.8, dalam=True, lantai=_flat, tiang=lambda c: [], hujan=False),
    "dalam_rumah": dict(batas_x=3.9, y_min=-11, z_max=2.75, tepi=0.8, dalam=True, lantai=_flat, tiang=lambda c: [],
                        hujan=(-6, 8, 6, 22)),
}
LOCATIONS["jalan_malam"] = LOCATIONS["jalan_kota"]          # nama lama

TIMES = ("pagi", "siang", "senja", "malam")
WEATHERS = ("cerah", "mendung", "hujan", "habis_hujan", "kabut")

# tinggi titik bidik kamera (m) & pengali jarak untuk kamera 'detail'
PROP_ANCHOR_Z = {"gerobak": 1.4, "rambu_parkir": 2.3, "motor": 0.8, "mobil": 1.0, "tong_sampah": 0.6, "bangku": 0.5,
                 "pot_tanaman": 0.9, "garis_parkir": 0.05, "pohon": 2.5, "pohon_kelapa": 4.0, "tiang_listrik": 6.0,
                 "meja": 0.8, "kursi": 0.6, "sofa": 0.6, "tv": 1.1, "lemari": 1.2, "kasur": 0.6, "kompor": 1.0,
                 "kulkas": 1.2, "galon": 0.9, "sepeda": 0.7, "warung": 1.4, "payung_pasar": 1.5, "keranjang": 0.3,
                 "peti": 0.4, "karung": 0.35, "orang_orangan": 1.4, "gubuk": 1.8, "pos_ronda": 1.4,
                 "jam_dinding": 2.2, "lampu_gantung": 2.4, "rak": 1.0, "ember": 0.2, "batu": 0.3, "pagar": 0.6,
                 "karpet": 0.05, "lapak": 1.0, "jemuran": 2.0, "lampu_meja": 1.0,
                 "gerobak_makan": 0.85, "dingklik": 0.2, "meja_lipat": 0.5}
PROP_SIZE = {"gerobak": 2.0, "motor": 2.2, "mobil": 4.0, "bangku": 1.4, "rambu_parkir": 1.2, "pohon": 3.0,
             "pohon_kelapa": 4.0, "tiang_listrik": 3.0, "sofa": 2.0, "kasur": 2.2, "lemari": 1.8, "kulkas": 1.6,
             "warung": 2.5, "gubuk": 3.5, "pos_ronda": 3.0, "meja": 1.6, "sepeda": 1.8, "lapak": 2.2,
             "gerobak_makan": 1.4, "meja_lipat": 1.0}


def get(name):
    if name not in LOCATIONS:
        raise KeyError(f"lokasi '{name}' tidak ada. Pilihan: {', '.join(k for k in LOCATIONS if k != 'jalan_malam')}")
    return LOCATIONS[name]


def location_name(latar):
    return latar.get("lokasi", latar.get("jenis", "jalan_kota"))
