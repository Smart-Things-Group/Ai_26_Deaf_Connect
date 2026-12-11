"""k16_a6: bản port đặc trưng A6 khớp code lúc train vòng 6; ngưỡng khoá; A5 vẫn là mặc định."""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

from server.config import DEFAULTS, MODELS_PATH
from server.recognition import pose_a5, pose_a6
from server.recognition.classifier import MODELS, load_classifier
from server.recognition.hand_policy import canonical
from server.recognition.rolling_decoder import A6_THRESHOLDS
from tests.test_pose_a5 import _inputs

EVIDENCE = Path(__file__).resolve().parents[1] / "docs/evidence"
TRAIN_CODE = EVIDENCE / "round6_2026_12_10"
A5_CODE = EVIDENCE / "v12_pose_train_2026_12_05"


@unittest.skipUnless(TRAIN_CODE.is_dir() and A5_CODE.is_dir(), "training code not on this machine")
class PortMatchesTrainingCode(unittest.TestCase):
    def test_features_are_identical(self):
        sys.path[:0] = [str(TRAIN_CODE), str(A5_CODE)]
        try:
            import features_a6 as train
        finally:
            sys.path.remove(str(TRAIN_CODE))
            sys.path.remove(str(A5_CODE))
        self.assertEqual((pose_a6.TIPS, pose_a6.FAR, pose_a6.TOUCH, pose_a6.SIZE),
                         (train.TIPS, train.FAR, train.TOUCH, train.SIZE))
        for seed in range(40):
            t, p, target, hand = _inputs(seed)
            if seed % 4 == 0:
                p[:, (0, 2, 5, 7, 8, 9, 10), 3] = 0  # mặt và tai không thấy: khoảng cách "xa"
            xy, seen, ok = pose_a5.sample_pose(t, p, target)
            np.testing.assert_array_equal(pose_a6.features(hand, xy, seen, (640, 360), ok),
                                          train.features_a6(hand, xy, seen, (640, 360), ok))
        self.assertIsNone(pose_a6.features(hand, xy, seen, (640, 360), False))

    def test_real_windows_give_the_exported_features(self):
        with np.load(MODELS_PATH / "k16_a6/parity.npz") as z:
            hands, times, poses, offsets, expected = z["hands"], z["times"], z["poses"], z["offsets"], z["features"]
        for i, x in enumerate(hands):
            base = canonical(x)
            got = pose_a6.window_features(base, times[offsets[i]:offsets[i + 1]], poses[offsets[i]:offsets[i + 1]],
                                          not np.array_equal(base, x))
            np.testing.assert_array_equal(got, expected[i])


class A6Model(unittest.TestCase):
    def test_locked_thresholds_labels_and_parity(self):
        meta = json.loads((MODELS_PATH / "k16_a6/candidate_metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(tuple(sorted(meta["selected"]["class_thresholds"].items())), A6_THRESHOLDS)
        self.assertIs(meta["selected"]["two_pass"], False)
        classifier = load_classifier(MODELS_PATH, "k16_a6")
        self.assertTrue(classifier.uses_pose and classifier.rolling and classifier.composes)
        self.assertEqual(classifier.decoder_config.class_thresholds, A6_THRESHOLDS)
        self.assertEqual(classifier.labels[-1], "UNKNOWN")
        self.assertEqual(len(classifier.texts), 16)
        self.assertNotIn("K08", classifier.texts)
        self.assertEqual([classifier.texts["K%02d" % n] for n in range(13, 18)],
                         ["Nôn ói", "Ho", "Tiêu chảy", "Sổ mũi", "Mệt mỏi"])
        self.assertLessEqual(classifier.check_parity(), 1e-5)

    def test_thresholds_are_the_owners_choice(self):
        # Chủ dự án 11-12-2026: Nguy hiểm 0,8, còn lại 0,7. Ngưỡng chọn ở vòng 6 vẫn ghi lại trong metadata.
        thresholds = dict(A6_THRESHOLDS)
        self.assertEqual(thresholds.pop("K04"), .8)
        self.assertEqual(set(thresholds.values()), {.7})
        self.assertEqual(len(thresholds), 15)
        meta = json.loads((MODELS_PATH / "k16_a6/candidate_metadata.json").read_text(encoding="utf-8"))
        result = TRAIN_CODE / "result.json"
        if result.is_file():
            chosen = json.loads(result.read_text(encoding="utf-8"))["chosen"]["A6"]["ALL"]
            self.assertEqual(meta["selected"]["class_thresholds_round6_selection"], chosen)

    def test_a5_stays_the_default(self):
        self.assertEqual(DEFAULTS["model"], "k12_a5")
        self.assertEqual(MODELS["k16_a6"].input_size, 317)

    def test_window_without_shoulders_is_skipped(self):
        classifier = load_classifier(MODELS_PATH, "k16_a6")
        hands = np.full((30, 126), .5, np.float32)
        window = [(i / 10, None, None, np.zeros((33, 5), np.float32)) for i in range(8)]
        self.assertIsNone(classifier.probabilities(hands, window))


if __name__ == "__main__":
    unittest.main()
