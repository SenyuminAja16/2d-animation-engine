"""Regression test Phase 4B/4C: modul murni Python (tanpa Blender).
Jalankan: .venv/bin/python -m unittest tests.test_phase4 -v"""
import math
import unittest

from engine import grip as G
from engine import performance as PF
from engine import schedule as SCH
from engine import seats


class TestSchedule(unittest.TestCase):
    def test_eat_cycles_cover_span_exactly(self):
        for seed in range(20):
            cyc = SCH.eat_cycles(10, 250, seed)
            self.assertEqual(cyc[0][0], 10)
            self.assertEqual(sum(L for _, L in cyc), 240)
            for (a, L), (b, _) in zip(cyc, cyc[1:]):
                self.assertEqual(a + L, b)
            self.assertTrue(all(L >= 24 for _, L in cyc))

    def test_eat_cycles_seeded(self):
        self.assertEqual(SCH.eat_cycles(1, 300, 7), SCH.eat_cycles(1, 300, 7))
        self.assertNotEqual(SCH.eat_cycles(1, 300, 7), SCH.eat_cycles(1, 300, 8))

    def test_place_window_never_straddles_cut(self):
        # benchmark: sendok ditaruh tepat sebelum potongan f282 (Phase 3: transisi tersembunyi di potongan)
        f0, f1, note = SCH.place_window(282, SCH.PLACE + SCH.RETRACT, [1, 75, 159, 199, 226, 282], 860)
        self.assertLessEqual(f1, 282 - SCH.MARGIN)
        self.assertGreaterEqual(f0, 226 + SCH.MARGIN)
        self.assertEqual(f1 - f0, SCH.PLACE + SCH.RETRACT)

    def test_fit_phase(self):
        cuts = [1, 100, 200]
        self.assertEqual(SCH.fit_phase(130, 20, cuts, 300)[0], 130)            # bebas potongan
        nf, _ = SCH.fit_phase(195, 24, cuts, 300)                               # menabrak f200 dekat awal -> sesudah
        self.assertGreaterEqual(nf, 200 + SCH.MARGIN)
        nf, _ = SCH.fit_phase(170, 24, cuts, 300)                               # selesai sebelum potongan
        self.assertLessEqual(nf + 24, 200 - SCH.MARGIN)

    def test_cycle_at_normalized(self):
        cyc = [[10, 60]]
        k, L = SCH.cycle_at(40, cyc)
        self.assertAlmostEqual(k, 24.0)
        self.assertIsNone(SCH.cycle_at(70, cyc))


class TestGrip(unittest.TestCase):
    def test_profiles_exist_for_spec_props(self):
        for kind in ("piring", "sendok", "sutil", "gelas", "hp", "kardus", "bungkus", "helm"):
            p = G.profile(kind)
            self.assertIn(p["gaya"], G.STYLES, kind)
            self.assertIn("jarak", p)

    def test_hand_angle_power_is_axis_independent_of_sign(self):
        a = G.hand_angle((0, 1), "power")
        b = G.hand_angle((0, -1), "power")
        self.assertAlmostEqual(G.wrap_deg(a - b) % 180, 0.0, places=6)

    def test_hand_angle_pinch_points_fingers_along_axis(self):
        # sumbu ke bawah layar (y-down): tangan istirahat sudah menunjuk ke bawah -> 0 derajat
        self.assertAlmostEqual(G.hand_angle((0, 1), "pinch"), 0.0, places=6)
        v = G.rot_canvas((0, 1), G.hand_angle((1, 0), "pinch"))
        self.assertAlmostEqual(v[0], 1.0, places=6)

    def test_unknown_prop_has_default(self):
        self.assertIn("gaya", G.profile("benda_tak_dikenal"))


class TestSeats(unittest.TestCase):
    def test_kursi_anchor_height_and_facing(self):
        a = seats.anchors_for({"jenis": "kursi", "posisi": [1, 2], "arah": 90, "nama": "k"})[0]
        self.assertEqual(a["name"], "k.duduk")
        self.assertAlmostEqual(a["pos"][2], 0.475)
        self.assertAlmostEqual(a["maju"][0], 0.0, places=6)
        self.assertAlmostEqual(a["maju"][1], -1.0, places=6)

    def test_multi_slot(self):
        names = [a["name"] for a in seats.anchors_for({"jenis": "sofa", "posisi": [0, 0], "nama": "s"})]
        self.assertEqual(names, ["s.duduk", "s.duduk1", "s.duduk2"])

    def test_find(self):
        props = [{"jenis": "bangku", "posisi": [0, 0], "nama": "b"}]
        self.assertIsNotNone(seats.find(props, "b.duduk2"))
        self.assertIsNone(seats.find(props, "b.duduk9"))


class TestPerformance(unittest.TestCase):
    def _build(self, seed=3):
        chars = [{"name": "a", "rig": True, "cat": False, "events": [[1, "neutral"], [200, "smile"]]},
                 {"name": "b", "rig": True, "cat": False, "events": [[1, "surprised"]]}]
        V = {"a": {"neutral": {"eyes": "open"}, "smile": {"eyes": "happy"}}, "b": {"surprised": {"eyes": "wide"}}}
        dlg = [{"tokoh": "a", "f0": 40, "f1": 120, "kata": [["x", 40, 60], ["y", 62, 80], ["z", 100, 120]]}]
        return PF.build(chars, dlg, V, 400, seed, {"a": [(1, 401, -1)]})

    def test_blinks_in_every_open_eyed_emotion(self):
        out = self._build()
        self.assertTrue(any(v == "closed" and f < 200 for f, v in out["a"]["mata"]))        # neutral
        self.assertTrue(any(v == "closed" for f, v in out["b"]["mata"]))                    # surprised (wide) juga berkedip

    def test_listener_reacts_and_speaker_gestures_with_free_hand_only(self):
        out = self._build()
        self.assertTrue(out["b"]["alis"])                                                   # pendengar: alis naik
        self.assertTrue(out["b"]["angguk"])
        for g0, g1, hs, kind in out["a"]["gestur"]:
            self.assertEqual(hs, 1)                                                         # tangan -1 sibuk

    def test_seeded(self):
        self.assertEqual(self._build(3), self._build(3))
        self.assertNotEqual(self._build(3)["a"]["mata"], self._build(4)["a"]["mata"])

    def test_nod_curve(self):
        self.assertEqual(PF.nod_at([[10, 6.0]], 9), 0.0)
        self.assertAlmostEqual(PF.nod_at([[10, 6.0]], 10 + 4.5), 6.0 * math.sin(math.pi * 4.5 / 9), places=6)


if __name__ == "__main__":
    unittest.main()
