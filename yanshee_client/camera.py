# -*- coding: utf-8 -*-
"""Luồng đọc camera và ô chứa đúng một ảnh mới nhất."""
import threading
import time
from collections import namedtuple

from .log import log

# at: time.monotonic() của robot ngay sau khi đọc xong ảnh
Frame = namedtuple("Frame", ["seq", "at", "image"])

PROP_WIDTH, PROP_HEIGHT = 3, 4  # cùng giá trị ở mọi phiên bản OpenCV


class FrameSlot(object):
    """Ảnh mới thay ảnh cũ; mỗi ảnh chỉ được lấy một lần."""

    def __init__(self):
        self._condition = threading.Condition()
        self._frame = None

    def put(self, frame):
        with self._condition:
            self._frame = frame
            self._condition.notify()

    def take(self, timeout):
        with self._condition:
            if self._frame is None and timeout > 0:
                self._condition.wait(timeout)
            frame, self._frame = self._frame, None
            return frame


def open_camera(index):
    import cv2
    return cv2.VideoCapture(index)


PORTRAIT_SIZE = (480, 640)  # (rộng, cao) ảnh gửi đi ở chế độ dọc
ROTATED_SIZE = (360, 640)   # (rộng, cao) khi webcam dựng dọc: 9:16 đúng như video train


def rotate_upright(image, direction):
    """Webcam dựng dọc trả ảnh nằm nghiêng: xoay lại cho đứng, rồi đưa về 360x640 (9:16). Không cắt gì."""
    import cv2
    code = cv2.ROTATE_90_CLOCKWISE if direction == "cw" else cv2.ROTATE_90_COUNTERCLOCKWISE
    upright = cv2.rotate(image, code)
    height, width = upright.shape[:2]
    # Ảnh đứng phải là 9:16 hoặc hẹp hơn một chút; nếu rộng hơn thì cắt hai bên cho đúng 9:16.
    target_w = int(round(height * 9.0 / 16.0))
    if width > target_w:
        x0 = (width - target_w) // 2
        upright = upright[:, x0:x0 + target_w]
    return cv2.resize(upright, ROTATED_SIZE, interpolation=cv2.INTER_AREA)


def turn_180(image):
    """Webcam lắp ngược: quay ảnh 180° (không lật gương)."""
    import cv2
    return cv2.rotate(image, cv2.ROTATE_180)


def crop_portrait(image):
    """Cắt vùng dọc 3:4 ở giữa ảnh rồi đưa về 480x640. Người cần đứng giữa khung. Không lật gương."""
    import cv2
    height, width = image.shape[:2]
    crop_w = min(width, int(round(height * 3.0 / 4.0)))
    crop_h = min(height, int(round(crop_w * 4.0 / 3.0)))
    x0, y0 = (width - crop_w) // 2, (height - crop_h) // 2
    part = image[y0:y0 + crop_h, x0:x0 + crop_w]
    interpolation = cv2.INTER_AREA if crop_w >= PORTRAIT_SIZE[0] else cv2.INTER_LINEAR
    return cv2.resize(part, PORTRAIT_SIZE, interpolation=interpolation)


def encode_jpeg(image, quality):
    import cv2
    ok, data = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise ValueError("JPEG encoding failed")
    return data.tobytes()


class CameraWorker(threading.Thread):
    def __init__(self, config, slot, state, stop, opener=open_camera, retry_s=2.0):
        super(CameraWorker, self).__init__(name="camera")
        self.daemon = True
        self._index = config["camera_index"]
        self._frame = config.get("frame", "landscape")
        self._portrait = self._frame == "portrait"
        self._rotate = config.get("rotate", "cw")
        self._upside_down = bool(config.get("upside_down", False))
        self._capture_size = (config.get("capture_width", 1280), config.get("capture_height", 720))
        self._slot = slot
        self._state = state
        self._stop_event = stop
        self._opener = opener
        self._retry_s = retry_s
        self._seq = 0

    def run(self):
        while not self._stop_event.is_set():
            capture = None
            try:
                capture = self._opener(self._index)
                problem = self._read(capture)
            except Exception as exc:
                problem = "error"
                log("CAMERA error: {}".format(exc))
            finally:
                if capture is not None:
                    capture.release()
            if not self._stop_event.is_set():
                self._state.update(camera=problem)
                log("CAMERA {}; retrying".format(problem))
                self._stop_event.wait(self._retry_s)

    def _read(self, capture):
        if not capture.isOpened():
            return "error"
        width, height = self._capture_size if self._frame in ("portrait", "rotated") else (640, 480)
        capture.set(PROP_WIDTH, width)
        capture.set(PROP_HEIGHT, height)
        while not self._stop_event.is_set():
            ok, image = capture.read()
            at = time.monotonic()
            if not ok or image is None:
                return "error"
            if self._upside_down:
                image = turn_180(image)
            if self._frame == "rotated":
                if image.shape[0] < 480 or image.shape[1] < image.shape[0]:
                    return "wrong_size"  # webcam phải trả ảnh ngang (nó đang dựng dọc nên ảnh nằm nghiêng)
                image = rotate_upright(image, self._rotate)
            elif self._portrait:
                # Ảnh phải đủ rộng để cắt được vùng 3:4 dọc (không được là ảnh dọc sẵn hay quá nhỏ).
                if image.shape[1] * 4 < image.shape[0] * 3 or image.shape[0] < 480:
                    return "wrong_size"
                image = crop_portrait(image)
            elif image.shape[:2] != (480, 640):
                return "wrong_size"
            self._slot.put(Frame(self._seq, at, image))
            self._seq += 1
            self._state.camera_frame()
        return "opening"
