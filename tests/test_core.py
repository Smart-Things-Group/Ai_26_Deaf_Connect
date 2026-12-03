"""Tiền xử lý và phân đoạn: giá trị mong đợi viết tay, không lấy từ mã đang kiểm tra."""
import unittest
from types import SimpleNamespace as NS

import numpy as np

from server.recognition.classifier import choose, softmax
from server.recognition.landmarks import features, visible
from server.recognition.resampler import resample
from server.recognition.segmenter import Sample, Segmenter


def sample(at, value=0.2, motion=0.02, seen=True):
    return Sample(at, np.full(126, value if seen else 0, np.float32), seen, motion)


def hand(value, points=21):
    return [NS(x=value, y=value + .01, z=value + .02) for _ in range(points)]


def category(name, score):
    return [NS(category_name=name, score=score)]


def sign(segmenter, start):
    regions = []
    for i in range(9):
        motion = 0.0 if i == 0 else 0.03 if i < 4 else 0.001
        region = segmenter.observe(sample(start + i * 100, motion=motion))
        if region:
            regions.append(region)
    return regions


class LandmarkTest(unittest.TestCase):
    def test_left_is_first_63_and_right_is_last_63_regardless_of_detection_order(self):
        x = features(NS(hand_landmarks=[hand(.8), hand(.2)],
                        handedness=[category("Right", .9), category("Left", .9)]))
        np.testing.assert_allclose(x[:3], [.2, .21, .22], atol=1e-6)
        np.testing.assert_allclose(x[63:66], [.8, .81, .82], atol=1e-6)

    def test_same_label_keeps_higher_score(self):
        x = features(NS(hand_landmarks=[hand(.2), hand(.5), hand(.7)],
                        handedness=[category("Left", .6), category("Left", .9), category("Left", .7)]))
        self.assertAlmostEqual(float(x[0]), .5, places=6)
        self.assertFalse(x[63:].any())

    def test_missing_handedness_or_incomplete_hand_is_zero(self):
        x = features(NS(hand_landmarks=[hand(.2), hand(.4, 20), hand(.6)],
                        handedness=[[], category("Right", .9)]))
        self.assertFalse(x.any())

    def test_visibility_requires_30_nonzero_values_in_one_hand(self):
        x = np.zeros(126, np.float32)
        x[:29] = 1
        x[63:92] = 1
        self.assertFalse(visible(x))
        x[92] = 1
        self.assertTrue(visible(x))


class ResamplerTest(unittest.TestCase):
    def test_adjacent_tracked_gap_up_to_250ms_is_interpolated(self):
        times, x = resample([sample(0, .2), sample(250, .4)])
        self.assertEqual((int(times[0]), int(times[-1]), x.shape), (0, 250, (30, 126)))
        self.assertTrue((x > 0).all())

    def test_adjacent_gap_over_250ms_stays_zero(self):
        _, x = resample([sample(0, .2), sample(251, .4)])
        self.assertFalse(x[1:-1].any())

    def test_observed_loss_bridges_150ms_but_not_151ms(self):
        _, x = resample([sample(0), sample(75, seen=False), sample(150)])
        self.assertTrue((x > 0).all())
        _, x = resample([sample(0), sample(75, seen=False), sample(151)])
        self.assertFalse(x[1:-1].any())

    def test_hands_are_interpolated_independently(self):
        middle = sample(100)
        middle.values[63:] = 0
        _, x = resample([sample(0), middle, sample(200)])
        self.assertTrue((x[:, :63] > 0).all())
        self.assertFalse(x[1:-1, 63:].any())

    def test_dense_irregular_stream_uses_30_distinct_sources(self):
        times, _ = resample([sample(t) for t in list(range(45)) + [300, 400, 500]])
        self.assertEqual(len(set(times.tolist())), 30)
        self.assertTrue((np.diff(times) > 0).all())

    def test_too_short_region_is_rejected(self):
        for samples in ([sample(0)], [sample(0), sample(28)]):
            with self.assertRaises(ValueError):
                resample(samples)


class SegmenterTest(unittest.TestCase):
    def test_two_genuine_identical_signs_make_two_regions(self):
        segmenter = Segmenter()
        regions = sign(segmenter, 1000) + sign(segmenter, 2200)
        self.assertEqual([r.boundary_at for r in regions], [1400, 2600])
        # Giữ 150 ms đầu của tư thế cuối; phần nghỉ dùng để xác minh thì bỏ.
        self.assertEqual(regions[0].samples[-1].at, 1500)

    def test_static_hand_makes_no_region(self):
        segmenter = Segmenter()
        self.assertFalse(any(segmenter.observe(sample(t, motion=0.0)) for t in range(0, 3000, 100)))

    def test_too_short_motion_is_rejected(self):
        segmenter = Segmenter()
        result = [segmenter.observe(sample(t, motion=m)) for t, m in
                  [(0, .03), (50, .03), (100, 0.), (200, 0.), (351, 0.)]]
        self.assertFalse(any(result))
        self.assertEqual(segmenter.reason, "reject_short_or_partial")

    def test_hand_loss_never_completes(self):
        segmenter = Segmenter()
        for t in range(0, 400, 100):
            segmenter.observe(sample(t))
        for t in range(400, 1300, 100):
            self.assertIsNone(segmenter.observe(sample(t, seen=False, motion=float("nan"))))
        self.assertEqual(segmenter.reason, "reject_hand_lost_unclear")

    def test_old_and_duplicate_timestamps_do_not_count_as_motion(self):
        segmenter = Segmenter()
        segmenter.observe(sample(100))
        segmenter.observe(sample(100))
        segmenter.observe(sample(50))
        self.assertFalse(segmenter.is_active)


class DecisionTest(unittest.TestCase):
    def test_softmax_of_log_probabilities_returns_probabilities(self):
        np.testing.assert_allclose(softmax(np.log(np.array([.2, .7, .1], np.float32))), [.2, .7, .1], atol=1e-6)

    def test_non_finite_output_is_refused(self):
        with self.assertRaises(ValueError):
            choose(np.array([.2, float("nan"), .1], np.float32))


if __name__ == "__main__":
    unittest.main()
