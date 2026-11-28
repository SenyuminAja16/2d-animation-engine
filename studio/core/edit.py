"""Scoped, reversible edits of a project's production.yaml -- the ONE supported write path.

Used by camera.*, scene.*, character.*, motion.*, lighting.*, grade.*, repair.* tools (and by any Python caller).
On exit the edit is handed to core.policy.commit(), which diffs before/after, attributes the change to open defects,
enforces the per-defect repair limit (refusing before writing), snapshots, writes and appends to
studio/mutations.jsonl. A direct `with ProductionEdit(...)` from Python is therefore counted exactly like a tool.

Note: YAML comments in production.yaml are not preserved by a tool edit (the snapshot keeps the original file)."""
from __future__ import annotations

import copy

from engine.common import StoryError


class ProductionEdit:
    def __init__(self, pr, label, intent=None, defect=None, reason=None):
        if not pr.production_file.exists():
            raise StoryError(f"{pr.id}: no production.yaml -- tool edits work on studio projects; edit legacy "
                             f"story.yaml by hand")
        self.pr, self.label, self.intent, self.defect, self.reason = pr, label, intent, defect, reason
        self.result = None

    def __enter__(self):
        from . import policy
        policy.sync_out_of_band(self.pr)                 # hand edits since the last tool edit are recorded first
        self.before = self.pr.production() or {}
        self.doc = copy.deepcopy(self.before)
        return self.doc

    def __exit__(self, et, ev, tb):
        if et is None:
            from . import policy
            self.result = policy.commit(self.pr, self.before, self.doc, self.label, intent=self.intent,
                                        defect=self.defect, reason=self.reason)
        return False


def shot_entry(doc, n):
    """production shot entry for plan shot number n (authored order == plan order for studio projects)."""
    shots = doc.get("shots") or []
    if not 1 <= int(n) <= len(shots):
        raise StoryError(f"shot {n} out of range 1..{len(shots)}")
    return shots[int(n) - 1]
