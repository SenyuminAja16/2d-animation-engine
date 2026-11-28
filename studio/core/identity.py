"""Separated identities (Studio v1.1, P1 §14) -- studio-side, no engine change.

  source identity        production.yaml sha + compiled story hash               (what was asked for)
  scene/render identity  engine build id + render source hash (engine minus transport) (what determines pixels)
  execution identity     transport source hash (engine/colab/*.py: upload, VM, timeouts) (how frames were produced)
  delivery identity      sha256 of the exported video                             (what was delivered)

The engine build id still hashes ALL engine source including the Colab transport (unchanged, nothing weakened).
A build whose id no longer matches is still CURRENT for the studio only when equivalence is demonstrated:
every non-source input is byte-identical (story, timeline, characters, assets, plan) and the render source is
identical, i.e. the only difference is transport code. For manifests that predate the split, the render source is
proven by reconstruction: the full-source hash recomputed with the transport files at the manifest's recorded git
commit must equal the manifest's source_hash exactly (SHA-256). The proof is written to studio/identity/<build>.json.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from engine.common import ROOT

TRANSPORT_GLOBS = ["engine/colab/*.py"]
NON_SOURCE_INPUTS = ("story_hash", "timeline_hash", "characters", "asset_manifest_hash", "plan_hash")


def _files(globs):
    return sorted({p for g in globs for p in ROOT.glob(g) if p.is_file()})


def _transport_set():
    return {str(p.relative_to(ROOT)) for p in _files(TRANSPORT_GLOBS)}


def _agg(files, override=None):
    from engine.manifest import sha256_file
    override = override or {}
    h = hashlib.sha256()
    for f in sorted(files):
        r = str(Path(f).relative_to(ROOT))
        h.update(r.encode()); h.update(b"\0")
        h.update((hashlib.sha256(override[r]).hexdigest() if r in override else sha256_file(f)).encode())
    return h.hexdigest()


def render_source_hash():
    from engine.manifest import SOURCE_GLOBS
    tr = _transport_set()
    return _agg([p for p in _files(SOURCE_GLOBS) if str(p.relative_to(ROOT)) not in tr])


def execution_hash():
    return _agg(_files(TRANSPORT_GLOBS))


def _git_show(commit, path):
    try:
        return subprocess.check_output(["git", "-C", str(ROOT), "show", f"{commit}:{path}"], stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def scene_equivalence(pr):
    """-> {current: bool|None, how, ...}. Exact build-id match, or demonstrated transport-only difference."""
    from engine import manifest as M
    from engine.common import Story
    man_f = pr.dir / "build" / "manifest.json"
    if not man_f.exists() or not pr.story_file.exists():
        return {"current": None, "how": "no build"}
    man = json.loads(man_f.read_text())
    old = man.get("inputs") or {}
    cur = M.inputs(Story(pr.dir))
    bid = man.get("build_id")
    if M.build_id_of(cur) == bid:
        return {"current": True, "how": "exact", "build_id": bid}
    diff = [k for k in NON_SOURCE_INPUTS if old.get(k) != cur.get(k)]
    if diff:
        return {"current": False, "how": "inputs_changed", "changed": diff, "build_id": bid}
    proof_f = pr.state / "identity" / f"{bid}.json"
    if proof_f.exists():
        p = json.loads(proof_f.read_text())
        if p.get("render_source_hash") == render_source_hash():
            return {"current": True, "how": "transport_only (recorded proof)", "proof": str(proof_f.relative_to(ROOT)),
                    "build_id": bid}
        return {"current": False, "how": "render_source_changed", "build_id": bid}
    commit = old.get("git_commit")
    if not commit or not old.get("source_hash"):
        return {"current": False, "how": "source_changed (no commit recorded to prove equivalence)", "build_id": bid}
    from engine.manifest import SOURCE_GLOBS
    over = {}
    for r in _transport_set():
        b = _git_show(commit, r)
        if b is None:
            return {"current": False, "how": f"source_changed ({r} not in {commit[:8]})", "build_id": bid}
        over[r] = b
    rebuilt = _agg(_files(SOURCE_GLOBS), over)
    if rebuilt != old["source_hash"]:
        return {"current": False, "how": "render_source_changed", "build_id": bid,
                "note": "full-source hash with transport files at the recorded commit does not reproduce the build"}
    proof = {"build_id": bid, "render_source_hash": render_source_hash(), "execution_hash_now": execution_hash(),
             "manifest_source_hash": old["source_hash"], "reconstructed_with_transport_at": commit,
             "transport_files": sorted(over), "non_source_inputs_identical": list(NON_SOURCE_INPUTS),
             "method": "sha256 aggregate of SOURCE_GLOBS with transport files taken from the manifest's git commit "
                       "reproduces the manifest source_hash exactly; every other input is byte-identical"}
    proof_f.parent.mkdir(parents=True, exist_ok=True)
    proof_f.write_text(json.dumps(proof, indent=1))
    return {"current": True, "how": "transport_only (equivalence demonstrated)", "proof": str(proof_f.relative_to(ROOT)),
            "build_id": bid}


def identities(pr):
    from .compile import source_hash
    from .policy import sha
    eq = scene_equivalence(pr)
    v = pr.dir / "output" / f"{pr.id}.mp4"
    from .evidence import sha256_file
    return {"source": {"production_sha": sha(pr.production_file.read_text())[:16] if pr.production_file.exists() else None,
                       "compiled_hash": source_hash(pr) if pr.production_file.exists() else None},
            "scene_render": {"build_id": eq.get("build_id"), "render_source_hash": render_source_hash()[:16],
                             "current": eq["current"], "how": eq["how"]},
            "execution": {"transport_hash": execution_hash()[:16], "globs": TRANSPORT_GLOBS},
            "delivery": {"video_sha256": sha256_file(v) if v.exists() else None}}
