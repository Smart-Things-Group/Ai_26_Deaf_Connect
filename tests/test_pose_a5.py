"""k12_a5: bản port đặc trưng A5 khớp code lúc train; ngưỡng khoá; bộ quét bỏ cửa sổ không thấy vai."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

from server.config import MODELS_PATH
from server.recognition import pose_a5
from server.recognition.classifier import MODELS, load_classifier
from server.recognition.rolling_decoder import A5_THRESHOLDS, RollingDecoder, to_training_pose, to_training_view

TRAIN_CODE = Path(__file__).resolve().parents[1] / "docs/evidence/v12_pose_train_2026_12_05"


def _inputs(seed):
    rng = np.random.default_rng(seed)
    t = np.sort(rng.uniform(0, 2, 25))
    p = np.zeros((25, 33, 5), np.float32)
    p[:, :, :2] = rng.uniform(.3, .7, (25, 33, 2))
    p[:, :, 3] = rng.uniform(.2, 1, (25, 33))
    p[:, 11, :2], p[:, 12, :2] = [.3, .4], [.7, .4]
    hand = rng.uniform(.3, .7, (30, 126)).astype(np.float32)
    hand[rng.uniform(size=30) < .2, :63] = 0
    hand[rng.uniform(size=30) < .5, 63:] = 0
    return t, p, np.linspace(t[0], t[-1], 30), hand


@unittest.skipUnless(TRAIN_CODE.is_dir(), "training code not on this machine")
class PortMatchesTrainingCode(unittest.TestCase):
    def test_sample_mirror_and_features_are_identical(self):
        sys.path.insert(0, str(TRAIN_CODE))
        try:
            import pose_features as train
        finally:
            sys.path.remove(str(TRAIN_CODE))
        np.testing.assert_array_equal(pose_a5.IDS, train.IDS_A4)
        np.testing.assert_array_equal(pose_a5.SWAP, train.SWAP_A4)
        for seed in range(20):
            t, p, target, hand = _inputs(seed)
            a, b = pose_a5.sample_pose(t, p, target), train.sample_pose(t, p, target, train.IDS_A4)
            for x, y in zip(a, b):
                np.testing.assert_array_equal(x, y)
            xy, seen, ok = a
            for x, y in zip(pose_a5.mirror_pose(xy, seen), train.mirror_pose(xy, seen, train.SWAP_A4)):
                np.testing.assert_array_equal(x, y)
            np.testing.assert_array_equal(pose_a5.features(hand, xy, seen, (640, 360), ok),
                                          train.features_a5(hand, xy, seen, (640, 360), ok))
        self.assertIsNone(pose_a5.features(hand, xy, seen, (640, 360), False))


class A5Model(unittest.TestCase):
    def test_locked_thresholds_and_no_second_pass(self):
        meta = json.loads((MODELS_PATH / "k12_a5/candidate_metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(tuple(sorted(meta["selected"]["class_thresholds"].items())), A5_THRESHOLDS)
        self.assertIs(meta["selected"]["two_pass"], False)
        classifier = load_classifier(MODELS_PATH, "k12_a5")
        self.assertTrue(classifier.uses_pose and classifier.rolling and classifier.composes)
        self.assertEqual(classifier.decoder_config.class_thresholds, A5_THRESHOLDS)
        self.assertEqual(len(classifier.texts), 12)
        self.assertFalse(MODELS["k12_v11"].pose)

    def test_window_without_shoulders_is_skipped(self):
        classifier = load_classifier(MODELS_PATH, "k12_a5")
        hands = np.full((30, 126), .5, np.float32)
        window = [(i / 10, None, None, np.zeros((33, 5), np.float32)) for i in range(8)]
        self.assertIsNone(classifier.probabilities(hands, window))

    def test_pose_uses_the_same_frame_change_as_hands(self):
        pose = np.zeros((33, 5), np.float32)
        pose[:, 0] = np.linspace(0, 1, 33)
        hands = np.zeros(126, np.float32)
        hands[:63:3] = pose[:21, 0]
        hands[1:63:3] = .5
        for width, height in ((480, 640), (360, 640), (640, 480)):
            np.testing.assert_allclose(to_training_pose(pose, width, height)[:21, 0],
                                       to_training_view(hands, width, height)[:63:3], atol=1e-6)


class WindowedDecoder(unittest.TestCase):
    def test_none_score_drops_only_that_window(self):
        labels = tuple("K%02d" % i for i in range(1, 13)) + ("UNKNOWN",)
        calls = []

        def score(x, window):
            calls.append(len(window))
            self.assertTrue(all(s[3] == "pose" for s in window))
            return None

        decoder = RollingDecoder(score, labels, windowed=True)
        hand = np.full(126, .5, np.float32)
        for i in range(30):
            decoder.add(i / 10, hand, "pose")
        self.assertTrue(calls)
        self.assertEqual(decoder.last_windows, 0)


if __name__ == "__main__":
    unittest.main()
