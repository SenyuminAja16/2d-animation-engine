"""Style pack registry: styles/<id>/style.yaml (+ capabilities.yaml).

A style controls which capabilities (actions, cameras, environments, props, character options, QC profile, skills)
are active. Selecting a reserved/disabled style yields an explicit NOT_SUPPORTED instead of silently falling back.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from engine.common import ROOT, StoryError

STYLES_DIR = ROOT / "styles"


@dataclass
class Style:
    id: str
    dir: Path
    manifest: dict
    capabilities: dict = field(default_factory=dict)

    @property
    def status(self):
        return self.manifest.get("status", "active")

    @property
    def available(self):
        return self.status == "active"

    @property
    def reason(self):
        return self.manifest.get("status_reason", "")

    def character_presets(self):
        f = self.dir / "characters" / "presets.yaml"
        return (yaml.safe_load(f.read_text()) or {}).get("presets", {}) if f.exists() else {}

    def lighting_presets(self):
        f = self.dir / "lighting" / "presets.yaml"
        return (yaml.safe_load(f.read_text()) or {}).get("presets", {}) if f.exists() else {}

    def cap(self, key, default=None):
        return self.capabilities.get(key, default)

    def supported(self, kind):
        """set of supported names for kind in (actions, cameras, moves, objects, props, locations)"""
        v = self.capabilities.get(kind) or {}
        if isinstance(v, dict):
            return {k for k, meta in v.items() if (meta or {}).get("status", "supported") in ("supported", "partial")}
        return set(v)

    def summary(self):
        m = self.manifest
        return {"id": self.id, "version": m.get("version"), "status": self.status, "name": m.get("name"),
                "description": m.get("description"), "reason": self.reason or None}


def load(sid) -> Style:
    d = STYLES_DIR / sid
    f = d / "style.yaml"
    if not f.exists():
        raise StoryError(f"style '{sid}' not found. Available: {', '.join(s.id for s in all_styles())}")
    m = yaml.safe_load(f.read_text()) or {}
    caps = {}
    cf = d / m.get("capabilities_file", "capabilities.yaml")
    if cf.exists():
        caps = yaml.safe_load(cf.read_text()) or {}
    return Style(id=m.get("id", sid), dir=d, manifest=m, capabilities=caps)


def get(sid) -> Style:
    return load(sid)


def all_styles():
    if not STYLES_DIR.exists():
        return []
    return [load(p.name) for p in sorted(STYLES_DIR.iterdir()) if (p / "style.yaml").exists()]
