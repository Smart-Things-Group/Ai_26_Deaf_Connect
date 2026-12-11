"""Đặc trưng A6 cho model k16_a6 = A5 (197 số, pose_a5.py) + 120 số về đầu ngón tay = 317.

Port của docs/evidence/round6_2026_12_10/features_a6.py (bản đã train và đánh giá ở vòng 6), viết lại dạng mảng
cho nhanh. Mỗi tay: 5 đầu ngón (điểm 4, 8, 12, 16, 20) × 6 mốc (giữa hai mắt, mũi, giữa miệng, tai gần nhất,
ngực, bụng): khoảng cách theo bề rộng vai, chặn ở 3,0 ("xa"), rồi mức chạm max(0, 1 - khoảng cách / 0,25).
Tay hoặc mốc không thấy: khoảng cách 3,0, mức chạm 0.
tests/test_pose_a6.py so từng giá trị với bản gốc; không sửa riêng một bên.
"""
import numpy as np

from . import pose_a5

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
    q = h[:, :, :, :2] * pixel                                   # (30, 2, 21, 2)
    size = np.sqrt(((q[:, :, 9] - q[:, :, 0]) ** 2).sum(-1))     # (30, 2)
    usable = hv & (size > 1e-6)
    tips = (q[:, :, TIPS] - origin) / unit                       # (30, 2, 5, 2)

    def dist(target):  # target (30, 2) -> (30, 2, 5)
        d = tips - target[:, None, None, :]
        return np.sqrt((d ** 2).sum(-1))

    eye_ok, mouth_ok, nose_ok = seen[:, 1:3].all(1), seen[:, 11:13].all(1), seen[:, 0]
    # Tai gần nhất với từng đầu ngón; bằng nhau thì lấy tai 3 (như min() của bản gốc).
    d3 = np.where(seen[:, 3, None, None], dist(body[:, 3]), np.inf)
    d4 = np.where(seen[:, 4, None, None], dist(body[:, 4]), np.inf)
    marks = [
        (dist(body[:, 1:3].mean(1)), eye_ok[:, None, None]),
        (dist(body[:, 0]), nose_ok[:, None, None]),
        (dist(body[:, 11:13].mean(1)), mouth_ok[:, None, None]),
        (np.minimum(d3, d4), (seen[:, 3] | seen[:, 4])[:, None, None]),
        (dist(np.broadcast_to(pose_a5.CHEST, (30, 2))), True),
        (dist(np.broadcast_to(pose_a5.BELLY, (30, 2))), True),
    ]
    out = np.full((30, 2, 5, 6), FAR)
    for k, (d, present) in enumerate(marks):
        out[:, :, :, k] = np.where(present & usable[:, :, None], np.minimum(FAR, d), FAR)
    return out


def features(hand, xy, seen, shape=pose_a5.TRAIN_SHAPE, has_shoulders=True):
    """(30, 317) hoặc None nếu không thấy vai (như pose_a5.features)."""
    base = pose_a5.features(hand, xy, seen, shape, has_shoulders)
    if base is None:
        return None
    dist = finger_distances(hand, xy, seen, shape)
    contact = np.maximum(0., 1. - dist / TOUCH)
    extra = np.concatenate([dist.reshape(30, 2, 30), contact.reshape(30, 2, 30)], axis=2).reshape(30, 120)
    return np.concatenate([base, extra.astype(np.float32)], axis=1).astype(np.float32)


def window_features(hands, times, poses, flipped):
    """Một cửa sổ của bộ quét -> (30, 317) hoặc None; cùng cách lấy Pose như pose_a5.window_features."""
    times = np.asarray(times, np.float64)
    target = np.linspace(times[0], times[-1], 30)
    xy, seen, ok = pose_a5.sample_pose(times, np.asarray(poses, np.float32), target)
    if flipped:
        xy, seen = pose_a5.mirror_pose(xy, seen)
    return features(hands, xy, seen, pose_a5.TRAIN_SHAPE, ok)
