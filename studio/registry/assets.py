"""Asset registry.

Sources merged into one searchable catalog:
  assets/catalog/assets.yaml     curated entries: environments, procedural props, holdable objects (semantic metadata:
                                 dimensions, origin, orientation, anchors, collision, styles, license, version)
  assets/external/aset.json      licensed downloaded assets (Poly Haven CC0) written by scripts/aset_eksternal.py
  styles/<id>/capabilities.yaml  props/objects/locations not yet curated get a minimal auto entry (marked as such)
"""
from __future__ import annotations

import json

import yaml

from engine.common import ROOT

CATALOG = ROOT / "assets" / "catalog" / "assets.yaml"
EXTERNAL = ROOT / "assets" / "external" / "aset.json"
REQUIRED_FOR_REGISTER = ("id", "category", "source", "license", "version", "styles")


def _curated():
    return (yaml.safe_load(CATALOG.read_text()) or {}).get("assets", []) if CATALOG.exists() else []


def _external():
    out = []
    if EXTERNAL.exists():
        for a in json.loads(EXTERNAL.read_text()):
            out.append({"id": f"ext.{a['id']}", "category": "model" if a.get("jenis") == "model" else "texture",
                        "name": a.get("nama"), "source": a.get("sumber"), "license": a.get("lisensi"),
                        "authors": a.get("penulis"), "dimensions_mm": a.get("dimensi_mm"), "files": a.get("berkas"),
                        "usage": a.get("kegunaan"), "version": a.get("diunduh"), "styles": ["*"],
                        "engine": {"prop": "aset", "id": a["id"]} if a.get("jenis") == "model" else None,
                        "available": external_available(a["id"]), "curation": "external_manifest"})
    return out


def external_available(aid):
    d = ROOT / "assets" / "external" / "polyhaven" / str(aid)
    return d.exists() and any(d.iterdir())


def _auto_from_styles(seen):
    from . import styles as S
    out = []
    for st in S.all_styles():
        for kind, cat in (("props", "prop"), ("objects", "holdable"), ("locations", "environment")):
            for name, meta in (st.capabilities.get(kind) or {}).items():
                aid = f"{cat}.{name}"
                if aid in seen or (meta or {}).get("status") == "unsupported":
                    continue
                out.append({"id": aid, "category": cat, "styles": [st.id], "engine": {"name": (meta or {}).get("engine", name)},
                            "notes": (meta or {}).get("note"), "source": "procedural (engine/sets/kit.py)",
                            "license": "project-original", "version": "engine", "curation": "auto (minimal metadata)"})
                seen.add(aid)
    return out


def catalog():
    cur = _curated()
    for a in cur:
        a.setdefault("curation", "curated")
    seen = {a["id"] for a in cur}
    ext = _external()
    seen |= {a["id"] for a in ext}
    return cur + ext + _auto_from_styles(seen)


def search(query=None, category=None, style=None):
    q = (query or "").lower()
    out = []
    for a in catalog():
        if category and a.get("category") != category:
            continue
        if style and not ({"*", style} & set(a.get("styles", ["*"]))):
            continue
        text = json.dumps(a, default=str).lower()
        if q and not all(t in text for t in q.split()):
            continue
        out.append(a)
    return out


def get(aid):
    return next((a for a in catalog() if a["id"] == aid), None)


def register(entry: dict):
    """add/replace a curated entry after validating required provenance fields"""
    missing = [k for k in REQUIRED_FOR_REGISTER if not entry.get(k)]
    if missing:
        raise ValueError(f"asset entry missing required fields: {', '.join(missing)}")
    lic = str(entry["license"]).lower()
    if not any(t in lic for t in ("cc0", "cc-by", "cc by", "project-original", "public domain", "mit", "ofl")):
        raise ValueError(f"license '{entry['license']}' not on the accepted list (CC0, CC-BY, OFL, MIT, public domain, "
                         "project-original); record a commercial-use-compatible license first")
    doc = yaml.safe_load(CATALOG.read_text()) if CATALOG.exists() else {"schema": "studio.assets/1", "assets": []}
    doc["assets"] = [a for a in doc.get("assets", []) if a["id"] != entry["id"]] + [entry]
    CATALOG.parent.mkdir(parents=True, exist_ok=True)
    CATALOG.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
    return entry
