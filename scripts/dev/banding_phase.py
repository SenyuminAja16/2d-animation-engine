"""Tahap C: lembar perbandingan berdampingan (referensi Phase 2 vs hasil baru) per frame benchmark.
  .venv/bin/python scripts/dev/banding_phase.py <folder_ref> <folder_baru> <keluaran.jpg>"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FR = [(60, "establishing"), (120, "two-shot"), (180, "medium Darto"), (212, "detail wajan"), (250, "interaksi makan"),
      (330, "MCU Jali"), (500, "OTS Jali->Darto"), (580, "MCU Darto"), (760, "penutup")]
ref, new, out = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
font = ImageFont.truetype(str(Path(__file__).resolve().parents[2] / "assets/fonts/Poppins-Bold.ttf"), 20)
tw, th = 300, 533
sheet = Image.new("RGB", (tw * 2 * 3 + 20 * 2, (th + 34) * 3), (18, 18, 18))
for i, (f, lab) in enumerate(FR):
    a = next(iter(ref.glob(f"*{f:04d}*.png")), None)
    b = new / f"f_{f:04d}.png"
    x0, y0 = (i % 3) * (tw * 2 + 20), (i // 3) * (th + 34)
    d = ImageDraw.Draw(sheet)
    d.text((x0 + 6, y0 + 4), f"f{f} {lab}:  Phase 2 | Phase 3", font=font, fill=(255, 212, 0))
    for k, p in enumerate((a, b)):
        if p and Path(p).exists():
            sheet.paste(Image.open(p).convert("RGB").resize((tw, th)), (x0 + k * tw, y0 + 34))
sheet.save(out, quality=88)
print(out)
