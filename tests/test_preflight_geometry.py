"""Pre-render quality gates (2026-11-29): geometric + motion preflight rules, local temporal noise metric, gate wiring.
Regression = replay of compact samples cut from REAL historical builds (tests/fixtures/geometry, made by
scripts/dev/make_geometry_fixtures.py); false-negative tests = known-bad cases must be detected, known-good must pass.
No Blender, no network. Run: .venv/bin/python -m unittest tests.test_preflight_geometry -v"""
import copy
import gzip
import json
import math
import unittest
from pathlib import Path

import numpy as np
import yaml

from engine import qa_rules as Q

FX = Path(__file__).parent / "fixtures" / "geometry"


def fixture(name):
    with gzip.open(FX / f"{name}.json.gz", "rt") as fh:
        return json.load(fh)


def run(fx):
    return Q.geometry_findings(fx["samples"], fx["ctx"])


def hits(res, check, ch=None, status=None):
    return [f for f in res["findings"] if f["check"] == check and (ch is None or f["character"] == ch)
            and (status is None or f["status"] == status)]


def covers(fs, frame):
    return any(f["frames"] and f["frames"][0] <= frame <= f["frames"][1] for f in fs)


class LimbShape(unittest.TestCase):
    S, E, W = (0.0, 0.0), (0.0, -0.3), (0.3, -0.3)                 # 90 deg elbow

    def test_curve_is_not_a_cable(self):
        a0, a1 = (0.0, 0.02), (0.32, -0.3)                          # _awal / _ujung extensions of bl_rig._limb_curve
        sh = Q.limb_shape(self.S, self.E, self.W, a0, a1)
        self.assertLess(sh["cable_frac"], Q.GEO["cable_frac"])
        self.assertEqual(sh["inflections"], 0)                      # monotonic: no S-wiggle
        self.assertGreater(sh["len_ratio"], Q.GEO["limb_len_warn"])  # no rubber shortening at 90 deg

    def test_hinged_strip_is_a_cable(self):
        strip = [(0.0, -0.3 * t / 10) for t in range(11)] + [(0.3 * t / 10, -0.3) for t in range(1, 11)]
        sh = Q.limb_shape(self.S, self.E, self.W, strip=strip)
        self.assertGreaterEqual(sh["cable_frac"], Q.GEO["cable_frac"])

    def test_bend_sign(self):
        self.assertAlmostEqual(abs(Q.bend_deg(self.S, self.E, self.W)), 90.0, places=3)
        self.assertAlmostEqual(Q.bend_deg((0, 0), (0, -1), (0, -2)), 0.0, places=6)


class HistoricalRegressions(unittest.TestCase):
    """Defects that shipped in earlier builds must be detected (false-negative guard)."""

    def test_stick_9e429a4_grip_flip_and_hyperflex(self):
        r = run(fixture("stick_slim_jointflip"))
        self.assertTrue(covers(hits(r, "joint_flip", "sam", "FAIL"), 161))
        self.assertTrue(covers(hits(r, "joint_flip", "priya", "FAIL"), 492))
        self.assertTrue(covers(hits(r, "hyperflex", "priya", "FAIL"), 493))
        self.assertTrue(hits(r, "angular_limb", "sam"))             # skinned stick limbs read as hinged cables

    def test_slim_head_too_large(self):
        r = run(fixture("stick_slim_jointflip"))
        for ch in ("sam", "priya"):
            self.assertTrue(hits(r, "proportions", ch, "FAIL"), ch)

    def test_old_engine_sit_stand(self):
        r = run(fixture("old_engine_sitstand"))
        self.assertTrue(covers(hits(r, "drawing_swap", "omar"), 214))       # thigh pop at the drawing -> rig swap
        self.assertTrue(hits(r, "step_clear", "omar"))                      # standing inside the chair footprint
        self.assertTrue(hits(r, "seat_contact", "omar", "FAIL"))
        pops = hits(r, "limb_pop", "sam", "FAIL")                           # 4-frame sprite walk cycle pops
        self.assertGreaterEqual(len(pops), 4)

    def test_curve_knee_pop_at_full_extension(self):
        r = run(fixture("curve_knee_pop"))
        self.assertTrue(covers(hits(r, "joint_speed", "omar"), 232))
        self.assertTrue(covers(hits(r, "joint_speed", "omar", "FAIL"), 235))   # arm swing-out at the walk start

    def test_one_frame_turn_pop(self):
        # false negative found by the independent review (2026-11-29): f232 -> f233 front <-> 3/4 switch in one frame
        r = run(fixture("curve_knee_pop"))
        self.assertTrue(covers(hits(r, "turn_pop", "omar"), 233))

    def test_standing_inside_chair_footprint(self):
        # false negative fixed 2026-11-29: step_clear used the root-to-seat-centre distance and skipped walk frames
        r = run(fixture("curve_standing_in_chair"))
        fs = hits(r, "step_clear", "omar", "FAIL")
        for f in (233, 240, 245):
            self.assertTrue(covers(fs, f), f)

    def test_edge_on_turn(self):
        # false negative found by the independent review of the 2026-11-29 correction: the squash turn through a
        # 0.4-wide card reads as a paper flip, and turn_pop (one-frame switches only) PASSed it
        r = run(fixture("curve_edge_on_turn"))
        fs = hits(r, "turn_edge_on", "omar", "FAIL")
        self.assertTrue(covers(fs, 147) or covers(fs, 146))
        self.assertTrue(covers(fs, 233) or covers(fs, 232))
        self.assertFalse(hits(run(fixture("curve_good_idle")), "turn_edge_on"))

    def test_poly_signed_dist(self):
        sq = [(0, 0), (1, 0), (1, 1), (0, 1)]
        self.assertLess(Q.poly_signed_dist(sq, (0.5, 0.5)), 0)
        self.assertAlmostEqual(Q.poly_signed_dist(sq, (1.2, 0.5)), 0.2, places=6)

    def test_known_good_window(self):
        r = run(fixture("curve_good_idle"))
        # the window was "known-good" for the checks of its time; the extended pointing arm of that engine sagged into
        # a U (independent review, f94-99 / f114), which arm_sag (2026-11-29) now detects -- the only FAIL allowed
        fails = [f for f in r["findings"] if f["status"] == "FAIL"]
        self.assertEqual({f["check"] for f in fails}, {"arm_sag"}, fails)
        self.assertTrue(covers(fails, 114))
        for c in ("angular_limb", "joint_flip", "hyperflex", "limb_length", "foot_sliding", "turn_pop"):
            self.assertEqual(r["summary"][c], "PASS", c)

    def test_front_view_depth_is_not_tested(self):
        r = run(fixture("curve_good_idle"))
        self.assertIn("front_view_depth", [n["check"] for n in r["not_tested"]])
        self.assertNotEqual(r["summary"]["status"], "NOT_TESTED")


class Synthetic(unittest.TestCase):
    """Defects with no historical build (or that must be caught in isolation)."""

    def _good(self):
        return copy.deepcopy(fixture("curve_good_idle"))

    def test_scissor_walk(self):
        fx = self._good()
        fx["ctx"]["characters"]["sam"]["walking"] = [[90, 112]]
        for r in fx["samples"]["sam"]:
            if 90 <= r["f"] < 112:
                r["view"] = "q"
                hx, hy = 0.0, 0.66
                # thighs cross ~0.2 leg lengths below the hips (two hip pivots), shins back out, both soles planted
                r["j"]["leg-1"][:3] = [[hx - 0.06, hy], [hx + 0.07, hy - 0.26], [hx + 0.02, 0.13]]
                r["j"]["leg+1"][:3] = [[hx + 0.06, hy], [hx - 0.07, hy - 0.26], [hx - 0.02, 0.13]]
                for sd in ("-1", "1"):
                    r["soles"][sd][2] = 0.0
        res = run(fx)
        self.assertTrue(hits(res, "scissor_walk", "sam"), [f["check"] for f in res["findings"]])

    def test_single_frame_elbow_flip(self):
        fx = self._good()
        rec = next(r for r in fx["samples"]["sam"] if r["f"] == 115)
        S, E, W = rec["j"]["arm-1"][:3]
        # mirror the elbow across the shoulder-wrist line for ONE frame and bend it hard (IK branch flip)
        dx, dy = W[0] - S[0], W[1] - S[1]
        n = math.hypot(dx, dy)
        nx, ny = -dy / n, dx / n
        mid = ((S[0] + W[0]) / 2, (S[1] + W[1]) / 2)
        for k, sgn in ((114, 1), (115, -1), (116, 1)):
            r = next(x for x in fx["samples"]["sam"] if x["f"] == k)
            r["j"]["arm-1"][1] = [mid[0] + sgn * 0.12 * nx, mid[1] + sgn * 0.12 * ny]
            r["j"]["arm-1"][0], r["j"]["arm-1"][2] = list(S), list(W)
        res = run(fx)
        self.assertTrue(covers(hits(res, "joint_flip", "sam", "FAIL"), 115))


class LocalTemporal(unittest.TestCase):
    def _tex(self, H=256, W=320, seed=1):
        g = np.random.default_rng(seed)
        base = g.uniform(60, 190, (H // 8 + 2, W // 8 + 2))
        return np.kron(base, np.ones((8, 8)))                    # blocky texture: alignable, high detail

    def test_smooth_pan_passes(self):
        t = self._tex(H=300, W=360)
        fr = {f: t[20:276, 20 + 2 * i:340 + 2 * i] for i, f in enumerate(range(10, 16))}   # camera pan 2 px / frame
        self.assertEqual(Q.local_temporal_noise(fr)["status"], "PASS")

    def test_sparkle_fails(self):
        t = self._tex()[:256, :320]
        g = np.random.default_rng(7)
        fr = {}
        for f in range(10, 16):
            x = t.copy()
            x[:, :160] += g.normal(0, 14, (256, 160))           # boiling sampling noise on half the frame
            fr[f] = np.clip(x, 0, 255)
        self.assertEqual(Q.local_temporal_noise(fr)["status"], "FAIL")

    def test_too_few_frames_not_tested(self):
        t = self._tex()[:256, :320]
        self.assertEqual(Q.local_temporal_noise({1: t, 2: t})["status"], "NOT_TESTED")
        self.assertEqual(Q.local_temporal_noise({1: t, 2: t, 3: t}, cuts=[2])["status"], "NOT_TESTED")


class GateWiring(unittest.TestCase):
    def test_profile_order(self):
        p = yaml.safe_load(Path("styles/hybrid_cartoon/qc/profile.yaml").read_text())
        self.assertIn("qc.geometry", p["levels"]["2_scene"])
        self.assertTrue(p["preflight"]["solid_preview_evidence"])
        self.assertEqual(p["preflight"]["temporal_windows"], "per_shot")

    def test_tools_registered(self):
        from studio.registry import tools as T
        T.load_all()
        REGISTRY = T.REGISTRY
        for t in ("qc.geometry", "render.solid_preview", "qc.flicker", "qc.foot_sliding"):
            self.assertIn(t, REGISTRY)
            self.assertIsNotNone(REGISTRY[t].fn, t)

    def test_style_defaults(self):
        st = yaml.safe_load(Path("styles/hybrid_cartoon/style.yaml").read_text())
        self.assertEqual((st["character_proportions"], st["character_limbs"]), ("balanced", "curve"))

    def test_eevee_stability_settings(self):
        src = Path("engine/blender_build.py").read_text()
        self.assertIn("filter_size = 1.5", src.replace("filter_size=1.5", "filter_size = 1.5"))
        self.assertIn('"clamp_surface_indirect", 3.0', src)


if __name__ == "__main__":
    unittest.main()
