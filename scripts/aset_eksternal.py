"""Unduh aset eksternal berlisensi (Poly Haven, CC0) ke assets/external/ dan catat sumber + lisensinya.

  .venv/bin/python scripts/aset_eksternal.py          # unduh yang belum ada
  .venv/bin/python scripts/aset_eksternal.py --cek    # hanya tampilkan daftar & status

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

# (id, jenis, kegunaan)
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
]


def _get(url, timeout=60):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _json(url):
    return json.loads(_get(url))


def fetch(aid, kind):
    d = DST / "polyhaven" / aid
    info = _json(f"https://api.polyhaven.com/info/{aid}")
    files = _json(f"https://api.polyhaven.com/files/{aid}")
    got = []
    if kind == "tekstur":
        for mp, keys in (("diff", ("Diffuse", "diff")), ("nor", ("nor_gl",)), ("rough", ("Rough", "rough")), ("arm", ("arm",)),
                         ("disp", ("Displacement",))):
            ent = next((files[k] for k in keys if k in files), None)
            if not ent or "1k" not in ent:
                continue
            e = ent["1k"].get("jpg") or ent["1k"].get("png")
            out = d / f"{mp}.{e['url'].rsplit('.', 1)[1]}"
            if not out.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(_get(e["url"]))
            got.append(out.name)
    else:
        g = files["gltf"]["1k"]["gltf"]
        main = d / Path(g["url"]).name
        if not main.exists():
            main.parent.mkdir(parents=True, exist_ok=True)
            main.write_bytes(_get(g["url"]))
        for rel, ent in g.get("include", {}).items():
            out = d / rel
            if not out.exists():
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(_get(ent["url"]))
        got.append(main.name)
    return {"id": aid, "jenis": kind, "nama": info.get("name"), "penulis": list((info.get("authors") or {}).keys()),
            "lisensi": "CC0 1.0 (Poly Haven)", "sumber": f"https://polyhaven.com/a/{aid}",
            "dimensi_mm": info.get("dimensions"), "berkas": got}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cek", action="store_true")
    a = ap.parse_args()
    if a.cek:
        for aid, kind, use in ASSETS:
            print(("ada  " if (DST / "polyhaven" / aid).exists() else "belum"), kind, aid, "-", use)
        return
    rows = []
    for aid, kind, use in ASSETS:
        print("  unduh", aid, flush=True)
        try:
            r = fetch(aid, kind)
        except Exception as e:                                  # noqa: BLE001
            print("   GAGAL", aid, e, file=sys.stderr)
            continue
        r["kegunaan"] = use
        r["diunduh"] = datetime.date.today().isoformat()
        rows.append(r)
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
