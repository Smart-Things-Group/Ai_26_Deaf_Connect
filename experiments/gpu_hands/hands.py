"""Luồng MediaPipe Hands (HandLandmarker, chế độ VIDEO, 2 tay) viết lại quanh hai model gốc, để đổi được nơi chạy model.

palm(x 1x192x192x3) -> (1x2016x18, 1x2016x1); mark(x 1x224x224x3) -> (1x63, 1x1, 1x1, 1x63). Laptop: ONNX Runtime; Jetson: TensorRT.
Vào: ảnh RGB. Ra: 126 số giống server/recognition/landmarks.features (tay Left trước, Right sau; x, y, z chuẩn hoá theo ảnh).
"""
import math

import cv2
import numpy as np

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
    def __init__(self, palm, mark, border=cv2.BORDER_REPLICATE):
        self._palm, self._mark, self._border = palm, mark, border
        self.reset()

    def reset(self):
        self._rects, self.palm_runs = [], 0

    def detect(self, rgb):
        h, w = rgb.shape[:2]
        side = max(h, w)
        k = 192 / side
        m = np.float32([[k, 0, (side - w) / 2 * k], [0, k, (side - h) / 2 * k]])
        x = cv2.warpAffine(rgb, m, (192, 192), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        raw, score = self._palm(x[None].astype(np.float32) / 255)
        self.palm_runs += 1
        score = score.reshape(-1)
        keep = np.flatnonzero(score > 0)                 # sigmoid > 0,5
        if not len(keep):
            return []
        raw, score, at = raw.reshape(-1, 18)[keep] / 192, 1 / (1 + np.exp(-np.clip(score[keep], -100, 100))), ANCHORS[keep]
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
        x = cv2.warpAffine(rgb, back, (224, 224), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=self._border)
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


def ort(folder, threads=2):
    """Hai hàm chạy model bằng ONNX Runtime CPU."""
    import onnxruntime
    out = []
    for name in ("hand_detector", "hand_landmarks_detector"):
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads = threads
        n = onnxruntime.InferenceSession("%s/%s.onnx" % (folder, name), o, providers=["CPUExecutionProvider"])
        out.append(lambda x, n=n: n.run(None, {"input_1": x}))
    return out
