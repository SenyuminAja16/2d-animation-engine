"""Directional (camera-aware 2.5D) turns, 2026-11-29: intermediate yaw drawings, the directional / multi-angle QC
checks and their regression fixtures (real defective frames of intermediate engine builds, plus the accepted build)."""
import gzip
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT))
import qa_rules as Q  # noqa: E402

FX = ROOT / "tests" / "fixtures" / "geometry"


def fixture(name):
    with gzip.open(FX / f"{name}.json.gz", "rt") as fh:
        return json.load(fh)


def hits(res, check, status="FAIL"):
    return [f for f in res["findings"] if f["check"] == check and f["status"] == status]


def frames(fs):
    return {f for x in fs for f in range(x["frames"][0], x["frames"][1] + 1)}


class DirectionalFixtures(unittest.TestCase):
    def run_fx(self, name):
        fx = fixture(name)
        return Q.geometry_findings(fx["samples"], fx["ctx"])

    def test_skipped_drawing_is_a_sprite_pop(self):
        r = self.run_fx("dir_sprite_pop_sam")                       # q -> y50 in one frame (y75 skipped)
        self.assertIn(78, frames(hits(r, "sprite_pop")))
        self.assertIn(78, frames(hits(r, "face_feature_jump", "WARN")))

    def test_flip_on_asymmetric_drawing(self):
        r = self.run_fx("dir_flip_off_front_omar")                  # mirror flipped between front and y25
        self.assertIn(146, frames(hits(r, "limb_discontinuity")))
        self.assertIn(146, frames(hits(r, "turn_pop")))

    def test_seated_leg_mode_switch(self):
        r = self.run_fx("dir_seated_mode_omar")
        self.assertIn(146, frames(hits(r, "joint_flip")) | frames(hits(r, "limb_pop")))

    def test_deduplicated_flip_key_hand_jump(self):
        r = self.run_fx("dir_channel_dedupe_omar")
        self.assertIn(82, frames(hits(r, "limb_discontinuity")))

    def test_walk_phase_per_canvas_leg(self):
        r = self.run_fx("dir_walk_flip_omar")
        self.assertIn(240, frames(hits(r, "limb_discontinuity")))

    def test_accepted_build_is_clean(self):
        for name in ("dir_good", "dir_good_omar_turns"):
            r = self.run_fx(name)
            self.assertEqual(hits(r, "sprite_pop") + hits(r, "limb_discontinuity") + hits(r, "limb_swap")
                             + hits(r, "face_feature_jump") + hits(r, "face_feature_jump", "WARN"), [], name)
            self.assertEqual([f for f in r["findings"] if f["status"] == "FAIL"], [], name)

    def test_drawings_change_one_step_per_frame(self):
        fx = fixture("dir_good")
        recs = [x for x in fx["samples"]["sam"] if not x["hidden"]]
        seq = [Q.drawing_index(x) for x in recs]
        self.assertIn(0, seq)                                       # passes through front ...
        self.assertTrue(any(abs(s) == 4 for s in seq if s is not None))   # ... from the 3/4 drawing
        for a, b in zip(seq, seq[1:]):
            if a is not None and b is not None:
                self.assertLessEqual(abs(a - b), 1)


def rec(f, **kw):
    r = {"f": f, "hidden": False, "view": "front", "mirror": 1.0, "j": {}, "ang": {}, "limb_vis": {}, "root": [0, 0, 0]}
    r.update(kw)
    return r


CTX = {"cuts": [1], "characters": {"a": {"u": 0.0013, "limbs": "curve", "directional": True,
                                         "orient_support": {"front": "supported", "front_3q": "supported",
                                                            "side": "supported (profile drawing)",
                                                            "rear_3q": "NOT_SUPPORTED: back drawing used",
                                                            "back": "supported"}}}}


class DirectionalRules(unittest.TestCase):
    def test_arm_sag_u_shape(self):
        S, W = (0.0, 0.0), (0.6, 0.05)
        self.assertGreater(Q.arm_sag([S, (0.3, -0.08), W]), 0.06)     # elbow hangs below the line: U
        self.assertEqual(Q.arm_sag([S, (0.3, 0.06), W]), 0.0)         # slight convex arc: natural
        self.assertEqual(Q.arm_sag([S, (0.05, -0.3), (0.1, -0.6)]), 0.0)   # hanging arm is not "extended"

    def test_forced_front_facing_and_mirrored(self):
        s = {"a": [rec(10, drawing="q", orient=[0, 130.0, "rear_3q", "yaw100"]),
                   rec(11, drawing="y50", mirror=-1.0, orient=[0, 30.0, "front_3q", "yaw50"])]}
        r = Q.geometry_findings(s, CTX)
        fs = hits(r, "view_orientation")
        self.assertEqual(frames(fs), {10, 11})
        self.assertIn(10, frames(hits(r, "view_unsupported", "WARN")))

    def test_limb_swap_physical(self):
        A, B = [[0, 0, 1], [0.3, 0, 1]], [[1, 0, 1], [0.8, 0, 1]]
        s = {"a": [rec(10, jw={"arm-1": A, "arm+1": B}), rec(11, jw={"arm-1": B, "arm+1": A})]}
        self.assertIn(11, frames(hits(Q.geometry_findings(s, CTX), "limb_swap")))
        # the same data after a mirror flip is a relabel (canvas arm -1 now draws the other physical arm): no swap
        s = {"a": [rec(10, jw={"arm-1": A, "arm+1": B}, drawing="front"),
                   rec(11, mirror=-1.0, jw={"arm-1": B, "arm+1": A}, drawing="front")]}
        self.assertEqual(hits(Q.geometry_findings(s, CTX), "limb_swap"), [])

    def test_prop_detach_and_elevation(self):
        s = {"a": [rec(10, prop_d={"cup": 0.03}), rec(11, prop_d={"cup": 0.11, }, cam_elev=60.0)]}
        r = Q.geometry_findings(s, CTX)
        self.assertIn(11, frames(hits(r, "prop_detach")))
        self.assertIn(11, frames(hits(r, "camera_elevation")))

    def test_hand_penetration_deep_fails(self):
        s = {"a": [rec(10, env=[["hand+1", "plant", 0.005]]), rec(12, env=[["hand+1", "plant", 0.02]])]}
        r = Q.geometry_findings(s, CTX)
        self.assertIn(10, frames(hits(r, "env_penetration")))
        self.assertIn(12, frames(hits(r, "env_penetration", "WARN")))


class DirectionalDrawings(unittest.TestCase):
    def test_view_turn_and_named_drawings(self):
        from engine import chars as C
        self.assertEqual(C.view_turn("front"), 0.0)
        self.assertEqual(C.view_turn("q"), 1.0)
        self.assertEqual(C.view_turn(0.5), 0.5)
        self.assertIsNone(C.view_turn("back"))
        sp = C.normalize({"rambut": "keriting"})
        a, b = C.Canvas(), C.Canvas()
        C.hair_and_head(a, sp, "q")
        C.hair_and_head(b, sp, 1.0)                                 # numeric 1 == the 3/4 drawing
        self.assertEqual(a.im.tobytes(), b.im.tobytes())

    def test_intermediate_eyes_move_monotonically(self):
        from engine import chars as C
        from engine import rig2d as R
        xs = []
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            c = C.Canvas()
            R._face_part(c, eyes="open", turn=t)
            m = R._feature_metrics(c.im, True)
            self.assertEqual(len(m["eyes"]), 2)
            xs.append(sum(e[0] for e in m["eyes"]) / 2)
        self.assertEqual(xs, sorted(xs))                            # eyes slide toward the facing side
        steps = [b - a for a, b in zip(xs, xs[1:])]
        self.assertLess(max(steps) / max(1e-6, min(steps)), 1.6)    # evenly spaced (no jump between drawings)


class MultiAngle(unittest.TestCase):
    def test_diagnostic_cameras(self):
        from studio.tools.qc import _ma_cameras
        plan = {"end": 40, "characters": [{"name": "a", "loc": [[1, 0, 0, 0], [40, 1, 0, 0]]},
                                          {"name": "b", "loc": [[1, 2, 1, 0]]}]}
        cams = _ma_cameras(plan, ["a", "b"])
        self.assertTrue({f"az{a:03d}" for a in range(0, 360, 45)} <= set(cams))
        self.assertTrue({"orbit", "high40_az270", "low_az270", "dolly_az300", "ots_a"} <= set(cams))
        f, pos, tgt = cams["high40_az270"][0][:3]
        import math
        el = math.degrees(math.atan2(pos[2] - tgt[2], math.dist(pos[:2], tgt[:2])))
        self.assertAlmostEqual(el, 40.0, delta=0.5)

    def test_invariance_compare(self):
        from studio.tools.qc import _ma_compare
        mk = lambda h, rx: {"samples": {"a": [rec(5, orient=[h, 0, "front", "front"], root=[rx, 0, 0],   # noqa: E731
                                                  soles={"-1": [0, 0, 0.0, 0, [rx, 0], None, None]})]},
                            "props_world": {"cup": {"5": [rx, 0, 1]}}}
        same = _ma_compare({"c1": mk(10.0, 0.0), "c2": mk(10.0, 0.0)}, Q.GEO)
        self.assertEqual((same["heading_max_deg"], same["root_max_m"], same["prop_max_m"]), (0.0, 0.0, 0.0))
        diff = _ma_compare({"c1": mk(10.0, 0.0), "c2": mk(40.0, 0.1)}, Q.GEO)
        self.assertAlmostEqual(diff["heading_max_deg"], 30.0)
        self.assertAlmostEqual(diff["root_max_m"], 0.1)


if __name__ == "__main__":
    unittest.main()
