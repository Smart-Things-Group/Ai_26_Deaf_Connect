"""Phân đoạn theo khoảng thời gian cố định. Quỹ đạo tổng hợp: kiểm tra logic, không phải người ký thật."""
import random
import unittest

import numpy as np

from server.recognition.horizon_segmenter import (DRIFT, INSUFFICIENT, MOVING_STATE, STILL, HorizonSegmenter,
                                                  MotionWindow)
from server.recognition.landmarks import motion, visible
from server.recognition.segmenter import Sample

GRID = np.array([[(i % 5) * .02, (i // 5) * .02, -.001 * (i + 1)] for i in range(21)])


def hands(left=None, right=None):
    """Mỗi tay là (x, y) hoặc None; hình dạng bàn tay giữ nguyên."""
    x = np.zeros(126, np.float32)
    for start, at in ((0, left), (63, right)):
        if at is not None:
            x[start:start + 63] = (GRID + [at[0], at[1], 0]).ravel()
    return x


def ramp(t, start, end, distance):
    return distance * min(max((t - start) / (end - start), 0.0), 1.0)


def times(fps, until, jitter_seed=None):
    step, rng, at, out = 1000.0 / fps, random.Random(jitter_seed), 0.0, []
    while at <= until:
        out.append(int(round(at)))
        at += step if jitter_seed is None else step * rng.uniform(.5, 1.7)
    return out


def run(segmenter, frames):
    """Trả về (các vùng hoàn tất, các lý do hủy)."""
    regions, rejects, previous, reason = [], [], None, None
    for at, x in frames:
        segmenter.tick(at)
        region = segmenter.observe(Sample(at, x, visible(x), motion(previous, x)))
        previous = x
        if region:
            regions.append(region)
        if segmenter.reason != reason and segmenter.reason.startswith("reject_"):
            rejects.append(segmenter.reason)
        reason = segmenter.reason
    return regions, rejects


# Cùng tốc độ với quỹ đạo của audit_sequence_mechanism.py: x và y cùng đi 0,2 đơn vị/giây.
SLOW = (lambda t: hands((.3 + ramp(t, 600, 1600, .2), .3 + ramp(t, 600, 1600, .2))), 2600)
TOO_SLOW = (lambda t: hands((.3 + ramp(t, 600, 1600, .1), .4)), 2600)
FAST = (lambda t: hands((.3 + ramp(t, 600, 1100, .3), .4)), 2100)
TWO = (lambda t: hands((.3 + ramp(t, 600, 1200, .2) - ramp(t, 1800, 2400, .2), .4)), 3400)


class FrameRateTest(unittest.TestCase):
    def marks(self, path, until, expected, fps, seed=None):
        stamps = times(fps, until, seed)
        regions, rejects = run(HorizonSegmenter(), [(t, path(t)) for t in stamps])
        self.assertEqual((len(regions), rejects), (expected, []), "fps=%s seed=%s" % (fps, seed))
        for region in regions:
            self.assertGreaterEqual(region.ready_at - region.boundary_at, 250)
        return [mark for r in regions for mark in (r.samples[0].at, r.boundary_at)], max(np.diff(stamps))

    def check(self, path, until, expected):
        """Mọi FPS cho cùng số đoạn. FPS đều: start/boundary lệch không quá một ảnh ở 10 FPS.

        Ảnh không đều: mốc phải trùng ảnh thật và được phát hiện ở ảnh kế tiếp, nên mỗi luồng
        có thể lệch tối đa hai lần khoảng cách ảnh lớn nhất của chính nó so với bản 40 FPS.
        """
        regular = [self.marks(path, until, expected, fps)[0] for fps in (10, 15, 20, 30, 40)]
        for values in zip(*regular):
            self.assertLessEqual(max(values) - min(values), 100, regular)
        for fps in (15, 20, 30):
            for seed in range(20):
                found, gap = self.marks(path, until, expected, fps, seed)
                for mark, reference in zip(found, regular[-1]):
                    self.assertLessEqual(abs(mark - reference), 2 * gap, (fps, seed, found, regular[-1]))

    def test_slow_steady_sign_is_found_once_at_every_frame_rate(self):
        self.check(SLOW[0], SLOW[1], 1)

    def test_movement_below_the_threshold_is_ignored_at_every_frame_rate(self):
        self.check(TOO_SLOW[0], TOO_SLOW[1], 0)

    def test_fast_sign_is_found_once_at_every_frame_rate(self):
        self.check(FAST[0], FAST[1], 1)

    def test_two_signs_with_a_pause_are_two_regions_at_every_frame_rate(self):
        self.check(TWO[0], TWO[1], 2)

    def test_still_hand_with_tracking_noise_never_starts_at_any_frame_rate(self):
        base = hands((.3, .4))
        for fps in (10, 15, 20, 30, 40):
            rng = np.random.default_rng(fps)
            frames = [(t, (base + np.where(base != 0, rng.normal(0, .002, 126), 0)).astype(np.float32))
                      for t in times(fps, 6000)]
            segmenter = HorizonSegmenter()
            self.assertEqual(run(segmenter, frames), ([], []), fps)
            self.assertEqual((segmenter.started, segmenter.reason), (0, "waiting_motion"), fps)


class TrackingNoiseTest(unittest.TestCase):
    def test_single_frame_glitch_never_starts_a_segment(self):
        for fps in (10, 15, 20, 30, 40):
            stamps = times(fps, 3000)
            glitch = stamps[len(stamps) // 2]
            segmenter = HorizonSegmenter()
            run(segmenter, [(t, hands((.5 if t == glitch else .3, .4))) for t in stamps])
            self.assertEqual(segmenter.started, 0, fps)

    def test_tracker_jumping_once_to_a_new_place_is_not_signing(self):
        for fps in (10, 15, 20, 30, 40):
            segmenter = HorizonSegmenter()
            run(segmenter, [(t, hands((.3 if t < 1500 else .5, .4))) for t in times(fps, 3000)])
            self.assertEqual(segmenter.started, 0, fps)


class MotionWindowTest(unittest.TestCase):
    def feed(self, frames):
        window = MotionWindow(150, 150)  # kiểm tra cơ chế, độc lập với khoảng thời gian đang chọn
        return [window.update(at, x) for at, x in frames]

    def test_short_history_is_insufficient_not_still(self):
        states = [state for _, state in self.feed([(t, hands((.3, .4))) for t in range(0, 400, 50)])]
        self.assertEqual(states[:3], [INSUFFICIENT] * 3)
        self.assertEqual(states[3:], [STILL] * 5)

    def test_same_speed_gives_the_same_value_for_any_frame_spacing(self):
        values = []
        for step in (25, 33, 50, 66, 100, 140):
            rows = self.feed([(t, hands((.2 + .0002 * t, .4))) for t in range(0, 1200, step)])
            self.assertEqual(rows[-1][1], MOVING_STATE)
            values.append(rows[-1][0])
        self.assertLess(max(values) - min(values), 1e-5)

    def test_speed_between_both_thresholds_is_neither_moving_nor_still(self):
        self.assertEqual(self.feed([(t, hands((.3 + .00012 * t, .4))) for t in range(0, 600, 33)])[-1][1], DRIFT)

    def test_hand_that_moved_away_and_back_inside_the_window_is_not_still(self):
        frames = [(t, hands((.3 + (.05 if t == 450 else 0), .4))) for t in range(0, 600, 50)]
        states = dict((at, state) for (at, _), (_, state) in zip(frames, self.feed(frames)))
        self.assertEqual((states[400], states[550]), (STILL, DRIFT))

    def test_motion_is_not_joined_across_a_long_hand_loss(self):
        before = [(t, hands((.3, .4))) for t in range(0, 300, 33)]
        lost = [(t, hands()) for t in range(300, 600, 33)]
        after = [(t, hands((.6, .4))) for t in range(600, 900, 33)]
        states = [state for _, state in self.feed(before + lost + after)]
        self.assertNotIn(MOVING_STATE, states)
        self.assertEqual(states[len(before) + len(lost)], INSUFFICIENT)

    def test_short_flicker_still_compares_with_the_pose_before_it(self):
        frames = [(t, hands() if t in (330, 363) else hands((.3 + .0004 * t, .4))) for t in range(0, 600, 33)]
        states = dict((at, state) for (at, _), (_, state) in zip(frames, self.feed(frames)))
        self.assertEqual((states[330], states[396]), (INSUFFICIENT, MOVING_STATE))

    def test_other_still_hand_does_not_prove_rest_when_a_hand_just_vanished(self):
        frames = [(t, hands((.3, .4), (.6, .4))) for t in range(0, 400, 50)] + [(400, hands(None, (.6, .4)))]
        self.assertEqual([state for _, state in self.feed(frames)][-2:], [STILL, INSUFFICIENT])

    def test_hand_gone_for_long_no_longer_blocks_rest_of_the_other_hand(self):
        frames = [(t, hands((.3, .4) if t < 400 else None, (.6, .4))) for t in range(0, 800, 50)]
        states = dict((at, state) for (at, _), (_, state) in zip(frames, self.feed(frames)))
        self.assertEqual((states[450], states[600]), (INSUFFICIENT, STILL))

    def test_reset_forgets_everything(self):
        window = MotionWindow(150, 150)
        for t in range(0, 400, 50):
            window.update(t, hands((.3, .4)))
        window.reset()
        self.assertEqual(window.update(400, hands((.6, .4)))[1], INSUFFICIENT)


class ParameterTest(unittest.TestCase):
    def test_a_slow_movement_cannot_be_both_moving_and_still(self):
        for move_ms, still_ms in ((150, 74), (150, 151)):
            with self.assertRaises(ValueError):
                MotionWindow(move_ms, still_ms)

    def test_rest_is_seen_soon_after_the_hand_stops(self):
        window = MotionWindow(150, 100)
        states = {t: window.update(t, hands((.3 + ramp(t, 0, 500, .3), .4)))[1] for t in range(0, 800, 25)}
        self.assertEqual((states[500], states[600]), (MOVING_STATE, STILL))


class LossTest(unittest.TestCase):
    def path(self, lost_from, lost_to, until=3600):
        return [(t, hands() if lost_from <= t < lost_to else hands((.3 + ramp(t, 600, 1800, .4), .4)))
                for t in times(30, until)]

    def test_short_loss_keeps_the_segment_and_still_needs_visible_rest(self):
        segmenter = HorizonSegmenter()
        regions, rejects = run(segmenter, self.path(1000, 1120))
        self.assertEqual((len(regions), rejects, segmenter.started), (1, [], 1))
        self.assertGreaterEqual(regions[0].boundary_at, 1700)  # không chốt ngay sau lúc mất tay
        self.assertGreaterEqual(regions[0].ready_at - regions[0].boundary_at, 250)

    def test_long_loss_only_rejects(self):
        regions, rejects = run(HorizonSegmenter(), self.path(1200, 9999))
        self.assertEqual((regions, rejects), ([], ["reject_hand_lost_unclear"]))

    def test_old_and_duplicate_frames_change_nothing(self):
        frames = self.path(0, 0)
        noisy = []
        for n, frame in enumerate(frames):
            noisy += [frame, frame] + ([frames[n - 3]] if n > 3 else [])
        marks = [[(r.samples[0].at, r.boundary_at, r.ready_at) for r in run(HorizonSegmenter(), each)[0]]
                 for each in (frames, noisy)]
        self.assertEqual(len(marks[0]), 1)
        self.assertEqual(marks[0], marks[1])

    def test_turning_point_of_a_shaking_hand_does_not_end_the_sign(self):
        def shake(t):
            return hands((.4 + (.1 * np.sin((t - 600) / 150.0) if t > 600 else 0), .4))

        for fps in (10, 15, 20, 30, 40):
            regions, _ = run(HorizonSegmenter(), [(t, shake(t)) for t in times(fps, 6000)])
            self.assertEqual(regions, [], fps)

    def test_motion_without_rest_is_rejected_at_the_deadline(self):
        def shake(t):
            return hands((.4 + (.1 * np.sin(t / 150.0) if t > 600 else 0), .4))

        regions, rejects = run(HorizonSegmenter(), [(t, shake(t)) for t in times(30, 9500)])
        self.assertEqual((regions, rejects[0]), ([], "reject_incomplete_deadline"))


if __name__ == "__main__":
    unittest.main()
