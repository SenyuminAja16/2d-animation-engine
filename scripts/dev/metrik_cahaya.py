"""Metrik cahaya sederhana untuk still (PNG): black crush, sorotan terbakar, kecerahan median, dan kontras lokal.
  .venv/bin/python scripts/dev/metrik_cahaya.py <png...>"""
import sys

import numpy as np
from PIL import Image

print(f"{'berkas':40s} {'hitam<3%':>9s} {'gelap<8%':>9s} {'terbakar>97%':>13s} {'median':>7s} {'p95':>6s}")
for p in sys.argv[1:]:
    a = np.asarray(Image.open(p).convert("RGB"), dtype=np.float32) / 255
    y = a @ np.array([0.2126, 0.7152, 0.0722])
    print(f"{p[-40:]:40s} {100 * (y < 0.03).mean():8.1f}% {100 * (y < 0.08).mean():8.1f}% {100 * (y > 0.97).mean():12.2f}% "
          f"{np.median(y):7.3f} {np.percentile(y, 95):6.3f}")
