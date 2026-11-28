"""Scoped, reversible edits of a project's production.yaml (snapshot first, then write).
Used by camera.*, scene.*, character.*, motion.*, lighting.*, repair.* tools. Note: YAML comments in production.yaml
are not preserved by a tool edit (the snapshot keeps the original file)."""
from __future__ import annotations

import yaml

from engine.common import StoryError


class ProductionEdit:
    def __init__(self, pr, label):
        if not pr.production_file.exists():
            raise StoryError(f"{pr.id}: no production.yaml -- tool edits work on studio projects; edit legacy "
                             f"story.yaml by hand")
        self.pr, self.label = pr, label
        self.doc = pr.production()

    def __enter__(self):
        self.snap = self.pr.snapshot(self.label)
        return self.doc

    def __exit__(self, et, ev, tb):
        if et is None:
            self.pr.production_file.write_text(yaml.safe_dump(self.doc, sort_keys=False, allow_unicode=True, width=120))
        return False


def shot_entry(doc, n):
    """production shot entry for plan shot number n. Plan shots are sorted by start time, as authored order usually
    is; we map by sorted cue order to be safe (requires timeline for exact ordering, so we use authored order)."""
    shots = doc.get("shots") or []
    if not 1 <= int(n) <= len(shots):
        raise StoryError(f"shot {n} out of range 1..{len(shots)}")
    return shots[int(n) - 1]
