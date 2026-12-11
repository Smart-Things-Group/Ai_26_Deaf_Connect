"""Unit test A6 (criteria.md mục 7). python -m unittest test_features_a6 (chạy trong thư mục này)."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'v12_pose_train_2026_12_05'))
from pose_features import IDS_A4, SWAP_A4, features_a5, mirror_pose, sample_pose  # noqa: E402
from features_a6 import FAR, TOUCH, features_a6, finger_distances  # noqa: E402


def make_input(seed=5):
    rng = np.random.default_rng(seed)
    t = np.arange(40) / 30.
    target = np.linspace(t[0], t[-1], 30)
    p = np.zeros((40, 33, 5), np.float32)
    p[:, :, 3] = 1
    p[:, :, :2] = rng.uniform(.3, .7, (40, 33, 2))
    p[:, 11, :2] = [.3, .4]
    p[:, 12, :2] = [.7, .4]
    xy, seen, ok = sample_pose(t, p, target, IDS_A4)
    hand = rng.uniform(.3, .7, (30, 126)).astype(np.float32)
    hand[:, 63:] = 0
    hand[10:12, :63] = 0
    return hand, xy, seen, ok


class A6Test(unittest.TestCase):
    def test_prefix_is_a5_and_shape(self):
        hand, xy, seen, ok = make_input()
        x = features_a6(hand, xy, seen, (640, 360), ok)
        self.assertEqual(x.shape, (30, 317))
        self.assertTrue(np.isfinite(x).all())
        np.testing.assert_array_equal(x[:, :197], features_a5(hand, xy, seen, (640, 360), ok))
        self.assertIsNone(features_a6(hand, xy, seen, (640, 360), False))

    def test_missing_hand_is_far_not_zero(self):
        hand, xy, seen, ok = make_input()
        x = features_a6(hand, xy, seen, (640, 360), ok)
        right = x[:, 197 + 60:]
        self.assertTrue((right[:, :30] == FAR).all() and (right[:, 30:] == 0).all())
        left = x[:, 197:197 + 60]
        self.assertTrue((left[10:12, :30] == FAR).all() and (left[10:12, 30:] == 0).all())
        self.assertTrue((left[:10, :30] < FAR).any())

    def test_missing_landmark_is_far(self):
        hand, xy, seen, ok = make_input()
        seen = seen.copy()
        seen[:, 0] = False  # mũi
        d = finger_distances(hand, xy, seen, (640, 360))
        self.assertTrue((d[:, :, :, 1] == FAR).all())
        self.assertTrue((d[:10, 0, :, 4] < FAR).all())  # ngực vẫn đo được

    def test_contact_formula(self):
        hand, xy, seen, ok = make_input()
        x = features_a6(hand, xy, seen, (640, 360), ok)
        d, c = x[:, 197:227], x[:, 227:257]
        np.testing.assert_allclose(c, np.maximum(0, 1 - d / TOUCH), atol=1e-6)

    def test_shift_and_scale_of_whole_person(self):
        hand, xy, seen, ok = make_input()
        a = finger_distances(hand, xy, seen, (640, 360))
        h = hand.reshape(30, 2, 21, 3).copy()
        vis = np.count_nonzero(h, axis=(2, 3)) >= 30
        center = np.array([.5, .5])
        h2 = h.copy()
        h2[..., :2] = (h[..., :2] - center) * .8 + center + [.04, -.03]
        h2[~vis] = 0
        xy2 = (xy - center) * .8 + center + [.04, -.03]
        b = finger_distances(h2.reshape(30, 126).astype(np.float32), xy2, seen, (640, 360))
        np.testing.assert_allclose(a, b, atol=2e-4)

    def test_mirror_swaps_sides(self):
        hand, xy, seen, ok = make_input()
        x = features_a6(hand, xy, seen, (640, 360), ok)
        mh = hand.reshape(30, 2, 21, 3)[:, ::-1].copy()
        mh[:, 1, :, 0] = 1 - mh[:, 1, :, 0]
        mh[:, 0] = 0
        mxy, mseen = mirror_pose(xy, seen, SWAP_A4)
        y = features_a6(mh.reshape(30, 126), mxy, mseen, (640, 360), ok)
        np.testing.assert_allclose(y[:, 257:317], x[:, 197:257], atol=2e-4)
        self.assertTrue((y[:, 197:227] == FAR).all())


if __name__ == '__main__':
    unittest.main()
