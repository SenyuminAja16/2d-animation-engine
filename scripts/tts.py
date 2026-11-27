"""Narasi per shot dengan edge-tts + timestamp per kata -> build/audio/timeline.json"""
import asyncio, json, subprocess, sys
from pathlib import Path
import edge_tts

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "build" / "audio"
PAD_BEFORE, PAD_AFTER = 0.15, 0.45  # detik jeda di awal/akhir tiap shot

def duration(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))

async def synth(text, voice, rate, path):
    words = []
    com = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    with open(path, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "t0": ch["offset"] / 1e7, "t1": (ch["offset"] + ch["duration"]) / 1e7})
    return words

async def main():
    story = json.loads((ROOT / "scripts" / "story.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    t, timeline = 0.0, []
    for s in story["shots"]:
        mp3 = OUT / f"{s['id']}.mp3"
        words = await synth(s["text"], story["voice"], story["rate"], mp3)
        d = duration(mp3) + PAD_BEFORE + PAD_AFTER
        timeline.append({"id": s["id"], "start": round(t, 3), "dur": round(d, 3), "audio": str(mp3),
                         "words": [{"w": w["w"], "t0": round(t + PAD_BEFORE + w["t0"], 3), "t1": round(t + PAD_BEFORE + w["t1"], 3)} for w in words]})
        t += d
    (OUT / "timeline.json").write_text(json.dumps({"total": round(t, 3), "shots": timeline}, indent=1, ensure_ascii=False))
    print(f"total {t:.2f}s"); [print(s["id"], s["start"], s["dur"], len(s["words"])) for s in timeline]

asyncio.run(main())
