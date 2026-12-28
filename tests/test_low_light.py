"""--low-light: cứu tay khi người ký tối. Model giả nên không cần file ONNX."""
import unittest

import numpy as np

from server.recognition import hand_rescue as hr
from server.recognition.rolling_decoder import LOCKED, resample

W, H = 480, 640


def pose():
    q = np.zeros((33, 5), np.float32)
    q[:, 3:] = 1
    for i, xy in {0: (.5, .25), 11: (.65, .4), 12: (.35, .4), 13: (.7, .6), 14: (.3, .6), 15: (.62, .5), 16: (.38, .5),
                  17: (.60, .45), 19: (.61, .45), 18: (.40, .45), 20: (.39, .45)}.items():
        q[i, :2] = xy
    return q


class Fake(hr.Rescuer):
    def __init__(self, conf=.97, whole=0.):
        self._last, self.conf, self.score, self.seen = [None, None], conf, whole, []

    def landmark(self, rgb, region):
        self.seen.append(region)
        n = np.array([np.sin(region[2]), -np.cos(region[2])])
        wrist = region[0] - n * region[1] / 4
        return np.column_stack([wrist + np.linspace(0, 1, 21)[:, None] * n * region[1] / 2, np.full(21, .5)]), self.conf

    def whole(self, rgb, q):
        return np.zeros((2, 21, 2)) + np.arange(21)[None, :, None], np.full(2, self.score)


class LowLightTest(unittest.TestCase):
    rgb = np.zeros((H, W, 3), np.uint8)

    def test_only_a_dark_signer_is_stretched(self):
        self.assertIsNone(hr.stretch_table(np.full((H, W, 3), 140, np.uint8), pose()))
        dark = np.random.default_rng(0).integers(55, 80, (H, W, 3)).astype(np.uint8)
        table = hr.stretch_table(dark, pose())
        self.assertLess(table[55], 20)
        self.assertGreater(table[80], 240)

    def test_burnt_background_counts_as_backlit_even_when_the_signer_is_bright(self):
        room = np.full((H, W, 3), 150, np.uint8)
        self.assertFalse(hr.backlit(room, pose()))
        room[:H // 6] = 255
        self.assertTrue(hr.backlit(room, pose()))

    def test_missing_hands_are_filled_on_their_own_side(self):
        x = Fake()(self.rgb, np.zeros(126, np.float32), pose())
        for side, wrist in ((0, .62), (1, .38)):
            self.assertAlmostEqual(float(x[side * 63]), wrist, delta=.06)

    def test_hand_seen_by_mediapipe_is_kept_and_misplaced_one_is_replaced(self):
        good = np.zeros(126, np.float32)
        good[:63] = np.tile([.62, .5, .1], 21)
        np.testing.assert_array_equal(Fake()(self.rgb, good, pose())[:63], good[:63])
        bad = np.zeros(126, np.float32)
        bad[:63] = np.tile([.1, .9, .1], 21)
        self.assertAlmostEqual(float(Fake()(self.rgb, bad, pose())[0]), .62, delta=.06)

    def test_nothing_is_invented(self):
        empty = np.zeros(126, np.float32)
        self.assertFalse(Fake(conf=.2)(self.rgb, empty, pose()).any())      # model 21 điểm không chắc
        hidden = pose()
        hidden[15:17, 3] = .1
        self.assertFalse(Fake()(self.rgb, empty, hidden).any())             # Pose không thấy cổ tay

    def test_short_loss_is_bridged_only_with_the_wider_gap(self):
        hand = np.zeros(126, np.float32)
        hand[:63] = .5
        samples = [(i * .1, hand if i not in (5, 6) else np.zeros(126, np.float32), (i not in (5, 6), False)) for i in range(11)]
        self.assertFalse(resample(samples)[:, 0].all())
        self.assertTrue(resample(samples, .4)[:, 0].all())
        self.assertEqual(LOCKED.lost_hand_gap_s, .15)


if __name__ == "__main__":
    unittest.main()
