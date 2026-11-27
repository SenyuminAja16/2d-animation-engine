"""Narasi per baris dengan edge-tts + timestamp per kata -> build/audio/timeline.json
Baris yang teks/suaranya tidak berubah tidak dibuat ulang (cache)."""
import asyncio
import json
import subprocess

import edge_tts

from .common import digest

PAD_BEFORE = 0.15


def _duration(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))


async def _synth(text, voice, rate, pitch, path):
    words = []
    com = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    with open(path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "t0": ch["offset"] / 1e7, "t1": (ch["offset"] + ch["duration"]) / 1e7})
    return words


def run(story, log=print):
    cache_f = story.path("audio", "cache.json")
    cache = json.loads(cache_f.read_text()) if cache_f.exists() else {}
    # Waktu diakumulasi dalam MILIDETIK INTEGER (Phase 4A): start(n+1) == start(n) + dur(n) persis.
    # (Phase 3: round(start) dan round(dur) terpisah -> 9.38 + 5.854 = 15.234000000000002 > 15.234 -> n4 dianggap n3.)
    t_ms, lines = 0, []
    for line in story.lines:
        voice, rate, pitch = line["voice"], line["rate"], line["pitch"]
        key = digest([line["text"], voice, rate, pitch])
        mp3 = story.path("audio", f"{line['id']}.mp3")
        if cache.get(line["id"], {}).get("key") == key and mp3.exists():
            words = cache[line["id"]]["words"]
        else:
            log(f"  suara: {line['id']} ({voice})")
            words = asyncio.run(_synth(line["text"], voice, rate, pitch, mp3))
            cache[line["id"]] = {"key": key, "words": words}
        pause = line["pause"]
        dur_ms = int(round((_duration(mp3) + PAD_BEFORE + pause) * 1000))
        pad_ms = int(round(PAD_BEFORE * 1000))
        wl = []
        for w in words:
            w0 = t_ms + pad_ms + int(round(w["t0"] * 1000))
            w1 = max(w0 + 1, t_ms + pad_ms + int(round(w["t1"] * 1000)))
            wl.append({"w": w["w"], "t0": w0 / 1000, "t1": min(w1, t_ms + dur_ms) / 1000})
        lines.append({"id": line["id"], "text": line["text"], "start": t_ms / 1000, "dur": dur_ms / 1000,
                      "start_ms": t_ms, "end_ms": t_ms + dur_ms, "audio": str(mp3), "words": wl})
        t_ms += dur_ms
    cache_f.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    story.path("audio", "timeline.json").write_text(json.dumps({"total": t_ms / 1000, "total_ms": t_ms, "time_unit": "ms",
                                                                 "lines": lines}, ensure_ascii=False, indent=1))
    log(f"  narasi total {t_ms / 1000:.1f} detik, {len(lines)} baris")
