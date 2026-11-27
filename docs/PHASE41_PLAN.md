# Phase 4.1 — Completion & Visual Refinement: audit dan rencana

Basis: build `P4-1472c66e2e` (benchmark) dan `P4-2297686747` (generalisasi). Phase 5 TIDAK dimulai.

## Audit ulang (angka direproduksi dari interaksi.json build P4)

| Masalah | Angka | Akar masalah di kode |
|---|---|---|
| A1 orientasi sutil | 387/457 frame galat >10°, 304 >25°; median per shot 27–75° | `pose('cook')` menetapkan arah gagang (`off = tc*0.07 + Z*0.12`) TANPA memperhitungkan lengan; `_grip_ik` lalu hanya bisa memutar pergelangan (batas 75°). Kepalan yang diputar jauh dari lengan bawah tampak "menempel di samping lengan". |
| A1 orientasi sendok & piring | sendok median 11–83°/shot; piring median 65–104° di shot 2, 3, 11 | Sama: titik genggam (tepi piring sisi `Lat`, sudut sendok) tetap; hanya pergelangan yang berputar. **Koreksi laporan Phase 4:** klaim "178° hanya di frame transisi" SALAH. |
| A2 skala piring | k 0,74–0,88 di semua MCU Jali (median 0,85) | Piring diletakkan `F*0.20` (arah hadap badan). Pada tampak 3/4, F hampir sejajar bidang sprite, sehingga piring berada DI BELAKANG bidang tokoh. Lapisan presentasi lalu mengecilkannya ke arah kamera. |
| A3 serah-terima gelas | residual 0,148 m (110,8 px) di f325; Dimas 17→59 px f321–324 | Titik serah = tengah dua tokoh setinggi dada tokoh TERPENDEK, tanpa uji jangkauan. Kedua lengan tidak sampai, dan benda berpindah dari tangan pemberi (batas jangkau) ke tangan penerima (batas jangkau lain), sehingga melompat. |
| A4 validator | 13 PASS walau kasus di atas ada | Validator tidak membaca galat orientasi, skala presentasi, maupun residual/lompatan serah-terima. |

## Rencana (urutan sesuai spesifikasi F)

1. **A1** Solver derajat-kebebasan genggam per kelas profil (umum, tanpa nama tokoh):
   - utensil dengan ujung: arah gagang 3D dicari (azimut/elevasi) dengan ujung tetap di target;
   - piring: sudut titik di tepi dicari, pusat tetap;
   - gelas: sudut genggam di badan gelas dicari.

   Biaya = galat orientasi + tekuk pergelangan di atas batas nyaman + residual + kehalusan temporal + deviasi dari desain. Toleransi orientasi per profil (`toleransi_orientasi`): utensil 10°, piring 20°, gelas 25°, …
2. **A2** Blocking piring/gelas di depan bidang sprite: posisi logis digeser sepanjang sinar kamera sampai seluruh benda ≥3,5 cm di depan bidang tokoh. Skala fisik tetap 1; `skala_min` piring = 1,0 (pelanggaran = FAIL).
3. **A3** Titik serah-terima dicari dari kandidat (posisi antar-tokoh × tinggi × lateral) yang meminimalkan residual MAKS kedua lengan. Lompatan fisik di frame perpindahan dicatat; tidak terjangkau dicatat sebagai kegagalan (tidak disembunyikan).
4. **A4** Modul aturan murni `engine/qa_rules.py` (PASS/WARN/FAIL/NOT_TESTED/NOT_APPLICABLE) dipakai validator Blender dan regression test. Test mereproduksi 40°, 0,74× dan 0,148 m sebagai FAIL.
5. **B** Mata: `bawah` (fokus: kelopak terbuka, pupil di bawah, alis datar) dibedakan dari `ngantuk`, `sedih`, `tutup` (kedip), `senyum_tutup`. Sprite tampak samping (`side`) dasar yang umum.
6. **D/E** `scripts/dev/qa_render.py` (crush, clipping, flicker, artefak alpha/outline, kelengkapan frame, durasi A/V, event dialog). Metadata per potongan render (build ID, checksum adegan, source/config hash, rentang, setelan, checksum keluaran); validasi sebelum perakitan.
7. **C1/C2** Pencahayaan (key/fill/rim, practical, kedalaman) dan hero asset, setelah gerbang diagnostik lolos.
8. Before/after, generalisasi, lalu video final.
