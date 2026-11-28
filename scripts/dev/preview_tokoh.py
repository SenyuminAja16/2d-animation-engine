"""Pratinjau cepat gambar tokoh (tanpa Blender): .venv/bin/python scripts/dev/preview_tokoh.py stories/<nama> out.png [ekspresi...]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PIL import Image
from engine import chars as C
from engine.common import Story

st = Story(sys.argv[1]); out = sys.argv[2]
exprs = sys.argv[3:] or ["neutral", "smile", "talk", "surprised"]
tiles = []
for name, cdef in st.data["tokoh"].items():
    sp = C.normalize(cdef.get("rupa", {}))
    for e in exprs:
        v = {"view": "back"} if e == "back" else {"expr": e}
        if e.startswith("view:"):
            v = {"view": e[5:], "expr": "neutral"}
        im = C.draw_human(sp, v).im.resize((C.W // 2, C.H // 2), Image.LANCZOS)
        bg = Image.new("RGBA", im.size, (90, 100, 120, 255)); bg.alpha_composite(im); tiles.append(bg)
W, H = tiles[0].size
cols = len(exprs)
sheet = Image.new("RGB", (W * cols, H * ((len(tiles) + cols - 1) // cols)))
for i, t in enumerate(tiles):
    sheet.paste(t.convert("RGB"), ((i % cols) * W, (i // cols) * H))
sheet.save(out)

# lapisan rig (termasuk 3/4) bila diminta: PREVIEW_RIG=1
import os
if os.environ.get("PREVIEW_RIG"):
    from engine import rig2d
    tiles = []
    for name, cdef in st.data["tokoh"].items():
        sp = C.normalize(cdef.get("rupa", {}))
        L = rig2d.draw_layers(sp)
        for sfx in ("", "_q"):
            base = Image.new("RGBA", (C.W * C.S, C.H * C.S), (90, 100, 120, 255))
            for ln in ["sepatu_kiri", "sepatu_kanan", "kaki_utuh_kiri", "kaki_utuh_kanan", "tangan_relaxed_kiri_b", "tangan_relaxed_kanan_b", "badan" + sfx, "lengan_utuh_kiri", "lengan_utuh_kanan",
                       "kepala" + sfx, "wajah" + sfx, "mata_open" + sfx, "alis_calm" + sfx, "mulut_smile" + sfx]:
                base.alpha_composite(L[ln].im)
            tiles.append(base.resize((C.W // 2, C.H // 2), Image.LANCZOS))
    sheet = Image.new("RGB", (C.W // 2 * len(tiles), C.H // 2))
    for i, t in enumerate(tiles):
        sheet.paste(t.convert("RGB"), (i * C.W // 2, 0))
    sheet.save(out.replace(".png", "_rig.png"))
