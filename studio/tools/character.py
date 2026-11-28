"""character.*, motion.*, interaction.* tools"""
from __future__ import annotations

import json

from PIL import Image, ImageDraw, ImageFont

from engine import chars as C
from engine.common import ROOT

from ..core import compile as CC
from ..core.edit import ProductionEdit
from ..core.result import Finding
from ..registry import styles as S
from ..registry.tools import tool
from ._common import PROJECT, ToolResult, plan_of, proj, rel, result
from ..backends.legacy import Log


@tool("character.create", "Generate character art + layered rigs for the project's cast (engine chars stage; cached "
      "per look spec)", inputs={"project": PROJECT}, mutates=True, cost="cpu_light",
      artifacts=("build/chars/<name>/",), example="python -m studio tools run character.create --project ep1")
def character_create(project):
    pr = proj(project)
    story = pr.story()
    log = Log()
    C.run(story, log=log)
    return result("character.create", pr, summary=f"{len(story.data.get('tokoh', {}))} character(s) ready",
                  artifacts=[rel(story.build / "chars")], data={"log": log.lines})


@tool("character.preview", "Contact sheet of each cast member (expressions + back view) without Blender",
      inputs={"project": PROJECT, "expressions": {"type": "list", "default": "neutral,smile,talk,surprised,sad,back"}},
      cost="cpu_light", artifacts=("output/character_preview.png",),
      example="python -m studio tools run character.preview --project ep1")
def character_preview(project, expressions):
    pr = proj(project)
    story = pr.story()
    tiles, labels = [], []
    for name, cdef in story.data.get("tokoh", {}).items():
        if cdef.get("jenis") == "kucing":
            continue
        sp = C.normalize(cdef.get("rupa", {}))
        for e in expressions:
            v = {"view": "back"} if e == "back" else {"expr": e}
            im = C.draw_human(sp, v).im.resize((C.W // 3, C.H // 3), Image.LANCZOS)
            bg = Image.new("RGBA", im.size, (96, 104, 122, 255)); bg.alpha_composite(im)
            tiles.append(bg); labels.append(f"{name}: {e}")
    if not tiles:
        return result("character.preview", pr, status="SKIPPED", summary="no human cast")
    w, h = tiles[0].size
    cols = len(expressions)
    sheet = Image.new("RGB", (w * cols, (h + 34) * ((len(tiles) + cols - 1) // cols)), (30, 30, 34))
    font = ImageFont.truetype(str(ROOT / "assets/fonts/Poppins-Bold.ttf"), 20)
    for i, (t, lb) in enumerate(zip(tiles, labels)):
        x, y = (i % cols) * w, (i // cols) * (h + 34)
        sheet.paste(t.convert("RGB"), (x, y + 34))
        ImageDraw.Draw(sheet).text((x + 8, y + 6), lb, font=font, fill=(255, 212, 0))
    out = pr.dir / "output" / "character_preview.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return result("character.preview", pr, summary=f"{len(tiles)} tiles", artifacts=[rel(out)],
                  findings=[Finding("character_readability", "NOT_TESTED", "INFO",
                                    "perceptual review required: open the sheet and judge silhouettes/faces",
                                    artifacts=[rel(out)], kind="perceptual")])


@tool("character.inspect", "Normalized look spec, available presets and generated variants for a cast member",
      inputs={"project": PROJECT, "name": {"type": "str", "required": True}}, cost="free")
def character_inspect(project, name):
    pr = proj(project)
    story = pr.story()
    cd = story.data.get("tokoh", {}).get(name)
    if cd is None:
        raise ValueError(f"no cast member '{name}'")
    sp = C.normalize(cd.get("rupa", {}))
    rig = story.build / "chars" / name / "rig.json"
    return result("character.inspect", pr, summary=f"{name}",
                  data={"spec": {k: (list(v) if isinstance(v, tuple) else v) for k, v in sp.items()},
                        "rig_built": rig.exists(), "height": cd.get("tinggi"), "position": cd.get("posisi"),
                        "presets": sorted(S.get(pr.style).character_presets())})


@tool("character.presets", "List style character presets (international appearance archetypes)",
      inputs={"style": {"type": "str", "default": "hybrid_cartoon"}}, cost="free")
def character_presets(style):
    p = S.get(style).character_presets()
    return ToolResult(tool_id="character.presets", summary=f"{len(p)} presets", data={"presets": p})


def _add_action(pr, action, label):
    st = S.get(pr.style)
    acts = st.capabilities.get("actions", {})
    if action["do"] not in acts:
        comp = (st.capabilities.get("compositions") or {}).get(action["do"])
        raise ValueError(f"'{action['do']}' is not a supported action" +
                         (f" ({comp['status']}: {comp.get('recipe') or comp.get('fallback')})" if comp else ""))
    for req in acts[action["do"]].get("requires", []):
        if req not in action:
            raise ValueError(f"action {action['do']} requires '{req}'")
    with ProductionEdit(pr, label) as doc:
        if action["who"] not in (doc.get("cast") or {}):
            raise ValueError(f"'{action['who']}' not in cast")
        doc.setdefault("actions", []).append(action)
    return result(label.split("_")[0], pr, summary=f"added action {action}", artifacts=[rel(pr.production_file)])


def _act_inputs(extra=None):
    d = {"project": PROJECT, "who": {"type": "str", "required": True}, "start": {"type": "str", "required": True,
         "help": "cue"}, "until": {"type": "str", "help": "cue"}}
    d.update(extra or {})
    return d


@tool("character.set_expression", "Add an expression/gesture beat (smile, sad, angry, surprised, sleepy, look, point, "
      "wave, idle)", inputs=_act_inputs({"expression": {"type": "str", "required": True,
                                         "choices": ("idle", "smile", "sad", "angry", "surprised", "sleepy", "look", "point", "wave")}}),
      mutates=True, cost="free")
def set_expression(project, who, start, until, expression):
    a = {"who": who, "do": expression, "from": start}
    if until:
        a["until"] = until
    r = _add_action(proj(project), a, "character.set_expression")
    r.tool_id = "character.set_expression"
    return r


@tool("character.face_target", "Turn a character's body toward a cast member, prop, [x,y] or 'camera' from a cue",
      inputs=_act_inputs({"target": {"type": "str", "required": True}}), mutates=True, cost="free")
def face_target(project, who, start, until, target):
    r = _add_action(proj(project), {"who": who, "do": "face", "from": start, "facing": target}, "character.face_target")
    r.tool_id = "character.face_target"
    return r


@tool("motion.apply", "Add any supported action (validated against the style capability catalog)",
      inputs={"project": PROJECT, "action": {"type": "dict", "required": True,
                                              "help": "production action, e.g. {\"who\":\"sam\",\"do\":\"walk\",\"from\":\"n2\",\"to\":[0,2]}"}},
      mutates=True, cost="free")
def motion_apply(project, action):
    r = _add_action(proj(project), action, "motion.apply")
    r.tool_id = "motion.apply"
    return r


@tool("motion.inspect", "Resolved per-character timeline from build/plan.json (rig actions, walks, expression events)",
      inputs={"project": PROJECT, "name": {"type": "str", "required": True}}, cost="free")
def motion_inspect(project, name):
    pr = proj(project)
    plan = plan_of(pr)
    c = next((c for c in plan["characters"] if c["name"] == name), None)
    if c is None:
        raise ValueError(f"no character '{name}' in plan")
    ev = c.get("events", [])
    return result("motion.inspect", pr, summary=f"{name}: {len(c.get('rig_acts', []))} rig actions, {len(ev)} events",
                  data={"rig_acts": c.get("rig_acts"), "loc_keys": c.get("loc")[:20],
                        "events_head": ev[:40], "variants": c.get("variants")})


@tool("interaction.inspect", "Hand/prop interaction report from the last scene build (grips, residuals, handovers, "
      "seats, collisions) -- build/interaksi.json", inputs={"project": PROJECT}, cost="free")
def interaction_inspect(project):
    pr = proj(project)
    f = pr.dir / "build" / "interaksi.json"
    if not f.exists():
        return result("interaction.inspect", pr, status="SKIPPED", qc_status="NOT_TESTED", summary="no scene build yet")
    d = json.loads(f.read_text())
    props = {n: {k: v for k, v in p.items() if not k.endswith("per_frame")} for n, p in d.get("props", {}).items()}
    return result("interaction.inspect", pr, summary=f"{len(props)} held prop(s), {len(d.get('serah_terima', []))} handover(s)",
                  data={"props": props, "handovers": d.get("serah_terima"), "keys": sorted(d)})


@tool("interaction.handover", "Add a handover: <who> gives <object> to <to> at cue (requires the giver holds/picks it)",
      inputs=_act_inputs({"object": {"type": "str", "required": True}, "to": {"type": "str", "required": True}}),
      mutates=True, cost="free")
def handover(project, who, start, until, object, to):
    r = _add_action(proj(project), {"who": who, "do": "give", "from": start, "object": object, "to": to},
                    "interaction.handover")
    r.tool_id = "interaction.handover"
    return r
