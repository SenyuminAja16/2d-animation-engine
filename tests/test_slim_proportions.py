"""Slim Hybrid proportions (Style 01 default since 2026-11-28) + balanced composition. No Blender, no network.
Run: .venv/bin/python -m unittest tests.test_slim_proportions -v"""
import json
import unittest

from engine import chars as C
from engine import rig2d as R
from studio.core import compile as CC
from studio.registry import styles

from tests import test_studio as TS


class SlimDefault(unittest.TestCase):
    def _compile(self, **extra):
        st = styles.get("hybrid_cartoon")
        prod = dict(json.loads(json.dumps(TS.Compile.PROD)), **extra)
        return CC.Compiler(st).compile(prod, st.character_presets())

    def test_style_default_is_balanced(self):
        # 2026-11-29: balanced proportions replaced slim as the default; slim stays selectable
        out = self._compile()
        self.assertTrue(all((t.get("rupa") or {}).get("proporsi") == "balanced" for t in out["tokoh"].values()))
        self.assertEqual(out["komposisi_kamera"], "balanced")
        out = self._compile(character_proportions="slim")
        self.assertTrue(all(t["rupa"]["proporsi"] == "slim" for t in out["tokoh"].values()))

    def test_chibi_legacy_preset(self):
        out = self._compile(character_proportions="chibi", camera_composition=True)
        for t in out["tokoh"].values():
            self.assertEqual(t["rupa"]["proporsi"], "chibi")
            self.assertIsNone(C.normalize(t)["proporsi"])                 # chibi = classic drawing
        self.assertIs(out["komposisi_kamera"], True)


class Profile(unittest.TestCase):
    def test_context_restores_classic_constants(self):
        before = (R.SHOULDER, R.NECK, R.ELBOW, R.WRIST, R.HAND, R.SEAT_Y, R.TURN_PX, R.LOOK_PX)
        with R.proportions("slim"):
            self.assertIsNotNone(R.PROF)
            self.assertLess(R.NECK[1], 720)                               # hips/torso raised: neck higher
            self.assertGreater(R.HAND[1], 228)                            # longer arms
        self.assertIsNone(R.PROF)
        self.assertEqual(before, (R.SHOULDER, R.NECK, R.ELBOW, R.WRIST, R.HAND, R.SEAT_Y, R.TURN_PX, R.LOOK_PX))

    def test_head_fits_canvas_and_aim_heights(self):
        for name in R.PROFILES:
            with R.proportions(name):
                hx, hy = R.head_pt(C.HX, C.HY)
                top = hy - (C.HY - 41) * R.PROF["head"]                  # tallest hair (afro) top at classic y 41
                self.assertGreaterEqual(top, 0, name)
                self.assertLess(R.body_pt(500, R.HIP_Y)[1], R.HIP_Y)
            if name in R.COMPARISON_ONLY:                                     # evidence sheets only, not selectable
                self.assertIsNone(C.normalize({"proporsi": name})["proporsi"])
            else:
                self.assertIsNotNone(C.normalize({"proporsi": name})["proporsi"])
        hh, mh = R.subject_heights("slim")
        self.assertGreater(hh, 0.645)                                      # head sits higher than classic
        self.assertEqual(R.subject_heights(None), (0.645, 0.41))


if __name__ == "__main__":
    unittest.main()
