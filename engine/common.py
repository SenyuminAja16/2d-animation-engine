"""Hal-hal umum: membaca story.yaml, lokasi folder, dan pembaca 'cue' waktu.

Cue adalah cara menunjuk waktu di narasi tanpa menulis detik:
    "s2"              -> awal baris narasi s2
    "s2:meniup"       -> saat kata "meniup" mulai diucapkan di baris s2
    "s3:tidak#2"      -> kemunculan ke-2 kata "tidak" di baris s3
    "s5:itu.end"      -> saat kata "itu" selesai diucapkan
    "s2:pak-0.1"      -> 0,1 detik sebelum kata "pak"
    "end"             -> akhir video
    12.5              -> detik ke-12,5 (angka biasa)
"""
import hashlib
import json
import math
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FPS = 30


class StoryError(Exception):
    pass


class Story:
    def __init__(self, story_dir):
        self.dir = Path(story_dir).resolve()
        f = self.dir / "story.yaml"
        if not f.exists():
            raise StoryError(f"Tidak ada {f}")
        self.data = yaml.safe_load(f.read_text()) or {}
        self.slug = self.dir.name
        self.build = self.dir / "build"
        self.out = self.dir / "output"
        d = self.data
        self.voice = d.get("suara", "id-ID-ArdiNeural")
        self.lines = []
        for i, l in enumerate(d.get("narasi", [])):
            if isinstance(l, str):
                l = {"teks": l}
            self.lines.append({"id": str(l.get("id", f"n{i + 1}")), "text": l.get("teks", l.get("text", "")),
                               "voice": l.get("suara", self.voice), "rate": l.get("kecepatan", d.get("kecepatan", "+0%")),
                               "pitch": l.get("nada", d.get("nada", "+0Hz")), "pause": float(l.get("jeda", d.get("jeda", 0.45)))})
        if not self.lines:
            raise StoryError("story.yaml belum punya 'narasi'")

    def path(self, *parts):
        p = self.build.joinpath(*parts)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def timeline(self):
        f = self.build / "audio" / "timeline.json"
        if not f.exists():
            raise StoryError("Narasi belum dibuat. Jalankan langkah 'tts' dulu.")
        return normalize_timeline(json.loads(f.read_text()))


def to_ms(t):
    """detik (float) -> milidetik integer (pembulatan setengah ke atas, deterministik)"""
    return int(math.floor(float(t) * 1000 + 0.5))


def normalize_timeline(tl):
    """Phase 4A: representasi waktu tunggal = milidetik integer.
    Tiap baris mendapat start_ms / end_ms dengan aturan batas eksplisit: interval SETENGAH-TERBUKA [start_ms, end_ms),
    dan end_ms baris n == start_ms baris n+1 (tidak ada celah / tumpang tindih akibat pembulatan float).
    Kata mendapat t0_ms / t1_ms. Field detik (start, dur, t0, t1, total) tetap ada untuk konsumen lama (audio, subtitle).
    Timeline lama (tanpa *_ms) dinormalisasi di sini, jadi build lama tetap bisa dipakai."""
    lines = tl["lines"]
    for l in lines:
        l["start_ms"] = to_ms(l["start"]) if "start_ms" not in l else int(l["start_ms"])
    for i, l in enumerate(lines):
        nxt = lines[i + 1]["start_ms"] if i + 1 < len(lines) else None
        own_end = int(l["end_ms"]) if "end_ms" in l else to_ms(l["start"] + l["dur"])
        l["end_ms"] = nxt if nxt is not None else own_end           # rapat ke baris berikutnya
        if l["end_ms"] <= l["start_ms"]:
            raise StoryError(f"timeline: baris {l['id']} berdurasi nol/negatif ({l['start_ms']}..{l['end_ms']} ms)")
        for w in l["words"]:
            w["t0_ms"], w["t1_ms"] = to_ms(w["t0"]), to_ms(w["t1"])
    tl["total_ms"] = int(tl.get("total_ms") or to_ms(tl["total"]))
    if lines:
        tl["total_ms"] = max(tl["total_ms"], lines[-1]["end_ms"])
    tl["time_unit"] = "ms"
    return tl


def norm_word(w):
    return re.sub(r"[^\w]", "", w.lower())


CUE_RE = re.compile(r"^(?P<line>[A-Za-z0-9_]+)(?::(?P<word>[^#+\-.]+?)(?:#(?P<n>\d+))?(?P<end>\.end)?)?"
                    r"\s*(?P<off>[+-]\s*\d+(?:\.\d+)?)?$")


class Cues:
    def __init__(self, timeline):
        self.tl = timeline if "total_ms" in timeline and all("end_ms" in l for l in timeline["lines"]) \
            else normalize_timeline(timeline)
        self.lines = {l["id"]: l for l in self.tl["lines"]}
        self.total = self.tl["total"]

    def line_of(self, cue):
        """ID baris yang DIRUJUK cue ('n4', 'n4:kata', 'n4:kata+0.2'); None bila cue berupa angka/awal/akhir.
        Dipakai untuk aksi bicara: baris ditentukan oleh ID, bukan dengan mencari interval waktu."""
        if cue is None or isinstance(cue, (int, float)):
            return None
        m = CUE_RE.match(str(cue).strip())
        if not m or m["line"] not in self.lines:
            return None
        return m["line"]

    def line_at(self, t):
        """baris yang aktif pada waktu t (detik), interval setengah-terbuka [start_ms, end_ms) dalam ms integer"""
        ms = to_ms(t)
        for l in self.tl["lines"]:
            if l["start_ms"] <= ms < l["end_ms"]:
                return l
        return self.tl["lines"][-1] if self.tl["lines"] and ms >= self.tl["lines"][-1]["start_ms"] else None

    def __call__(self, cue):
        if cue is None:
            return None
        if isinstance(cue, (int, float)):
            return float(cue)
        cue = str(cue).strip()
        if cue in ("end", "akhir"):
            return self.total
        if cue in ("start", "awal"):
            return 0.0
        m = CUE_RE.match(cue)
        if not m:
            raise StoryError(f"Cue '{cue}' tidak dikenali (contoh: s2, s2:kata, s2:kata#2, s2:kata.end, s2:kata+0.3)")
        line = self.lines.get(m["line"])
        if line is None:
            raise StoryError(f"Cue '{cue}': baris '{m['line']}' tidak ada. Baris yang ada: {', '.join(self.lines)}")
        if m["word"] is None:
            t = line["start"]
        else:
            w = norm_word(m["word"])
            hits = [x for x in line["words"] if norm_word(x["w"]) == w]
            n = int(m["n"] or 1)
            if len(hits) < n:
                words = " ".join(x["w"] for x in line["words"])
                raise StoryError(f"Cue '{cue}': kata '{m['word']}' (ke-{n}) tidak ada di baris {m['line']}: \"{words}\"")
            t = hits[n - 1]["t1" if m["end"] else "t0"]
        if m["off"]:
            t += float(m["off"].replace(" ", ""))
        return max(0.0, min(self.total, t))

    def line_end(self, line_id):
        """akhir UCAPAN baris (akhir kata terakhir), bukan akhir jeda"""
        l = self.lines[line_id]
        return l["words"][-1]["t1_ms"] / 1000 if l["words"] else l["end_ms"] / 1000

    def words_between(self, t0, t1):
        """kata yang MULAI di [t0, t1) — dibandingkan dalam ms integer (tanpa toleransi float)"""
        a, b = to_ms(t0), to_ms(t1)
        return [w for l in self.tl["lines"] for w in l["words"] if a <= w["t0_ms"] < b]


def frame(t):
    """detik -> nomor frame (frame pertama = 1). Lewat ms integer, pembulatan setengah ke atas (aturan batas eksplisit:
    kejadian pada ms m jatuh di frame floor(m*FPS/1000 + 0.5) + 1)."""
    ms = to_ms(t)
    return (ms * FPS + 500) // 1000 + 1


def digest(obj):
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]
