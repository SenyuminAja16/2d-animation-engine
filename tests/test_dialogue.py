"""Regresi Phase 4A — waktu dialog & event mulut.
Jalankan:  .venv/bin/python -m unittest tests.test_dialogue -v
(tanpa Blender; memakai story.yaml + timeline.json aktual benchmark dan cerita sintetis di direktori sementara)"""
import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from engine import plan as planner
from engine.common import Cues, Story, StoryError, frame, normalize_timeline, to_ms

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "stories" / "benchmark_warung"

# timeline persis seperti yang dihasilkan tts.py Phase 3 (start & dur dibulatkan terpisah) -> memicu bug float
PHASE3_TL = {"total": 28.622, "lines": [
    {"id": "n1", "start": 0.0, "dur": 5.254, "words": [{"w": "Jam", "t0": 0.251, "t1": 0.606}, {"w": "malam", "t0": 1.027, "t1": 3.963}]},
    {"id": "n2", "start": 5.254, "dur": 4.126, "words": [{"w": "Cuma", "t0": 5.505, "t1": 5.782}, {"w": "menyala", "t0": 7.5, "t1": 8.097}]},
    {"id": "n3", "start": 9.38, "dur": 5.854, "words": [{"w": "Pak", "t0": 9.631, "t1": 10.223}, {"w": "pedas", "t0": 13.2, "t1": 13.937}]},
    {"id": "n4", "start": 15.234, "dur": 5.134, "words": [{"w": "Tumben", "t0": 15.484, "t1": 16.165}, {"w": "Jal", "t0": 16.456, "t1": 17.067},
                                                         {"w": "Buat", "t0": 18.003, "t1": 18.323}, {"w": "siapa", "t0": 18.4, "t1": 19.017}]},
    {"id": "n5", "start": 20.368, "dur": 8.254, "words": [{"w": "Buat", "t0": 20.618, "t1": 20.921}, {"w": "istri", "t0": 20.921, "t1": 21.236},
                                                         {"w": "tahun", "t0": 24.5, "t1": 24.923}]},
]}


def _events_in(ch, a, b):
    return [(f, v) for f, v in ch["events"] if a <= f <= b]


def _variant_at(ch, f):
    cur = None
    for ff, v in ch["events"]:
        if ff <= f:
            cur = v
    return cur


class TestTimeBase(unittest.TestCase):
    def test_float_artifact_reproduced(self):
        """dokumentasi bug: perbandingan float lama memasukkan awal n4 ke interval n3"""
        n3, n4 = PHASE3_TL["lines"][2], PHASE3_TL["lines"][3]
        self.assertEqual(n3["start"] + n3["dur"], 15.234000000000002)
        self.assertTrue(n3["start"] <= n4["start"] < n3["start"] + n3["dur"])          # perilaku lama (salah)

    def test_normalized_boundaries_are_contiguous(self):
        tl = normalize_timeline(copy.deepcopy(PHASE3_TL))
        L = tl["lines"]
        for a, b in zip(L, L[1:]):
            self.assertEqual(a["end_ms"], b["start_ms"], f"{a['id']}->{b['id']}")
        self.assertEqual(L[2]["end_ms"], 15234)
        self.assertEqual(L[3]["start_ms"], 15234)

    def test_line_at_half_open(self):
        cue = Cues(copy.deepcopy(PHASE3_TL))
        self.assertEqual(cue.line_at(15.234)["id"], "n4")
        self.assertEqual(cue.line_at(15.2334)["id"], "n3")           # 15233 ms (resolusi ms)
        self.assertEqual(cue.line_at(20.368)["id"], "n5")
        self.assertEqual(cue.line_at(0.0)["id"], "n1")

    def test_line_of_from_cue_id(self):
        cue = Cues(copy.deepcopy(PHASE3_TL))
        self.assertEqual(cue.line_of("n4"), "n4")
        self.assertEqual(cue.line_of("n4:buat"), "n4")
        self.assertEqual(cue.line_of("n5:tahun+0.2"), "n5")
        self.assertIsNone(cue.line_of(12.0))
        self.assertIsNone(cue.line_of("akhir"))

    def test_line_end_after_start(self):
        cue = Cues(copy.deepcopy(PHASE3_TL))
        for l in PHASE3_TL["lines"]:
            self.assertGreater(cue.line_end(l["id"]), cue(l["id"]))

    def test_frame_rounding_rule(self):
        self.assertEqual(frame(0.0), 1)
        self.assertEqual(frame(15.234), 458)           # 457.02 -> 457 (+1)
        self.assertEqual(frame(0.05), 3)               # 1.5 frame -> setengah ke atas (aturan eksplisit)
        self.assertEqual(frame(15.234000000000002), frame(15.234))
        self.assertEqual(to_ms(15.234000000000002), 15234)


def _make_story(tmp, data, tl):
    d = Path(tmp) / "s"
    (d / "build" / "audio").mkdir(parents=True)
    (d / "story.yaml").write_text(yaml.safe_dump(data, allow_unicode=True))
    (d / "build" / "audio" / "timeline.json").write_text(json.dumps(tl))
    return Story(d)


SYN = {"judul": "uji", "narasi": [{"id": l["id"], "teks": "x"} for l in PHASE3_TL["lines"]],
       "latar": {"lokasi": "jalan_kota", "waktu": "malam"},
       "tokoh": {"a": {"posisi": [-1, 2], "rupa": {}}, "b": {"posisi": [1, 2], "rupa": {}}},
       "shot": [{"mulai": 0, "kamera": "pembuka"}]}


class TestAdjacentDialogue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _plan(self, acts):
        data = copy.deepcopy(SYN); data["aksi"] = acts
        return planner.build_plan(_make_story(self.tmp, data, copy.deepcopy(PHASE3_TL)))

    def _check_dialogue(self, p, who, line):
        dl = [d for d in p["dialogue"] if d["tokoh"] == who and d["baris"] == line]
        self.assertEqual(len(dl), 1, f"{who}/{line}: entri dialog")
        d = dl[0]
        self.assertGreater(d["f1"], d["f0"])
        self.assertGreater(d["n_event_buka"], 0)
        ch = next(c for c in p["characters"] if c["name"] == who)
        for w, w0, w1 in d["kata"]:                                     # tiap kata: mulut terbuka di dalam rentangnya
            vs = {_variant_at(ch, f) for f in range(w0, w1)}
            self.assertIn(d["buka"], vs, f"{who}/{line} kata '{w}' f{w0}-{w1}: tanpa mulut terbuka ({vs})")
        return d

    def test_adjacent_lines_both_speakers(self):
        p = self._plan([{"tokoh": "a", "lakukan": "bicara", "dari": "n3", "ekspresi": "senyum"},
                        {"tokoh": "b", "lakukan": "bicara", "dari": "n4", "ekspresi": "kaget", "lalu": "senyum"},
                        {"tokoh": "a", "lakukan": "bicara", "dari": "n5", "ekspresi": "senyum"}])
        self._check_dialogue(p, "a", "n3")
        d4 = self._check_dialogue(p, "b", "n4")
        d5 = self._check_dialogue(p, "a", "n5")
        self.assertEqual(d4["buka"], "surprisedtalk")
        self.assertEqual(d5["buka"], "smiletalk")
        self.assertEqual(len(d4["kata"]), 4)                            # hanya kata n4
        self.assertTrue(all(w0 >= d4["f0"] for _, w0, _ in d4["kata"]))

    def test_word_cue_start(self):
        p = self._plan([{"tokoh": "b", "lakukan": "bicara", "dari": "n4:buat", "ekspresi": "normal"}])
        d = self._check_dialogue(p, "b", "n4")
        self.assertEqual([w for w, _, _ in d["kata"]], ["Buat", "siapa"])

    def test_numeric_start_on_exact_boundary(self):
        p = self._plan([{"tokoh": "b", "lakukan": "bicara", "dari": 15.234, "ekspresi": "normal"}])
        self._check_dialogue(p, "b", "n4")

    def test_invalid_range_rejected(self):
        with self.assertRaises(StoryError):
            self._plan([{"tokoh": "b", "lakukan": "bicara", "dari": "n4", "sampai": "n3"}])


@unittest.skipUnless((BENCH / "build" / "audio" / "timeline.json").exists(), "timeline benchmark belum ada")
class TestBenchmark(unittest.TestCase):
    def test_all_benchmark_dialogue(self):
        p = planner.build_plan(Story(BENCH))
        story = yaml.safe_load((BENCH / "story.yaml").read_text())
        talks = [a for a in story["aksi"] if a["lakukan"] == "bicara"]
        self.assertEqual(len(p["dialogue"]), len(talks))
        for d in p["dialogue"]:
            ch = next(c for c in p["characters"] if c["name"] == d["tokoh"])
            self.assertGreater(d["f1"], d["f0"], d)
            self.assertGreater(d["n_event_buka"], 0, d)
            for w, w0, w1 in d["kata"]:
                self.assertIn(d["buka"], {_variant_at(ch, f) for f in range(w0, w1)}, (d["tokoh"], d["baris"], w))
        by = {(d["tokoh"], d["baris"]) for d in p["dialogue"]}
        self.assertIn(("darto", "n4"), by)
        self.assertIn(("jali", "n5"), by)


if __name__ == "__main__":
    unittest.main()
