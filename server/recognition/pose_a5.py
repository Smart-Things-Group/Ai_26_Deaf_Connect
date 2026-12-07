"""Đặc trưng A5 "4 tham số ký hiệu" cho model k12_a5 (hình dạng tay, vị trí, hướng lòng bàn tay, chuyển động).

Port từng phép tính của docs/evidence/v12_pose_train_2026_12_05/pose_features.py (sample_pose, mirror_pose,
features_a5 với IDS_A4/SWAP_A4), là bản đã train và đánh giá ở docs/evidence/v12_round5_2026_12_07.
tests/test_pose_a5.py so từng giá trị với bản gốc; không sửa riêng một bên.
"""
import numpy as np

# Pose 13 điểm: mũi, mắt T/P, tai T/P, vai T/P, khuỷu T/P, cổ tay Pose T/P, miệng T/P (vai ở vị trí 5, 6).
IDS = np.array([0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16, 9, 10])
SWAP = np.array([0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11])
CHEST, BELLY = np.array([0., .45]), np.array([0., 1.10])  # đơn vị bề rộng vai, gốc giữa hai vai
PALM = [0, 5, 9, 13, 17]
FINGERS = [(2, 3, 4), (5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]
SIZE = 197
# Khung train 9:16 (cao, rộng): đổi toạ độ chuẩn hoá sang điểm ảnh.
TRAIN_SHAPE = (640, 360)
MIN_VISIBILITY = .5


def sample_pose(t, p, target, ids=IDS):
    """Pose (n, 33, 5) tại thời điểm t (giây) -> (30, 13, 2) tại target; vai được nội suy ở mọi mốc.

    Cùng luật với bản vòng lặp lúc train: trùng mốc (|Δt| < 1e-5, ưu tiên điểm trước) thì lấy đúng giá trị; điểm khác
    vai được nội suy khi hai điểm thấy kề nhau cách <= 150 ms; vai nội suy (np.interp) ở mọi mốc.
    """
    p = p[:, ids]
    n = len(ids)
    target = np.asarray(target, np.float64)
    xy = np.zeros((len(target), n, 2), np.float32)
    seen = np.zeros((len(target), n), bool)
    valid = p[:, :, 3] >= MIN_VISIBILITY
    inside = (t >= min(target) - 1e-4) & (t <= max(target) + 1e-4)
    for point in range(n):
        indices = np.flatnonzero(valid[:, point] & inside)
        if not len(indices):
            continue
        times = t[indices]
        values = p[indices, point, :2]
        k = np.searchsorted(times, target)
        before = np.clip(k - 1, 0, len(times) - 1)
        after = np.clip(k, 0, len(times) - 1)
        hit_before = (k >= 1) & (np.abs(times[before] - target) < 1e-5)
        hit_after = ~hit_before & (k < len(times)) & (np.abs(times[after] - target) < 1e-5)
        hit = hit_before | hit_after
        source = np.where(hit_before, before, after)
        xy[hit, point] = values[source[hit]]
        seen[hit, point] = True
        if point not in (5, 6):
            inner = ~hit & (k > 0) & (k < len(times))
            gap = times[after] - times[before]
            between = inner & (gap <= .150 + 1e-6)
            if between.any():
                w = ((target - times[before]) / np.where(between, gap, 1.0))[between, None]
                xy[between, point] = (1 - w) * values[before[between]] + w * values[after[between]]
                seen[between, point] = True
    both = valid[:, 5] & valid[:, 6] & inside
    if both.any():
        for h in (5, 6):
            for d in (0, 1):
                xy[:, h, d] = np.interp(target, t[both], p[both, h, d])
        seen[:, 5:7] = True
    return xy, seen, bool(both.any())


def mirror_pose(xy, seen, swap=SWAP):
    """Đi cùng hand_policy.mirror: đổi bên trái/phải và x thành 1 - x."""
    a = xy[:, swap].copy()
    v = seen[:, swap].copy()
    a[:, :, 0] = 1 - a[:, :, 0]
    mask = v.copy()
    mask[:, 5:7] = True
    a[~mask] = 0
    return a, v


def _units(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.where(n > 1e-9, v / np.where(n > 1e-9, n, 1.0), 0.0)


def features(hand, xy, seen, shape=TRAIN_SHAPE, has_shoulders=True):
    """97 số mỗi tay (hình dạng 60, gập 5, hướng 6, vị trí 24, chuyển động 2) × 2 + 3 cờ = 197; None nếu không thấy vai."""
    if not has_shoulders:
        return None
    height, width = shape
    pixel = np.array([width, height])
    p = xy * pixel
    mid = (p[:, 5] + p[:, 6]) / 2
    origin = np.median(mid, axis=0)
    unit = float(np.median(np.linalg.norm(p[:, 5] - p[:, 6], axis=1)))
    if not np.isfinite(unit) or unit <= 1e-6:
        return None
    h = hand.reshape(30, 2, 21, 3).astype(np.float64)
    hv = np.count_nonzero(h, axis=(2, 3)) >= 30
    px = h * np.array([width, height, width])  # điểm ảnh; z theo cùng thang x
    body = (p - origin) / unit
    body[~seen] = 0
    # Mốc trên mặt theo từng mẫu; không thấy thì không ghi (giữ 0).
    eye, eye_ok = body[:, 1:3].mean(1), seen[:, 1:3].all(1)
    mouth, mouth_ok = body[:, 11:13].mean(1), seen[:, 11:13].all(1)
    nose, nose_ok = body[:, 0], seen[:, 0]
    out = np.zeros((30, 2, 97), np.float64)
    for side in range(2):
        q = px[:, side]
        size = np.linalg.norm(q[:, 9, :2] - q[:, 0, :2], axis=1)
        ok = hv[:, side] & (size > 1e-6)
        if not ok.any():
            continue
        q, f = q[ok], np.zeros((int(ok.sum()), 97))
        f[:, :60] = ((q[:, 1:] - q[:, :1]) / size[ok, None, None]).reshape(-1, 60)
        for k, (a, b, c) in enumerate(FINGERS):
            u, w = q[:, b] - q[:, a], q[:, c] - q[:, b]
            d = np.linalg.norm(u, axis=1) * np.linalg.norm(w, axis=1)
            cos = np.einsum("ij,ij->i", u, w) / np.where(d > 1e-12, d, 1.0)
            f[:, 60 + k] = np.where(d > 1e-12, np.arccos(np.clip(cos, -1, 1)) / np.pi, 0.0)
        f[:, 65:68] = _units(np.cross(q[:, 5] - q[:, 0], q[:, 17] - q[:, 0]))
        f[:, 68:71] = _units(q[:, 8] - q[:, 5])
        local = (q[:, :, :2] - origin) / unit
        palm, tip = local[:, PALM].mean(1), local[:, 8]
        rows = np.flatnonzero(ok)
        for j, point in enumerate((palm, tip)):
            # Tai gần nhất trong các tai thấy được; bằng nhau thì lấy tai đứng trước (3), như min() của bản gốc.
            d3 = np.where(seen[rows, 3], np.linalg.norm(point - body[rows, 3], axis=1), np.inf)
            d4 = np.where(seen[rows, 4], np.linalg.norm(point - body[rows, 4], axis=1), np.inf)
            ear = np.where((d4 < d3)[:, None], body[rows, 4], body[rows, 3])
            ear_ok = seen[rows, 3] | seen[rows, 4]
            marks = ((eye[rows], eye_ok[rows]), (nose[rows], nose_ok[rows]), (mouth[rows], mouth_ok[rows]),
                     (ear, ear_ok), (np.broadcast_to(CHEST, point.shape), None), (np.broadcast_to(BELLY, point.shape), None))
            for k, (mark, present) in enumerate(marks):
                column = slice(71 + j * 12 + k * 2, 73 + j * 12 + k * 2)
                f[:, column] = point - mark if present is None else np.where(present[:, None], point - mark, 0.0)
        # Chuyển động: chỉ khi mẫu liền trước cũng dùng được.
        moving = np.zeros(len(rows), bool)
        moving[1:] = rows[1:] == rows[:-1] + 1
        f[moving, 95:97] = palm[1:][moving[1:]] - palm[:-1][moving[1:]]
        out[rows, side] = f
    flags = np.column_stack([hv, seen[:, 5] & seen[:, 6]])
    return np.concatenate([out.reshape(30, 194), flags], 1).astype(np.float32)


def window_features(hands, times, poses, flipped):
    """Một cửa sổ của bộ quét -> (30, 197) hoặc None.

    hands: (30, 126) đã qua canonical(); times: giây của các mẫu trong cửa sổ; poses: (n, 33, 5) ở khung train
    (x đã đổi như to_training_view); flipped: canonical() đã lật hai tay thì Pose cũng phải lật.
    """
    times = np.asarray(times, np.float64)
    target = np.linspace(times[0], times[-1], 30)
    xy, seen, ok = sample_pose(times, np.asarray(poses, np.float32), target)
    if flipped:
        xy, seen = mirror_pose(xy, seen)
    return features(hands, xy, seen, TRAIN_SHAPE, ok)
