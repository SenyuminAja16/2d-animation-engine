"""Mobile adaptive composition and platform safe areas (2026-11-29): device viewports, overlay profiles, subtitle
placement and the qc.safe_area evaluation on real Free Coffee Tomorrow fixtures (old build: subtitles truncated to the
bottom edge under the platform UI; new build: platform-safe subtitles)."""
import gzip
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import safe_area as SA  # noqa: E402

FX = ROOT / "tests" / "fixtures" / "safe_area"


def fixture(n):
    with gzip.open(FX / f"{n}.json.gz", "rt") as fh:
        return json.load(fh)


class Viewports(unittest.TestCase):
    def setUp(self):
        self.cfg = SA.load("youtube_shorts")

    def test_devices_and_modes(self):
        names = {f"{v['device']} {v['mode']}" for v in SA.views(self.cfg)}
        for d in ("9:16", "9:18", "9:19.5", "9:20", "9:21"):
            self.assertIn(f"{d} fit", names)
        self.assertNotIn("9:16 fill", names)                 # identical to fit on the master ratio
        self.assertIn("9:21 fill", names)

    def test_fill_crops_sides_fit_letterboxes(self):
        u0, v0, u1, v1 = SA.visible_rect(SA.ratio_key("9:20"), "fill")
        self.assertAlmostEqual(u0, 0.1, places=3)
        self.assertAlmostEqual(u1, 0.9, places=3)
        self.assertEqual((v0, v1), (0.0, 1.0))
        self.assertEqual(SA.visible_rect(SA.ratio_key("9:20"), "fit"), (0.0, 0.0, 1.0, 1.0))

    def test_overlays_map_into_video(self):
        z = SA.overlay_rects(self.cfg, SA.ratio_key("9:16"), "fit", "default")
        self.assertEqual(z["default:right_rail"], (0.83, 0.4, 1.0, 0.87))
        zf = SA.overlay_rects(self.cfg, SA.ratio_key("9:20"), "fill", "default")
        self.assertLess(zf["default:right_rail"][0], 0.83)  # rail reaches further into the cropped video

    def test_protected_devices(self):
        self.assertTrue(SA.protected(self.cfg, "9:20"))
        self.assertFalse(SA.protected(self.cfg, "9:21"))   # evaluated and reported, not enforced

    def test_subtitle_box_and_margins(self):
        u0, u1, vb = SA.subtitle_box(self.cfg)
        self.assertGreater(u0, 0.1)                         # inside the 9:21 crop
        self.assertLess(u1, 0.77)                           # left of the action rail
        self.assertLess(vb, 0.70)                           # above the expanded description
        ml, mr, mv = SA.subtitle_margins(self.cfg, 0)
        self.assertGreater(mr, ml)
        self.assertGreaterEqual(mv, round((1 - vb) * 1920))

    def test_no_platform_is_legacy(self):
        cfg = SA.load(None)
        self.assertEqual(SA.overlay_rects(cfg, SA.ratio_key("9:16"), "fit"), {})


class Evaluate(unittest.TestCase):
    def setUp(self):
        self.cfg = SA.load("youtube_shorts")

    def test_synthetic_face_under_rail_and_crop(self):
        scr = {"a": {"10": {"head": [0.80, 0.50, 0.95, 0.58]},             # under the right rail
                     "11": {"head": [0.02, 0.30, 0.12, 0.36]},             # cut by the 9:20 centre crop
                     "12": {"head": [0.40, 0.25, 0.50, 0.31]}}}            # safe
        fs = SA.evaluate(scr, self.cfg)
        fr = lambda c: {f for x in fs if x["check"] == c and x["status"] == "FAIL" for a, b in x["frames"] for f in range(a, b + 1)}  # noqa: E731
        self.assertIn(10, fr("overlay_occlusion"))
        self.assertIn(11, fr("device_crop"))
        self.assertNotIn(12, fr("device_crop") | fr("overlay_occlusion"))

    def test_hands_only_while_working(self):
        scr = {"a": {"5": {"head": [0.4, 0.2, 0.5, 0.3], "hand+1": [0.9, 0.6]},
                     "50": {"head": [0.4, 0.2, 0.5, 0.3], "hand+1": [0.9, 0.6]}}}
        fs = SA.evaluate(scr, self.cfg, acts={"a": [(40, 60, "point")]})
        hands = {f for x in fs if "hand" in x["part"] and x["status"] == "FAIL" for a, b in x["frames"] for f in range(a, b + 1)}
        self.assertEqual(hands, {50})

    def test_subtitle_parse(self):
        ass = ("Style: Cap,Poppins,116,&H0,&H0,&H0,&H0,-1,0,0,0,100,100,0,0,1,8,4,2,161,301,634,1\n"
               "Dialogue: 0,0:00:01.00,0:00:02.00,Cap,,0,0,0,,{\\c&H00FF&}Every day.\n")
        (f0, f1, box, text), = SA.subtitle_boxes(ass)
        self.assertEqual((f0, f1, text), (25, 48, "Every day."))
        self.assertAlmostEqual(box[3], 1 - 634 / 1920, places=3)


class CafeRegression(unittest.TestCase):
    """real builds of Free Coffee Tomorrow: 'subtitles.position: 0.72' was truncated to 0 px (bottom edge, under the
    platform UI) -- caught by subtitle_overlay; the platform-safe build places every subtitle clear of all overlays"""

    def run_fx(self, n):
        fx = fixture(n)
        return SA.evaluate(fx["screen"], SA.load("youtube_shorts"), acts={k: [tuple(a) for a in v] for k, v in fx["acts"].items()},
                           subs=SA.subtitle_boxes(fx["captions"]), cuts=fx["cuts"])

    def test_old_build_subtitles_under_ui(self):
        fs = self.run_fx("cafe_before")
        self.assertTrue(any(f["check"] == "subtitle_overlay" and f["status"] == "FAIL" for f in fs))

    def test_new_build_subtitles_and_faces_clear(self):
        fs = self.run_fx("cafe_after")
        self.assertFalse([f for f in fs if f["check"].startswith("subtitle")])
        self.assertFalse([f for f in fs if f["part"] == "face" and f["check"] == "overlay_occlusion" and f["status"] == "FAIL"])

    def test_new_build_reports_pointing_hand_under_rail(self):
        # shot 3 is a user-authored ('custom') camera: the director does not reframe it, QC reports it before render
        fs = self.run_fx("cafe_after")
        self.assertTrue(any(f["subject"] == "sam" and "point" in f["part"] and f["status"] == "FAIL" for f in fs))


class Captions(unittest.TestCase):
    def test_fraction_position_and_platform(self):
        import tempfile

        from engine import captions

        class St:
            def __init__(self, d, tl):
                self.data, self.timeline, self.dir = d, tl, Path(tempfile.mkdtemp())

            def path(self, n):
                return self.dir / n
        tl = {"lines": [{"text": "Every day.", "words": [{"w": "Every", "t0": 0.1, "t1": 0.4}, {"w": "day", "t0": 0.4, "t1": 0.8}]}]}
        s = St({"subtitle": {"posisi": 0.72}}, tl)
        captions.run(s, log=lambda *a: None)
        self.assertIn(",70,70,538,", s.path("captions.ass").read_text())      # 0.72 of the height, not 0 px
        s = St({"subtitle": {"posisi": 0.72}, "platform": "youtube_shorts"}, tl)
        captions.run(s, log=lambda *a: None)
        style = [ln for ln in s.path("captions.ass").read_text().splitlines() if ln.startswith("Style:")][0]
        ml, mr, mv = map(int, style.split(",")[19:22])
        self.assertEqual((ml, mr, mv), SA.subtitle_margins(SA.load("youtube_shorts"), 538))


if __name__ == "__main__":
    unittest.main()
