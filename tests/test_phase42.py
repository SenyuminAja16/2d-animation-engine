"""Regression test Phase 4.2 (gerbang A): kasus gagal Phase 4.1 yang dilaporkan reviewer HARUS tertangkap.
Angka dari build P4-4b69684991 / P4-21e3aadc90:
  - 178 frame sendok & 140 frame sutil: target genggam dibalik 180° TANPA mencerminkan tangan (ibu jari di sisi salah)
  - f240: cekung sendok di dagu, bukan di mulut
  - piring: geser presentasi 0,0757 m (tak berbatas) di 538 frame
  - piring Jali masuk papan meja samping gerobak (~10 cm)
  - Sri f500-501: pergelangan 74,8°
Jalankan: .venv/bin/python -m unittest tests.test_phase42 -v"""
import math
import unittest

from engine import actions as ACT
from engine import grip as G
from engine import qa_rules as QA


class TestSignedGrip(unittest.TestCase):
    def test_thumb_side_matches_tip_for_both_variants(self):
        """untuk setiap arah alat & sisi tubuh: varian pronasi (theta = hand_angle) dan supinasi (theta + 180,
        tangan dicerminkan) keduanya menempatkan IBU JARI ke arah ujung alat"""
        for side in (-1, 1):
            for deg in range(0, 360, 15):
                ax = (math.cos(math.radians(deg)), math.sin(math.radians(deg)))
                th = G.hand_angle(ax, "power", side)
                for sup, t in ((False, th), (True, th + 180)):
                    tdx, tdy = G.thumb_dir(t, side, sup)
                    self.assertGreater(tdx * ax[0] + tdy * ax[1], 0.99, (side, deg, sup))

    def test_phase41_flip_without_mirror_is_inversion(self):
        """Phase 4.1: theta = th + 180 TANPA cermin -> ibu jari menjauhi ujung alat (inversi tidak sah)"""
        ax = (1.0, -0.4)
        th = G.hand_angle(ax, "power", -1)
        tdx, tdy = G.thumb_dir(th + 180, -1, supinated=False)
        self.assertLess(tdx * ax[0] + tdy * ax[1], 0)

    def test_grip_inversion_rule(self):
        self.assertEqual(QA.grip_inversion(list(range(75, 253)))["status"], "FAIL")   # 178 frame sendok
        self.assertEqual(QA.grip_inversion([])["status"], "PASS")

    def test_utensil_profile_declares_forearm_rotation(self):
        self.assertIn("supinasi", G.profile("sendok")["rotasi_lengan"])
        self.assertIn("pronasi", G.profile("sutil")["rotasi_lengan"])


class TestEatPrimitive(unittest.TestCase):
    def test_phases_cover_cycle(self):
        k = 0
        for name, a, b in ACT.EAT_PHASES:
            self.assertEqual(a, k); k = b
        self.assertEqual(k, ACT.CYCLE)
        self.assertEqual([n for n, _, _ in ACT.EAT_PHASES],
                         ["sendok", "angkat", "dekat_mulut", "kontak", "tarik", "kembali", "istirahat"])

    def test_spoon_levelled_before_it_rises(self):
        """akar masalah f240: tangan mendahului cekung ke wajah. Orientasi 'di mulut' harus tercapai lebih dulu."""
        for i in range(0, 480):
            st = ACT.eat(i / 10)
            if st["fase"] in ("angkat", "dekat_mulut"):
                self.assertGreaterEqual(st["level"] + 1e-6, min(1.0, st["s"] / 0.82), st)

    def test_contact_at_mouth_and_mouth_open(self):
        for k in range(18, 23):
            st = ACT.eat(k)
            self.assertEqual(st["fase"], "kontak"); self.assertEqual(st["s"], 1.0); self.assertEqual(st["maju"], 0.0)
            self.assertEqual(st["mulut"], "buka")

    def test_contact_frames(self):
        self.assertEqual(ACT.contact_frames([[100, 48]]), [118, 119, 120, 121, 122])

    def test_drink_lip_contact_phase(self):
        self.assertEqual(ACT.drink(20)["fase"], "kontak")
        self.assertEqual(ACT.drink(20)["s"], 1.0)


class TestContactAndPresentation(unittest.TestCase):
    def test_spoon_at_chin_fails(self):
        """f240 Phase 4.1: pusat cekung ~70 px di bawah mulut (lebar cekung 35 px)"""
        r = QA.mouth_contact({240: ["kontak", 70.0, 35.2], 241: ["kontak", 66.0, 35.2]})
        self.assertEqual(r["status"], "FAIL")

    def test_spoon_in_mouth_passes(self):
        r = QA.mouth_contact({f: ["kontak", 4.2, 35.2] for f in range(118, 123)})
        self.assertEqual(r["status"], "PASS")

    def test_contact_only_judged_in_contact_phase(self):
        r = QA.mouth_contact({10: ["istirahat", 300.0, 35.2]})
        self.assertEqual(r["status"], "NOT_APPLICABLE")

    def test_unbounded_plate_shift_fails(self):
        lim = G.profile("piring")["presentasi"]["geser_maks"]
        r = QA.presentation_shift({f: [0.0757, "q"] for f in range(199, 737)}, lim)
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(QA.presentation_shift({1: [0.0198, "q"]}, lim)["status"], "PASS")

    def test_plate_in_table_fails(self):
        r = QA.world_collision({f: [-0.10, "meja"] for f in range(226, 450)})
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(QA.world_collision({373: [0.0041, "meja"]})["status"], "PASS")

    def test_contact_wrist(self):
        ph = {500: ["kontak", 3.0, 80.0], 501: ["kontak", 3.0, 80.0]}
        self.assertEqual(QA.contact_wrist({500: 74.8, 501: 74.8}, ph)["status"], "FAIL")
        self.assertEqual(QA.contact_wrist({500: 30.0}, ph)["status"], "PASS")

    def test_handover_collision(self):
        self.assertEqual(QA.handover_collision([{"benda": "gelas", "status_tabrakan": "tembus"}])["status"], "FAIL")
        self.assertEqual(QA.handover_collision([{"benda": "gelas"}])["status"], "NOT_TESTED")

    def test_elbow_branch(self):
        self.assertEqual(QA.elbow_branch([("sri", 500, -1)])["status"], "WARN")
        self.assertEqual(QA.elbow_branch([])["status"], "PASS")


if __name__ == "__main__":
    unittest.main()


class TestProvenanceHardening(unittest.TestCase):
    def _mk(self, tmp, cfg_ok=True, manifest_scene=True):
        import json
        from pathlib import Path
        from engine import provenance as PV
        b = Path(tmp) / "st" / "build"; fr = b / "frames_final"; fr.mkdir(parents=True)
        (b.parent / "story.yaml").write_text("judul: x\n"); (b / "plan.json").write_text("{}")
        (b / "scene.blend").write_bytes(b"blend")
        man = {"build_id": "P4-x", "inputs": {"source_hash": "src"},
               "scene_build": {"scene_blend_sha256": PV.sha256_file(b / "scene.blend")} if manifest_scene else {}}
        (b / "manifest.json").write_text(json.dumps(man))
        (fr / "f_0001.png").write_bytes(b"png1")
        PV.record_chunk(fr, b / "scene.blend", [(1, "f_0001.png")], {"engine": "EEVEE"}, "lokal")
        if not cfg_ok:
            (b.parent / "story.yaml").write_text("judul: diubah\n")
        return PV, fr

    def test_config_hash_change_fails(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            PV, fr = self._mk(t, cfg_ok=False)
            r = PV.validate(fr, 1, 1, "P4-x")
            self.assertEqual(r["cek"]["config_hash_sama"]["status"], "FAIL")
            self.assertEqual(r["status"], "FAIL")

    def test_missing_scene_identity_is_fail_not_pass(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            PV, fr = self._mk(t, manifest_scene=False)
            r = PV.validate(fr, 1, 1, "P4-x")
            self.assertEqual(r["cek"]["checksum_adegan_sama"]["status"], "FAIL")
            self.assertEqual(r["status"], "FAIL")

    def test_clean_chunk_passes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            PV, fr = self._mk(t)
            self.assertEqual(PV.validate(fr, 1, 1, "P4-x")["status"], "PASS")


class TestSeatFootprint(unittest.TestCase):
    """Phase 4.2-D: bangku memanjang dilihat serong -> bidang sprite harus di depan seluruh jejak dudukan"""
    def test_bench_exposes_box_and_support_exceeds_radius(self):
        import math
        from engine import seats
        a = seats.find([{"jenis": "bangku", "nama": "b", "posisi": [0, 0], "arah": 0}], "b.duduk1")
        self.assertIn("setengah", a)
        hx, hy = a["setengah"]
        vx, vy = math.cos(math.radians(20)), math.sin(math.radians(20))   # kamera 20 derajat dari normal bangku
        support = abs(vx) * hx + abs(vy) * hy
        self.assertGreater(support, a["lebar"] + 0.15)       # cara lama (jari-jari 0,2) menutupi kaki

    def test_end_slot_footprint_includes_offset(self):
        from engine import seats
        a = seats.find([{"jenis": "bangku", "nama": "b", "posisi": [0, 0]}], "b.duduk")   # slot ujung (y -0,45)
        self.assertAlmostEqual(a["setengah"][1], 0.75 + 0.45)

    def test_round_stool_unchanged(self):
        from engine import seats
        self.assertNotIn("setengah", seats.find([{"jenis": "kursi", "nama": "k", "posisi": [0, 0]}], "k.duduk"))


class TestHousePlantsAvoid(unittest.TestCase):
    def test_signature_accepts_avoid(self):
        import inspect, sys
        sys.path.insert(0, "engine/sets"); sys.path.insert(0, "engine")
        src = open("engine/sets/kit.py").read()
        self.assertIn("avoid=()", src.split("def house(")[1].split(")")[0] + ")")
        self.assertIn("avoid=avoid", open("engine/sets/gang_kampung.py").read())


class TestTemporalFlicker(unittest.TestCase):
    def test_alternating_luma_warns(self):
        from engine import qa_rules as Q
        m = {f: 82.0 + (1.5 if f % 2 else -0.2) for f in range(459, 474)}       # pola OTS f459-473 Phase 4.1
        self.assertIn(Q.temporal_flicker(m)["status"], ("WARN", "FAIL"))

    def test_smooth_ramp_passes(self):
        from engine import qa_rules as Q
        m = {f: 75.0 - 0.6 * (f - 205) for f in range(205, 224)}               # dolly ke wajan: turun halus
        self.assertEqual(Q.temporal_flicker(m)["status"], "PASS")

    def test_cut_ignored(self):
        from engine import qa_rules as Q
        m = {f: (60.0 if f < 100 else 90.0) for f in range(95, 105)}
        self.assertEqual(Q.temporal_flicker(m, cuts=[100])["status"], "PASS")


class TestCameraRules(unittest.TestCase):
    def test_face_turned_away_fails_profile_passes(self):
        from engine import qa_rules as Q
        rows = [{"shot": 1, "kamera": "mcu", "akhir": {"arah_wajah_thd_kamera_derajat": 146.0, "wajah_terhalang": 0.0}},
                {"shot": 2, "kamera": "medium", "akhir": {"arah_wajah_thd_kamera_derajat": 96.0, "wajah_terhalang": 0.0}}]
        r = Q.subject_face(rows)
        self.assertEqual(r["status"], "FAIL"); self.assertEqual([m["shot"] for m in r["masalah"]], [1])

    def test_face_occluded_by_other_head_fails(self):
        from engine import qa_rules as Q                    # uji ke-3 sebelum perbaikan blocking: 0,26 oleh kepala Harjo
        r = Q.subject_face([{"shot": 4, "kamera": "mcu", "akhir": {"arah_wajah_thd_kamera_derajat": 78.0,
                                                                     "wajah_terhalang": 0.26, "penghalang": ["harjo"]}}])
        self.assertEqual(r["status"], "FAIL")

    def test_composition_out_of_band(self):
        from engine import qa_rules as Q
        rows = [{"shot": 1, "frame": 1, "pita": {"tinggi": [0.34, 0.6]}, "akhir": {"tinggi": 0.10}},
                {"shot": 2, "frame": 9, "pita": {"tinggi": [0.34, 0.6]}, "akhir": {"tinggi": 0.40}}]
        self.assertEqual(Q.composition_bands(rows)["status"], "FAIL")

    def test_handover_in_single_closeup_warns(self):
        from engine import qa_rules as Q
        shots = [{"n": 4, "f0": 300, "f1": 440, "kamera": "mcu", "subjek": "wulan", "ke_arah": None}]
        ev = [{"frame": 398, "pemberi": "wulan", "penerima": "harjo", "benda": "kopi"}]
        self.assertEqual(Q.action_in_shot(ev, shots)["status"], "WARN")


class TestEatVisibility(unittest.TestCase):
    def test_contact_anchored_into_eater_shot(self):
        from engine import schedule as SC
        cyc = SC.eat_cycles(1, 282, 7123)
        shot = (226, 281)
        cyc2, notes = SC.eat_cycles_visible(1, 282, 7123, [shot])
        self.assertTrue(SC.contact_in(cyc2, shot[0] + 6, shot[1] - 6))
        self.assertEqual(sum(L for _, L in cyc2), 281)          # tetap menutup rentang persis
        self.assertTrue(all(L >= 24 for _, L in cyc2))

    def test_no_change_when_already_visible(self):
        from engine import schedule as SC
        cyc = SC.eat_cycles(1, 300, 5)
        a, b = next((c0, c0 + L) for c0, L in cyc)
        self.assertEqual(SC.eat_cycles_visible(1, 300, 5, [(a, b + 10)])[0], cyc)


class TestEatShotRule(unittest.TestCase):
    def test_eating_shot_without_bite_warns(self):
        from engine import qa_rules as Q                  # benchmark sebelum penjadwal sadar-shot: kontak hanya f222-226
        shots = [{"n": 5, "f0": 226, "f1": 281, "kamera": "medium", "subjek": "jali"}]
        e = [{"nama": "jali", "benda": "piring", "f0": 1, "f1": 254, "kontak": [118, 170, 222, 223, 224, 225, 226]}]
        self.assertEqual(Q.eat_contact_in_shot(e, shots)["status"], "WARN")
        e[0]["kontak"] += [233, 234, 235]
        self.assertEqual(Q.eat_contact_in_shot(e, shots)["status"], "PASS")
