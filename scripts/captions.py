"""Subtitle 1-3 kata gaya Shorts dari timestamp narasi -> build/captions.ass"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TL = json.loads((ROOT / "build/audio/timeline.json").read_text())
STORY = {s["id"]: s["text"] for s in json.loads((ROOT / "scripts/story.json").read_text())["shots"]}
MAX_WORDS, MAX_CHARS = 3, 16

def ts(t):
    h, r = divmod(max(0, t), 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"

words = []
for shot in TL["shots"]:
    tokens = STORY[shot["id"]].split()
    use_tokens = len(tokens) == len(shot["words"])        # pakai teks asli (dengan tanda baca) bila jumlahnya cocok
    for i, w in enumerate(shot["words"]):
        words.append({**w, "text": tokens[i] if use_tokens else w["w"]})

chunks, cur = [], []
for w in words:
    cur.append(w)
    txt = " ".join(x["text"] for x in cur)
    if len(cur) >= MAX_WORDS or len(txt) >= MAX_CHARS or w["text"][-1] in ",.?!":
        chunks.append(cur); cur = []
if cur:
    chunks.append(cur)

HL = r"{\c&H00D4FF&}"          # kuning (#FFD400, format BGR) untuk kata yang sedang diucapkan
WHITE = r"{\c&HFFFFFF&}"
lines = []
for i, c in enumerate(chunks):
    end = c[-1]["t1"] + 0.25
    if i + 1 < len(chunks):
        nxt = chunks[i + 1][0]["t0"]
        end = nxt if nxt - c[-1]["t1"] < 0.6 else end
    texts = [x["text"] for x in c]
    texts[-1] = texts[-1].rstrip(",")
    for j, w in enumerate(c):
        t0 = w["t0"]
        t1 = c[j + 1]["t0"] if j + 1 < len(c) else end
        body = " ".join(HL + t + WHITE if k == j else t for k, t in enumerate(texts))
        pop = r"{\fscx80\fscy80\t(0,90,\fscx104\fscy104)\t(90,150,\fscx100\fscy100)}" if j == 0 else ""
        lines.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},Cap,,0,0,0,,{pop}{body}")

head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Poppins,96,&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,5,4,2,80,80,640,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
(ROOT / "build/captions.ass").write_text(head + "\n".join(lines) + "\n")
print(len(chunks), "caption chunks")
