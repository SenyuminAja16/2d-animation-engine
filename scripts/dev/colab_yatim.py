"""Deteksi VM Colab 'yatim': alokasi GPU aktif di akun yang tidak tercatat sebagai sesi bernama di colab-cli
(mis. alokasi yang datang terlambat setelah permintaan GPU dilaporkan 'tidak tersedia'). VM yatim tetap memakai
compute unit. Default hanya MELAPORKAN; '--hentikan' melepas VM yatim (bukan sesi bernama).
  ~/.local/share/uv/tools/google-colab-cli/bin/python scripts/dev/colab_yatim.py [--hentikan]"""
import json
import sys
from pathlib import Path

from colab_cli.common import State

st = State()
known = {v.get("endpoint") for v in json.loads((Path.home() / ".config/colab-cli/sessions.json").read_text()).values()}
aktif = [a.endpoint for a in st.client.list_assignments()]
yatim = [e for e in aktif if e not in known]
print(f"alokasi aktif {len(aktif)}, sesi bernama {len(known & set(aktif))}, yatim {len(yatim)}: {yatim}")
if yatim and "--hentikan" in sys.argv:
    for e in yatim:
        st.client.unassign(e)
        print("dilepas:", e)
