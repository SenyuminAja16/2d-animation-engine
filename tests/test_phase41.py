"""Regression test Phase 4.1-A4: validator HARUS menandai kasus gagal Phase 4 yang dulu lolos (false negative).
Angka diambil dari build P4-1472c66e2e / P4-2297686747 (interaksi.json):
  - galat orientasi tangan sutil ~40° (median 39,7°)
  - piring dipegang dengan skala presentasi 0,74x
  - serah-terima gelas: residual 0,148 m (110,8 px) di frame perpindahan f325
Jalankan: .venv/bin/python -m unittest tests.test_phase41 -v"""
import unittest

from engine import grip as G
from engine import qa_rules as QA


def rows(n, ori=0.0, k=1.0, res_m=0.0, res_px=0.0, mode="hand", f0=1):
    return [[f0 + i, res_m, res_px, k, mode, ori] for i in range(n)]


class TestKnownFailuresAreDetected(unittest.TestCase):
    def test_utensil_orientation_40deg_fails(self):
        tol = G.profile("sutil")["toleransi_orientasi"]
        self.assertEqual(tol, 10)
        r = QA.orientation(rows(100, ori=39.7), tol)
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["di_atas_toleransi"], 100)

    def test_orientation_within_tolerance_passes(self):
        r = QA.orientation(rows(100, ori=0.5), 10)
        self.assertEqual(r["status"], "PASS")

    def test_orientation_single_spike_warns_not_passes(self):
        rr = rows(100, ori=0.5)
        rr[50][5] = 15.0                                    # 1 frame di atas toleransi, < 2x toleransi
        self.assertEqual(QA.orientation(rr, 10)["status"], "WARN")
        rr[50][5] = 52.0                                    # > 2x toleransi -> FAIL walau hanya 1 frame
        self.assertEqual(QA.orientation(rr, 10)["status"], "FAIL")

    def test_plate_scale_074_fails(self):
        smin = G.profile("piring")["presentasi"]["skala_min"]
        self.assertEqual(smin, 1.0)
        r = QA.physical_scale(rows(80, k=0.7404), smin)
        self.assertEqual(r["status"], "FAIL")
        self.assertAlmostEqual(r["skala_min_terukur"], 0.7404, places=4)

    def test_plate_scale_one_passes(self):
        self.assertEqual(QA.physical_scale(rows(80, k=1.0), 1.0)["status"], "PASS")

    def test_handover_0148m_fails(self):
        ev = [{"benda": "teh", "frame": 325, "residual_pemberi_px": 58.9, "residual_penerima_px": 110.8,
               "lompatan_m": 0.148, "residual_maks_m": 0.1476}]
        r = QA.handover(ev)
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(len(r["serah"][0]["alasan"]), 3)

    def test_handover_reachable_continuous_passes(self):
        ev = [{"benda": "teh", "frame": 325, "residual_pemberi_px": 0.0, "residual_penerima_px": 0.0,
               "lompatan_m": 0.0095, "residual_maks_m": 0.0}]
        self.assertEqual(QA.handover(ev)["status"], "PASS")

    def test_pick_jump_fails(self):
        ev = [{"benda": "teh", "frame": 131, "lompatan_m": 0.2836, "residual_maks_px": 74.9}]
        self.assertEqual(QA.transitions(ev)["status"], "FAIL")

    def test_wrist_bend_at_limit_fails(self):
        self.assertEqual(QA.wrist({f: 74.9 for f in range(100)})["status"], "FAIL")
        self.assertEqual(QA.wrist({f: 20.0 for f in range(100)})["status"], "PASS")


class TestStatusSeparation(unittest.TestCase):
    def test_not_applicable_vs_not_tested(self):
        self.assertIn("NOT_APPLICABLE", QA.STATUSES)
        self.assertIn("NOT_TESTED", QA.STATUSES)
        self.assertEqual(QA.handover([])["status"], "NOT_APPLICABLE")
        self.assertEqual(QA.orientation([], 10)["status"], "NOT_APPLICABLE")
        self.assertEqual(QA.transitions([])["status"], "NOT_APPLICABLE")

    def test_only_visible_frames_count(self):
        rr = rows(10, ori=40.0)                             # benda di luar bingkai: tidak relevan
        self.assertEqual(QA.orientation(rr, 10, frames=set())["status"], "NOT_APPLICABLE")
        self.assertEqual(QA.orientation(rr, 10, frames={1, 2})["status"], "FAIL")

    def test_summary_counts_all_statuses(self):
        s = QA.summarize({"a": {"status": "PASS"}, "b": {"status": "NOT_APPLICABLE"}, "c": {"status": "NOT_TESTED"}})
        self.assertEqual(s["PASS"], 1)
        self.assertEqual(s["NOT_APPLICABLE"], 1)
        self.assertEqual(s["NOT_TESTED"], 1)


class TestGripProfiles41(unittest.TestCase):
    def test_tolerances_per_grip_type(self):
        self.assertEqual(G.profile("sutil")["toleransi_orientasi"], 10)
        self.assertEqual(G.profile("sendok")["toleransi_orientasi"], 10)
        self.assertEqual(G.profile("piring")["toleransi_orientasi"], 20)
        self.assertEqual(G.profile("gelas")["toleransi_orientasi"], 25)
        for k in ("hp", "kardus", "bungkus", "helm"):
            self.assertIn("toleransi_orientasi", G.profile(k))

    def test_dof_declared_for_grips_with_free_parameter(self):
        self.assertEqual(G.profile("sutil")["dof"], "arah_gagang")
        self.assertEqual(G.profile("piring")["dof"], "sudut_tepi")
        self.assertEqual(G.profile("gelas")["dof"], "sudut_badan")
        self.assertIsNone(G.profile("hp")["dof"])

    def test_signed_power_grip_tip_on_thumb_side(self):
        # ibu jari sprite di x = -side; ujung alat ke kiri layar (-x) -> tangan kanan (side +1) tanpa rotasi
        self.assertAlmostEqual(G.hand_angle((-1, 0), "power", side=1), 0.0, places=6)
        self.assertAlmostEqual(G.hand_angle((1, 0), "power", side=-1), 0.0, places=6)
        self.assertAlmostEqual(abs(G.hand_angle((1, 0), "power", side=1)), 180.0, places=6)

    def test_physical_size_constant_for_plates_and_cups(self):
        self.assertEqual(G.profile("piring")["presentasi"]["skala_min"], 1.0)
        self.assertEqual(G.profile("teh")["presentasi"]["skala_min"], 1.0)


class TestEyeStatesAndProfile41(unittest.TestCase):
    """Phase 4.1-B: 'bawah' (fokus) harus tampak TERBUKA, tidak sama dengan 'ngantuk'."""

    @staticmethod
    def ink(eyes):
        import numpy as np
        from engine import chars as C
        c = C.Canvas()
        C.eye_shape(c, 500, 455, eyes, 1.0, sx=1)
        a = np.array(c.im.getchannel("A")) > 128
        rows = np.where(a.any(axis=1))[0]
        return a.sum(), (rows.max() - rows.min()) if len(rows) else 0

    def test_focus_down_is_open_not_sleepy(self):
        area_open, h_open = self.ink("open")
        area_down, h_down = self.ink("bawah")
        area_sleepy, h_sleepy = self.ink("ngantuk")
        self.assertGreater(area_down, 0.75 * area_open)        # fokus: mata tetap terbuka
        self.assertLess(area_sleepy, 0.65 * area_open)         # ngantuk: setengah tertutup
        self.assertGreater(area_down, 1.3 * area_sleepy)

    def test_all_eye_states_distinct(self):
        import numpy as np
        from engine import chars as C
        ims = {}
        for e in ("bawah", "ngantuk", "sedih", "closed", "happy"):
            c = C.Canvas(); C.eye_shape(c, 500, 455, e, 1.0, sx=1)
            ims[e] = np.array(c.im.getchannel("A")) > 128
        keys = list(ims)
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                a, b = ims[keys[i]], ims[keys[j]]
                iou = (a & b).sum() / max(1, (a | b).sum())
                self.assertLess(iou, 0.8, f"{keys[i]} vs {keys[j]} terlalu mirip (IoU {iou:.2f})")

    def test_rig_declares_new_states_and_profile(self):
        from engine import rig2d as R
        for e in ("bawah", "ngantuk", "sedih", "closed", "happy"):
            self.assertIn(e, R.EYES)
        self.assertIn("fokus", R.BROWS)
        self.assertEqual(set(R.SHOULDER_S), {-1, 1})
        self.assertLess(R.SHOULDER_S[1][0] - R.SHOULDER_S[-1][0], R.SHOULDER_Q[1][0] - R.SHOULDER_Q[-1][0])

    def test_sad_expression_uses_sad_eyes(self):
        from engine import chars as C
        self.assertEqual(C.EXPR["sad"][0], "sedih")
        self.assertEqual(C.EXPR["sleepy"][0], "ngantuk")


if __name__ == "__main__":
    unittest.main()
