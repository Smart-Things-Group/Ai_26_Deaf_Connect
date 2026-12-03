"""Đối chiếu từng bit float với mã Java gốc trong java_parity/original (cần JDK >= 17)."""
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from server.recognition.classifier import choose
from server.recognition.landmarks import motion
from server.recognition.resampler import resample
from server.recognition.segmenter import Sample, Segmenter
from server.tools.verify_models import check_hashes

HERE = Path(__file__).resolve().parent / "java_parity"
ORIGINAL = HERE / "original"


def f2h(value):
    return "%x" % struct.unpack("<I", struct.pack("<f", value))[0]


def h2f(text):
    return struct.unpack("<f", struct.pack("<I", int(text, 16)))[0]


def vec(values):
    return " ".join("%x" % b for b in np.asarray(values, np.float32).view(np.uint32))


def random_vector(rng):
    x = rng.random(126, dtype=np.float32)
    x[2::3] = (x[2::3] - 0.5) * 0.2
    for hand in (0, 1):
        roll = rng.random()
        if roll < 0.25:
            x[hand * 63:(hand + 1) * 63] = 0
        elif roll < 0.3:  # quanh ngưỡng 30 giá trị khác 0
            keep = int(rng.integers(28, 33))
            x[hand * 63 + keep:(hand + 1) * 63] = 0
    return x


@unittest.skipUnless(shutil.which("javac") and shutil.which("java"), "NOT_RUN: không có JDK")
class JavaParityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        check_hashes(ORIGINAL)  # chắc chắn đang so với đúng bản Java gốc
        cls.tmp = tempfile.TemporaryDirectory()
        sources = [
            ORIGINAL / "VslOnlineSignSegmenter.java",
            ORIGINAL / "VslClassDecision.java",
            ORIGINAL / "SignRegionResampler.java",
            HERE / "stub/VslTrialEngine.java",
            HERE / "ParityHarness.java",
        ]
        subprocess.run(["javac", "-encoding", "UTF-8", "-d", cls.tmp.name] + [str(s) for s in sources], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def java(self, lines):
        result = subprocess.run(
            ["java", "-cp", self.tmp.name, "vn.deafconnect.pilot.ParityHarness"],
            input="\n".join(lines) + "\n", capture_output=True, text=True, check=True, timeout=120)
        return result.stdout.splitlines()

    def test_resampler_matches_java_bit_for_bit(self):
        rng = np.random.default_rng(20261129)
        cases, lines = [], []
        for index in range(400):
            n = int(rng.integers(1, 70)) if index % 3 else int(rng.integers(2, 12))
            gaps = rng.choice([1, 5, 33, 80, 120, 149, 150, 151, 176, 249, 250, 251, 400], size=n)
            if index % 5 == 0:
                gaps = rng.integers(1, 4, size=n)
            times = 10 ** 9 + np.cumsum(gaps)
            samples = [Sample(int(t), random_vector(rng), True, 0.0) for t in times]
            cases.append(samples)
            lines.append("RESAMPLE %d" % n)
            lines += ["%d %s" % (s.at, vec(s.values)) for s in samples]
        output = iter(self.java(lines))
        compared = 0
        for samples in cases:
            first = next(output)
            if first == "ERR":
                with self.assertRaises(ValueError):
                    resample(samples)
                continue
            rows = [first] + [next(output) for _ in range(29)]
            times, tensor = resample(samples)
            for j, row in enumerate(rows):
                parts = row.split(" ")
                self.assertEqual(int(parts[0]), int(times[j]))
                self.assertEqual([int(p, 16) for p in parts[1:]], tensor[j].view(np.uint32).tolist())
            compared += 1
        self.assertGreater(compared, 300)

    def test_motion_matches_java_bit_for_bit(self):
        rng = np.random.default_rng(7)
        pairs, lines = [], []
        for _ in range(500):
            a = random_vector(rng)
            if rng.random() < .6:
                b = (a + rng.normal(0, 0.014, 126) * (a != 0)).astype(np.float32)
            else:
                b = random_vector(rng)
            pairs.append((a, b))
            lines += ["MOTION", vec(a), vec(b)]
        for (a, b), expected in zip(pairs, self.java(lines), strict=True):
            expected, actual = h2f(expected), motion(a, b)
            if np.isnan(expected):
                self.assertTrue(np.isnan(actual))
            else:
                self.assertEqual(f2h(expected), f2h(actual))

    def test_segmenter_matches_java_on_random_streams(self):
        rnd = random.Random(42)
        edge = [0.0, 0.0069999, 0.0070001, 0.0139999, 0.0140001, 0.03, float("nan")]
        # float32 sát ngưỡng, kể cả đúng bằng .014f và .007f
        edge += [h2f("%x" % (int(f2h(v), 16) + d)) for v in (0.014, 0.007) for d in (-1, 0, 1)]
        streams, lines = [], []
        for _ in range(600):
            at, ops, mode = 10 ** 6, [], "move"
            for _ in range(120):
                if rnd.random() < 0.15:
                    mode = rnd.choice(["move", "move", "rest", "rest", "lost", "edge"])
                at += rnd.choice([67, 80, 100, 120, 134, 160, 176, 190])
                roll = rnd.random()
                if roll < 0.015:
                    at += rnd.choice([400, 501, 800])
                if roll < 0.02:
                    ops.append(("C",))
                if roll > 0.9:
                    ops.append(("T", at + rnd.choice([0, 499, 501])))
                stamp = at - rnd.choice([0, 500]) if rnd.random() < 0.02 else at
                value = {"move": rnd.uniform(.012, .05), "rest": rnd.uniform(0, .0075),
                         "lost": float("nan"), "edge": rnd.choice(edge)}[mode]
                ops.append(("O", stamp, mode != "lost", h2f(f2h(value))))
            streams.append(ops)
            lines.append("SEG %d" % len(ops))
            for op in ops:
                if op[0] == "O":
                    lines.append("O %d %d %s" % (op[1], op[2], f2h(op[3])))
                else:
                    lines.append(" ".join(str(part) for part in op))
        output = iter(self.java(lines))
        evidences = set()
        zero = np.zeros(126, np.float32)
        for number, ops in enumerate(streams):
            segmenter = Segmenter()
            for step, op in enumerate(ops):
                region = None
                if op[0] == "T":
                    segmenter.tick(op[1])
                elif op[0] == "C":
                    segmenter.clear()
                else:
                    region = segmenter.observe(Sample(op[1], zero, op[2], op[3]))
                actual = "%s %d" % (segmenter.reason, segmenter.is_active)
                if region:
                    evidences.add(region.evidence)
                    actual += " %s %d %d " % (region.evidence, region.boundary_at, region.ready_at)
                    actual += " ".join(str(s.at) for s in region.samples)
                self.assertEqual(next(output), actual, "stream %d step %d" % (number, step))
        self.assertEqual(evidences, {"experimental_online_visible_motion_rest_v1",
                                     "experimental_online_visible_motion_cycle_v1"})

    def test_class_decision_matches_java(self):
        cases = [(.6, .3, .1), (.1, .8, .1), (.2, .2, .6), (.4, .4, .2), (.3, .35, .35), (.5, 0., .5)]
        lines = ["DECIDE " + " ".join(f2h(v) for v in c) + " " + f2h(0.0) for c in cases]
        expected = [int(v) for v in self.java(lines)]
        self.assertEqual(expected, [choose(np.array(c, np.float32)) for c in cases])


if __name__ == "__main__":
    unittest.main()
