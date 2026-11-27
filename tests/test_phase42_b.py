"""Regression test Phase 4.2-B: lapisan khusus kulit (blush) TIDAK boleh keluar dari kulit wajah tampak yang sama.
Kasus reviewer: Sri (berhijab) close-up f420/f475 — blush menimpa hijab. Diuji di GENERATOR sprite (bukan gambar render).
Jalankan: .venv/bin/python -m unittest tests.test_phase42_b -v"""
import unittest

import numpy as np

from engine import chars as C


def _blush_overflow(sp, view, masked=True):
    """jumlah piksel blush (lapisan wajah) di luar kulit; blush digambar tanpa detail lain"""
    turn = {"front": 0, "q": 1, "s": 2}[view]
    m = C.skin_mask(sp, view)
    c = C.Canvas()
    det = {"kulit": sp["kulit"], "tua": False, "skin_mask": m} if masked else None
    yo = 30 if sp["hijab"] else 0
    if turn >= C.PROFILE_TURN:
        C._skin_only(c, det, lambda cc: cc.ellipse(C.HX + 112, 548 + yo, 40, 28, (236, 120, 110, 150), outline=False))
    else:
        tx = int(70 * turn)
        C._skin_only(c, det, lambda cc: [cc.ellipse(x, 545 + yo, 52 * k, 30, (236, 120, 110, 150), outline=False)
                                         for x, k in ((330 + tx + int(35 * turn), 1 - 0.35 * turn),
                                                      (670 + int(tx * 0.45), 1 - 0.2 * turn))])
    a = np.asarray(c.im)[..., 3] > 8
    skin = np.asarray(C.skin_mask(sp, view)) > 0
    return int((a & ~skin).sum()), int(a.sum())


class TestSkinMask(unittest.TestCase):
    SPECS = {
        "berhijab": {"kulit": "langsat", "hijab": "pink", "baju": "krem"},
        "helm": {"kulit": "sawo", "topi": ["helm", "hijau"], "baju": "hijau"},
        "rambut": {"kulit": "sawo", "rambut": ["cepak", "hitam"], "baju": "kuning"},
    }

    def test_blush_never_outside_skin(self):
        for nm, raw in self.SPECS.items():
            sp = C.normalize(raw)
            for view in ("front", "q", "s"):
                out, tot = _blush_overflow(sp, view)
                self.assertGreater(tot, 0, (nm, view))
                self.assertEqual(out, 0, (nm, view, out, tot))

    def test_unmasked_hijab_overflows(self):
        """reproduksi Phase 4.1: tanpa mask, blush tokoh berhijab keluar dari kulit pada sedikitnya satu tampak"""
        raw = self.SPECS["berhijab"]
        sp = C.normalize(raw)
        self.assertTrue(any(_blush_overflow(sp, v, masked=False)[0] > 0 for v in ("front", "q", "s")))


if __name__ == "__main__":
    unittest.main()
