"""Đặc trưng A6 = A5 (197 số) + B+ (criteria.md mục 1): mỗi tay 30 khoảng cách đầu ngón → mốc và 30 mức chạm mềm.

Thứ tự: [A5 197] [tay trái: 5 đầu ngón × 6 mốc khoảng cách (30), mức chạm (30)] [tay phải: như vậy] = 317.
Đầu ngón: điểm 4, 8, 12, 16, 20. Mốc: giữa hai mắt, mũi, giữa miệng, tai gần nhất (với từng đầu ngón), ngực, bụng; cùng
hệ vai và cùng cách lấy mốc như features_a5. Tay không thấy, cỡ bàn tay 0 hoặc mốc không thấy: khoảng cách = 3,0 ("xa"),
mức chạm = 0. Khoảng cách thật lớn hơn 3,0 cũng ghi 3,0 (cùng nghĩa "xa"). Mức chạm = max(0, 1 − khoảng cách / 0,25).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent / 'v12_pose_train_2026_12_05'))
from pose_features import features_a5, CHEST, BELLY

TIPS = [4, 8, 12, 16, 20]
FAR = 3.0
TOUCH = .25
SIZE = 317


def finger_distances(hand, xy, seen, shape):
    """(30, 2, 5, 6) khoảng cách 2D theo đơn vị bề rộng vai, đã chặn ở FAR."""
    height, width = shape
    pixel = np.array([width, height])
    p = xy * pixel
    mid = (p[:, 5] + p[:, 6]) / 2
    origin = np.median(mid, axis=0)
    unit = float(np.median(np.linalg.norm(p[:, 5] - p[:, 6], axis=1)))
    body = (p - origin) / unit
    body[~seen] = 0
    h = hand.reshape(30, 2, 21, 3).astype(np.float64)
    hv = np.count_nonzero(h, axis=(2, 3)) >= 30
    dist = np.full((30, 2, 5, 6), FAR)
    for i in range(30):
        eye = body[i, 1:3].mean(0) if seen[i, 1:3].all() else None
        mouth = body[i, 11:13].mean(0) if seen[i, 11:13].all() else None
        ears = [body[i, k] for k in (3, 4) if seen[i, k]]
        nose = body[i, 0] if seen[i, 0] else None
        for side in range(2):
            if not hv[i, side]:
                continue
            q = h[i, side, :, :2] * pixel
            if float(np.linalg.norm(q[9] - q[0])) <= 1e-6:
                continue
            tips = (q[TIPS] - origin) / unit
            for j, tip in enumerate(tips):
                ear = min(ears, key=lambda e: float(np.linalg.norm(tip - e))) if ears else None
                for k, target in enumerate((eye, nose, mouth, ear, CHEST, BELLY)):
                    if target is not None:
                        dist[i, side, j, k] = min(FAR, float(np.linalg.norm(tip - target)))
    return dist


def features_a6(hand, xy, seen, shape, has_shoulders=True):
    base = features_a5(hand, xy, seen, shape, has_shoulders)
    if base is None:
        return None
    dist = finger_distances(hand, xy, seen, shape)
    contact = np.maximum(0., 1. - dist / TOUCH)
    extra = np.concatenate([dist.reshape(30, 2, 30), contact.reshape(30, 2, 30)], axis=2).reshape(30, 120)
    out = np.concatenate([base, extra.astype(np.float32)], axis=1).astype(np.float32)
    assert out.shape == (30, SIZE)
    return out
