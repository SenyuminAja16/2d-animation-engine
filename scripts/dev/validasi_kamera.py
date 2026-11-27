"""Phase 4.2-C/D: validasi kamera & komposisi (murni Python) dari build/kamera.json + plan.json + interaksi.json.
pakai: python scripts/dev/validasi_kamera.py stories/<cerita> [out.json]
Cek: komposisi_pita (okupansi/headroom/garis mata/letak per tipe shot), wajah_subjek (berpaling/tertutup pada shot
wajah), aksi_dalam_shot (serah-terima di shot yang membingkai kedua tokoh; heuristik)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engine import qa_rules as Q  # noqa: E402


def _eaters(plan, inter):
    """jendela makan/minum per tokoh (plan) + frame kontak cekung/bibir-mulut (interaksi.json)"""
    out = []
    for c in plan["characters"]:
        for a in c.get("rig_acts", []):
            if a["type"] != "eat":
                continue
            f1 = (a.get("taruh") or [a.get("f1", plan["end"])])[0]
            k = []
            kinds = {a.get("benda")} | ({"sendok"} if a.get("benda") in ("piring", "nasi_goreng", "mangkok") else set())
            for n, p in inter.get("props", {}).items():    # benda bisa berpindah tangan: cocokkan JENIS + jendela waktu
                if n.rsplit("_", 2)[0] in kinds:
                    k += [int(f) for f, v in p.get("kontak_mulut_per_frame", {}).items() if v[0] == "kontak" and a["f0"] <= int(f) <= f1]
            out.append({"nama": c["name"], "benda": a.get("benda"), "f0": a["f0"], "f1": f1, "kontak": k})
    return out


def main():
    st = Path(sys.argv[1]); b = st / "build"
    cam = json.loads((b / "kamera.json").read_text())
    plan = json.loads((b / "plan.json").read_text())
    inter = json.loads((b / "interaksi.json").read_text()) if (b / "interaksi.json").exists() else {}
    shots = [dict(s, ke_arah=s.get("ke_arah")) for s in plan["shots"]]
    cek = {"komposisi_pita": Q.composition_bands(cam.get("komposisi", [])),
           "wajah_subjek": Q.subject_face(cam.get("shots", [])),
           "aksi_dalam_shot": Q.action_in_shot(inter.get("serah_terima", []), shots),
           "suapan_dalam_shot": Q.eat_contact_in_shot(_eaters(plan, inter), shots)}
    cnt = {}
    for v in cek.values():
        cnt[v["status"]] = cnt.get(v["status"], 0) + 1
    rep = {"cerita": st.name, "build_id": cam.get("build_id"), "ringkas": cnt, "cek": cek}
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else b / "validasi_kamera.json"
    out.write_text(json.dumps(rep, indent=1))
    print(json.dumps({"cerita": st.name, "ringkas": cnt, **{k: v["status"] for k, v in cek.items()}}))


if __name__ == "__main__":
    main()
