"""Gabung beberapa gambar berdampingan dengan label (dipakai paket review).
  python banding_gambar.py <keluaran.jpg> <tinggi> "<label>=<path>[@x0,y0,x1,y1]" ...
Crop opsional dalam piksel gambar asli."""
import sys

from PIL import Image, ImageDraw, ImageFont

out, H = sys.argv[1], int(sys.argv[2])
tiles = []
for arg in sys.argv[3:]:
    lab, path = arg.split("=", 1)
    box = None
    if "@" in path:
        path, b = path.split("@")
        box = tuple(int(v) for v in b.split(","))
    im = Image.open(path).convert("RGB")
    if box:
        im = im.crop(box)
    im = im.resize((int(im.width * H / im.height), H), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", max(14, H // 32))
    except OSError:
        font = ImageFont.load_default()
    tw = d.textlength(lab, font=font)
    d.rectangle((0, 0, tw + 16, H // 32 + 14), fill=(0, 0, 0))
    d.text((8, 5), lab, fill=(255, 230, 80), font=font)
    tiles.append(im)
W = sum(t.width for t in tiles) + 6 * (len(tiles) - 1)
canvas = Image.new("RGB", (W, H), (20, 20, 20))
x = 0
for t in tiles:
    canvas.paste(t, (x, 0)); x += t.width + 6
canvas.save(out, quality=92)
print(out, canvas.size)
