"""Tính một lần cho mọi cửa sổ của một bước quét A6 (tối đa 6), thay vì gọi lần lượt từng cửa sổ.

Chỉ để nhanh hơn: từng phép tính giữ đúng thứ tự của rolling_decoder.resample, pose_a5.sample_pose, pose_a5.features và
pose_a6.finger_distances. Các hàm đó vẫn là bản gốc; tests/test_batch_windows.py so từng giá trị, phải bằng tuyệt đối.
"""
import numpy as np

from . import pose_a5
from .landmarks import HAND_SLICES
from .pose_a5 import BELLY, CHEST, FINGERS, IDS, MIN_VISIBILITY, PALM, TRAIN_SHAPE, _units
from .pose_a6 import FAR, TIPS, TOUCH

EPS, NEXT_SAMPLE_GAP_S = 1e-6, .25   # như rolling_decoder
# Số lẻ float64 nhân mảng float32: numpy 1 (Jetson) ra float32, numpy 2 (laptop) ra float64. Bản gốc theo numpy của máy.
WEIGHT = (np.float64(1) * np.zeros(1, np.float32)).dtype


def resample(samples, lost_hand_gap_s):
    x = np.zeros((30, 126), np.float32)
    target = np.linspace(samples[0][0], samples[-1][0], 30)
    for side, hand in enumerate(HAND_SLICES):
        ok = np.array([i for i, sample in enumerate(samples) if sample[2][side]], int)
        if not len(ok):
            continue
        times = np.array([samples[i][0] for i in ok])
        values = np.array([samples[i][1][hand] for i in ok], np.float32)
        k = np.searchsorted(times, target - 1e-9)
        after, before = np.minimum(k, len(ok) - 1), np.maximum(k - 1, 0)
        hit = (k < len(ok)) & (np.abs(times[after] - target) < EPS)
        gap = times[after] - times[before]
        limit = np.where(ok[after] == ok[before] + 1, NEXT_SAMPLE_GAP_S, lost_hand_gap_s)
        between = ~hit & (k > 0) & (k < len(ok)) & (gap <= limit + EPS)
        rows = x[:, hand]
        rows[hit] = values[after[hit]]
        w = (target[between] - times[before[between]]) / gap[between]
        rows[between] = ((1 - w).astype(WEIGHT)[:, None] * values[before[between]]
                         + w.astype(WEIGHT)[:, None] * values[after[between]])
        x[:, hand] = rows
    return x


def sample_pose(t, p, target):
    """Như pose_a5.sample_pose; các điểm thấy ở cùng những mẫu được tính chung."""
    p = p[:, IDS]
    xy, seen = np.zeros((len(target), len(IDS), 2), np.float32), np.zeros((len(target), len(IDS)), bool)
    valid = p[:, :, 3] >= MIN_VISIBILITY
    inside = (t >= min(target) - 1e-4) & (t <= max(target) + 1e-4)
    groups = {}
    for point in range(len(IDS)):
        groups.setdefault((valid[:, point].tobytes(), point in (5, 6)), []).append(point)
    for (_, shoulder), points in groups.items():
        indices = np.flatnonzero(valid[:, points[0]] & inside)
        if not len(indices):
            continue
        times, values = t[indices], p[indices][:, points, :2]
        k = np.searchsorted(times, target)
        before, after = np.clip(k - 1, 0, len(times) - 1), np.clip(k, 0, len(times) - 1)
        hit_before = (k >= 1) & (np.abs(times[before] - target) < 1e-5)
        hit_after = ~hit_before & (k < len(times)) & (np.abs(times[after] - target) < 1e-5)
        hit = hit_before | hit_after
        part, shown = np.zeros((len(target), len(points), 2), np.float32), hit.copy()
        part[hit] = values[np.where(hit_before, before, after)[hit]]
        if not shoulder:
            gap = times[after] - times[before]
            between = ~hit & (k > 0) & (k < len(times)) & (gap <= .150 + 1e-6)
            if between.any():
                w = ((target - times[before]) / np.where(between, gap, 1.0))[between, None, None]
                part[between] = (1 - w) * values[before[between]] + w * values[after[between]]
                shown |= between
        xy[:, points], seen[:, points] = part, shown[:, None]
    both = valid[:, 5] & valid[:, 6] & inside
    if both.any():
        for h in (5, 6):
            for d in (0, 1):
                xy[:, h, d] = np.interp(target, t[both], p[both, h, d])
        seen[:, 5:7] = True
    return xy, seen, bool(both.any())


def features(hands, xy, seen):
    """hands (n, 30, 126), xy (n, 30, 13, 2), seen (n, 30, 13) -> [(30, 317) hoặc None]."""
    n, (height, width) = len(hands), TRAIN_SHAPE
    pixel = np.array([width, height])
    p = xy * pixel
    origin = np.median((p[:, :, 5] + p[:, :, 6]) / 2, axis=1)                      # (n, 2)
    unit = np.median(np.linalg.norm(p[:, :, 5] - p[:, :, 6], axis=2), axis=1)      # (n,)
    usable = np.isfinite(unit) & (unit > 1e-6)
    unit = np.where(usable, unit, 1.)
    # Gộp mọi mẫu của mọi cửa sổ thành một mảng dòng; origin, unit lặp theo dòng.
    origin, unit = np.repeat(origin, 30, axis=0), np.repeat(unit, 30)
    p, seen = p.reshape(-1, 13, 2), seen.reshape(-1, 13)
    body = (p - origin[:, None]) / unit[:, None, None]
    body[~seen] = 0
    h = hands.reshape(-1, 2, 21, 3).astype(np.float64)
    hv = np.count_nonzero(h, axis=(2, 3)) >= 30
    eye, eye_ok = body[:, 1:3].mean(1), seen[:, 1:3].all(1)
    mouth, mouth_ok = body[:, 11:13].mean(1), seen[:, 11:13].all(1)
    nose, nose_ok = body[:, 0], seen[:, 0]
    total = len(h)
    out, dist = np.zeros((total, 2, 97), np.float64), np.full((total, 2, 5, 6), FAR)

    px = h * np.array([width, height, width])
    size = np.linalg.norm(px[:, :, 9, :2] - px[:, :, 0, :2], axis=2)
    ok = hv & (size > 1e-6)
    rows, side = np.nonzero(ok)            # mỗi dòng: một bàn tay dùng được
    if len(rows):
        q, o, s = px[rows, side], origin[rows], unit[rows]
        f = np.zeros((len(rows), 97))
        f[:, :60] = ((q[:, 1:] - q[:, :1]) / size[rows, side][:, None, None]).reshape(-1, 60)
        a, b, c = np.array(FINGERS).T
        u, w = q[:, b] - q[:, a], q[:, c] - q[:, b]                                 # (m, 5, 3)
        d = np.linalg.norm(u, axis=2) * np.linalg.norm(w, axis=2)
        cos = np.einsum("ijk,ijk->ij", u, w) / np.where(d > 1e-12, d, 1.0)
        f[:, 60:65] = np.where(d > 1e-12, np.arccos(np.clip(cos, -1, 1)) / np.pi, 0.0)
        f[:, 65:68] = _units(np.cross(q[:, 5] - q[:, 0], q[:, 17] - q[:, 0]))
        f[:, 68:71] = _units(q[:, 8] - q[:, 5])
        local = (q[:, :, :2] - o[:, None]) / s[:, None, None]
        palm = local[:, PALM].mean(1)
        ears, ear_seen = body[rows][:, 3:5], seen[rows][:, 3:5]
        ear_ok = ear_seen.any(1)
        for j, point in enumerate((palm, local[:, 8])):
            e = np.where(ear_seen, np.linalg.norm(point[:, None] - ears, axis=2), np.inf)
            ear = np.where((e[:, 1] < e[:, 0])[:, None], ears[:, 1], ears[:, 0])
            marks = ((eye[rows], eye_ok[rows]), (nose[rows], nose_ok[rows]), (mouth[rows], mouth_ok[rows]),
                     (ear, ear_ok), (CHEST, None), (BELLY, None))
            for k, (mark, present) in enumerate(marks):
                column = slice(71 + j * 12 + k * 2, 73 + j * 12 + k * 2)
                f[:, column] = point - mark if present is None else np.where(present[:, None], point - mark, 0.0)
        out[rows, side] = f
        # Chuyển động: chỉ khi mẫu liền trước (cùng cửa sổ, cùng tay) cũng dùng được.
        where = np.zeros((total, 2, 2))
        where[rows, side] = palm
        before = np.zeros_like(ok)
        before[1:] = ok[:-1]
        before[::30] = False
        r, z = np.nonzero(ok & before)
        out[r, z, 95:97] = where[r, z] - where[r - 1, z]

        tips = local[:, TIPS]                                                       # (m, 5, 2)

        def far(target):
            return np.sqrt(((tips - target) ** 2).sum(-1))
        d3 = np.where(ear_seen[:, 0, None], far(ears[:, None, 0]), np.inf)
        d4 = np.where(ear_seen[:, 1, None], far(ears[:, None, 1]), np.inf)
        touch = np.full((len(rows), 5, 6), FAR)
        for k, (value, present) in enumerate((
                (far(eye[rows][:, None]), eye_ok[rows]), (far(nose[rows][:, None]), nose_ok[rows]),
                (far(mouth[rows][:, None]), mouth_ok[rows]), (np.minimum(d3, d4), ear_ok),
                (far(CHEST), None), (far(BELLY), None))):
            value = np.minimum(FAR, value)
            touch[:, :, k] = value if present is None else np.where(present[:, None], value, FAR)
        dist[rows, side] = touch
    flags = np.column_stack([hv, seen[:, 5] & seen[:, 6]])
    contact = np.maximum(0., 1. - dist / TOUCH)
    extra = np.concatenate([dist.reshape(-1, 2, 30), contact.reshape(-1, 2, 30)], axis=2).reshape(-1, 120)
    result = np.concatenate([out.reshape(-1, 194), flags, extra], axis=1).astype(np.float32).reshape(n, 30, 317)
    return [row if good else None for row, good in zip(result, usable)]


def window_features(items):
    """items: [(tay (30, 126), thời điểm, Pose (n, 33, 5), đã lật gương)] -> [(30, 317) hoặc None], như pose_a6.window_features."""
    result, ready = [None] * len(items), []
    for i, (hands, times, poses, flipped) in enumerate(items):
        times = np.asarray(times, np.float64)
        xy, seen, ok = sample_pose(times, np.asarray(poses, np.float32), np.linspace(times[0], times[-1], 30))
        if ok:
            ready.append((i, hands) + (pose_a5.mirror_pose(xy, seen) if flipped else (xy, seen)))
    if ready:
        order, hands, xy, seen = zip(*ready)
        for i, row in zip(order, features(np.stack(hands), np.stack(xy), np.stack(seen))):
            result[i] = row
    return result
