"""Ảnh -> 126 giá trị landmark, giống VslTrialEngine.features / VslCameraCapture.detectHands."""
import logging
import math
import os

import numpy as np

# Chặn JPEG khai kích thước khổng lồ; phải đặt trước khi import cv2.
os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(1 << 22))

HAND_SLICES = (slice(0, 63), slice(63, 126))  # categoryName "Left" trước, "Right" sau
MIN_NONZERO = 30
FRAME_SHAPE = (480, 640)  # (cao, rộng) khung ngang mặc định, như robot
# Khung dọc 480x640 do client cắt từ webcam (phương án B, 04-12-2026), giống ảnh dọc của Android.
# Khung 9:16 (360x640) khi webcam dựng dọc: đúng tỉ lệ video train, hệ số đổi khung = 1.
FRAME_SHAPES = (FRAME_SHAPE, (640, 480), (640, 360))


class BadFrame(ValueError):
    """Ảnh không dùng được; bỏ riêng ảnh này, không ảnh hưởng phiên."""


def hand_present(values):
    return bool(np.count_nonzero(values) >= MIN_NONZERO)


def visible(x):
    return any(hand_present(x[hand]) for hand in HAND_SLICES)


def motion(previous, current):
    """RMS chênh lệch giữa hai mẫu; NaN khi không có tay chung. Khớp từng bit với Java."""
    if previous is None or current is None:
        return float("nan")
    parts = []
    for hand in HAND_SLICES:
        a, b = previous[hand], current[hand]
        if hand_present(a) and hand_present(b):
            used = (a != 0) | (b != 0)
            # Trừ ở float32 rồi mới sang double, như Java.
            parts.append((a[used] - b[used]).astype(np.float64))
    if not parts:
        return float("nan")
    d = np.concatenate(parts)
    # cumsum cộng tuần tự như vòng lặp Java; np.sum cộng theo cặp có thể lệch bit cuối.
    return float(np.float32(math.sqrt(np.cumsum(d * d)[-1] / d.size)))


def features(result):
    x = np.zeros(126, np.float32)
    scores = [-1.0, -1.0]
    for points, categories in zip(result.hand_landmarks, result.handedness):
        if not categories or len(points) != 21:
            continue
        side = {"left": 0, "right": 1}.get((categories[0].category_name or "").lower())
        if side is None or categories[0].score <= scores[side]:
            continue
        x[HAND_SLICES[side]] = [v for p in points for v in (p.x, p.y, p.z)]
        scores[side] = categories[0].score
    return x


def decode_rgb(jpeg):
    """Giải mã JPEG 640x480 (ngang) hoặc 480x640 (dọc) sang RGB. Không lật gương, không xoay."""
    import cv2

    try:
        bgr = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    except cv2.error as exc:
        raise BadFrame("cannot decode image") from exc
    if bgr is None:
        raise BadFrame("cannot decode image")
    if bgr.shape[:2] not in FRAME_SHAPES:
        raise BadFrame("expected 640x480, 480x640 or 360x640 image")
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)


class HandTracker:
    """MediaPipe HandLandmarker chế độ VIDEO. Mỗi phiên dùng một tracker riêng."""

    gpu = None   # gpu_hands.Hands khi bật --gpu-hands; None: MediaPipe

    def __init__(self, task_path):
        import mediapipe as mp

        self._mp = mp
        self.shape = FRAME_SHAPE  # (cao, rộng) của ảnh gần nhất, để đổi toạ độ đúng khung
        self.overlay_hands = []
        self.overlay_pose = []
        self.overlay_pose_at = -1
        vision = mp.tasks.vision
        # Truyền bytes: MediaPipe trên Windows có thể không mở được đường dẫn có dấu.
        with open(task_path, "rb") as stream:
            task = stream.read()
        self._landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=task),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        ))

    def track(self, jpeg, timestamp_ms):
        return self._hands(self._decode(jpeg), timestamp_ms)

    def _hands(self, image, timestamp_ms):
        if self.gpu is not None:
            try:
                x = self.gpu(image.numpy_view())
                self.overlay_hands = [x[hand].reshape(21, 3)[:, :2].tolist() for hand in HAND_SLICES if hand_present(x[hand])]
                return x
            except Exception:
                logging.getLogger(__name__).exception("gpu_hands_failed; this session continues with MediaPipe on the CPU")
                self.gpu = None
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        self.overlay_hands = [[[float(p.x), float(p.y)] for p in hand]
                              for hand in result.hand_landmarks if len(hand) == 21]
        return features(result)

    def overlay(self, timestamp_ms):
        height, width = self.shape
        return {"width": width, "height": height, "hands": self.overlay_hands,
                "pose": self.overlay_pose if 0 <= timestamp_ms - self.overlay_pose_at <= 250 else []}

    def _decode(self, jpeg):
        rgb = decode_rgb(jpeg)
        self.shape = rgb.shape[:2]
        self._image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        return self._image

    def close(self):
        self._landmarker.close()


def pose_values(result):
    """(33, 5): x, y, z, visibility, presence của người đầu tiên; không thấy người: toàn 0."""
    p = np.zeros((33, 5), np.float32)
    if result.pose_landmarks:
        p[:] = [[q.x, q.y, q.z, q.visibility, q.presence] for q in result.pose_landmarks[0]]
    return p


class HandPoseTracker(HandTracker):
    """Tay trên mọi ảnh như HandTracker; Pose Lite chỉ chạy khi bộ quét lấy mẫu (pose()), trên ảnh vừa theo dõi tay.

    Cùng cài đặt với bản trích Pose lúc train (pose_feasibility_2026_12_05/extract_pose.py): VIDEO, 1 người, ngưỡng 0,5.
    Nếu bộ quét báo trước (want_pose) thì Pose chạy trên một luồng riêng song song với phần dò tay của cùng ảnh:
    cùng ảnh, cùng mốc thời gian nên cùng kết quả, chỉ đỡ thời gian chờ (MediaPipe nhả GIL khi chạy).
    Mọi lần gọi Pose đều qua một luồng duy nhất, nên PoseLandmarker không bao giờ bị gọi đồng thời.
    """

    def __init__(self, task_path, pose_task_path):
        from concurrent.futures import ThreadPoolExecutor

        super().__init__(task_path)
        vision = self._mp.tasks.vision
        with open(pose_task_path, "rb") as stream:
            task = stream.read()
        self._pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=self._mp.tasks.BaseOptions(model_asset_buffer=task),
            running_mode=vision.RunningMode.VIDEO,
        ))
        self._image = None
        self._wanted = None    # mốc của ảnh sắp tới mà bộ quét sẽ cần Pose
        self._pending = None   # (mốc, future) của Pose đang chạy song song
        self._worker = ThreadPoolExecutor(1, thread_name_prefix="pose")

    def want_pose(self, timestamp_ms):
        """Báo trước: ảnh có mốc này sẽ cần Pose, chạy song song với phần dò tay."""
        self._wanted = timestamp_ms

    def track(self, jpeg, timestamp_ms):
        image = self._decode(jpeg)
        self._pending = None
        if self._wanted == timestamp_ms:
            self._pending = (timestamp_ms, self._worker.submit(self._detect, image, timestamp_ms))
        self._wanted = None
        return self._hands(image, timestamp_ms)

    def _detect(self, image, timestamp_ms):
        return pose_values(self._pose.detect_for_video(image, timestamp_ms))

    def pose(self, timestamp_ms):
        pending, self._pending = self._pending, None
        if pending is not None and pending[0] == timestamp_ms:
            values = pending[1].result()
        elif self._image is None:
            values = np.zeros((33, 5), np.float32)
        else:
            values = self._worker.submit(self._detect, self._image, timestamp_ms).result()
        self.overlay_pose = [[float(p[0]), float(p[1])] if p[3] >= .5 and p[4] >= .5
                             else None for p in values]
        self.overlay_pose_at = timestamp_ms
        return values

    def close(self):
        try:
            self._worker.shutdown(wait=True)
            self._pose.close()
        finally:
            super().close()
