"""Adapter to the existing engine pipeline (make.py + engine/). No logic is duplicated: every stage calls the
same functions the legacy CLI calls, so `make.py stories/x` and `python -m studio` produce identical artifacts.

Stages (engine names in brackets):  voice[suara] -> characters[tokoh] -> plan[rencana] -> scene[adegan]
                                    -> render -> audio -> subtitles[subtitle] -> video
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import time

from engine.common import ROOT

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import make as M  # noqa: E402  (legacy CLI module; importing it has no side effects)
from engine import audio, captions, chars, manifest, plan as planner, tts  # noqa: E402

STAGES = ["voice", "characters", "plan", "scene", "render", "audio", "subtitles", "video"]
ENGINE_STEP = dict(zip(STAGES, M.STEPS))


class Log:
    def __init__(self, echo=True):
        self.lines, self.echo = [], echo

    def __call__(self, msg):
        self.lines.append(str(msg))
        if self.echo:
            print(msg, file=sys.stderr, flush=True)


def plan_obj(story, mode="penuh"):
    f = story.build / "plan.json"
    return json.loads(f.read_text()) if f.exists() else planner.build_plan(story, mode)


def scene_current(story):
    """scene.blend exists, finished building, and was built from exactly the current inputs (build id)"""
    doc = manifest.load(story)
    if not doc or not (story.build / "scene.blend").exists() or not (doc.get("scene_build") or {}).get("selesai"):
        return False
    return manifest.build_id_of(manifest.inputs(story)) == doc["build_id"]


def run_stage(stage, story, log, mode="penuh", colab=False):
    t0 = time.time()
    M.USE_COLAB = bool(colab)
    out = None
    if stage == "voice":
        tts.run(story, log)
    elif stage == "characters":
        chars.run(story, log=log)
    elif stage == "plan":
        out = planner.run(story, mode, log)
    elif stage == "scene":
        if scene_current(story):
            log(f"  scene up to date [build {manifest.current_id(story)}] -- skipped")
        else:
            with contextlib.redirect_stdout(io.StringIO()):
                out = M.build_scene(story)
            log(f"  scene built [build {manifest.current_id(story)}]")
    elif stage == "render":
        out = M.render(story, plan_obj(story, mode), mode)
    elif stage == "audio":
        audio.run(story, plan_obj(story, mode), log)
    elif stage == "subtitles":
        captions.run(story, log)
    elif stage == "video":
        out = M.assemble(story, plan_obj(story, mode), mode)
    else:
        raise ValueError(f"unknown stage {stage}; stages: {', '.join(STAGES)}")
    return out, time.time() - t0


def contact_sheet(story, pct=50, samples=16):
    """one graded still per shot (mid frame) + sheet -> output/<slug>_cek.png  (make.py --cek)"""
    plan = plan_obj(story)
    out = story.build / "cek"
    picks = [(f"shot_{s['n']:02d}.png", (s["f0"] + s["f1"]) // 2) for s in plan["shots"]]
    M.render_stills(story, picks, out, pct, samples)
    # reuse make.stills() for grading + sheet layout, but our pct/samples (stills() renders again otherwise)
    orig = M.render_stills
    try:
        M.render_stills = lambda *a, **k: None
        M.stills(story, plan)
    finally:
        M.render_stills = orig
    return story.out / f"{story.slug}_cek.png", [out / f"graded_{s['n']:02d}.png" for s in plan["shots"]]


def stills(story, frames, pct=100, samples=32):
    M.frame_stills(story, frames, pct=pct, samples=samples, plan=plan_obj(story))
    return [story.out / "still" / f"f_{f:04d}.png" for f in frames]


def render_frames(story, frames, colab=False, force=False, samples=None):
    """samples: final render samples (project mode); make.render reads ANIM_SAMPLES (default 32)"""
    import os
    plan = plan_obj(story)
    M.USE_COLAB = bool(colab)
    if samples:
        os.environ["ANIM_SAMPLES"] = str(int(samples))
    if force:
        for f in frames:
            (story.build / "frames_penuh" / f"f_{f:04d}.png").unlink(missing_ok=True)
    return M.render(story, plan, "penuh", list(frames))


def assemble_clip(story, a, b):
    return M.assemble_clip(story, plan_obj(story), a, b)


def assemble(story, mode="penuh"):
    return M.assemble(story, plan_obj(story, mode), mode)


def colab_stop(log):
    from engine.colab import remote
    remote.stop(log)
