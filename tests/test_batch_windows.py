"""Chấm gộp mọi cửa sổ của một bước phải cho đúng từng giá trị như chấm từng cửa sổ."""
import unittest

import numpy as np

from server.config import MODELS_PATH
from server.recognition import batch_windows, pose_a5, pose_a6, rolling_decoder
from server.recognition.classifier import LIVE_CHOOSER, LIVE_FOLDER, LIVE_MODELS, load_classifier


def window(seed):
    """Cửa sổ ngẫu nhiên có mất tay, mất điểm Pose, nhịp lệch, như ảnh thật đến không đều."""
    rng = np.random.default_rng(seed)
    n = int(rng.integers(3, 24))
    t = 5 + np.cumsum(rng.choice([.033, .05, .1, .1, .2], n))
    out = []
    for at in t:
        x, seen = np.zeros(126, np.float32), rng.random(2) < rng.choice([.4, .9, 1.])
        for side in (0, 1):
            if seen[side]:
                x[63 * side:63 * side + 63] = rng.random(63)
        pose = rng.random((33, 5)).astype(np.float32)
        pose[:, 3] = np.where(rng.random(33) < rng.choice([.6, .95, 1.]), .9, .1)
        if seed % 9 == 0:
            pose[11:13, 3] = 0          # không thấy vai
        if seed % 5 == 0:
            pose[[2, 5, 7, 8, 9, 10], 3] = 0
        out.append((float(at), x, tuple(bool(s) for s in seen), None if seed % 7 == 0 and rng.random() < .3 else pose))
    return out


class BatchMatchesOriginal(unittest.TestCase):
    def test_resample_is_identical(self):
        for seed in range(200):
            for gap in (.15, .40):
                np.testing.assert_array_equal(batch_windows.resample(window(seed), gap), rolling_decoder.resample(window(seed), gap))

    def test_pose_sampling_is_identical(self):
        for seed in range(200):
            w = [s for s in window(seed) if s[3] is not None]
            t, p = np.array([s[0] for s in w]), np.stack([s[3] for s in w])
            for a, b in zip(batch_windows.sample_pose(t, p, np.linspace(t[0], t[-1], 30)),
                            pose_a5.sample_pose(t, p, np.linspace(t[0], t[-1], 30))):
                np.testing.assert_array_equal(a, b)

    def test_features_are_identical(self):
        items = []
        for seed in range(240):
            w = window(seed)
            poses = [np.zeros((33, 5), np.float32) if s[3] is None else s[3] for s in w]
            items.append((rolling_decoder.resample(w), [s[0] for s in w], poses, bool(seed % 2)))
        skipped = 0
        for start in range(0, len(items), 6):
            for one, got in zip(items[start:start + 6], batch_windows.window_features(items[start:start + 6])):
                expected = pose_a6.window_features(*one)
                if expected is None:
                    skipped += 1
                    self.assertIsNone(got)
                else:
                    np.testing.assert_array_equal(got, expected)
        self.assertGreater(skipped, 5)

    def test_real_windows_give_the_same_probabilities(self):
        classifier = load_classifier(MODELS_PATH, "k16_a6")
        with np.load(MODELS_PATH / "k16_a6/parity.npz") as z:
            hands, times, poses, offsets = z["hands"], z["times"], z["poses"], z["offsets"]
        items = [(x, [(t, None, None, p) for t, p in zip(times[a:b], poses[a:b])])
                 for x, a, b in zip(hands, offsets[:-1], offsets[1:])]
        for live in (False, True):
            if live:
                classifier.single_hand = True
                classifier.add_voters(MODELS_PATH / LIVE_FOLDER, LIVE_MODELS, LIVE_CHOOSER)
            for start in range(0, len(items), 6):
                for one, got in zip(items[start:start + 6], classifier.probabilities_many(items[start:start + 6])):
                    expected = classifier.probabilities(*one)
                    if expected is None:
                        self.assertIsNone(got)
                    else:
                        np.testing.assert_allclose(got, expected, rtol=0, atol=1e-6)


if __name__ == "__main__":
    unittest.main()
