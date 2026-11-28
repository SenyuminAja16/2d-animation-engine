"""Immutable, content-addressed review evidence (Studio v1.1).

projects/<id>/studio/evidence/<build>/<kind>/<sha12>_<name>

Contact sheets, stills, event sheets and clips are written by the engine to fixed paths (output/<id>_cek.png ...)
that the next build overwrites. Every artifact that a review may cite is archived here first; reviews reference the
archived copy plus its SHA-256, so later previews can never change what an earlier review looked at.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from engine.common import ROOT


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def _rel(p):
    p = Path(p)
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def resolve(pr, path):
    p = Path(path)
    for c in (p, ROOT / p, pr.dir / p):
        if c.exists():
            return c.resolve()
    return None


def archive(pr, src, build, kind="artifact"):
    src = Path(src)
    h = sha256_file(src)
    d = pr.state / "evidence" / str(build or "nobuild") / kind
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{h[:12]}_{src.name}"
    if not dst.exists():
        shutil.copy2(src, dst)
    return {"path": _rel(dst), "sha256": h, "bytes": dst.stat().st_size, "source": _rel(src), "kind": kind,
            "build_id": build}


def is_archived(pr, path):
    p = Path(path)
    try:
        p.resolve().relative_to((pr.state / "evidence").resolve())
        return True
    except ValueError:
        return False


def verify(rec):
    """evidence record still exists with the recorded checksum"""
    p = ROOT / rec["path"] if not Path(rec["path"]).is_absolute() else Path(rec["path"])
    if not p.exists():
        return False, "missing"
    if sha256_file(p) != rec["sha256"]:
        return False, "checksum changed"
    return True, "ok"
