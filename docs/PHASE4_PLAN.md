# Phase 4 — Rencana implementasi (dari audit source aktual Phase 3 v12)

Baseline source + data build Phase 3 v12 disalin ke `output/phase4/_baseline_phase3_v12_src/` sebelum perubahan apa pun
(project bukan repo git; provenance memakai hash source, lihat 4A-A2).

## Temuan audit (akar masalah, dengan lokasi kode)

| ID | Gejala | Akar masalah (aktual) |
|---|---|---|
| A1 | n4/n5 tanpa event mulut | `plan.py` `build_plan()`: baris dialog dicari dengan `l.start <= t0 < l.start + l.dur` (float). `tts.py` membulatkan `start` dan `dur` terpisah → `9.38 + 5.854 = 15.234000000000002`, sehingga awal n4 (15.234) masih "di dalam" n3. `line_end(n3) = 13.937 < t0` → `words_between()` kosong, event `after` ditulis SEBELUM event bicara. Terkonfirmasi di plan.json: Darto n4 hanya `[458, surprised]`, Jali n5 tanpa `smiletalk`. |
| A2 | still "Phase 3" cocok dengan video Phase 2 | Tidak ada manifest build; still/video/laporan tidak membawa ID build. |
| B2 | piring menempel badan di MCU Jali | `bl_interact.pose()` piring: pusat 9 cm di depan perut (`PLATE_FWD`) pada garis tengah; titik genggam = tepi terdekat ke bahu (sisi DALAM, tertutup piring). Presentasi `skala` menaruh piring di depan seluruh lengan → tangan tertutup. Tidak ada lapisan ibu jari. |
| B3 | gagang sutil di depan jari | Sprite `lengan_bawah_*_genggam` adalah satu lapisan; benda 3D selalu di depan/ belakang seluruh lengan (tidak bisa "di dalam" kepalan). |
| B4 | skala piring 0.85–1.06, regang sutil 1.023 | `Director.bake()` §3: transform logis, penempelan ke tangan FK (`geser`), regang sutil, dan skala presentasi digabung dalam satu matriks; residual IK disembunyikan dengan memindahkan benda (dicatat hanya sebagai `geser`). |
| B5 | dingklik ikut kamera | `Rig._stools()`: `COPY_LOCATION` ke empty anak `cermin` (anak `hadap` yang LOCKED_TRACK ke kamera) → posisi dunia dingklik berubah tiap ganti kamera. |
| B6 | sendok pindah ke piring tepat di cut f281→282 | Director: segmen `on` dimulai tepat di `f1` makan = awal shot berikutnya; `retract` tanpa fase `place`. |
| C | Darto menatap kamera saat memasak | Target pandang wajan ada (`pose('cook')` → `look`), tetapi `lx` dibagi 220 px dan pupil hanya bergeser `look_px=30`; kepala tidak berotasi; `lz` (ke bawah) dipotong oleh mata yang hanya bergeser 0.6×. Pada tampak depan dengan kamera di depan wajan, proyeksi wajan hampir di tengah wajah → pupil ~0. |
| C | ekspresi senyum 15 dtk tanpa variasi | kedip otomatis hanya untuk varian `neutral`; emosi/mata/mulut dikendalikan satu nama varian. |
| D1 | tinta berbintik | `bl_utils.image_mat/char_mat`: `surface_render_method = "DITHERED"`. |
| D3 | f60 black crush 0.3% → 11.2% | `make.py assemble()` memakai `grade_filters(story)` global; override per shot tidak pernah dipakai. |
| D6 | OTS: kandidat tidak dicari saat bahu depan terlalu kecil | `bl_camsolve.solve()`: pencarian hanya bila `fg > FG_MAX`, tidak bila `fg < FG_MIN`. |

## Tahapan

1. **4A (selesai dulu, P0)** — waktu integer-ms di timeline (`tts.py`, `common.Timeline`), resolusi baris via ID cue,
   validasi `t1 > t0`, regresi `tests/test_dialogue.py`; manifest build (`engine/manifest.py`) + stempel build ID di
   PNG/JSON.
2. **4B** — profil genggam (`engine/grip.py`, data per tipe benda), pemisahan logis/fisik/presentasi di Director +
   residual dicatat, jangkar kursi dunia, jadwal transisi reach→grip→lift→carry→place→release→retract.
3. **4C** — state performa terpisah (emosi, mata, mulut, kepala, gestur) + kedip di semua emosi, pandangan berbasis
   target dengan kemiringan kepala, variasi ber-seed.
4. **4D** — A/B alpha (DITHERED/BLENDED/threshold × 32/64), grading per shot + metrik luminans, lampu, solver kamera.
5. **4E** — validator: status PASS/WARN/FAIL/NOT_TESTED, cakupan dialog, genggam layar, temporal.
6. Generalisasi — cerita alternatif (ambil/taruh/serah), lingkungan lain, tokoh lain, siang.

Setiap tahap: still diagnostik lokal → klip pendek (Colab) → validator → inspeksi manual. Render penuh hanya di akhir.
