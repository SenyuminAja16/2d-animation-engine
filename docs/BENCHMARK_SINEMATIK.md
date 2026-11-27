# Peningkatan visual sinematik: audit, perubahan, benchmark

Benchmark: `stories/benchmark_warung` ("Satu Bungkus Lagi"). Warung nasi goreng pinggir jalan, malam setelah hujan,
2 tokoh rig 2D (penjual memasak, pembeli ojol duduk makan), properti 3D.
Hasil render: `stories/benchmark_warung/output/benchmark/*.png`. Perbandingan: `output/benchmark_sebelum_sesudah.png`.

## 1. Audit (kondisi awal)
| Area | Masalah | Dampak |
|---|---|---|
| Tokoh | 1 PNG utuh per pose, billboard datar | tidak bisa duduk/makan/memasak; gerak kaku; tidak bisa interaksi dengan benda |
| Tokoh ↔ tanah | tidak ada bayangan kontak, kaki melayang | tokoh terlihat ditempel |
| Material | warna polos | aspal/dinding tampak plastik, tidak ada genangan, retak, atau noda |
| Geometri | kubus tajam tanpa bevel, properti sedikit | tepi tidak menangkap cahaya, adegan miskin detail |
| Cahaya | satu setelan per waktu; volume dunia menyerap sinar matahari di Eevee Next | siang gelap, malam datar tanpa kontras hangat/dingin |
| Kamera | 9 preset, OTS menembus kepala | tidak ada MCU/ECU/tracking/dolly |
| Performa | bpy.ops O(n²) | membangun adegan butuh 9 menit |
| Grading | tidak ada | warna pucat dibanding referensi |

## 2. Perubahan (fitur lama tetap ada)
- **Geometri**: primitif dibuat lewat bmesh (adegan dibangun dalam 3 detik, sebelumnya 9 menit); bevel otomatis; smooth by angle.
- **Material prosedural** (`kit.ground_mat`, `wall_mat`, `roof_mat`, `glass_mat`):
  - noise warna, butiran, retak, genangan yang ikut nilai basah;
  - pola paving, keramik, kayu, bata, genteng;
  - noda dari bawah dan bekas aliran air.
- **8 preset cahaya** (`atmosfer.PRESETS`): cuaca baru `habis_hujan`. Kabut pindah ke kotak volume, jadi matahari tidak lagi terserap.
- **Rig 2D berlapis** (`rig2d.py`, `bl_rig.py`):
  - lapisan kaki, badan, lengan L/R, kepala, mata, alis, mulut;
  - pose duduk, pegang, makan, minum, masak, melirik;
  - benda pegangan, dingklik otomatis, bayangan kontak;
  - kaki menapak tepat di tanah;
  - napas, miring kepala, ayunan lengan saat berjalan.
- **Kamera**: `sedang_dekat` (MCU), `sangat_dekat` (ECU), `ikuti`, `dolly`; OTS dengan tokoh tampak belakang dan peringatan bila terjepit tembok; establishing yang mendarat ke subjek.
- **Aset detail**: `gerobak_makan`, `dingklik`, `meja_lipat`.
- **Grading**: oranye-teal per waktu, saturasi, kontras, sharpen, vignette, grain. Grading yang sama dipakai juga di contact sheet `--cek`.

## 3. Perbandingan dengan referensi
| Aspek | Sebelum | Sesudah | Referensi | Sisa celah |
|---|---|---|---|---|
| Cahaya | malam datar, biru gelap | bohlam hangat menerangi tokoh, ambient dingin, bloom | hangat vs dingin, sangat kontras | latar jauh bisa sedikit lebih gelap |
| Kedalaman | DOF lemah | bokeh lampu, latar blur di MCU/CU | bokeh kuat | ✓ |
| Permukaan | aspal polos | paving, genangan memantulkan lampu | aspal basah bertekstur | tekstur aspal close-up masih bisa lebih kasar |
| Tokoh | billboard | rig berlapis, duduk dan makan, bayangan kontak | sprite 2D + bayangan | gaya tokoh referensi lebih detail (keriput, rompi); identitas tokoh sengaja tidak diubah |
| Kekayaan objek | sedikit | gerobak dengan ±150 detail | sedang | ✓ |

## 4. Langkah berikutnya
1. Bawa `gerobak_makan` dan preset `malam_hujan` ke gang_kampung dan pasar.
2. Tetesan air di kaca jendela; pose lari dan membungkuk; rotasi badan 3/4.
3. Lampu kendaraan (depan, rem, sein) sebagai cahaya nyata pada `motor`.
4. Render video penuh: `.venv/bin/python make.py stories/benchmark_warung`.
