"""Provider-independent voice configuration + usage-rights policy (Studio v1.1).

project.yaml:
  delivery: {use: internal}            # internal | commercial   (default internal: previews, pilots, permitted tests)
  voice:
    provider: edge_tts                 # see PROVIDERS
    license:                           # required for commercial use (recorded by the USER, never assumed)
      status: verified                 # verified | unverified
      terms: "<provider/model terms or contract reference>"
      evidence: "<path or URL of the licence / contract / model card>"
      verified_by: "<who checked it>"
      verified_at: "YYYY-MM-DD"

Commercial delivery is BLOCKED unless the provider can grant commercial use AND a verified licence record with
existing evidence is present. No provider is assumed cleared; no paid API is called; nothing is purchased.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from engine.common import ROOT

PROVIDERS = {
    "edge_tts": {
        "implemented": True, "network": True, "cost": "free", "word_timestamps": "native (WordBoundary)",
        "commercial_use": "not_granted",
        "terms": "Unofficial client of Microsoft Edge's online read-aloud voices. The library licence covers its code, "
                 "not the voices; Microsoft grants no commercial licence through it (docs/studio/VOICE.md).",
        "use": "internal previews, pilots, otherwise permitted testing"},
    "user_narration": {
        "implemented": True, "network": False, "cost": "user-supplied",
        "word_timestamps": "sidecar <audio>.words.json [{w,t0,t1}] or an even estimate (flagged; lip-sync timing WARN)",
        "commercial_use": "per_contract",
        "terms": "Rights come from the narrator's release/contract; record it as the licence evidence.",
        "use": "any use the narrator's contract allows"},
    "azure_speech": {
        "implemented": False, "network": True, "cost": "paid per character (free tier exists)",
        "word_timestamps": "native", "commercial_use": "per_provider_terms",
        "terms": "Official Azure AI Speech SDK; commercial use under the Azure subscription terms. Needs the user's own "
                 "credentials -- the studio never creates or buys a subscription.",
        "use": "deferred: provider interface documented, not wired"},
    "piper_local": {
        "implemented": False, "network": False, "cost": "free, offline", "word_timestamps": "via forced alignment",
        "commercial_use": "per_voice_model",
        "terms": "Engine code licence (MIT / GPL-3.0 depending on fork) is not the voice licence: each voice model "
                 "has its own dataset licence, several are non-commercial. Verify the chosen model card.",
        "use": "deferred"},
    "kokoro_local": {
        "implemented": False, "network": False, "cost": "free, local", "word_timestamps": "via alignment",
        "commercial_use": "per_model_license",
        "terms": "Model weights are published under an open licence on the model card; voice packs and training data "
                 "terms must be checked by the user for the chosen version. Not assumed cleared.",
        "use": "deferred"},
}
COMMERCIAL_CAPABLE = {"per_contract", "per_provider_terms", "per_voice_model", "per_model_license"}


def config(pr):
    v = pr.meta.get("voice") or {}
    return {"provider": v.get("provider", "edge_tts"), "license": v.get("license") or {},
            "use": (pr.meta.get("delivery") or {}).get("use", "internal")}


def _evidence_exists(ev):
    if not ev:
        return False
    if str(ev).startswith(("http://", "https://")):
        return True                                   # a URL is recorded as evidence; its content is the user's check
    p = Path(ev)
    return (p if p.is_absolute() else ROOT / p).exists()


def check(pr):
    c = config(pr)
    prov = PROVIDERS.get(c["provider"])
    if prov is None:
        return {"ok": False, "use": c["use"], "provider": c["provider"],
                "message": f"unknown voice provider '{c['provider']}' (known: {', '.join(PROVIDERS)})"}
    if not prov["implemented"]:
        return {"ok": False, "use": c["use"], "provider": c["provider"],
                "message": f"voice provider '{c['provider']}' is not implemented ({prov['use']})"}
    lic = c["license"]
    if c["use"] != "commercial":
        note = (f"use={c['use']}: {c['provider']} output allowed for internal/permitted testing"
                + ("; NOT cleared for commercial delivery" if prov["commercial_use"] == "not_granted" or
                   lic.get("status") != "verified" else ""))
        return {"ok": True, "use": c["use"], "provider": c["provider"], "message": note, "commercial_cleared": False}
    if prov["commercial_use"] not in COMMERCIAL_CAPABLE:
        return {"ok": False, "use": "commercial", "provider": c["provider"],
                "message": f"commercial delivery BLOCKED: {c['provider']} grants no commercial use ({prov['terms'][:140]}). "
                           f"Alternatives: {', '.join(k for k, v in PROVIDERS.items() if v['commercial_use'] in COMMERCIAL_CAPABLE)}"}
    if lic.get("status") != "verified" or not lic.get("verified_by") or not _evidence_exists(lic.get("evidence")):
        return {"ok": False, "use": "commercial", "provider": c["provider"],
                "message": f"commercial delivery BLOCKED: no verified licence record for {c['provider']} "
                           f"(project.yaml voice.license: status verified, terms, evidence, verified_by, verified_at)"}
    return {"ok": True, "use": "commercial", "provider": c["provider"], "commercial_cleared": True,
            "message": f"commercial use recorded as verified by {lic['verified_by']} ({lic.get('terms', '')[:80]})"}


# ---------------------------------------------------------------------- user-supplied narration
def prepare_user_narration(pr, story, log=print):
    """write user audio as the engine's TTS cache so engine/tts.py reuses it (no network, no engine change).
    production.yaml narration line: {id, text, audio: path/to/line.wav} (+ optional <audio>.words.json)."""
    from engine.common import digest
    prod = pr.production() or {}
    lines = {l.get("id"): l for l in prod.get("narration") or [] if isinstance(l, dict)}
    cache_f = story.path("audio", "cache.json")
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    report = []
    for line in story.lines:
        src = (lines.get(line["id"]) or {}).get("audio")
        if not src:
            raise ValueError(f"voice provider user_narration: line {line['id']} has no `audio:` file")
        p = Path(src) if Path(src).is_absolute() else pr.dir / src
        if not p.exists():
            raise FileNotFoundError(f"narration audio for {line['id']} not found: {p}")
        mp3 = story.path("audio", f"{line['id']}.mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-ac", "1", "-ar", "24000", str(mp3)], check=True)
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                             "csv=p=0", str(mp3)]))
        side = p.with_suffix(p.suffix + ".words.json")
        side2 = p.with_name(p.stem + ".words.json")
        sf = side if side.exists() else (side2 if side2.exists() else None)
        if sf:
            words = json.loads(sf.read_text())
            est = False
        else:                                             # even estimate weighted by word length (flagged)
            ws = line["text"].split()
            tot = sum(len(w) + 1 for w in ws) or 1
            t, words = 0.0, []
            for w in ws:
                d = dur * (len(w) + 1) / tot
                words.append({"w": w.strip(",.!?;:"), "t0": round(t, 3), "t1": round(t + d * 0.9, 3)})
                t += d
            est = True
        key = digest([line["text"], line["voice"], line["rate"], line["pitch"]])
        cache[line["id"]] = {"key": key, "words": words, "provider": "user_narration", "source": str(p),
                             "timing_estimated": est}
        report.append({"line": line["id"], "seconds": round(dur, 2), "timing_estimated": est})
        log(f"  user narration {line['id']}: {dur:.2f}s" + (" (word timing ESTIMATED)" if est else ""))
    cache_f.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    return report
