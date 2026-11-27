# Pembuat Video Animasi 2.5D (gaya Shorts)

Tulis cerita dalam satu file `story.yaml`, lalu satu perintah membuat video vertikal 1080×1920:
narasi suara AI → tokoh 2D → adegan 3D Blender → render → musik & efek suara → subtitle → MP4.

## Mulai cepat

```bash
cd ~/Documents/2d-animation
.venv/bin/python make.py baru cerita_saya          # salin template ke stories/cerita_saya/story.yaml
# ... edit stories/cerita_saya/story.yaml ...
.venv/bin/python make.py stories/cerita_saya --cek        # ±1 menit: contact sheet 1 frame per shot
.venv/bin/python make.py stories/cerita_saya --pratinjau  # ±5-10 menit: video kasar 540p untuk cek timing
.venv/bin/python make.py stories/cerita_saya              # ±1 menit render per detik video: hasil final
```

Perintah tambahan:
```bash
.venv/bin/python make.py stories/cerita_saya --frame 120,300        # still resolusi penuh (64 sampel) di GPU laptop
.venv/bin/python make.py stories/cerita_saya --klip 159-281 --colab # tes animasi pendek (video + suara + subtitle)
.venv/bin/python make.py stories/cerita_saya --colab                # render video di GPU Google Colab
.venv/bin/python make.py --colab-stop                               # matikan VM Colab (VM menganggur tetap memakai compute unit)
COLAB_SESSION=anim2d_b .venv/bin/python scripts/dev/colab_bantu.py stories/cerita_saya   # sesi Colab ke-2 (render mundur, paralel)
```
- Still selalu dirender di laptop. Hanya video yang dikirim ke Colab.
- `--frame` menyimpan still ke `output/still/`, dan `--klip` menyimpan `<nama>_klip_A_B.mp4`.
- Sesi Colab kedua merender dari frame terakhir mundur ke folder frame yang sama, sementara `--colab` maju dari depan. Masing-masing melewati frame yang sudah dibuat sesi lain, dan sesi kedua dimatikan otomatis setelah selesai.
- Di satu GPU, `COLAB_WORKERS` (bawaan 3) mengatur jumlah proses Blender, tapi tambahannya kecil.

Hasil ada di `stories/<nama>/output/`:
- `<nama>_cek.png`: contact sheet, berisi nomor shot, jenis kamera, dan waktu mulai
- `<nama>_pratinjau.mp4`: video pratinjau
- `<nama>.mp4`: video final

Contoh lengkap:
- `stories/peluit/`: "Peluit Jam Satu Pagi"
- `stories/helm_kedua/`: sama dengan template

### Alur kerja yang disarankan
1. Tulis `narasi` dulu, lalu jalankan `--cek`. Langkah ini sekaligus membuat suara narasi.
2. Susun `shot` dan `aksi` dengan cue kata (lihat di bawah). Ulangi `--cek` sampai semua sudut kamera bagus.
3. Jalankan `--pratinjau` untuk mengecek gerakan dan timing ekspresi.
4. Jalankan tanpa opsi untuk video final.

Langkah yang tidak berubah dilewati otomatis: suara dan gambar tokoh di-cache, dan render melanjutkan frame yang sudah ada.
Untuk menjalankan langkah tertentu saja: `--langkah audio,subtitle,video`.
Daftar langkah: `suara, tokoh, rencana, adegan, render, audio, subtitle, video`.

---

## Cue: menunjuk waktu lewat kata

Hampir semua waktu ditulis sebagai **cue**, jadi tidak perlu menghitung detik. Kalau narasi diubah, timing ikut menyesuaikan.

| Cue | Artinya |
|---|---|
| `s2` | awal baris narasi `s2` |
| `"s2:meniup"` | saat kata "meniup" mulai diucapkan di baris s2 |
| `"s3:tidak#2"` | kemunculan ke-2 kata "tidak" di baris s3 |
| `"s5:itu.end"` | saat kata "itu" **selesai** diucapkan |
| `"s2:pak-0.1"` / `"s3+0.4"` | geser maju/mundur sekian detik |
| `end` | akhir video |
| `12.5` | detik ke-12,5 |

Cue yang memakai `:` `#` `+` `-` sebaiknya ditulis dalam tanda kutip.

---

## Referensi `story.yaml`

### Umum
```yaml
judul: Judul Video
suara: id-ID-ArdiNeural     # id-ID-ArdiNeural (pria) | id-ID-GadisNeural (wanita)
kecepatan: "-5%"            # kecepatan bicara
nada: "+0Hz"                # tinggi suara, mis. "-5Hz"
jeda: 0.45                  # jeda sesudah tiap baris (detik)
```

### `narasi`
```yaml
narasi:
  - {id: s1, teks: "Kalimat narasi."}
  - {id: s2, teks: "Dialog tokoh perempuan?", suara: id-ID-GadisNeural, jeda: 0.6}
```

### `latar`: lokasi + waktu + cuaca + properti
Tiga kunci utama bisa dikombinasikan bebas, jadi 5 lokasi × 4 waktu × 5 cuaca = 100 suasana berbeda:
```yaml
latar:
  lokasi: gang_kampung     # jalan_kota | gang_kampung | desa_sawah | pasar | dalam_rumah
  waktu: senja             # pagi | siang | senja | malam
  cuaca: hujan             # cerah | mendung | hujan | habis_hujan | kabut
  cahaya: malam_hujan      # (opsional) paksa preset cahaya, lihat tabel di bawah
  acak: 12                 # ganti angka -> susunan rumah/ruko/warna berbeda
```
Waktu dan cuaca otomatis mengatur:
- langit, matahari atau bulan, awan, dan bintang
- kabut, genangan, dan butiran hujan
- lampu jalan, jendela, dan neon (menyala hanya saat senja atau malam)
- terang tokoh dan suara latar bawaan
- warna akhir video

Preset cahaya dipilih otomatis dari waktu + cuaca + dalam/luar ruangan. Bisa dipaksa dengan `cahaya:`.

Kunci tambahan untuk suasana larut malam (khusus `jalan_kota`):
```yaml
  toko_buka: 0.25        # porsi papan neon yang menyala (0..1); sisanya toko tutup
  terang_neon: 0.5       # pengali terang neon
  jendela_nyala: 0.2     # porsi jendela lantai atas yang menyala
  terang_jendela: 0.6    # pengali terang jendela
  bloom: {kuat: 0.35, ukuran: 0.4}   # bloom kompositor (juga bisa per shot: bloom: ...)
  tokoh_cahaya: {ambien: [0.66, 0.7, 0.82], gain: 2.0, batas: 1.0, tint_lampu: 0.35}  # respons cahaya shader tokoh
```

| Preset | Dipakai untuk | Ciri |
|---|---|---|
| `pagi_cerah` | pagi | matahari rendah kekuningan, bayangan panjang |
| `siang_cerah` | siang cerah | matahari tinggi, kontras kuat |
| `siang_mendung` | siang/pagi mendung atau hujan | cahaya lembut tanpa bayangan tegas, kabut tipis |
| `senja_emas` | senja | golden hour oranye, rim light |
| `malam_cerah` | malam cerah | bulan sebagai rim light dingin, lampu praktis hangat |
| `malam_hujan` | malam hujan / habis_hujan | ambient biru dingin + lampu hangat, kabut lembap |
| `dalam_hangat` | dalam rumah malam/senja | lampu tungsten hangat |
| `dalam_sejuk` | dalam rumah siang | cahaya jendela kebiruan |

`habis_hujan`: aspal basah dengan genangan yang memantulkan lampu, udara lembap, tetapi tanpa butiran hujan.

| Lokasi | Gambaran | Tempat tokoh (x) | Opsi khusus |
|---|---|---|---|
| `jalan_kota` | jalan raya, trotoar, ruko warna-warni, neon, lampu jalan | aspal −4..4, trotoar ±4..±7 (tinggi 0.15) | `nama_toko`, `neon`, `warna_warni`, `lampu_kiri`/`lampu_kanan` (posisi Y tiang), `lampu_berkedip`, `lampu_hias`, `umbul_umbul`, `hiasan` |
| `gang_kampung` | gang sempit, rumah petak pastel, selokan, tiang listrik + kabel, jemuran | −1.6..1.6 | `jemuran` (true/false/daftar Y), `tiang_listrik`, `lampu_hias`, `umbul_umbul`, `hiasan` |
| `desa_sawah` | jalan tanah, sawah padi, pohon kelapa, gubuk, gunung | jalan −1.5..1.5, rumput ±1.6..±2.4 | `padi` (hijau/kuning/muda/tidak), `kepadatan_padi`, `jumlah_kelapa`, `gubuk`, `rumah_desa`, `tiang_listrik`, `kunang` |
| `pasar` | lorong pasar beratap, lapak buah & barang, terpal warna-warni | −2.3..2.3 | `nama_pasar`, `spanduk` (daftar Y), `lampu_hias` |
| `dalam_rumah` | ruangan 8.4 × 17 m, jendela berpemandangan, pintu, lampu gantung | −3.9..3.9, y −11..4.5 | `isi` (ruang_tamu/dapur/kamar/kosong), `lantai` (keramik/kayu), `warna_dinding`, `warna_gorden` |

Kunci umum lainnya:

| Kunci | Default | Keterangan |
|---|---|---|
| `basah` | dari waktu/cuaca | 0 kering … 1 banyak genangan |
| `kabut` | dari waktu/cuaca | kepekatan kabut, mis. 0.01 |
| `cahaya_langit` | malam 0.75 … siang 1.0 | terang cahaya sekitar dari langit; kecilkan untuk bayangan lebih gelap/dramatis |
| `hujan_lebat` | 1.0 | pengali kepadatan hujan (0.3 gerimis … 2 deras) |
| `bulan`, `bintang`, `awan` | true | |
| `warna_langit`, `warna_cakrawala` | dari waktu | nama warna atau `#rrggbb` |
| `efek` | `[ngengat, daun, debu]` | Efek hanya muncul pada kondisi yang cocok: `ngengat` di lampu saat malam, `daun` jatuh di luar ruangan (tidak saat hujan), `debu` melayang di dalam ruangan saat siang |
| `properti` | | daftar benda, lihat tabel berikut |

Nama lama `jenis: jalan_malam` masih berlaku. Artinya `lokasi: jalan_kota, waktu: malam`.
Kamera otomatis menyesuaikan lokasi:
- tidak menembus tembok gang atau ruangan
- tidak melewati langit-langit
- di dalam ruangan, shot pembuka dan penutup tidak terbang ke langit

Properti (`{jenis: ..., posisi: [x, y], ...}`). `arah` (derajat) memutar benda, dan `warna` berlaku untuk kebanyakan benda:

| Kelompok | jenis | opsi tambahan |
|---|---|---|
| Kendaraan | `motor`, `mobil`, `sepeda` | `warna`, `arah`, `lampu_nyala` |
| Jualan | `gerobak` | `tulisan`, `warna`, `jam: "01:00"` (subjek `gerobak.jam`), `uap` |
| Jualan (detail) | `gerobak_makan` | gerobak nasi goreng lengkap: etalase kaca berisi bahan, kompor + api biru berkedip, wajan, botol kecap/saus, tumpukan piring, termos, tabung gas, kanopi bergaris + rumbai, spanduk, kerupuk gantung, 2 bohlam yang benar-benar menerangi. Opsi `tulisan`, `warna`, `tinggi_meja`, `bangku`, `menu`, `ember`. Subjek `<nama>.wajan` |
| Duduk | `dingklik`, `meja_lipat` | dingklik plastik (`warna`, `tinggi`); meja lipat dengan gelas teh (`gelas: 2`) |
| | `warung` | `tulisan`, `warna` |
| | `lapak`, `payung_pasar`, `keranjang`, `peti`, `karung` | `jumlah` (untuk `peti` dan `karung`) |
| Jalan | `rambu_parkir`, `garis_parkir` (`jumlah`), `tong_sampah`, `pot_tanaman`, `bangku`, `tiang_listrik`, `pagar` (`panjang`) | |
| Alam/desa | `pohon` (`ukuran`), `pohon_kelapa` (`tinggi`), `batu`, `gubuk`, `orang_orangan`, `pos_ronda` (`tulisan`) | |
| | `jemuran` | `sampai_x`, `tinggi` |
| Rumah | `meja` (`ukuran: [panjang, lebar]`, `isi`), `kursi`, `sofa`, `tv` (`nyala`), `lemari`, `kasur`, `karpet` | |
| | `kompor` (`menyala`, ada uap), `kulkas`, `galon`, `rak`, `ember` | |
| | `lampu_gantung`, `lampu_meja`, `jam_dinding` | |

Tambahkan `nama: xxx` kalau ada dua properti sejenis, supaya kamera bisa membidik salah satunya.

### `tokoh`
```yaml
tokoh:
  udin:
    posisi: [-4.9, 1.2]       # [x, y]
    tinggi: 1.75              # meter (anak-anak ~1.3)
    diam: neutral             # pose saat tidak ada aksi (mis. 'back' = tampak belakang)
    tampil: ["s3", "s5"]      # opsional: hanya terlihat di rentang ini
    rupa:
      kulit: sawo             # terang | langsat | sawo | gelap
      rambut: [cepak, abu]    # cepak | poni | panjang | sanggul | botak
      hijab: tosca            # (menggantikan rambut)
      topi: [topi, biru]      # topi | peci | helm | caping | kupluk
      baju: putih
      celana: biru_tua
      rompi: oranye           # rompi parkir dengan strip reflektif
      jaket: ojol             # jaket berresleting (menutupi baju)
      celemek: coklat
      dress: tosca            # gaun/seragam terusan
      sepatu: hitam
      handuk: hijau
      tas: coklat             # tas selempang
      kumis: true
      kacamata: true
      tangan: pinggang        # pose tangan kanan saat diam: turun | pinggang
      alat: peluit            # menambah pose meniup peluit
      umur: tua               # kerut halus wajah (otomatis bila rambut abu)
    hadap: gerobak            # arah BADAN di dunia: nama tokoh/properti, [x, y], sudut (derajat), atau 'kamera'
  meong:
    jenis: kucing
    warna: oranye
    posisi: [-3, 2.5]
```
Nama warna: putih, hitam, abu, abu_muda, merah, merah_tua, biru, biru_tua, biru_muda, navy, hijau, hijau_tua, ojol, kuning, oranye, coklat, coklat_tua, krem, tosca, ungu, pink, emas. Kode `#rrggbb` juga bisa dipakai.

Setiap manusia otomatis punya varian:
- Ekspresi: `neutral, blink, talk, smile, smiletalk, sad, sadtalk, angry, angrytalk, surprised, surprisedtalk, look`
- Pose: `point, pointtalk, wave, wavetalk`
- Jalan: `walkA-D`, tampak belakang `back, back_walkA-D`
- Peluit: `whistle, whistle2` (hanya kalau `alat: peluit`)

**Arah hadap & tampak**: tokoh ber-rig punya arah badan sendiri (`hadap`, bisa diganti per aksi). Setiap frame, sudut antara arah badan dan kamera menentukan tampaknya: depan, 3/4 kiri/kanan (dicerminkan), atau belakang. Pergantian tampak diberi filter supaya tidak berkedip. Kamera preset (`sedang`, `dekat`, …) otomatis ditempatkan di depan wajah tokoh dan tetap di satu sisi garis aksi (aturan 180°).

Tips: **jangan menaruh tokoh tepat di belakang tiang lampu.** Taruh tokoh di Y sedikit lebih kecil dari Y lampu (misalnya lampu 1.5, tokoh 0.6–1.2). Langkah `rencana` akan memberi PERINGATAN kalau tiang menghalangi kamera.

### `shot`
Setiap shot dimulai pada `mulai` dan berakhir saat shot berikutnya dimulai. Idealnya ganti shot setiap 2–3 detik.
```yaml
shot:
  - {mulai: s1, kamera: pembuka, subjek: udin}
  - {mulai: "s1:ada", kamera: sedang, subjek: udin, gerak: [maju, zoom]}
  - {mulai: s5, kamera: lewat_bahu, subjek: udin, ke_arah: perawat}
```
| kamera | isi bingkai | gerak bawaan |
|---|---|---|
| `pembuka` | establishing singkat, turun & mendarat menatap subjek | crane turun |
| `penutup` | menahan subjek (`tahan: 0.6` = porsi durasi), lalu mundur & naik pelan | crane naik |
| `dekat` | wajah (close-up) | maju |
| `sedang` | pinggang ke atas | maju |
| `penuh` | seluruh badan | maju |
| `lebar` | tokoh kecil + jalan | geser kanan |
| `bawah` | dari bawah, menengadah | naik |
| `atas` | dari atas | diam |
| `detail` | close-up properti (`subjek: gerobak.jam`, `motor`, …) | maju |
| `lewat_bahu` | dari belakang bahu `subjek` (tampil membelakangi kamera), membidik `ke_arah`. `bahu: -1` pindah ke bahu satunya | maju |
| `sedang_dekat` | dada ke atas (medium close-up) | maju |
| `sangat_dekat` | mata & mulut (extreme close-up) | maju |
| `ikuti` | tracking: kamera mengikuti tokoh yang berjalan dari samping | |
| `dolly` | kamera bergeser menyamping sambil membidik (`arah: kiri`) | |
| `bebas` | `posisi_kamera: [[x,y,z],[x,y,z]]`, `target: [[…],[…]]` (awal & akhir) | |

Opsi lain:
- `gerak`: `maju, mundur, geser_kiri, geser_kanan, naik, diam, zoom` (zoom cepat di awal shot), `guncang`, `crane_naik, crane_turun`. Bisa digabung dalam bentuk daftar.
- `lensa`: angka, atau `[awal, akhir]`
- `fstop`: makin kecil, latar makin blur
- `jarak`: pengali jarak kamera
- `tinggi`: geser tinggi kamera (m)
- `sudut`: putar posisi kamera (derajat). Untuk tokoh yang punya `hadap`, nilai positif berarti makin ke sisi penonton (lebih serong).
- `ke_arah` pada `penuh`, `sedang`, `lebar`, atau `penutup`: **two-shot**. Kedua subjek masuk bingkai secara seimbang, kamera serong 40° (bawaan) dari garis keduanya di sisi penonton.
- `geser` (khusus `lewat_bahu`): makin besar, kepala di latar depan makin ke tepi bingkai.
- `dari_belakang: true`

Kalau subjeknya sedang berjalan, kamera otomatis mengikutinya. Properti `gerobak_makan` punya subjek tambahan `<nama>.wajan` untuk shot `detail`.
Kalau kamera `lewat_bahu` terjepit tembok, `--cek` memberi peringatan dan saran (`bahu: -1` atau tukar subjek).

### `aksi`
```yaml
aksi:
  - {tokoh: udin, lakukan: meniup, dari: "s1:meniup", sampai: "s1:kosong.end+0.5"}
  - {tokoh: kopi, lakukan: bicara, dari: "s4:buat", sampai: "s4:pak.end", ekspresi: kaget, lalu: diam}
  - {tokoh: perawat, lakukan: jalan, dari: s5, sampai: end, ke: [-5.3, 27], arah: belakang}
```
| lakukan | keterangan |
|---|---|
| `diam, senyum, sedih, marah, kaget, menoleh, menunjuk, melambai` | ganti ekspresi/pose. Tanpa `sampai`, berlaku sampai aksi berikutnya |
| `bicara` | mulut buka-tutup mengikuti kata narasi di rentang itu. `ekspresi`: normal, senyum, sedih, marah, kaget, menunjuk, melambai |
| `meniup` | meniup peluit: garis bunyi bergetar, badan gemetar, bunyi peluit otomatis (`suara: false` untuk mematikan) |
| `jalan` | pindah ke `ke: [x, y]` dengan animasi langkah. `arah`: depan / belakang |
| `sembunyi` / `muncul` | |
| nama varian langsung | mis. `lakukan: wavetalk` |
| `duduk` | duduk; dingklik plastik muncul otomatis di bawahnya (`kursi: tidak` untuk mematikan, `warna_kursi: biru/hijau`) |
| `pegang` / `memegang` | memegang `benda` di depan dada |
| `makan` / `minum` | menyuap dari `benda` ke mulut berulang (minum: default `gelas`) |
| `masak` / `memasak` / `mengaduk` | tangan di atas wajan, mengaduk dengan `benda` (mis. `sutil`) |
| `melirik` | mata melirik ke `arah: kiri/kanan` |
| `hadap` / `menghadap` | ubah arah badan saja, mis. `{tokoh: darto, lakukan: hadap, dari: n4, hadap: jali}`. Kunci `hadap:` juga bisa ditempel di aksi lain |

Aksi rig di atas boleh tumpang tindih dengan `bicara`/ekspresi (mis. duduk + makan + bicara sekaligus).
`tangan: kiri/kanan` memilih tangan (default kanan). `benda`: `gelas, teh, kopi, piring, nasi_goreng, sutil, sendok, hp, kantong, mangkok, helm, bungkus`.

**Rig berlapis v2**:
- Tokoh manusia terdiri dari lapisan terpisah: kaki, badan, lengan atas dan bawah dengan siku, tangan biasa/menggenggam/menunjuk, kepala, mata, alis, mulut. Ada versi depan dan 3/4.
- Lengan memakai IK dua ruas. Saat `masak`, tangan menargetkan wajan di dunia (anchor dari properti `gerobak_makan`), dan ujung sutil mengaduk melingkar di dalam wajan. Tokoh harus berdiri dalam jangkauan wajan (±0.5 m).
- Saat `makan` dengan piring, piring dipegang tangan lain dan sendok bolak-balik ke mulut. `pegang` sesudah `makan` dengan benda yang sama memakai objek yang sama, jadi bendanya tidak hilang.
- Benda pegangan dan dingklik memakai orientasi dunia, jadi tidak ikut berputar mengikuti kamera.
- Tampak belakang memakai gambar utuh. Untuk kembali ke sprite lama per tokoh: `rig: false` di bawah `tokoh.<nama>`.

`lalu:` menentukan ekspresi sesudah `sampai`. Kedip mata dan efek "pop" saat ganti ekspresi ditambahkan otomatis.

### Suara & tampilan
```yaml
musik: {suasana: haru, volume: 0.07}     # haru | ceria | tegang | misteri | tidak
suara_latar: [jangkrik, kota]            # jangkrik | kota | hujan | burung | kodok | keramaian
                                         # (kosongkan -> dipilih otomatis dari waktu, cuaca & lokasi)
efek_suara:
  - {jenis: meong, saat: "s3:tidak#2+0.5", volume: 0.8}
  - {jenis: langkah, saat: n5, durasi: 3}
efek_otomatis: true                      # whoosh di kamera pembuka/penutup, peluit saat 'meniup'
subtitle: {ukuran: 116, garis: 8, posisi: 640, warna_sorot: "#FFD400", maks_kata: 3}   # atau subtitle: false
warna: {saturasi: 1.1, kontras: 1.05, terang: 0, tajam: 0.35, vinyet: 0.45, oranye_teal: 0.7, grain: true}
# grading akhir (bawaan di atas; oranye-teal ikut waktu), berlaku juga di contact sheet & still
```
Efek suara: `peluit, bip, meong, klakson, langkah, ketuk, motor, whoosh_naik, whoosh_turun`.

---

## Struktur folder
```
make.py                 perintah utama
engine/
  common.py             story.yaml, cue waktu
  tts.py                narasi (edge-tts) + timestamp per kata
  chars.py              generator gambar tokoh
  rig2d.py              pecah tokoh jadi lapisan rig + rig.json (pivot, sudut pose lengan)
  bl_rig.py             dijalankan di Blender: rakit & animasikan rig berlapis, benda pegangan, dingklik, bayangan kontak
  palette.py            nama-nama warna
  plan.py               story -> plan.json (frame, preset kamera, jadwal ekspresi)
  blender_build.py      dijalankan di Blender: bangun adegan dari plan.json
  bl_utils.py           helper Blender
  sets/atmosfer.py      waktu & cuaca + 8 preset cahaya (langit, matahari/bulan, kabut volume, hujan)
  sets/kit.py           bangunan, material prosedural (aspal/paving/dinding/genteng), semua properti,
                        aset detail gerobak_makan (etalase kaca, kompor+api, wajan, kerupuk, bohlam)
  sets/jalan_kota.py, gang_kampung.py, desa_sawah.py, pasar.py, dalam_rumah.py   lokasi
  locations.py          data tiap lokasi untuk kamera (batas tembok, tinggi lantai, tiang)
  audio.py              musik, suara latar, efek suara
  captions.py           subtitle
  sets/kit_anchors.py   titik interaksi dunia (wajan, meja, serah) untuk target tangan
  colab/remote.py       render video di GPU Google Colab (Colab CLI), per potongan, lanjut otomatis
  colab/setup_vm.py     pasang Blender + EGL NVIDIA di VM
scripts/dev/preview_tokoh.py   pratinjau tokoh tanpa Blender (PREVIEW_RIG=1: komposit rig)
scripts/dev/colab_bantu.py     sesi Colab kedua untuk render paralel
stories/<nama>/story.yaml   cerita
stories/<nama>/build/       file sementara (boleh dihapus)
stories/<nama>/output/      hasil
```

## Mengembangkan
- **Lokasi baru** (mis. `pantai`):
  1. Buat `engine/sets/pantai.py` dengan fungsi `build(cfg, env, M, avoid)`. Contoh paling ringkas ada di `pasar.py`.
     - `env` berisi `malam`, `gelap`, `basah`, dan `hujan`.
     - `M` berisi material umum.
     - `avoid` adalah daftar posisi tokoh dan properti yang harus dibiarkan kosong.
     - Fungsi ini mengembalikan `{"lamps": [...], "steam": [...], "bulbs": [...]}`.
  2. Daftarkan batas kameranya di `LOCATIONS` dalam `engine/locations.py`.
- **Properti baru**: tambahkan cabang di `build_prop()` (`engine/sets/kit.py`), lalu isi tinggi titik bidik dan ukurannya di `PROP_ANCHOR_Z` dan `PROP_SIZE` (`engine/locations.py`).
- **Gaya rambut/topi baru**: `hair_and_head()` dan `hat()` di `chars.py`. Naikkan `VERSION` supaya PNG lama dibuat ulang.

## Catatan teknis
- Render memakai Blender Eevee + GPU NVIDIA (variabel PRIME offload sudah diatur di `make.py`).
- Render Colab memakai Colab CLI (`~/.local/bin/colab`, sudah login).
  - GPU dicoba berurutan: L4 → T4 → A100 → G4. GPU sering penuh, jadi coba lagi beberapa menit kemudian.
  - Kecepatan kira-kira: T4 ±9–10 detik/frame, A100 ±3,5 detik/frame (1080×1920, 32 sampel).
  - Kernel yang macet karena perintah lama otomatis di-restart.
- Shader tokoh (`char_mat` di `bl_utils.py`) terpisah dari material lain. Responsnya terhadap cahaya dibatasi dan diberi ambient tint per preset (`TOKOH_LOOK` di `atmosfer.py`), supaya kulit konsisten, garis tetap tajam, dan kilau mata tidak hilang.
- Suara narasi memakai layanan edge-tts (butuh internet, teks narasi dikirim ke Microsoft).
- Musik dan efek suara disintesis sendiri, jadi aman dari klaim hak cipta. Font Poppins berlisensi OFL.
