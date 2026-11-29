"""Subtitle gaya Shorts (1-3 kata, kata aktif berwarna) -> build/captions.ass"""


def ts(t):
    h, r = divmod(max(0, t), 3600); m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def ass_color(hexstr):
    h = hexstr.lstrip("#")
    return f"&H00{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def run(story, log=print):
    cfg = story.data.get("subtitle", {})
    path = story.path("captions.ass")
    if cfg is False or cfg.get("aktif", True) is False:
        path.write_text("")
        log("  subtitle: nonaktif"); return
    size = int(cfg.get("ukuran", 116))                           # 110-125: terbaca di layar ponsel
    outline = int(cfg.get("garis", 8))                           # tebal garis tepi 7-9
    pos = float(cfg.get("posisi", 640))                          # px from the bottom (of 1920); a value <= 1 is a
    margin = int(round((1 - pos) * 1920)) if pos <= 1 else int(pos)   # screen fraction: the subtitle's bottom edge
    #   measured from the top (production 'position: 0.72' was truncated to 0 px = under the platform UI, 2026-11-29)
    ml, mr = 70, 70
    if story.data.get("platform"):                               # platform safe area (platforms/<id>.yaml): above the
        from . import safe_area                                  # bottom UI, left of the action rail, inside the
        ml, mr, margin = safe_area.subtitle_margins(safe_area.load(story.data["platform"]), margin)  # crop of tall phones
    max_words = int(cfg.get("maks_kata", 3))
    hl = ass_color(cfg.get("warna_sorot", "#FFD400"))
    font = cfg.get("font", "Poppins")

    words = []
    for line in story.timeline["lines"]:
        tokens = line["text"].split()
        use_tokens = len(tokens) == len(line["words"])         # pakai teks asli (dengan tanda baca) bila cocok
        for i, w in enumerate(line["words"]):
            words.append({**w, "text": tokens[i] if use_tokens else w["w"]})
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or len(" ".join(x["text"] for x in cur)) >= 16 or w["text"][-1] in ",.?!\"":
            chunks.append(cur); cur = []
    if cur:
        chunks.append(cur)

    lines = []
    for i, c in enumerate(chunks):
        end = c[-1]["t1"] + 0.25
        if i + 1 < len(chunks):
            nxt = chunks[i + 1][0]["t0"]
            end = nxt if nxt - c[-1]["t1"] < 0.6 else end
        texts = [x["text"] for x in c]
        texts[-1] = texts[-1].rstrip(",")
        for j, w in enumerate(c):
            t1 = c[j + 1]["t0"] if j + 1 < len(c) else end
            body = " ".join("{\\c" + hl + "}" + t + "{\\c&HFFFFFF&}" if k == j else t for k, t in enumerate(texts))
            pop = "{\\fscx80\\fscy80\\t(0,90,\\fscx104\\fscy104)\\t(90,150,\\fscx100\\fscy100)}" if j == 0 else ""
            lines.append(f"Dialogue: 0,{ts(w['t0'])},{ts(t1)},Cap,,0,0,0,,{pop}{body}")
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,{outline},4,2,{ml},{mr},{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    path.write_text(head + "\n".join(lines) + "\n")
    log(f"  subtitle: {len(chunks)} potongan")
