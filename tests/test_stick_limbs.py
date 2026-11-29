"""Style 01 stick limbs (default since 2026-11-29) + legacy sleeve option, no cheek blush, step-out after a seat.
No Blender, no network. Run: .venv/bin/python -m unittest tests.test_stick_limbs -v"""
import json
import tempfile
import unittest
from pathlib import Path

from engine import chars as C
from engine import rig2d as R


class StickLimbs(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(C.normalize({"proporsi": "slim", "tungkai": "stick"})["tungkai"], "stick")
        self.assertEqual(C.normalize({"proporsi": "slim", "tungkai": "sleeve"})["tungkai"], "sleeve")
        self.assertEqual(C.normalize({"proporsi": "slim"})["tungkai"], "sleeve")           # legacy stories unchanged
        self.assertEqual(C.normalize({"tungkai": "stick"})["tungkai"], "sleeve")           # chibi keeps its drawings

    def test_style_default(self):
        import yaml
        st = yaml.safe_load(Path("styles/hybrid_cartoon/style.yaml").read_text())
        self.assertEqual(st["character_limbs"], "curve")                     # 2026-11-29 default
        self.assertIn("stick", st["character_limb_options"])
        self.assertIn("sleeve", st["character_limb_options"])

    def test_curve_rig(self):
        self.assertEqual(C.normalize({"proporsi": "balanced", "tungkai": "curve"})["tungkai"], "curve")
        with tempfile.TemporaryDirectory() as d:
            R.write(C.normalize({"proporsi": "balanced", "tungkai": "curve", "baju": "biru", "celana": "hitam"}), Path(d) / "c")
            m = json.loads((Path(d) / "c" / "rig.json").read_text())
        self.assertEqual(m["limbs"], "curve")
        self.assertEqual(set(m["limb_stroke"]), {"arm", "leg", "ink"})           # bl_rig draws the Bezier strokes
        self.assertFalse(R.STICK or R.CURVE)                                       # globals restored

    def test_rig_meta_and_layers(self):
        with tempfile.TemporaryDirectory() as d:
            out = {}
            for lim in ("stick", "sleeve"):
                R.write(C.normalize({"proporsi": "slim", "tungkai": lim, "baju": "biru", "celana": "hitam"}), Path(d) / lim)
                out[lim] = json.loads((Path(d) / lim / "rig.json").read_text())
            s, v = out["stick"], out["sleeve"]
            self.assertEqual((s["limbs"], v["limbs"]), ("stick", "sleeve"))
            self.assertGreater(s["limb_bend"], 0.2)
            self.assertEqual(sorted(s["layers"]), sorted(v["layers"]))               # same rig, same layer set
            for k in ("-1", "1"):                                                  # arm root inset into the torso
                self.assertLess(abs(s["shoulder"][k][0] - 500), abs(v["shoulder"][k][0] - 500))
                self.assertGreater(s["shoulder"][k][1], v["shoulder"][k][1])
            self.assertEqual(R.SHOULDER, R._CLASSIC["SHOULDER"])                    # globals restored
            self.assertGreater(s["wrist"][0], v["wrist"][0])                        # arm hangs clear of the torso
            self.assertEqual(R.WRIST, R._CLASSIC["WRIST"])                          # globals restored
            self.assertFalse(R.STICK)
            cw = lambda m, n: m["crops"][n][2] - m["crops"][n][0]                   # noqa: E731
            self.assertLess(cw(s, "kaki_utuh_kanan"), 0.6 * cw(v, "kaki_utuh_kanan"))  # a stroke, not a pant leg

    def test_no_blush_call(self):
        src = Path("engine/rig2d.py").read_text()
        self.assertNotIn("blush=True", src)

    def test_step_out_constant(self):
        from engine import plan
        self.assertGreaterEqual(plan.STEP_OUT[0], 18)                               # step starts after the rise


if __name__ == "__main__":
    unittest.main()
