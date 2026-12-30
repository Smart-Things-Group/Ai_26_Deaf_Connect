"""--gpu-hands: model giả nên không cần GPU, TensorRT hay file ONNX."""
import math
import unittest

import numpy as np

from server.recognition.gpu_hands import ANCHORS, Hands, load, rect_from_points, same_hand
from server.recognition.landmarks import HAND_SLICES, HandTracker, hand_present

IMAGE = np.zeros((640, 480, 3), np.uint8)
HAND = np.array([[112 + 40 * math.sin(i), 190 - 7 * i, i] for i in range(21)], np.float32)   # bàn tay hướng lên trong vùng 224


class Fake:
    """Model giả: palms = các ô lưới có bàn tay; right = điểm "tay phải" lần lượt cho mỗi lần đọc điểm mốc."""

    def __init__(self, palms=(), right=(), presence=.9):
        self.palms, self.right, self.presence, self.detections = list(palms), list(right), presence, 0

    def palm(self, x):
        assert x.shape == (1, 192, 192, 3) and x.dtype == np.float32
        self.detections += 1
        raw, score = np.zeros((1, 2016, 18), np.float32), np.full((1, 2016, 1), -9, np.float32)
        for i in self.palms:
            raw[0, i, 2:4] = 20
            raw[0, i, 5], raw[0, i, 9] = 8, -8      # cổ tay ở dưới, gốc ngón giữa ở trên
            score[0, i] = 3
        return [raw, score]

    def mark(self, x):
        assert x.shape == (1, 224, 224, 3) and x.dtype == np.float32
        right = self.right.pop(0) if self.right else .9
        return [HAND.reshape(1, 63), np.float32([[self.presence]]), np.float32([[right]]), HAND.reshape(1, 63)]


def far_apart():
    """Hai ô lưới 12x12 ở hai bên ảnh."""
    left = int(np.argmin(np.abs(ANCHORS - [.35, .5]).sum(1)))
    return [left, int(np.argmin(np.abs(ANCHORS - [.65, .5]).sum(1)))]


class HandsTest(unittest.TestCase):
    def test_no_hand_gives_zeros_and_keeps_looking(self):
        fake = Fake()
        hands = Hands(fake.palm, fake.mark)
        for _ in range(3):
            self.assertFalse(hands(IMAGE).any())
        self.assertEqual(fake.detections, 3)

    def test_left_goes_first_and_two_tracked_hands_skip_detection(self):
        fake = Fake(far_apart(), right=[.9, .1, .9, .1])
        hands = Hands(fake.palm, fake.mark)
        x = hands(IMAGE)
        self.assertTrue(all(hand_present(x[side]) for side in HAND_SLICES))
        self.assertLess(x[63:126].reshape(21, 3)[:, 0].mean(), x[0:63].reshape(21, 3)[:, 0].mean(), "ô bên trái ảnh là tay phải")
        self.assertEqual(x.dtype, np.float32)
        hands(IMAGE)
        self.assertEqual(fake.detections, 1)

    def test_one_hand_seen_twice_is_kept_once(self):
        i = far_apart()[0]
        fake = Fake([i], right=[.9] * 9)
        hands = Hands(fake.palm, fake.mark)
        hands(IMAGE)
        hands(IMAGE)
        self.assertEqual(len(hands._rects), 1)
        self.assertEqual(fake.detections, 2)

    def test_hand_that_leaves_is_dropped(self):
        fake = Fake(far_apart())
        hands = Hands(fake.palm, fake.mark)
        hands(IMAGE)
        fake.presence, fake.palms = .4, []
        self.assertFalse(hands(IMAGE).any())
        self.assertEqual(hands._rects, [])

    def test_next_region_turns_with_the_hand(self):
        p = HAND[:, :2].astype(float)
        up = rect_from_points(p)
        turned = rect_from_points(np.column_stack([-p[:, 1], p[:, 0]]))   # xoay 90 độ
        self.assertAlmostEqual(abs(math.remainder(turned[3] - up[3], 2 * math.pi)), math.pi / 2, 6)
        self.assertAlmostEqual(turned[2], up[2], 6)

    def test_same_hand(self):
        p = HAND[:, :2].astype(float)
        self.assertTrue(same_hand(p, p + 1))
        self.assertFalse(same_hand(p, p + 90))


class FallbackTest(unittest.TestCase):
    def tracker(self, gpu):
        t = HandTracker.__new__(HandTracker)
        t.gpu, t.overlay_hands = gpu, []
        t._landmarker = type("M", (), {"calls": 0, "detect_for_video": lambda self, image, at: (
            setattr(self, "calls", self.calls + 1), type("R", (), {"hand_landmarks": [], "handedness": []})())[1]})()
        return t

    def test_gpu_error_switches_this_session_to_mediapipe(self):
        def broken(rgb):
            raise RuntimeError("TensorRT run failed: 2")
        t, image = self.tracker(broken), type("I", (), {"numpy_view": lambda self: IMAGE})()
        with self.assertLogs("server.recognition.landmarks", "ERROR"):
            t._hands(image, 1)
        t._hands(image, 2)
        self.assertIsNone(t.gpu)
        self.assertEqual(t._landmarker.calls, 2)

    def test_gpu_result_is_used_and_drawn(self):
        x = np.zeros(126, np.float32)
        x[63:] = .5
        t = self.tracker(lambda rgb: x)
        self.assertIs(t._hands(type("I", (), {"numpy_view": lambda self: IMAGE})(), 1), x)
        self.assertEqual((len(t.overlay_hands), len(t.overlay_hands[0]), t._landmarker.calls), (1, 21, 0))

    def test_rescue_model_error_moves_to_the_cpu_model(self):
        from server.recognition.hand_rescue import Model

        def broken(x):
            raise RuntimeError("TensorRT run failed: 2")
        model = Model("unused.onnx", broken)
        model._open = lambda: setattr(model, "_net", type("N", (), {"run": lambda self, names, feed: ["cpu", list(feed)]})())
        model._name = "input"
        with self.assertLogs("server.recognition.hand_rescue", "ERROR"):
            self.assertEqual(model(IMAGE), ["cpu", ["input"]])
        self.assertEqual(model(IMAGE), ["cpu", ["input"]])
        self.assertEqual(Model("unused.onnx", lambda x: "gpu")(IMAGE), "gpu")

    def test_rescue_hashes_match_the_low_light_option(self):
        from server.recognition import gpu_hands, hand_rescue
        self.assertEqual({k + ".onnx": v[0] for k, v in gpu_hands.RESCUE.items()}, hand_rescue.FILES)

    def test_missing_files_raise_so_the_server_can_stay_on_cpu(self):
        with self.assertRaises(OSError):
            load("no_such_folder")


if __name__ == "__main__":
    unittest.main()
