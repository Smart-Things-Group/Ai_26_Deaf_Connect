"""Đoán tay bị che (hand_fill.py, chỉ --live-signing): đi theo cổ tay Pose, không tạo tay chưa từng thấy."""
import types
import unittest

import numpy as np

from server.recognition import rolling_decoder as rd
from server.recognition.hand_fill import MAX_GAP_S, fill
from server.recognition.rolling_recognizer import RollingRecognizer

SHAPE = np.random.default_rng(0).uniform(-.05, .05, (21, 3))
SHAPE[0] = 0


def wrist(t):
    return np.array([.5 + .3 * np.sin(4 * t), .6 - .2 * t])


def sample(t, seen=True, trust=1., side=1):
    x, pose = np.zeros(126, np.float32), np.zeros((33, 5), np.float32)
    points = SHAPE.copy()
    points[:, :2] += wrist(t)
    if seen:
        x[rd.HAND_SLICES[side]] = points.ravel()
    pose[15 + side, :2], pose[15 + side, 3] = wrist(t) + [.01, .02], trust
    flags = [False, False]
    flags[side] = seen
    return t, x, tuple(flags), pose


def window(hidden, n=20, **kw):
    return [sample(i * .05, i not in hidden, **kw) for i in range(n)]


def error(got, i):
    true = SHAPE[:, :2] + wrist(i * .05)
    return float(np.linalg.norm(got[i][1][63:].reshape(21, 3)[:, :2] - true, axis=1).mean())


class HandFillTest(unittest.TestCase):
    def test_hidden_hand_follows_the_pose_wrist(self):
        got = fill(window(range(5, 13)))
        self.assertTrue(all(s[2][1] for s in got))
        self.assertLess(max(error(got, i) for i in range(5, 13)), 1e-6)

    def test_unsure_pose_wrist_falls_back_to_a_straight_line(self):
        got = fill(window(range(5, 13), trust=.1))
        a, b = (got[i][1][63:65] for i in (4, 13))
        np.testing.assert_allclose(got[8][1][63:65], a + (b - a) * 4 / 9, atol=1e-6)

    def test_long_gap_and_unseen_hand_stay_empty(self):
        long = int(MAX_GAP_S / .05) + 1
        got = fill(window(range(3, 3 + long), n=30))
        self.assertFalse(any(got[i][2][1] for i in range(3, 3 + long)))
        self.assertFalse(any(s[2][0] or s[1][:63].any() for s in got))
        self.assertFalse(any(s[1].any() for s in fill(window(range(20)))))

    def test_before_first_sight_nothing_is_invented_and_tail_is_short(self):
        got = fill(window(list(range(0, 5)) + list(range(12, 20))))
        self.assertEqual([i for i, s in enumerate(got) if s[2][1]], list(range(5, 18)))

    def test_seen_samples_and_input_are_untouched(self):
        w = window(range(5, 9))
        kept = [s[1].copy() for s in w]
        got = fill(w)
        for i, s in enumerate(w):
            np.testing.assert_array_equal(s[1], kept[i])
            if s[2][1]:
                self.assertIs(got[i][1], s[1])

    def test_only_live_signing_uses_it(self):
        self.assertFalse(rd.LOCKED.fill_hidden_hands)
        self.assertTrue(rd.live_signing(rd.LOCKED).fill_hidden_hands)

    def test_guessed_hand_is_sent_for_drawing_only_when_enabled(self):
        for on in (True, False):
            now = {}

            class Tracker:
                shape = (640, 360)
                def track(self, jpeg, at): return now["s"][1]
                def pose(self, at): return now["s"][3]
                def overlay(self, at): return {"width": 360, "height": 640, "hands": [], "pose": []}
            labels = rd.A6_THRESHOLDS
            labels = tuple(k for k, _ in labels) + ("UNKNOWN",)
            clf = types.SimpleNamespace(uses_pose=True, labels=labels, sample_ms=50, probabilities=lambda x, w=None: np.eye(17)[16],
                                        decoder_config=rd.live_signing(rd.LOCKED) if on else rd.LOCKED)
            rec = RollingRecognizer(Tracker(), clf)
            for i in range(40):  # tay vào khung sau khi máy đã sẵn sàng, rồi bị che từ ảnh 26
                now["s"] = sample(i * .05, 16 <= i < 26)
                rec.process(b"", 1000 + i * 50)
                snap = rec.overlay(1000 + i * 50)
                if not on:
                    self.assertNotIn("guessed", snap)
                elif 16 <= i < 26 or i > 34:
                    self.assertEqual(snap["guessed"], [])
                elif i == 28:
                    np.testing.assert_allclose(snap["guessed"][0][0], wrist(1.4), atol=1e-5)


if __name__ == "__main__":
    unittest.main()
