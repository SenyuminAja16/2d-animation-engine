"""Targeted correction 2026-11-29: tapered torso, warm-charcoal curve limbs, stand-up that clears the chair,
world-planted walk feet, chair-footprint / world foot-lock QC, depth-aware temporal reprojection.
No Blender, no network. Run: .venv/bin/python -m unittest tests.test_motion_silhouette -v"""
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from engine import plan as planner
from engine import qa_rules as Q
from engine import rig2d as R
from engine.common import Story

FX = Path(__file__).parent / "fixtures" / "plan" / "standup"


class Silhouette(unittest.TestCase):
    def test_tapered_balanced_torso(self):
        b, w = R.PROFILES["balanced"], R.PROFILES["balanced_wide"]
        self.assertAlmostEqual(b["head"], w["head"])                          # head size kept
        self.assertAlmostEqual(b["torso"], w["torso"])                        # torso height kept
        ratio = b["body_w"] / w["body_w"]
        self.assertTrue(0.75 <= ratio <= 0.80, ratio)                         # ~20-25 % narrower, not the 60 % version
        self.assertGreater(b["taper"], 0.0)
        old = R.PROF
        try:
            R.PROF = b
            self.assertLess(R.body_kx(R.HIP_Y), R.body_kx(760))              # narrower toward the hem
            self.assertEqual(R.body_kx(700), R.body_kx(760))                  # shoulders untouched above the taper
        finally:
            R.PROF = old

    def test_head_torso_width_range(self):
        lo, hi, fail = Q.GEO["proportion"]["head_torso_w"]
        self.assertTrue(lo <= 1.35 <= hi)                                     # corrected torso
        self.assertLess(1.06, lo)                                             # first balanced torso (too wide) -> WARN
        self.assertGreater(2.0, fail)                                         # old slim head -> FAIL

    def test_curve_ink_lighter_warm_charcoal(self):
        from engine import chars as C
        lum = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]        # noqa: E731
        self.assertGreater(lum(R.CURVE_INK), lum(C.INK) * 1.5)                # readable on dark sets
        self.assertLess(lum(R.CURVE_INK), 100)                                # still an ink, not a grey cable
        self.assertGreater(R.CURVE_INK[0], R.CURVE_INK[2])                    # warm


class StandUpPlan(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(FX, self.tmp / "standup")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_rise_glide_clears_the_seat_before_the_step(self):
        p = planner.build_plan(Story(self.tmp / "standup"))
        om = next(c for c in p["characters"] if c["name"] == "omar")
        self.assertEqual(len(om["glides"]), 1)
        g0, g1 = om["glides"][0]
        self.assertEqual(g1 - g0, planner.RISE_FRAMES)
        self.assertGreaterEqual(om["walking"][0][0], g1)                      # the step starts after the rise
        loc = {k[0]: k[1:3] for k in om["loc"]}
        moved = float(np.hypot(loc[g1][0] - loc[g0][0], loc[g1][1] - loc[g0][1]))
        self.assertGreaterEqual(moved, planner.RISE_CLEAR + 0.2)             # past the seat front edge, not in place


class WorldFootQC(unittest.TestCase):
    def _rec(self, f, gnd, stance=1, mirror=1.0):
        return {"f": f, "hidden": False, "view": "q", "mirror": mirror, "root": [0, 0, 0], "ang": {}, "j": {},
                "soles": {"-1": [0, 0, 0.0, 0.0, gnd, stance, gnd]}, "pelvis_z": 0.5}

    def test_planted_foot_world_slide(self):
        ctx = {"fps": 30, "cuts": [], "characters": {"a": {"height": 1.7, "u": 0.001, "sits": [], "walking": [[1, 10]]}}}
        good = [self._rec(f, [0.3, 0.2]) for f in range(1, 10)]
        bad = [self._rec(f, [0.3 + 0.03 * f, 0.2]) for f in range(1, 10)]
        rg = Q.geometry_findings({"a": good}, ctx)
        rb = Q.geometry_findings({"a": bad}, ctx)
        self.assertFalse([x for x in rg["findings"] if x["check"] == "foot_sliding"])
        self.assertTrue([x for x in rb["findings"] if x["check"] == "foot_sliding" and x["status"] == "FAIL"])

    def test_swing_foot_is_not_checked(self):
        ctx = {"fps": 30, "cuts": [], "characters": {"a": {"height": 1.7, "u": 0.001, "sits": [], "walking": [[1, 10]]}}}
        swing = [self._rec(f, [0.3 + 0.05 * f, 0.2], stance=0) for f in range(1, 10)]
        r = Q.geometry_findings({"a": swing}, ctx)
        self.assertFalse([x for x in r["findings"] if x["check"] == "foot_sliding"])


class DepthReprojection(unittest.TestCase):
    """two planes (near card + far wall), camera dolly sideways: parallax must cancel, injected noise must not"""
    H, W, EXT = 384, 320, np.array([-0.3, 0.3, -0.36, 0.36])

    def _scene(self, tx):
        jj, ii = np.mgrid[0:self.H, 0:self.W].astype(float)
        e = self.EXT
        xn = e[0] + (ii + 0.5) / self.W * (e[1] - e[0])
        yn = e[3] - (jj + 0.5) / self.H * (e[3] - e[2])
        rng = np.random.default_rng(5)
        tex_far, tex_near = rng.uniform(40, 200, (200, 200)), rng.uniform(40, 200, (200, 200))
        zf, zn = 6.0, 2.0
        xw_n = tx + xn * zn
        near = np.abs(xw_n) < 0.25
        z = np.where(near, zn, zf)
        xw = tx + xn * z
        yw = yn * z
        u = ((xw + 5) * 12).astype(int) % 200
        v = ((yw + 5) * 12).astype(int) % 200
        img = np.where(near, tex_near[v, u], tex_far[v, u]).astype(np.float32)
        M = np.eye(4)
        M[0, 3] = tx
        return img, z.astype(np.float32), M

    def _window(self, noise=0.0):
        F, D = {}, {}
        g = np.random.default_rng(1)
        for i, f in enumerate((10, 11, 12)):
            img, z, M = self._scene(0.01 * i)
            if noise:
                img = np.clip(img + g.normal(0, noise, img.shape), 0, 255).astype(np.float32)
            F[f], D[f] = img, (z, M, self.EXT)
        return F, D

    def test_identity(self):
        img, z, M = self._scene(0.0)
        w, ok, err = Q.tn_reproject(img, z, (M, self.EXT), (M, self.EXT), z)
        self.assertGreater(ok.mean(), 0.97)                                    # depth edges are masked
        self.assertLess(float(np.abs(w - img)[ok].mean()), 1e-3)
        self.assertLess(float(err.max()), 1e-3)

    def test_parallax_is_not_flicker(self):
        F, D = self._window()
        r = Q.local_temporal_noise(F, depth=D)
        self.assertEqual(r["method"], "depth_reprojection")
        self.assertEqual(r["status"], "PASS", r)
        # the tile-shift method cannot cancel two depths in one tile: this is the false positive the depth mode removes
        self.assertEqual(Q.local_temporal_noise(F)["status"], "FAIL")

    def test_noise_still_detected(self):
        F, D = self._window(noise=14.0)
        self.assertEqual(Q.local_temporal_noise(F, depth=D)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
