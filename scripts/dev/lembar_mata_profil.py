"""Phase 4.1-B: lembar diagnostik keadaan mata (fokus-bawah / ngantuk / sedih / kedip / senyum-tutup) dan tampak
profil untuk beberapa tokoh, disusun dari lapisan sprite rig (chars/<tokoh>/*.png + rig.json). Tanpa Blender.
Pakai: python3 scripts/dev/lembar_mata_profil.py <keluaran.png> <story_dir>[:tokoh,...] ..."""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

STATES = [("open", "calm", "flat", "terbuka"), ("bawah", "fokus", "flat", "fokus ke bawah"),
          ("ngantuk", "calm", "flat", "ngantuk"), ("sedih", "sad", "frown", "sedih"),
          ("closed", "calm", "flat", "kedip"), ("happy", "soft", "smile", "senyum tutup")]


def compose(cdir, meta, names, box):
    W, H = meta["canvas"]
    res = meta["res"]
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for n in names:
        p = cdir / f"{n}.png"
        if not p.exists():
            continue
        x0, y0, x1, y1 = meta["crops"][n]
        lay = Image.open(p).convert("RGBA").resize((int(x1 - x0), int(y1 - y0)), Image.LANCZOS)
        im.alpha_composite(lay, (int(x0), int(y0)))
    return im.crop(box)


def main():
    out = Path(sys.argv[1])
    rows = []
    for arg in sys.argv[2:]:
        sd, _, only = arg.partition(":")
        cdirs = sorted(p for p in (Path(sd) / "build" / "chars").iterdir() if (p / "rig.json").exists())
        for cd in cdirs:
            if only and cd.name not in only.split(","):
                continue
            rows.append(cd)
    box = (150, 80, 850, 900)
    cw, ch = 210, 246
    sheet = Image.new("RGB", (cw * len(STATES) * 2 + 120, ch * len(rows) + 40), (238, 238, 232))
    dr = ImageDraw.Draw(sheet)
    for j, (e, b, m, lab) in enumerate(STATES):
        for k, sfx in enumerate(("", "_s")):
            dr.text((120 + (j * 2 + k) * cw + 8, 10), f"{lab}{' (profil)' if sfx else ''}", fill=(20, 20, 20))
    for i, cd in enumerate(rows):
        meta = json.loads((cd / "rig.json").read_text())
        dr.text((8, 40 + i * ch + ch // 2), cd.name, fill=(20, 20, 20))
        for j, (e, b, m, lab) in enumerate(STATES):
            for k, sfx in enumerate(("", "_s")):
                names = [f"badan{sfx}", f"kepala{sfx}", f"wajah{sfx}", f"mata_{e}{sfx}", f"alis_{b}{sfx}", f"mulut_{m}{sfx}"]
                im = compose(cd, meta, names, box).resize((cw - 6, ch - 6), Image.LANCZOS)
                bg = Image.new("RGBA", im.size, (250, 250, 246, 255)); bg.alpha_composite(im)
                sheet.paste(bg.convert("RGB"), (120 + (j * 2 + k) * cw, 40 + i * ch))
    sheet.save(out)
    print("lembar:", out, len(rows), "tokoh")


if __name__ == "__main__":
    main()
