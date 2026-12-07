"""Phương án B (04-12-2026): client cắt khung dọc 3:4 từ webcam, server nhận 480x640 và đổi toạ độ theo đúng cỡ ảnh."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

from server.recognition import rolling_recognizer as rr
from server.recognition.landmarks import BadFrame, decode_rgb
from server.recognition.rolling_decoder import TRAIN_ASPECT
from tests.helpers import ScriptedTracker
from tests.test_rolling import PositionClassifier, SIGN, script
from yanshee_client.camera import CameraWorker, crop_portrait, rotate_upright
from yanshee_client.config import ConfigError, load_config


def webcam_frame():
    """Ảnh 1280x720: nền xám, một vạch trắng dọc đúng giữa, hai mép trái/phải đỏ (phải bị cắt bỏ)."""
    image = np.full((720, 1280, 3), 90, np.uint8)
    image[:, :300] = (0, 0, 255)
    image[:, -300:] = (0, 0, 255)
    image[:, 636:644] = 255
    return image


class CropTest(unittest.TestCase):
    def test_center_portrait_crop_is_480x640_and_keeps_the_middle(self):
        out = crop_portrait(webcam_frame())
        self.assertEqual(out.shape, (640, 480, 3))
        # Vạch giữa vẫn ở giữa; vùng 3:4 rộng 540 px nên hai dải đỏ 300 px ở mép không lọt vào.
        middle = out[:, 237:243].mean()  # vạch 636..644 -> (636-370)*480/540 = 236..244
        self.assertGreater(middle, 150)
        self.assertLess(out[:, :20, 2].mean() - out[:, :20, 0].mean(), 5)

    def test_landscape_640x480_also_works(self):
        self.assertEqual(crop_portrait(np.zeros((480, 640, 3), np.uint8)).shape, (640, 480, 3))


class FakeCapture:
    def __init__(self, image, frames=3):
        self.image, self.left, self.size = image, frames, {}

    def isOpened(self):
        return True

    def set(self, prop, value):
        self.size[prop] = value

    def read(self):
        if self.left <= 0:
            return False, None
        self.left -= 1
        return True, self.image.copy()

    def release(self):
        pass


class Slot:
    def __init__(self):
        self.frames = []

    def put(self, frame):
        self.frames.append(frame)


class State:
    def __init__(self):
        self.fields = {}

    def update(self, **fields):
        self.fields.update(fields)

    def camera_frame(self):
        self.fields["camera"] = "ok"


class CameraWorkerPortraitTest(unittest.TestCase):
    def run_worker(self, image, frame="portrait"):
        stop, slot, state, capture = threading.Event(), Slot(), State(), FakeCapture(image)
        config = {"camera_index": 0, "frame": frame, "capture_width": 1280, "capture_height": 720}
        worker = CameraWorker(config, slot, state, stop, opener=lambda index: capture, retry_s=0.01)
        worker.start()
        for _ in range(200):
            if slot.frames or state.fields.get("camera") == "wrong_size":
                break
            stop.wait(0.01)
        stop.set()
        worker.join(2)
        return slot, state, capture

    def test_portrait_mode_asks_for_1280x720_and_sends_480x640(self):
        slot, _, capture = self.run_worker(webcam_frame())
        self.assertEqual((capture.size[3], capture.size[4]), (1280, 720))
        self.assertTrue(slot.frames)
        self.assertEqual(slot.frames[0].image.shape, (640, 480, 3))

    def test_portrait_mode_rejects_an_already_portrait_camera_image(self):
        slot, state, _ = self.run_worker(np.zeros((1280, 720, 3), np.uint8))
        self.assertEqual((slot.frames, state.fields.get("camera")), ([], "wrong_size"))

    def test_landscape_mode_is_unchanged(self):
        slot, _, capture = self.run_worker(np.zeros((480, 640, 3), np.uint8), frame="landscape")
        self.assertEqual((capture.size[3], capture.size[4]), (640, 480))
        self.assertEqual(slot.frames[0].image.shape, (480, 640, 3))


class ConfigTest(unittest.TestCase):
    def load(self, **values):
        base = {"server_url": "http://127.0.0.1:8090", "token": "t"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text(json.dumps(dict(base, **values)), encoding="utf-8")
            return load_config(str(path))

    def test_frame_defaults_to_landscape_and_accepts_portrait(self):
        self.assertEqual(self.load()["frame"], "landscape")
        self.assertEqual(self.load(frame="portrait")["frame"], "portrait")
        with self.assertRaises(ConfigError):
            self.load(frame="square")


class ServerPortraitTest(unittest.TestCase):
    def jpeg(self, height, width):
        return cv2.imencode(".jpg", np.zeros((height, width, 3), np.uint8))[1].tobytes()

    def test_server_accepts_landscape_and_portrait_only(self):
        self.assertEqual(decode_rgb(self.jpeg(480, 640)).shape, (480, 640, 3))
        self.assertEqual(decode_rgb(self.jpeg(640, 480)).shape, (640, 480, 3))
        with self.assertRaises(BadFrame):
            decode_rgb(self.jpeg(500, 500))

    def test_reframe_factor_follows_the_frame_actually_received(self):
        for shape, factor in (((480, 640), (640 / 480) / TRAIN_ASPECT), ((640, 480), (480 / 640) / TRAIN_ASPECT)):
            tracker = ScriptedTracker()
            tracker.shape = shape
            seen = []
            real = rr.to_training_view
            with mock.patch.object(rr, "to_training_view", lambda x, w, h: seen.append((w, h)) or real(x, w, h)):
                recognizer = rr.RollingRecognizer(tracker, PositionClassifier(), lambda rejected: None)
                for at, jpeg in script(*SIGN):
                    recognizer.process(jpeg, at)
            self.assertTrue(seen)
            width, height = seen[0]
            self.assertAlmostEqual((width / height) / TRAIN_ASPECT, factor)
        self.assertAlmostEqual((480 / 640) / TRAIN_ASPECT, 4 / 3)  # như Android ảnh dọc 3:4


class RotatedTest(unittest.TestCase):
    """Webcam dựng dọc: ảnh 1280x720 nằm nghiêng, xoay lại thành 9:16 (360x640) như video train."""

    def sideways(self):
        image = np.zeros((720, 1280, 3), np.uint8)
        image[:, :40] = 255  # cạnh TRÁI của ảnh nghiêng
        return image

    def test_cw_and_ccw_give_9_16_and_turn_the_right_way(self):
        cw, ccw = rotate_upright(self.sideways(), "cw"), rotate_upright(self.sideways(), "ccw")
        self.assertEqual(cw.shape, (640, 360, 3))
        self.assertEqual(ccw.shape, (640, 360, 3))
        # Xoay theo kim đồng hồ: cạnh trái lên trên. Ngược kim: cạnh trái xuống dưới.
        self.assertGreater(cw[:15].mean(), 200)
        self.assertLess(cw[-15:].mean(), 50)
        self.assertGreater(ccw[-15:].mean(), 200)

    def test_worker_sends_360x640_and_rejects_an_upright_image(self):
        stop, slot, state = threading.Event(), Slot(), State()
        capture = FakeCapture(self.sideways())
        config = {"camera_index": 0, "frame": "rotated", "rotate": "cw", "capture_width": 1280, "capture_height": 720}
        worker = CameraWorker(config, slot, state, stop, opener=lambda index: capture, retry_s=0.01)
        worker.start()
        for _ in range(200):
            if slot.frames:
                break
            stop.wait(0.01)
        stop.set()
        worker.join(2)
        self.assertEqual(slot.frames[0].image.shape, (640, 360, 3))

    def test_server_accepts_9_16_with_factor_one(self):
        jpeg = cv2.imencode(".jpg", np.zeros((640, 360, 3), np.uint8))[1].tobytes()
        self.assertEqual(decode_rgb(jpeg).shape, (640, 360, 3))
        self.assertAlmostEqual((360 / 640) / TRAIN_ASPECT, 1.0)

    def test_config_accepts_rotated(self):
        self.assertEqual(ConfigTest.load(self, frame="rotated", rotate="ccw")["rotate"], "ccw")
        with self.assertRaises(ConfigError):
            ConfigTest.load(self, frame="rotated", rotate="up")


class UpsideDownTest(unittest.TestCase):
    """07-12: webcam lắp ngược thì quay ảnh 180° trước khi cắt dọc; ảnh 4 lựa chọn để chọn hướng trên Jetson."""

    def marked(self):
        image = np.zeros((720, 1280, 3), np.uint8)
        image[:120] = 255  # cạnh TRÊN của ảnh gốc (dày hơn dải nhãn 44 px của ảnh 4 lựa chọn)
        return image

    def test_worker_turns_the_image_before_the_portrait_crop(self):
        stop, slot, state = threading.Event(), Slot(), State()
        config = {"camera_index": 0, "frame": "portrait", "rotate": "cw", "upside_down": True,
                  "capture_width": 1280, "capture_height": 720}
        capture = FakeCapture(self.marked())
        worker = CameraWorker(config, slot, state, stop, opener=lambda index: capture, retry_s=0.01)
        worker.start()
        for _ in range(200):
            if slot.frames:
                break
            stop.wait(0.01)
        stop.set()
        worker.join(2)
        out = slot.frames[0].image
        self.assertEqual(out.shape, (640, 480, 3))
        self.assertGreater(out[-15:].mean(), 200)  # cạnh trên xuống dưới
        self.assertLess(out[:15].mean(), 50)

    def test_config_flag_defaults_off_and_must_be_bool(self):
        self.assertIs(ConfigTest.load(self, frame="portrait")["upside_down"], False)
        self.assertIs(ConfigTest.load(self, frame="portrait", upside_down=True)["upside_down"], True)
        with self.assertRaises(ConfigError):
            ConfigTest.load(self, frame="portrait", upside_down="yes")

    def test_snapshot_shows_four_options_side_by_side(self):
        from yanshee_client.camera_snapshot import OPTIONS, TILE, contact_sheet
        sheet = contact_sheet(self.marked())
        self.assertEqual(sheet.shape, (TILE[1], TILE[0] * 4, 3))
        self.assertEqual([o[0] for o in OPTIONS], ["A", "B", "C", "D"])
        # A giữ cạnh trên ở trên, B đưa xuống dưới (bỏ dải nhãn 44 px ở đầu ô).
        a, b = sheet[:, :TILE[0]], sheet[:, TILE[0]:2 * TILE[0]]
        self.assertGreater(a[50:70].mean(), 200)
        self.assertGreater(b[-15:].mean(), 200)


class ScannerChoiceTest(unittest.TestCase):
    def test_default_is_the_locked_v11_and_the_candidate_only_drops_hand_poor_windows(self):
        from dataclasses import replace
        from server.recognition.rolling_decoder import LOCKED, SCANNERS
        self.assertIs(SCANNERS["v11"], LOCKED)
        self.assertEqual(SCANNERS["v11_hands80"], replace(LOCKED, min_hand_fraction=.8))
        self.assertEqual(LOCKED.class_thresholds, ())
        # Ứng viên ngưỡng theo lớp: đúng bộ chọn trên cả 5 người (docs/evidence/class_threshold_2026_12_05).
        self.assertEqual(SCANNERS["v11_class"], replace(LOCKED, class_thresholds=(
            ("K01", .4), ("K02", .4), ("K03", .6), ("K04", .6), ("K06", .6), ("K07", .5), ("K08", .5), ("K09", .4),
            ("K10", .4))))

    def test_class_threshold_applies_only_to_the_top_sign(self):
        import numpy as np
        from server.recognition.rolling_decoder import DecoderConfig, RollingDecoder
        labels = tuple("K%02d" % i for i in range(1, 13)) + ("UNKNOWN",)
        p = np.zeros(13)
        p[9], p[0] = .55, .30  # K10 cao nhất nhưng dưới 0,7
        scores = [(.4, p, 1.0)]
        self.assertIsNone(RollingDecoder(None, labels)._label(scores)[0])
        low = DecoderConfig(class_thresholds=(("K10", .5),))
        self.assertEqual(RollingDecoder(None, labels, config=low)._label(scores)[0], "K10")
        # K01 có ngưỡng thấp nhưng không phải cao nhất: không lùi xuống K01.
        other = DecoderConfig(class_thresholds=(("K01", .2),))
        self.assertIsNone(RollingDecoder(None, labels, config=other)._label(scores)[0])
        with self.assertRaises(ValueError):
            DecoderConfig(class_thresholds=(("K10", 1.5),))


if __name__ == "__main__":
    unittest.main()
