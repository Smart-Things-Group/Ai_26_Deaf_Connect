"""Model K12: đối chiếu với PyTorch và hàm lấy mẫu gốc của DeafConnect."""
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from server.recognition.classifier import MODELS, HandoffError, decide, load_classifier
from server.recognition.hand_policy import canonical, mirror, two_handed
from server.recognition.k12_sampler import resample
from server.recognition.segmenter import Sample

ROOT = Path(__file__).resolve().parents[1]
MODELS_PATH = ROOT / "server" / "models"
LABELS = ["K%02d" % n for n in range(1, 13)] + ["UNKNOWN"]


class SamplerTest(unittest.TestCase):
    def test_matches_original_python_sampler_exactly(self):
        with np.load(Path(__file__).parent / "fixtures" / "k12_sampler.npz") as data:
            count = len([name for name in data.files if name.startswith("t")])
            self.assertEqual(count, 120)
            for case in range(count):
                samples = [Sample(int(t), x, True, 0.0) for t, x in zip(data["t%d" % case], data["p%d" % case])]
                _, tensor = resample(samples)
                np.testing.assert_array_equal(tensor, data["x%d" % case], "case %d" % case)

    def test_tracked_gap_of_151ms_stays_zero_unlike_the_sign_sampler(self):
        values = np.full(126, .5, np.float32)
        _, tensor = resample([Sample(0, values, True, 0.0), Sample(151, values, True, 0.0)])
        self.assertFalse(tensor[1:-1].any())


class HandPolicyTest(unittest.TestCase):
    def test_matches_original_functions_exactly_including_rule_boundaries(self):
        with np.load(Path(__file__).parent / "fixtures" / "k12_hand_policy.npz") as data:
            fixture = {name: data[name] for name in data.files}
        # Mọi nhánh phải có trong dữ liệu đối chiếu.
        for name in ("flipped", "two_handed"):
            self.assertTrue(fixture[name].any() and not fixture[name].all(), name)
        for i, x in enumerate(fixture["x"]):
            before = x.copy()
            np.testing.assert_array_equal(canonical(x), fixture["canonical"][i], "case %d" % i)
            np.testing.assert_array_equal(mirror(x), fixture["mirror"][i], "case %d" % i)
            self.assertEqual(two_handed(x), bool(fixture["two_handed"][i]), "case %d" % i)
            np.testing.assert_array_equal(x, before)


class K12ModelTest(unittest.TestCase):
    def test_every_installed_model_matches_its_reference_outputs(self):
        for name in MODELS:
            self.assertLessEqual(load_classifier(MODELS_PATH, name).check_parity(), 1e-5, name)

    def test_training_example_of_each_class_is_recognised(self):
        for name in ("k12_v2", "k12_v3", "k12_v4", "k12_v9b", "k12_v11"):
            classifier = load_classifier(MODELS_PATH, name)
            with np.load(MODELS_PATH / name / "parity.npz") as data:
                found = [classifier.predict(range(30), x).label for x in data["x"][:13]]
            # Dữ liệu train: chỉ kiểm tra thứ tự nhãn, không phải độ chính xác.
            self.assertGreaterEqual(sum(a == b for a, b in zip(found, LABELS)), 12, (name, found))

    def test_locked_thresholds_and_words(self):
        v2, v3 = load_classifier(MODELS_PATH, "k12_v2"), load_classifier(MODELS_PATH, "k12_v3")
        v4 = load_classifier(MODELS_PATH, "k12_v4")
        self.assertEqual((v2.threshold, v3.threshold, v4.threshold), (0.6, 0.5, 0.6))
        self.assertEqual((v4.texts, v4.composes), (v2.texts, True))
        self.assertEqual((v2.texts["K01"], v2.texts["K10"], len(v2.texts)), ("Tôi", "Đau bụng", 12))
        self.assertTrue(v2.composes)
        self.assertFalse(load_classifier(MODELS_PATH, "sign_candidate").composes)

    def test_v9b_uses_its_locked_threshold_words_and_hand_rules(self):
        v4, v9b = load_classifier(MODELS_PATH, "k12_v4"), load_classifier(MODELS_PATH, "k12_v9b")
        self.assertEqual((v9b.threshold, v9b.texts, v9b.composes), (0.6, v4.texts, True))
        self.assertEqual((v4.hand_rules, v9b.hand_rules), (False, True))  # V4 không được train với luật này
        with np.load(MODELS_PATH / "k12_v9b" / "parity.npz") as data:
            for x, expected in zip(data["x"], data["probabilities"]):
                found = v9b.predict(range(30), x)
                np.testing.assert_allclose(found.probabilities, expected, atol=1e-5)
                self.assertEqual(found.label, decide(expected, v9b.labels, .6))

    def test_sign_below_threshold_becomes_unknown_but_equal_is_kept(self):
        labels = ("K01", "K02", "UNKNOWN")
        self.assertEqual(decide(np.array([.59, .21, .2]), labels, .6), "UNKNOWN")
        self.assertEqual(decide(np.array([.75, .15, .1]), labels, .75), "K01")
        self.assertEqual(decide(np.array([.3, .3, .4]), labels, .6), "UNKNOWN")

    def test_changed_threshold_in_metadata_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "k12_v2"
            shutil.copytree(MODELS_PATH / "k12_v2", target)
            meta = target / "candidate_metadata.json"
            meta.write_text(meta.read_text(encoding="utf-8").replace('"threshold": 0.6', '"threshold": 0.1'),
                            encoding="utf-8")
            with self.assertRaises(HandoffError):
                load_classifier(folder, "k12_v2")

    def test_unknown_model_name_is_reported(self):
        with self.assertRaises(HandoffError):
            load_classifier(MODELS_PATH, "k12_v99")


if __name__ == "__main__":
    unittest.main()
