"""Episode workspaces.

projects/<id>/
  project.yaml       metadata: style, language, format, production mode, budget  (hand-editable)
  production.yaml    English production plan (schema studio.production/1)          (hand/AI-authored)
  story.yaml         legacy engine story -- GENERATED from production.yaml by story.compile (do not hand-edit
                     when production.yaml exists); a project may instead ship a hand-written legacy story.yaml
  sources.yaml       factual source records (required for factual content)
  build/  output/    engine working dirs (same layout as stories/<name>/, git-ignored)
  studio/            studio state: ledger.json (budget usage), qc/, repairs/, snapshots/
Each project is fully independent: nothing here is read by another project.
Legacy stories (stories/<name>) can be opened read-mostly as projects too: `--project stories/<name>`.
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

import yaml

from engine.common import ROOT, Story, StoryError

PROJECTS = ROOT / "projects"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{1,63}$")

DEFAULT_PROJECT = {
    "schema": "studio.project/1",
    "style": "hybrid_cartoon",
    "language": "en",
    "locale": "en-US",
    "audience": "international",
    "creative_profile": "cinematic_narrative",   # creative_profiles/<id>: storytelling/pacing/camera intent (style-independent)
    "delivery": {"use": "internal"},             # internal | commercial (commercial needs verified voice rights: voice.check)
    "voice": {"provider": "edge_tts"},           # voice.providers lists providers + commercial-use terms
    "format": {"aspect": "9:16", "width": 1080, "height": 1920, "fps": 30},
    "duration_target_s": [20, 60],
    "mode": "standard",                       # draft | preview | standard | high_quality
    "budget": {
        "gpu_remote_minutes": 0,              # paid remote GPU (Colab). 0 = never start remote jobs automatically
        "gpu_local_minutes": 30,              # local Blender render time for stills/contact sheets/clips
        "max_repair_attempts": 2,             # per defect key (shot+check)
        "max_full_renders": 1,
        "render_video_location": "colab",     # colab | local  (project policy: video frames on Colab by default)
    },
}

MODES = {   # render settings per production mode (stills/preview/final)
    "draft":        {"still_pct": 25, "still_samples": 8,  "final_samples": 16, "contact_pct": 25, "contact_samples": 8},
    "preview":      {"still_pct": 50, "still_samples": 16, "final_samples": 24, "contact_pct": 50, "contact_samples": 16},
    "standard":     {"still_pct": 100, "still_samples": 32, "final_samples": 32, "contact_pct": 50, "contact_samples": 16},
    "high_quality": {"still_pct": 100, "still_samples": 64, "final_samples": 64, "contact_pct": 50, "contact_samples": 24},
}


def resolve_dir(ref) -> Path:
    """'episode_0001' -> projects/episode_0001 ; 'stories/x' or absolute path -> that dir"""
    p = Path(ref)
    if p.is_absolute() or "/" in str(ref):
        p = (ROOT / p) if not p.is_absolute() else p
        return p.resolve()
    return PROJECTS / str(ref)


class Project:
    def __init__(self, ref):
        self.dir = resolve_dir(ref)
        if not self.dir.exists():
            raise StoryError(f"project '{ref}' not found ({self.dir}). Create it: python -m studio project create {ref}")
        self.id = self.dir.name
        self.legacy = not (self.dir / "project.yaml").exists()
        meta = yaml.safe_load((self.dir / "project.yaml").read_text()) if not self.legacy else {}
        self.meta = _merge(DEFAULT_PROJECT, meta or {})
        if self.legacy:                           # legacy stories: Indonesian voice, video via Colab
            self.meta.update({"language": "id", "locale": "id-ID", "legacy": True})
        self.state = self.dir / "studio"

    # ------------------------------------------------------------------ files
    @property
    def production_file(self):
        return self.dir / "production.yaml"

    @property
    def story_file(self):
        return self.dir / "story.yaml"

    @property
    def style(self):
        return self.meta.get("style", "hybrid_cartoon")

    @property
    def mode(self):
        return self.meta.get("mode", "standard")

    def mode_settings(self):
        return MODES.get(self.mode, MODES["standard"])

    def production(self):
        if not self.production_file.exists():
            return None
        return yaml.safe_load(self.production_file.read_text()) or {}

    def state_path(self, *parts):
        p = self.state.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def story(self, compile_if_needed=True) -> Story:
        """engine Story for this project (compiles production.yaml -> story.yaml when stale)"""
        if compile_if_needed and self.production_file.exists():
            from .compile import compile_if_stale
            compile_if_stale(self)
        if not self.story_file.exists():
            raise StoryError(f"{self.id}: no story.yaml and no production.yaml")
        return Story(self.dir)

    def save_meta(self):
        if self.legacy:
            raise StoryError("legacy story folders have no project.yaml; create a project instead")
        out = {k: v for k, v in self.meta.items() if k != "legacy"}
        (self.dir / "project.yaml").write_text(yaml.safe_dump(out, sort_keys=False, allow_unicode=True))

    def snapshot(self, label):
        """copy editable config files -> studio/snapshots/<ts>_<label>/ (for rollback)"""
        d = self.state_path("snapshots", f"{time.strftime('%Y%m%d_%H%M%S')}_{label}", ".keep").parent
        for f in ("project.yaml", "production.yaml", "story.yaml"):
            if (self.dir / f).exists():
                shutil.copy2(self.dir / f, d / f)
        return d

    def snapshots(self):
        d = self.state / "snapshots"
        return sorted(p for p in d.iterdir() if p.is_dir()) if d.exists() else []


def _merge(a, b):
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return out


TEMPLATE_PRODUCTION = """\
# studio.production/1 -- English production plan. Compiled to the engine's story.yaml by `story.compile`.
# Full key reference: docs/studio/PRODUCTION_SCHEMA.md   Supported actions/cameras: python -m studio styles inspect {style}
schema: studio.production/1
title: {title}
content_type: fiction            # fiction | dramatization | factual  (factual -> sources.yaml required)
narrator: {{voice: en-US-AndrewNeural, rate: "+0%", pause: 0.35}}
voices: {{}}                       # speaker -> {{voice, rate, pitch}}
narration:
  - {{id: n1, text: "Write the first narration line here."}}
setting:
  location: modern_apartment     # python -m studio tools run environment.list
  time: morning                  # morning | day | golden_hour | night
  weather: clear                 # clear | overcast | rain | after_rain | fog
  seed: 1
  props: []
cast: {{}}
shots:
  - {{start: n1, camera: establishing}}
actions: []
music: {{mood: warm, volume: 0.06}}
"""


def create(pid, style="hybrid_cartoon", title=None, locale="en-US", mode="standard", from_template=True):
    if not ID_RE.match(pid):
        raise StoryError(f"project id '{pid}' invalid: lowercase letters, digits, '_' or '-', 2-64 chars")
    from ..registry import styles as S
    st = S.get(style)
    if not st.available:
        raise StoryError(f"style '{style}' is {st.status}: {st.reason}")
    d = PROJECTS / pid
    if d.exists():
        raise StoryError(f"project '{pid}' already exists: {d}")
    d.mkdir(parents=True)
    meta = _merge(DEFAULT_PROJECT, {"id": pid, "title": title or pid.replace("_", " ").title(), "style": style,
                                    "locale": locale, "language": locale.split("-")[0], "mode": mode,
                                    "created": time.strftime("%Y-%m-%d")})
    (d / "project.yaml").write_text(yaml.safe_dump(meta, sort_keys=False, allow_unicode=True))
    if from_template:
        (d / "production.yaml").write_text(TEMPLATE_PRODUCTION.format(title=meta["title"], style=style))
    return Project(pid)


def list_projects():
    if not PROJECTS.exists():
        return []
    return sorted(p.name for p in PROJECTS.iterdir() if (p / "project.yaml").exists())


def status(pr: Project):
    """which pipeline artifacts exist for the project (no side effects)"""
    b = pr.dir / "build"
    st = {"production.yaml": pr.production_file.exists(), "story.yaml": pr.story_file.exists(),
          "timeline": (b / "audio" / "timeline.json").exists(), "characters": (b / "chars").exists(),
          "plan": (b / "plan.json").exists(), "scene": (b / "scene.blend").exists(),
          "contact_sheet": (pr.dir / "output" / f"{pr.id}_cek.png").exists()}
    man = b / "manifest.json"
    st["build_id"] = json.loads(man.read_text()).get("build_id") if man.exists() else None
    plan = json.loads((b / "plan.json").read_text()) if st["plan"] else None
    fr = b / "frames_penuh"
    n = len(list(fr.glob("f_*.png"))) if fr.exists() else 0
    st["frames_rendered"] = n
    st["frames_total"] = plan["end"] if plan else None
    st["audio_mix"] = (b / "audio" / "mix.wav").exists()
    st["final_video"] = (pr.dir / "output" / f"{pr.id}.mp4").exists()
    st["scene_current"] = None
    if st["scene"] and st["story.yaml"]:
        try:                       # exact build id, or a demonstrated transport-only difference (core/identity.py)
            from .identity import scene_equivalence
            eq = scene_equivalence(pr)
            st["scene_current"], st["scene_current_how"] = eq["current"], eq["how"]
        except Exception:                                   # noqa: BLE001 -- status must never fail
            st["scene_current"] = None
    return st
