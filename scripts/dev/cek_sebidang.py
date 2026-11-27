"""Phase 4.2: deteksi kandidat Z-FIGHTING: dua objek mesh berbeda yang punya muka sebidang (jarak bidang < tol) dan
proyeksinya saling tumpang tindih (luas > min_area). Pada render, permukaan seperti itu bergantian tampil per frame
mengikuti goyang kamera (mis. gorden vs kaca jendela uji3 shot 2).
  blender -b <scene.blend> -P scripts/dev/cek_sebidang.py -- <out.json> [tol_m=0.0008] [min_area_m2=0.0004]
Hanya poligon yang menghadap arah berlawanan dari dalam objeknya (muka luar) dan objek yang terlihat di render."""
import json
import sys
from collections import defaultdict

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "sebidang.json"
TOL = float(argv[1]) if len(argv) > 1 else 0.0008
MIN_AREA = float(argv[2]) if len(argv) > 2 else 0.0004
SKIP_PREFIX = ("tanah", "lantai", "jalan", "langit", "dunia")      # bidang besar dasar: ditangani terpisah

dg = bpy.context.evaluated_depsgraph_get()
faces = []                                   # (obj, normal(tuple bulat), d, poly2d bbox, area)
for ob in bpy.context.scene.objects:
    if ob.type != "MESH" or ob.hide_render or not ob.visible_get():
        continue
    if ob.name.lower().startswith(SKIP_PREFIX):
        continue
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ob.matrix_world
    for p in me.polygons:
        if p.area * (mw.to_scale().length / 1.732) ** 2 < MIN_AREA:
            continue
        n = (mw.to_3x3() @ p.normal).normalized()
        c = mw @ p.center
        ax = max(range(3), key=lambda i: abs(n[i]))
        if abs(n[ax]) < 0.999:               # hanya muka sejajar sumbu (kotak set dressing); cukup untuk kasus nyata
            continue
        sgn = 1 if n[ax] > 0 else -1
        if ax == 2 and sgn < 0:              # muka bawah (alas di tanah/meja): tidak terlihat kamera
            continue
        vs = [mw @ me.vertices[i].co for i in p.vertices]
        o = [i for i in range(3) if i != ax]
        lo = (min(v[o[0]] for v in vs), min(v[o[1]] for v in vs))
        hi = (max(v[o[0]] for v in vs), max(v[o[1]] for v in vs))
        faces.append((ob.name, ax, sgn, c[ax], lo, hi))
    ev.to_mesh_clear()

bucket = defaultdict(list)
for f in faces:
    bucket[(f[1], f[2], round(f[3] / TOL))].append(f)
hits = {}
keys = list(bucket)
for k in keys:
    group = bucket[k] + bucket.get((k[0], k[1], k[2] + 1), [])
    for i in range(len(group)):
        for j in range(i + 1, len(group)):
            a, b = group[i], group[j]
            if a[0] == b[0] or abs(a[3] - b[3]) > TOL:
                continue
            w = min(a[5][0], b[5][0]) - max(a[4][0], b[4][0])
            h = min(a[5][1], b[5][1]) - max(a[4][1], b[4][1])
            if w > 0.01 and h > 0.01 and w * h > MIN_AREA:
                key = tuple(sorted((a[0], b[0])))
                hits[key] = max(hits.get(key, 0), round(w * h, 4))
res = sorted(({"objek": list(k), "luas_m2": v} for k, v in hits.items()), key=lambda r: -r["luas_m2"])
json.dump({"tol_m": TOL, "jumlah": len(res), "pasangan": res}, open(OUT, "w"), indent=1)
print("SEBIDANG", len(res), res[:25])
