"""Phase 4.1-D: QA pasca-render harus MENDETEKSI kasus buruk buatan (bukan hanya lolos pada data baik).
  - suara tergeser 120 ms dari timestamp -> sinkron dialog FAIL; tanpa geser -> PASS
  - satu frame lebih terang di tengah shot -> flicker FAIL; video stabil -> PASS
  - frame mentah hilang -> frame_lengkap FAIL
Jalankan: .venv/bin/python -m unittest tests.test_qa_render -v  (butuh ffmpeg)"""
import importlib.util
import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("qa_render", ROOT / "scripts" / "dev" / "qa_render.py")
QR = importlib.util.module_from_spec(spec)
spec.loader.exec_module(QR)
SR = 16000


def write_wav(p, x):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


def syllables(dur, seed):
    """sinyal mirip ucapan: ledakan nada 300-2000 Hz dengan jeda tak teratur"""
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur * SR)) / SR
    x = np.zeros_like(t)
    s = 0.1
    while s < dur - 0.2:
        L = rng.uniform(0.08, 0.25)
        m = (t >= s) & (t < s + L)
        f = rng.uniform(300, 1500)
        x[m] += 0.5 * np.sin(2 * np.pi * f * t[m]) * np.hanning(m.sum())
        s += L + rng.uniform(0.03, 0.2)
    return x


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "build" / "audio").mkdir(parents=True)
        (self.d / "build" / "frames_penuh").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.d)


class TestDialogueSync(Base):
    def make(self, shift_s):
        lines, total = [], 6.0
        mix = np.zeros(int(total * SR))
        for k, st in enumerate((0.5, 3.0)):
            x = syllables(2.0, k)
            p = self.d / "build" / "audio" / f"n{k + 1}.wav"
            write_wav(p, x)
            lines.append({"id": f"n{k + 1}", "start_ms": int(st * 1000), "audio": str(p),
                          "words": [{"w": "a", "t0": st + QR.PAD_BEFORE + 0.1, "t1": st + 0.5}]})
            i = int((st + QR.PAD_BEFORE + shift_s) * SR)
            mix[i:i + len(x)] += x
        mix += 0.01 * np.random.default_rng(9).standard_normal(len(mix))
        write_wav(self.d / "build" / "audio" / "mix.wav", mix)
        (self.d / "build" / "audio" / "timeline.json").write_text(json.dumps({"lines": lines}))
        return self.d / "build" / "audio" / "mix.wav"

    def test_shifted_voice_fails(self):
        v = self.make(0.12)
        r = QR.check_dialogue(self.d, {"fps": 30, "dialogue": []}, v)
        self.assertEqual(r["geser_audio_vs_timestamp"]["status"], "FAIL")

    def test_aligned_voice_passes(self):
        v = self.make(0.0)
        r = QR.check_dialogue(self.d, {"fps": 30, "dialogue": []}, v)
        self.assertEqual(r["geser_audio_vs_timestamp"]["status"], "PASS")

    def test_animation_word_event_offset_fails(self):
        self.make(0.0)
        tl = json.loads((self.d / "build" / "audio" / "timeline.json").read_text())
        t = tl["lines"][0]["words"][0]["t0"]
        plan = {"fps": 30, "dialogue": [{"baris": "n1", "kata": [["a", round(t * 30 + 1) + 4, round(t * 30 + 1) + 10]]}]}
        r = QR.check_dialogue(self.d, plan, None)
        self.assertEqual(r["event_kata_vs_timestamp_tts"]["status"], "FAIL")
        self.assertEqual(r["geser_audio_vs_timestamp"]["status"], "NOT_TESTED")


class TestFlickerAndFrames(Base):
    def video(self, levels):
        n = len(levels)
        fr = self.d / "build" / "frames_penuh"
        for i, lv in enumerate(levels):
            Image.new("RGB", (108, 192), (int(lv),) * 3).save(fr / f"f_{i + 1:04d}.png")
        out = self.d / "v.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-i", str(fr / "f_%04d.png"),
                        "-f", "lavfi", "-t", f"{n / 30:.4f}", "-i", "anullsrc=r=48000:cl=mono",
                        "-c:v", "libx264", "-crf", "1", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
        return out, {"fps": 30, "end": n, "shots": [{"f0": 1}]}

    def test_flicker_detected(self):
        lv = [100.0] * 90
        lv[45] = 112.0
        v, plan = self.video(lv)
        r = QR.check_video(self.d, plan, v, 1, 90)
        self.assertEqual(r["flicker_temporal"]["status"], "FAIL")

    def test_steady_passes(self):
        v, plan = self.video([100.0] * 90)
        r = QR.check_video(self.d, plan, v, 1, 90)
        self.assertEqual(r["flicker_temporal"]["status"], "PASS")
        self.assertEqual(r["durasi_av"]["status"], "PASS")

    def test_missing_frame_fails(self):
        self.video([100.0] * 30)
        (self.d / "build" / "frames_penuh" / "f_0010.png").unlink()
        r = QR.check_raw_frames(self.d, {"fps": 30, "end": 30}, 1, 30)
        self.assertEqual(r["frame_lengkap"]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
