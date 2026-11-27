"""Phase 4.1-C1: rim 2D tokoh -- arah & kekuatan per frame (Python, dapat diperiksa) -> properti root tokoh
'rim<i>_u', 'rim<i>_v', 'rim<i>_k' (dikunci per frame) -> driver di node 'rim<i>_*' setiap material sprite.

  L        = arah ke lampu (titik: posisi lampu - titik dada tokoh; arah: vektor tetap matahari/bulan)
  belakang = clamp(-dot(L, arah_ke_kamera) + 0.25, 0, 1)   -> lampu di depan tokoh = key, bukan rim (0)
  jatuh    = min(1, kuat / jarak^2)  (titik) | 1 (arah)
  k        = belakang x jatuh x gain
  (u, v)   = arah L di bidang sprite (sumbu lokal x/z objek 'cermin', sudah termasuk cermin), dinormalkan
Tanpa nama tokoh/cerita. Laporan ringkas dikembalikan untuk interaksi.json."""
import math

import bpy
from mathutils import Vector


def bake(rigs, rims, cam, end, step=1):
    if not rims:
        return {}
    sc = bpy.context.scene
    keys = {r.c["name"]: [] for r in rigs}
    for f in range(1, end + 1, step):
        sc.frame_set(f)
        C = cam.matrix_world.translation
        for r in rigs:
            mir = r.mirror
            Mw = mir.matrix_world
            P = Mw.translation + Vector((0, 0, 0.9 * r.c["height"] * 0.75))
            to_cam = (C - P).normalized()
            inv = Mw.to_3x3().inverted_safe()
            row = []
            for rim in rims[:2]:
                if rim["jenis"] == "titik":
                    Lv = Vector(rim["pos"]) - P
                    d2 = max(0.25, Lv.length_squared)
                    fall = min(1.0, rim["kuat"] / d2)
                else:
                    Lv = Vector(rim["arah"]); fall = 1.0
                L = Lv.normalized()
                back = max(0.0, min(1.0, -L.dot(to_cam) + 0.25))
                lo = inv @ L
                n2 = math.hypot(lo.x, lo.z)
                u, v = (lo.x / n2, lo.z / n2) if n2 > 1e-4 else (0.0, 0.0)
                row.append((u, v, back * fall * rim.get("gain", 1.0)))
            keys[r.c["name"]].append((f, row))
    rep = {}
    for r in rigs:
        root = r.root
        for f, row in keys[r.c["name"]]:
            for i, (u, v, k) in enumerate(row):
                for nm, val in (("u", u), ("v", v), ("k", k)):
                    root[f"rim{i}_{nm}"] = val
                    root.keyframe_insert(f'["rim{i}_{nm}"]', frame=f)
        # driver di setiap material sprite tokoh
        for o in bpy.data.objects:
            if not o.name.startswith(r.c["name"] + "_") or o.type != "MESH" or not o.active_material:
                continue
            nt = o.active_material.node_tree
            for n in nt.nodes:
                if n.type == "VALUE" and n.label.startswith("rim"):
                    fc = n.outputs[0].driver_add("default_value")
                    dr = fc.driver; dr.type = "AVERAGE"
                    var = dr.variables.new(); var.type = "SINGLE_PROP"
                    var.targets[0].id_type = "OBJECT"; var.targets[0].id = root
                    var.targets[0].data_path = f'["{n.label}"]'
        ks = [row[i][2] for _, row in keys[r.c["name"]] for i in range(len(row))]
        rep[r.c["name"]] = {"k_maks": round(max(ks, default=0), 3), "k_rata2": round(sum(ks) / max(1, len(ks)), 3),
                            "frame_rim_aktif": sum(1 for _, row in keys[r.c["name"]] if any(x[2] > 0.05 for x in row))}
    return rep
