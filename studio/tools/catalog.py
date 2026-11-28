"""Catalog entries for tools that are NOT implemented. They are listed so an operator (human or AI) can discover the
full studio vocabulary and get an honest NOT_SUPPORTED + reason, never a fabricated result.

deferred    = planned and feasible on this engine; not built yet
unsupported = the current style/backend cannot do it (needs a capability the engine lacks)
"""
from ..registry.tools import placeholder, run, tool
from ._common import PROJECT

D, U = "deferred", "unsupported"

for _id, _purpose, _status, _reason in [
    # project / pipeline
    ("project.archive", "Archive a finished project (build caches pruned, deliveries kept)", D,
     "manual for now: delete projects/<id>/build after export; deliveries/ is the archive"),
    ("project.publish", "Upload a delivery to a platform", U,
     "publishing to external platforms needs explicit authorization per upload; the studio never publishes"),
    ("research.collect", "Collect sources for factual content", D,
     "use the research-and-script skill: sources are recorded by hand in sources.yaml and checked by story.validate"),
    # character / animation
    ("character.set_pose", "Free-form pose a character (arbitrary joint angles)", U,
     "2D sprite rig: poses are a fixed library (variants); use motion.apply with a supported action"),
    ("character.look_at", "Aim head/eyes at an arbitrary world point", D,
     "gaze targets are characters/props (character.face_target); arbitrary points not exposed"),
    ("character.create_from_image", "Build a character from a reference image", U,
     "characters are procedural (engine/chars.py); no image-to-rig pipeline"),
    ("motion.blend", "Blend/crossfade two actions", U, "sprite variants switch on frames; no pose interpolation"),
    ("motion.retime", "Retime an action curve (ease, hold, speed)", D,
     "actions are timed by cues (from/to); per-action easing curves are not exposed"),
    ("motion.lip_sync_phonemes", "Phoneme-accurate mouth shapes", U,
     "mouths open/close on TTS word timestamps; no phoneme visemes (perceptual lip-sync is NOT_TESTED)"),
    ("interaction.reach", "IK reach to an arbitrary point", U, "hands follow prop anchors only (pick/put/give)"),
    ("interaction.grip", "Custom grip pose per object", D, "grip points are per object type in engine/plan.py HOLDABLE"),
    ("interaction.release", "Drop/throw an object with physics", U, "no rigid-body simulation; use put"),
    ("crowd.populate", "Background crowd", U, "no crowd system; cast is explicit (<= 4 recommended)"),
    # camera
    ("camera.orbit", "Orbit around the subject", U,
     "sprite characters are 2D cards: a large orbit reveals their flatness; use dolly/pan or cut between angles"),
    ("camera.handheld_custom", "Custom handheld noise profile", D, "only the built-in 'shake' move"),
    ("camera.split_screen", "Split-screen / picture-in-picture", U, "single camera per frame"),
    # environment / assets
    ("environment.create", "Create a new environment from a description", D,
     "new sets are Python modules in engine/sets (see environment-design skill); not generated at runtime"),
    ("environment.layout", "Rearrange a set's furniture layout", D,
     "modern_apartment exposes named layouts via setting.options.layout; free layout editing not built"),
    ("environment.decorate", "Auto-dress a set with props", D, "props are placed explicitly with scene.place"),
    ("asset.generate", "Generate a 3D asset with AI", U, "no generative 3D in the pipeline; license provenance required"),
    ("asset.normalize", "Normalize scale/pivot/materials of an imported asset", D,
     "asset.import (Poly Haven) normalizes size on import; arbitrary files not supported"),
    ("material.create", "Create a material", D, "materials are code (engine/bl_utils.mat); no material tool"),
    ("material.assign", "Assign a material to an object", D, "props take 'color'; full material assignment not exposed"),
    ("material.inspect", "Inspect materials of the scene", D, "use Blender on build/scene.blend"),
    ("lighting.compare", "Render the same shot under several lighting presets", D,
     "same mechanism as camera.compare; not wired yet (use lighting.apply_preset + camera.preview per preset)"),
    ("lighting.add_light", "Add a practical light", D, "practicals come with props (floor_lamp, pendant) and sets"),
    ("vfx.particles", "Rain/snow/dust particles", D, "rain exists via weather: rain; snow/custom particles not built"),
    # render / delivery
    ("render.cycles", "Render with Cycles", U, "the studio backend is Eevee only (style manifest)"),
    ("render.distributed", "Render across several machines", D,
     "the engine can split a range between 2 Colab sessions (scripts/colab); not exposed as a tool"),
    ("video.thumbnail", "Make a thumbnail", D, "use render.still on a chosen frame"),
    ("video.localize", "Re-voice/caption for another locale", D,
     "change locale/voices in project.yaml/production.yaml and re-run voice/audio/subtitles (frames reusable "
     "only if timing is unchanged)"),
    ("audio.music_generate", "Generate music", U, "music is synthesized procedurally from chord/melody tables (engine/audio.py, project-original); no free-form or AI music generation"),
    # QC
    ("qc.lip_sync_perceptual", "Perceptual lip-sync scoring", U,
     "needs a visual model/human; the studio reports NOT_TESTED, never PASS"),
    ("qc.aesthetic_score", "Automatic aesthetic scoring", U, "no validated metric; use qc.review with a human/AI look"),
]:
    placeholder(_id, _purpose, status=_status, reason=_reason)


@tool("qc.config", "Level-1 QC: configuration validity (alias of story.validate)", inputs={"project": PROJECT}, cost="free")
def qc_config(project):
    r = run("story.validate", project=project)
    r.tool_id = "qc.config"
    return r
