"""Skill registry: reads .claude/skills/*/SKILL.md frontmatter (name, description) and the `covers:` list each
skill declares (the fine-grained skill names from the master prompt that the grouped skill file covers)."""
from __future__ import annotations

import re

import yaml

from engine.common import ROOT

SKILLS = ROOT / ".claude" / "skills"
FILE_EXT = {"yaml", "yml", "json", "md", "py", "png", "mp4", "wav", "blend", "ass", "txt", "jsonl"}


def _front(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return yaml.safe_load(m.group(1)) if m else {}


def all_skills():
    out = []
    if not SKILLS.exists():
        return out
    for d in sorted(SKILLS.iterdir()):
        f = d / "SKILL.md"
        if not f.exists():
            continue
        t = f.read_text()
        fm = _front(t)
        cov = re.search(r"^Covers:\s*(.+)$", t, re.M)
        tools = sorted({x for x in re.findall(r"`([a-z]+\.[a-z_]+)`", t) if x.split(".")[1] not in FILE_EXT})
        out.append({"name": fm.get("name", d.name), "description": fm.get("description", ""),
                    "covers": [x.strip() for x in cov.group(1).split(",")] if cov else [],
                    "tools_referenced": tools, "path": str(f.relative_to(ROOT)),
                    "references": sorted(str(p.relative_to(ROOT)) for p in d.glob("*.md") if p.name != "SKILL.md")})
    return out


def find(name):
    for s in all_skills():
        if s["name"] == name or name in s["covers"]:
            return s
    return None
