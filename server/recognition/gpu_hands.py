"""Tùy chọn --gpu-hands (Jetson, mặc định tắt): dò bàn tay bằng GPU thay cho MediaPipe chạy CPU.

Vẫn là hai model tay của MediaPipe, chạy bằng TensorRT FP32; phần quanh model viết lại theo mediapipe v0.10.18
(tasks/cc/vision/hand_detector, hand_landmarker). Ra 126 số như landmarks.features nên model nhận diện không đổi.
Lỗi lúc khởi động hoặc lúc chạy: tự quay về MediaPipe. Tạo thư viện và engine: python -m server.tools.setup_gpu_hands
"""
import ctypes
import logging
import math
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)
FOLDER = "gpu_hands"
LIBRARY = "libtrt_run.so"
MODELS = {   # tên: (SHA-256 của ONNX chuyển từ hand_landmarker_float16_v1.task, cạnh ảnh vào, số đầu ra)
    "hand_detector": ("f6b1a9c9f334808cf6e32aa60f835615410cfc99d0c01f85e2650aaf73e20c09", 192, 2),
    "hand_landmarks_detector": ("c046d32ae827b4224031f49ff8aae192761f7dba3096c0817fa3f71cec532d47", 224, 4)}
# Hai model của --low-light (hand_rescue.py): tên: (SHA-256, tên đầu vào, cỡ vào, {đầu ra: cỡ}). rtmw_m là bước chậm nhất trên CPU Jetson.
RESCUE_FOLDER = "hand_rescue"
RESCUE = {
    "mp_landmark_dark": ("53768d93615d2fd1b24aa45ba13748b245aabf26fb8d1a2e9d53bbfac99d9ba0", "input_1", (1, 224, 224, 3),
                         {"Identity": (1, 63), "Identity_1": (1, 1)}),
    "rtmw_m": ("936fca9632e6f9fa295bdc9090b4b936a1454470f0b09ef802d4790b9bbb563c", "input", (1, 3, 256, 192),
               {"simcc_x": (1, 133, 384), "simcc_y": (1, 133, 512)})}
CHECK_LIMIT = .02   # sai lệch lớn nhất cho phép so với CPU ở ảnh kiểm tra lúc khởi động, tính theo độ lớn đầu ra
SUBSET = [0, 1, 2, 3, 5, 6, 9, 10, 13, 14, 17, 18]   # điểm dùng để tính vùng tay cho ảnh sau
Z_NORM = .4
# hand_detector_graph.cc đặt rotation_vector_target_angle(90), trường này tính bằng radian: giữ nguyên để khớp MediaPipe.
PALM_ANGLE = 90.


def anchors():
    out = []
    for cells, per in ((24, 2), (12, 6)):
        y, x = np.mgrid[:cells, :cells]
        out.append(np.repeat(np.stack([(x + .5) / cells, (y + .5) / cells], -1).reshape(-1, 2), per, 0))
    return np.concatenate(out).astype(np.float32)


ANCHORS = anchors()


def iou(a, b):
    """a (4,), b (n, 4): x1 y1 x2 y2."""
    w = np.clip(np.minimum(a[2], b[:, 2]) - np.maximum(a[0], b[:, 0]), 0, None)
    h = np.clip(np.minimum(a[3], b[:, 3]) - np.maximum(a[1], b[:, 1]), 0, None)
    i = w * h
    return i / np.maximum((a[2] - a[0]) * (a[3] - a[1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - i, 1e-9)


def wrap(a):
    return a - 2 * math.pi * math.floor((a + math.pi) / (2 * math.pi))


def rect(cx, cy, w, h, angle, scale, shift):
    """Dời theo trục tay, lấy cạnh dài, phóng to. Đơn vị điểm ảnh."""
    return (cx - h * shift * math.sin(angle), cy + h * shift * math.cos(angle), max(w, h) * scale, angle)


def box(r):
    return np.array([r[0] - r[2] / 2, r[1] - r[2] / 2, r[0] + r[2] / 2, r[1] + r[2] / 2])


def rect_from_points(p):
    a, m = p[0], ((p[5] + p[13]) / 2 + p[9]) / 2
    angle = wrap(math.pi / 2 - math.atan2(-(m[1] - a[1]), m[0] - a[0]))
    q = p[SUBSET]
    mid = (q.min(0) + q.max(0)) / 2
    c, s = math.cos(angle), math.sin(angle)
    r = (q - mid) @ np.array([[c, -s], [s, c]])          # quay ngược góc tay
    lo, hi = r.min(0), r.max(0)
    x, y = (lo + hi) / 2
    return rect(mid[0] + x * c - y * s, mid[1] + x * s + y * c, hi[0] - lo[0], hi[1] - lo[1], angle, 2., -.1)


def same_hand(p, q):
    """Hai kết quả là cùng một bàn tay (bước khử trùng của MediaPipe)."""
    limit = .2 * max(np.linalg.norm(h[i] - h[j]) for h in (p, q) for i, j in ((0, 5), (5, 17), (17, 0)))
    a, b = np.r_[p.min(0), p.max(0)], np.r_[q.min(0), q.max(0)]
    return (np.linalg.norm(p - q, axis=1) < limit).sum() >= 10 and iou(a, b[None])[0] > .2


class Hands:
    def __init__(self, palm, mark):
        import cv2
        self._cv, self._palm, self._mark = cv2, palm, mark
        self.reset()

    def reset(self):
        self._rects = []

    def detect(self, rgb):
        h, w = rgb.shape[:2]
        side = max(h, w)
        k = 192 / side
        m = np.float32([[k, 0, (side - w) / 2 * k], [0, k, (side - h) / 2 * k]])
        x = self._cv.warpAffine(rgb, m, (192, 192), flags=self._cv.INTER_LINEAR, borderMode=self._cv.BORDER_CONSTANT)
        raw, score = self._palm(x[None].astype(np.float32) / 255)
        score = score.reshape(-1)
        raw = raw.reshape(-1, 18)
        keep = np.flatnonzero((score > 0) & (raw[:, 2:4] >= 0).all(1))   # sigmoid > 0,5; bỏ khung cỡ âm như MediaPipe
        if not len(keep):
            return []
        raw, score, at = raw[keep] / 192, 1 / (1 + np.exp(-np.clip(score[keep], -100, 100))), ANCHORS[keep]
        c, wh = raw[:, :2] + at, raw[:, 2:4]
        v = np.concatenate([c - wh / 2, c + wh / 2, (raw[:, 4:].reshape(-1, 7, 2) + at[:, None]).reshape(-1, 14)], 1)
        order, out = np.argsort(-score, kind="stable"), []
        while len(order):                                # NMS có trọng số
            near = iou(v[order[0], :4], v[order, :4]) > .3
            group = order[near] if near.any() else order[:1]
            p = (v[group] * score[group, None]).sum(0) / score[group].sum()
            out.append(p)
            order = order[~near] if near.any() else order[1:]
        rects = []
        for p in out[:2]:
            p = p.copy() * side
            p[0::2] -= (side - w) / 2
            p[1::2] -= (side - h) / 2
            a, b = p[4:6], p[8:10]
            angle = wrap(PALM_ANGLE - math.atan2(-(b[1] - a[1]), b[0] - a[0]))
            rects.append(rect((p[0] + p[2]) / 2, (p[1] + p[3]) / 2, p[2] - p[0], p[3] - p[1], angle, 2.6, -.5))
        return rects

    def landmark(self, rgb, r):
        cx, cy, side, angle = r
        k, c, s = side / 224, math.cos(angle), math.sin(angle)
        back = np.float64([[k * c, -k * s, cx - k * (c - s) * 112], [k * s, k * c, cy - k * (s + c) * 112]])
        x = self._cv.warpAffine(rgb, back, (224, 224), flags=self._cv.INTER_LINEAR | self._cv.WARP_INVERSE_MAP, borderMode=self._cv.BORDER_REPLICATE)
        p, presence, handed, _ = self._mark(x[None].astype(np.float32) / 255)
        p = p.reshape(21, 3).astype(np.float64)
        return np.column_stack([p[:, :2] @ back[:, :2].T + back[:, 2], p[:, 2] / 224 / Z_NORM * side]), float(presence.ravel()[0]), float(handed.ravel()[0])

    def __call__(self, rgb):
        h, w = rgb.shape[:2]
        rects = list(self._rects)
        if len(rects) < 2:
            for r in self.detect(rgb):
                b = box(r)
                if not rects or iou(b, np.array([box(q) for q in rects])).max() < .5:
                    rects.append(r)
        self._rects, seen, x, best = [], [], np.zeros(126, np.float32), [-1., -1.]
        for r in rects[:2]:
            p, presence, right = self.landmark(rgb, r)
            if presence < .5:
                continue
            if any(same_hand(p[:, :2], q) for q in seen):
                continue
            seen.append(p[:, :2])
            self._rects.append(rect_from_points(p[:, :2]))
            side, score = (1, right) if right > .5 else (0, 1 - right)
            if score > best[side]:
                best[side] = score
                x[63 * side:63 * side + 63] = (p / [w, h, w]).astype(np.float32).reshape(-1)
        return x


class Net:
    def __init__(self, lib, engine, source, outputs):
        self._lock = threading.Lock()
        self._c = c = ctypes.CDLL(str(lib))
        c.trt_open.restype = c.trt_buffer.restype = ctypes.c_void_p
        c.trt_open.argtypes = [ctypes.c_char_p]
        c.trt_buffer.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t)]
        c.trt_run.argtypes = c.trt_close.argtypes = [ctypes.c_void_p]
        self._n = c.trt_open(str(engine).encode())
        if not self._n:
            raise RuntimeError("cannot load engine %s" % engine)
        self._in, self._out = self._view(source), [self._view(name) for name in outputs]

    def _view(self, name):
        size = ctypes.c_size_t()
        p = self._c.trt_buffer(self._n, name.encode(), ctypes.byref(size))
        if not p:
            raise RuntimeError("no tensor %s" % name)
        return np.ctypeslib.as_array(ctypes.cast(p, ctypes.POINTER(ctypes.c_float)), (size.value // 4,))

    def __call__(self, x):
        with self._lock:                                 # các phiên dùng chung một engine
            self._in[:] = np.asarray(x, np.float32).reshape(-1)
            code = self._c.trt_run(self._n)
            if code:
                raise RuntimeError("TensorRT run failed: %d" % code)
            return [o.copy() for o in self._out]


def probe(size):
    """Ảnh cố định để so GPU với CPU lúc khởi động."""
    return probe_shape((1, size, size, 3))


def probe_shape(shape):
    return np.random.default_rng(7).random(shape, np.float32)


def load_rescue(models):
    """({tên: hàm chạy model --low-light trên GPU}, sai lệch lớn nhất). Ném lỗi nếu thiếu file hoặc lệch, như load()."""
    folder = Path(models) / FOLDER
    expected, nets, worst = np.load(folder / "check_rescue.npz"), {}, 0.
    for name, (_, source, shape, outputs) in RESCUE.items():
        net = Net(folder / LIBRARY, folder / (name + "_fp32.engine"), source, list(outputs))

        def run(x, net=net, shapes=tuple(outputs.values())):
            return [value.reshape(size) for value, size in zip(net(x), shapes)]
        for i, got in enumerate(run(probe_shape(shape))):
            want = expected["%s_%d" % (name, i)]
            worst = max(worst, float(np.abs(got - want).max() / max(1., np.abs(want).max())))
        nets[name] = run
    if not worst <= CHECK_LIMIT:
        raise RuntimeError("GPU result differs from CPU: %.3g" % worst)
    return nets, worst


def load(models):
    """Hai hàm chạy model trên GPU, đã so với kết quả CPU lưu sẵn. Ném lỗi nếu thiếu file hoặc lệch."""
    folder = Path(models) / FOLDER
    expected, nets, worst = np.load(folder / "check.npz"), [], 0.
    for name, (_, size, outputs) in MODELS.items():
        net = Net(folder / LIBRARY, folder / (name + "_fp32.engine"), "input_1", ["Identity"] + ["Identity_%d" % i for i in range(1, outputs)])
        for i, got in enumerate(net(probe(size))):
            want = expected["%s_%d" % (name, i)].reshape(-1)
            worst = max(worst, float(np.abs(got - want).max() / max(1., np.abs(want).max())))
        nets.append(net)
    if not worst <= CHECK_LIMIT:
        raise RuntimeError("GPU result differs from CPU: %.3g" % worst)
    return nets, worst
