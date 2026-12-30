"""Tùy chọn --low-light: lấy lại bàn tay khi ngược sáng. Mặc định tắt.

MediaPipe mất tay chủ yếu ở bước dò lòng bàn tay, còn mô hình 21 điểm vẫn đọc được tay tối nếu cắt đúng vùng. Khi người tối:
kéo sáng theo vùng đầu + vai cho Pose, lấy vùng tay từ khuỷu/cổ tay/ngón của Pose, không được thì hỏi RTMW-m, rồi chạy thẳng mô
hình 21 điểm. Không ngược sáng: trả đúng kết quả của HandPoseTracker. Số đo: experiments/backlight_spike/README.md.
"""
import hashlib
import logging
from pathlib import Path

import numpy as np

from .landmarks import HAND_SLICES, HandPoseTracker, hand_present

# mp_landmark_dark: mp_landmark.onnx của OpenCV Zoo (Apache-2.0) học lại trên ảnh tay bị làm tối, backlight_spike/dark_hand.py
FILES = {"mp_landmark_dark.onnx": "53768d93615d2fd1b24aa45ba13748b245aabf26fb8d1a2e9d53bbfac99d9ba0",
         "rtmw_m.onnx": "936fca9632e6f9fa295bdc9090b4b936a1454470f0b09ef802d4790b9bbb563c"}        # RTMW-m (OpenMMLab), mã Apache-2.0
MEAN, STD = np.float32([123.675, 116.28, 103.53]), np.float32([58.395, 57.12, 57.375])
DARK_LIMIT = 130          # phân vị 70 của vùng đầu + vai; từ mức này trở lên coi là đủ sáng
BURNT_SHARE = .04         # phần ảnh cháy sáng; clip nền sạch của dự án: 0, ngược sáng mô phỏng: từ 0,04 trở lên
HAND_MIN, WHOLE_MIN = .5, .4
SAMPLE_MS, LOST_HAND_GAP_S = 50, .40   # đi kèm tùy chọn: ký nhanh và nối lúc mất tay ngắn


class Model:
    """gpu: hàm chạy cùng model trên GPU (gpu_hands.load_rescue); lỗi thì phiên này chuyển hẳn về CPU."""

    def __init__(self, path, gpu=None):
        self._path, self._gpu = path, gpu
        if gpu is None:
            self._open()

    def _open(self):
        import onnxruntime
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads, options.log_severity_level = 2, 3
        self._net = onnxruntime.InferenceSession(str(self._path), options, providers=["CPUExecutionProvider"])
        self._name = self._net.get_inputs()[0].name

    def __call__(self, x):
        if self._gpu is not None:
            try:
                return self._gpu(x)
            except Exception:
                logging.getLogger(__name__).exception("gpu_hands_failed in hand rescue; this session continues on the CPU")
                self._gpu = None
                self._open()
        return self._net.run(None, {self._name: x})


def backlit(rgb, pose):
    """Người tối, hoặc nền cháy sáng (vẫn là ngược sáng khi camera đã tăng phơi sáng cho người)."""
    return bool((rgb[::8, ::8].min(2) >= 245).mean() >= BURNT_SHARE) or stretch_table(rgb, pose) is not None


def stretch_table(rgb, pose):
    """Bảng kéo sáng theo vùng đầu + vai (trừ phần loé); None khi người đủ sáng."""
    h, w = rgb.shape[:2]
    if pose is None or pose[[0, 11, 12], 3].min() < .5:
        part = rgb[h // 8:, w // 4:3 * w // 4]
    else:
        a, b = sorted((pose[11, 0] * w, pose[12, 0] * w))
        top, low = pose[0, 1] * h - .09 * h, (pose[11, 1] + pose[12, 1]) / 2 * h + .3 * h
        part = rgb[max(0, int(top)):max(1, int(low)), max(0, int(a) - w // 9):max(1, int(b) + w // 9)]
    light = part[::3, ::3].max(2) if part.size else part
    if light.size < 50:
        return None
    lo, hi = np.percentile(light, [2, 70])
    if hi >= DARK_LIMIT:
        return None
    return (np.clip((np.arange(256) - lo) / max(hi - lo, 20), 0, 1) ** .8 * 255).astype(np.uint8)


def up_angle(v):
    return float(np.arctan2(v[0], -v[1]))


def crop(rgb, center, side, angle, size):
    """Vùng vuông xoay cho cổ tay -> ngón giữa hướng lên, kéo sáng riêng; kèm ma trận đưa điểm về ảnh gốc."""
    import cv2
    k, c, s, h = side / size, np.cos(angle), np.sin(angle), size / 2
    back = np.float32([[k * c, -k * s, center[0] - k * (c * h - s * h)], [k * s, k * c, center[1] - k * (s * h + c * h)]])
    out = cv2.warpAffine(rgb, back, (size, size), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    y = out.max(2)
    lo, hi = np.percentile(y[y > 0], [2, 80]) if (y > 0).any() else (0, 255)
    return (np.clip((out.astype(np.float32) - lo) / max(hi - lo, 12), 0, 1) ** .8 * 255).astype(np.uint8), back


def region_from_hand(p):
    """Vùng tay từ 21 điểm (điểm ảnh), như MediaPipe khi theo dõi."""
    a = up_angle(p[[5, 9, 13]].mean(0) - p[0])
    c, s = np.cos(a), np.sin(a)
    r = np.stack([p[:, 0] * c + p[:, 1] * s, -p[:, 0] * s + p[:, 1] * c], 1)
    lo, hi = r.min(0), r.max(0)
    side = max(hi - lo)
    m = (lo + hi) / 2 + np.array([0, -.1 * side])
    return np.array([m[0] * c - m[1] * s, m[0] * s + m[1] * c]), max(side, 4.) * 2., a


def region_from_pose(q, side, w, h):
    """(vùng tay, bề rộng vai) hoặc None. side 0 = tay trái (Pose 15), khớp khe tay của MediaPipe."""
    elbow, wrist = q[13 + side], q[15 + side]
    if q[[11, 12], 3].min() < .5 or wrist[3] < .5 or not (0 < wrist[0] < 1 and 0 < wrist[1] < 1):
        return None
    size = np.array([w, h])
    unit = np.linalg.norm((q[11, :2] - q[12, :2]) * size)
    if unit < 20:
        return None
    k = wrist[:2] * size
    v = (q[17 + side, :2] + q[19 + side, :2]) / 2 * size - k
    if elbow[3] > .5:
        v = .7 * v + .15 * (k - elbow[:2] * size)
    n = np.linalg.norm(v)
    return None if n < 2 else ((k + v / n * .2 * unit, .8 * unit, up_angle(v)), unit)


class Rescuer:
    def __init__(self, folder, gpu=None):
        folder, gpu = Path(folder), gpu or {}
        for name, digest in FILES.items():
            if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
                raise ValueError("%s: SHA256 does not match" % name)
        self._landmark = Model(folder / "mp_landmark_dark.onnx", gpu.get("mp_landmark_dark"))
        self._whole = Model(folder / "rtmw_m.onnx", gpu.get("rtmw_m"))
        self._last = [None, None]

    def reset(self):
        self._last = [None, None]

    def landmark(self, rgb, region):
        image, back = crop(rgb, *region, 224)
        p, conf = self._landmark(image[None].astype(np.float32) / 255)[:2]
        p = p.reshape(21, 3)
        return np.column_stack([p[:, :2] @ back[:, :2].T + back[:, 2], p[:, 2] * region[1] / 224]), float(conf.ravel()[0])

    def whole(self, rgb, q):
        """Hai bàn tay (2, 21, 2) theo điểm ảnh và độ tin cậy trung bình của từng tay, từ RTMW."""
        import cv2
        h, w = rgb.shape[:2]
        a, b = q[11, :2] * [w, h], q[12, :2] * [w, h]
        tall = 5. * np.linalg.norm(a - b)
        wide = tall * .75
        back = np.float32([[wide / 192, 0, (a[0] + b[0]) / 2 - wide / 2], [0, tall / 256, (a[1] + b[1]) / 2 - .34 * tall]])
        table = stretch_table(rgb, q)
        image = cv2.warpAffine(rgb if table is None else table[rgb], back, (192, 256), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        x, y = self._whole(((image.astype(np.float32) - MEAN) / STD).transpose(2, 0, 1)[None])[:2]
        p = np.stack([x[0].argmax(1), y[0].argmax(1)], 1) / 2.
        p, score = p @ back[:, :2].T + back[:, 2], np.minimum(x[0].max(1), y[0].max(1))
        return p[91:133].reshape(2, 21, 2), score[91:133].reshape(2, 21).mean(1)

    def __call__(self, rgb, values, q):
        """values: 126 số của MediaPipe; trả bản đã điền tay mất và bỏ tay đặt xa cổ tay cùng phía."""
        h, w = rgb.shape[:2]
        size, x, whole = np.array([w, h]), values.copy(), None
        regions = [region_from_pose(q, s, w, h) for s in range(2)]
        for s, hand in enumerate(HAND_SLICES):
            if hand_present(x[hand]):
                points = x[hand].reshape(21, 3)[:, :2] * size
                if regions[s] and q[15 + s, 3] > .8 and np.linalg.norm(points[0] - q[15 + s, :2] * size) > .6 * regions[s][1]:
                    x[hand] = 0
                else:
                    self._last[s] = points
        for s, hand in enumerate(HAND_SLICES):
            if hand_present(x[hand]):
                continue
            last, self._last[s] = self._last[s], None
            if regions[s] is None:
                continue
            (region, unit), wrist = regions[s], q[15 + s, :2] * size
            other = x[HAND_SLICES[1 - s]]
            if hand_present(other):   # MediaPipe đã gán chính bàn tay này cho phía kia
                o = other[:2] * size
                if np.linalg.norm(o - wrist) < .5 * np.linalg.norm(o - q[16 - s, :2] * size):
                    continue
            best, top = None, 0.
            for tried in ([region_from_hand(last)] if last is not None and np.linalg.norm(last[0] - wrist) < .35 * unit else []) + [region]:
                p, conf = self.landmark(rgb, tried)
                if conf >= HAND_MIN:
                    again, conf2 = self.landmark(rgb, region_from_hand(p[:, :2]))
                    if conf2 >= conf - .1:
                        p, conf = again, conf2
                if conf >= HAND_MIN and conf > top and np.linalg.norm(p[0, :2] - wrist) < .5 * unit:
                    best, top = p, conf
                    if conf > .95:
                        break
            if best is None:
                whole = whole or self.whole(rgb, q)
                if whole[1][s] >= WHOLE_MIN:
                    p, conf = self.landmark(rgb, region_from_hand(whole[0][s]))
                    best = p if conf >= HAND_MIN else None
            if best is not None:
                self._last[s] = best[:, :2]
                x[hand] = (best / [w, h, w]).astype(np.float32).ravel()
        return x


class LowLightTracker(HandPoseTracker):
    def __init__(self, task_path, pose_task_path, models, rescue_gpu=None):
        super().__init__(task_path, pose_task_path)
        self._rescue, self._last_pose = Rescuer(Path(models) / "hand_rescue", rescue_gpu), None

    def _detect(self, image, timestamp_ms):
        table = stretch_table(image.numpy_view(), self._last_pose)
        if table is not None:
            image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(table[image.numpy_view()]))
        self._last_pose = super()._detect(image, timestamp_ms)
        return self._last_pose

    def _hands(self, image, timestamp_ms):
        x = super()._hands(image, timestamp_ms)
        rgb = image.numpy_view()
        q = self._pending[1].result() if self._pending else self._last_pose
        if q is None or not backlit(rgb, q):
            self._rescue.reset()
            return x
        x = self._rescue(rgb, x, q)
        self.overlay_hands = [x[hand].reshape(21, 3)[:, :2].tolist() for hand in HAND_SLICES if hand_present(x[hand])]
        return x
