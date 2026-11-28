"""Unduh aset eksternal berlisensi (Poly Haven, CC0) ke assets/external/ dan catat sumber + lisensinya.

  .venv/bin/python scripts/aset_eksternal.py               # unduh yang belum ada
  .venv/bin/python scripts/aset_eksternal.py --cek         # hanya tampilkan daftar & status
  .venv/bin/python scripts/aset_eksternal.py --kit loft    # hanya satu kit (loft | street | streetlife | look)

Semua aset Poly Haven berlisensi CC0 1.0 (domain publik, tanpa atribusi wajib); penulis tetap dicatat.
Hasil: assets/external/polyhaven/<id>/..., assets/external/aset.json, assets/external/LISENSI_ASET.md"""
import argparse
import datetime
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DST = ROOT / "assets" / "external"
UA = {"User-Agent": "anim-pipeline/1.0"}

# (id, jenis, kegunaan[, resolusi, kit])   jenis: tekstur | model | hdri
# Studio visual overhaul (2026-11-28): kit 'loft' (interior modern), 'street' (eksterior urban), 'look' (HDRI langit).
# Hanya aset yang dipakai shot nyata; resolusi seperlunya (bandwidth terbatas, jarak kamera menentukan).
ASSETS = [
    # tekstur PBR 1k (warna, normal GL, kekasaran / ARM)
    ("asphalt_02", "tekstur", "aspal jalan: agregat & retak halus (dicampur genangan prosedural)"),
    ("concrete_pavers_02", "tekstur", "paving trotoar depan ruko"),
    ("damaged_plaster", "tekstur", "plester dinding ruko yang lapuk (normal & kekasaran; warna cat tetap prosedural)"),
    ("rusty_corrugated_iron", "tekstur", "atap seng / kanopi ruko"),
    ("rusty_metal_02", "tekstur", "logam berkarat: rangka gerobak, tiang, pagar"),
    # model glTF 1k
    ("exterior_aircon_unit", "model", "unit luar AC di dinding ruko"),
    ("potted_plant_01", "model", "tanaman pot depan ruko"),
    ("potted_plant_02", "model", "tanaman pot depan ruko"),
    ("potted_plant_04", "model", "tanaman pot depan ruko"),
    ("plastic_crate_01", "model", "krat plastik di samping gerobak"),
    ("plastic_bottle_gallon", "model", "galon air di warung"),
    # ---- kit 'loft' (engine/sets/modern_apartment.py, visual overhaul)
    ("laminate_floor_02", "tekstur", "lantai kayu laminasi apartemen", "2k", "loft"),
    ("white_plaster_02", "tekstur", "dinding plester halus apartemen (normal & kekasaran; warna cat dari opsi)", "1k", "loft"),
    ("marble_01", "tekstur", "meja dapur marmer", "1k", "loft"),
    ("fabric_pattern_07", "tekstur", "karpet tenun ruang tamu", "1k", "loft"),
    ("sofa_02", "model", "sofa kulit ruang tamu (hero)", "1k", "loft"),
    ("modern_arm_chair_01", "model", "kursi lengan kayu-kulit", "1k", "loft"),
    ("mid_century_lounge_chair", "model", "kursi santai mid-century", "1k", "loft"),
    ("modern_coffee_table_01", "model", "meja kopi beton-kayu", "1k", "loft"),
    ("side_table_01", "model", "meja samping kayu", "1k", "loft"),
    ("modern_wooden_cabinet", "model", "bufet / konsol TV", "1k", "loft"),
    ("modern_ceiling_lamp_01", "model", "lampu gantung bola (practical)", "1k", "loft"),
    ("desk_lamp_arm_01", "model", "lampu meja lengan oranye (aksen warna, practical)", "1k", "loft"),
    ("book_encyclopedia_set_01", "model", "deretan buku rak", "1k", "loft"),
    ("ceramic_vase_01", "model", "vas keramik putih", "1k", "loft"),
    ("ceramic_vase_03", "model", "vas keramik tinggi", "1k", "loft"),
    ("throw_pillows_01", "model", "bantal sofa motif (aksen warna)", "1k", "loft"),
    ("hanging_picture_frame_02", "model", "bingkai lukisan dinding", "1k", "loft"),
    ("wooden_display_shelves_01", "model", "rak kubus kayu", "1k", "loft"),
    ("planter_pot_clay", "model", "pot tanah liat", "1k", "loft"),
    # ---- kit 'street' (engine/sets/city_street.py, visual overhaul)
    ("red_brick_03", "tekstur", "fasad bata", "1k", "street"),
    ("modular_urban_apartments_facade", "model", "fasad apartemen modular (jendela, pintu, panel)", "1k", "street"),
    ("modular_fire_escape", "model", "tangga darurat besi di fasad", "1k", "street"),
    ("street_lamp_01", "model", "lampu jalan klasik", "1k", "street"),
    ("fire_hydrant", "model", "hidran trotoar", "1k", "street"),
    ("metal_trash_can", "model", "tong sampah logam", "1k", "street"),
    ("utility_box_01", "model", "kotak utilitas listrik", "1k", "street"),
    ("water_manhole_cover", "model", "tutup manhole", "1k", "street"),
    ("modular_street_seating", "model", "bangku jalan", "1k", "street"),
    ("rollershutter_door", "model", "pintu gulung toko", "1k", "street"),
    ("security_light", "model", "lampu dinding (practical)", "1k", "street"),
    ("outdoor_table_chair_set_01", "model", "teras kafe: meja lipat kayu + 2 kursi", "1k", "streetlife"),
    ("standing_chalkboard_01", "model", "papan kapur A-frame (teks cerita)", "1k", "streetlife"),
    ("planter_box_01", "model", "pot kayu panjang untuk bunga/semak", "1k", "streetlife"),
    ("wooden_crate_02", "model", "peti buah di depan toko", "1k", "streetlife"),
    ("food_apple_01", "model", "buah: apel (lapak buah)", "1k", "streetlife"),
    ("food_lime_01", "model", "buah: jeruk nipis (lapak buah)", "1k", "streetlife"),
    ("food_pomegranate_01", "model", "buah: delima (lapak buah)", "1k", "streetlife"),
    ("food_kiwi_01", "model", "buah: kiwi (lapak buah)", "1k", "streetlife"),
    ("flower_gazania", "model", "bunga oranye (toko bunga, pot)", "1k", "streetlife"),
    ("flower_ursinia", "model", "bunga kuning (toko bunga, pot)", "1k", "streetlife"),
    ("cardboard_box_01", "model", "kardus pengiriman", "1k", "streetlife"),
    ("trashbag", "model", "kantong sampah di trotoar", "1k", "streetlife"),
    ("hand_truck", "model", "troli barang kurir", "1k", "streetlife"),
    ("plastic_crate_02", "model", "krat plastik", "1k", "streetlife"),
    ("island_tree_02", "model", "pohon jalan (zaitun) di lubang pohon", "1k", "streetlife"),
    # ---- kit 'look' (HDRI: langit eksterior + pemandangan jendela + pantulan)
    ("canary_wharf", "hdri", "langit siang kota: pemandangan jendela & cahaya langit", "2k", "look"),
    ("the_sky_is_on_fire", "hdri", "langit senja dramatis (jalan kota sore)", "2k", "look"),
    ("shanghai_bund", "hdri", "kota malam: pemandangan jendela malam & pantulan", "2k", "look"),
    ("kloofendal_48d_partly_cloudy_puresky", "hdri", "langit biru berawan tanpa tanah (pure sky): eksterior pagi/siang", "2k", "look"),
]


def _get(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _json(url):
    return json.loads(_get(url))


def _save(url, out):
    """unduh ke berkas .part lalu ganti nama (unduhan terputus tidak meninggalkan berkas rusak)"""
    if out.exists():
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    tmp.write_bytes(_get(url, timeout=600))
    tmp.rename(out)


def fetch(aid, kind, res="1k"):
    d = DST / "polyhaven" / aid
    info = _json(f"https://api.polyhaven.com/info/{aid}")
    files = _json(f"https://api.polyhaven.com/files/{aid}")
    got = []
    if kind == "hdri":
        e = files["hdri"][res]["hdr"]
        out = d / f"{aid}_{res}.hdr"
        _save(e["url"], out)
        got.append(out.name)
    elif kind == "tekstur":
        for mp, keys in (("diff", ("Diffuse", "diff", "col_1")), ("nor", ("nor_gl",)), ("rough", ("Rough", "rough")), ("arm", ("arm",)),
                         ("disp", ("Displacement",))):
            ent = next((files[k] for k in keys if k in files), None)
            r_ = res if mp in ("diff", "nor") else "1k"                 # peta detail kasar cukup 1k
            if not ent or r_ not in ent:
                continue
            e = ent[r_].get("jpg") or ent[r_].get("png")
            out = d / f"{mp}.{e['url'].rsplit('.', 1)[1]}"
            _save(e["url"], out)
            got.append(out.name)
    else:
        g = files["gltf"][res]["gltf"]
        main = d / Path(g["url"]).name
        for rel, ent in g.get("include", {}).items():               # tekstur dulu, .gltf terakhir = penanda lengkap
            _save(ent["url"], d / rel)
        _save(g["url"], main)
        got.append(main.name)
    return {"id": aid, "jenis": kind, "nama": info.get("name"), "penulis": list((info.get("authors") or {}).keys()),
            "lisensi": "CC0 1.0 (Poly Haven)", "sumber": f"https://polyhaven.com/a/{aid}",
            "dimensi_mm": info.get("dimensions"), "berkas": got, "resolusi": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cek", action="store_true")
    ap.add_argument("--kit", default=None, help="hanya aset kit ini (loft | street | streetlife | look)")
    a = ap.parse_args()
    items = [(t + (None, None))[:5] for t in ASSETS]
    if a.kit:
        items = [t for t in items if t[4] == a.kit]
    if a.cek:
        for aid, kind, use, res, kit in items:
            print(("ada  " if _complete(aid, kind) else "belum"), kind, res or "1k", kit or "-", aid, "-", use)
        return
    # catatan lama digabung (unduhan yang gagal kali ini tidak menghapus catatan aset yang sudah ada)
    old = {r["id"]: r for r in (json.loads((DST / "aset.json").read_text()) if (DST / "aset.json").exists() else [])}
    for aid, kind, use, res, kit in items:
        if _complete(aid, kind) and aid in old:
            continue
        print("  unduh", aid, res or "1k", flush=True)
        try:
            r = fetch(aid, kind, res or "1k")
        except Exception as e:                                  # noqa: BLE001
            print("   GAGAL", aid, e, file=sys.stderr, flush=True)
            continue
        r["kegunaan"] = use
        r["diunduh"] = datetime.date.today().isoformat()
        if kit:
            r["kit"] = kit
        old[aid] = {**old.get(aid, {}), **r}
        _write(old)
    _write(old)


def _complete(aid, kind):
    d = DST / "polyhaven" / aid
    if not d.exists():
        return False
    if kind == "model":
        return any(d.glob("*.gltf"))
    if kind == "hdri":
        return any(d.glob("*.hdr"))
    return any(d.glob("diff.*"))


def _write(recs):
    order = [t[0] for t in ASSETS]
    rows = sorted(recs.values(), key=lambda r: order.index(r["id"]) if r["id"] in order else 999)
    DST.mkdir(parents=True, exist_ok=True)
    (DST / "aset.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    lines = ["# Aset eksternal & lisensi", "",
             "Semua aset di folder ini berasal dari Poly Haven (https://polyhaven.com) dengan lisensi **CC0 1.0**",
             "(domain publik: boleh dipakai, diubah, dan didistribusikan tanpa atribusi). Penulis tetap dicatat.",
             "Dibuat otomatis oleh `scripts/aset_eksternal.py`.", "",
             "| ID | Jenis | Nama | Penulis | Lisensi | Sumber | Dipakai untuk | Diunduh |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| `{r['id']}` | {r['jenis']} | {r['nama']} | {', '.join(r['penulis'])} | {r['lisensi']} | {r['sumber']} | {r['kegunaan']} | {r['diunduh']} |")
    lines += ["", "Aset prosedural (dibuat kode, tanpa lisensi pihak ketiga): ruko, rolling door, neon, gerobak, motor,",
              "dingklik, meja lipat, nasi goreng, hujan, uap, api gas: lihat `engine/sets/kit.py` dan `engine/blender_build.py`."]
    (DST / "LISENSI_ASET.md").write_text("\n".join(lines) + "\n")
    print("selesai:", len(rows), "aset ->", DST)


if __name__ == "__main__":
    main()
