"""Luật tay bắt buộc của K12 V9b, chạy trên tensor [30,126] trước model (không nằm trong ONNX).

Port của DeafConnect/AI_edge/vsl: k12_v4.mirror, k12_v5.canonical, k12_v6.two_handed.
Chỉ đổi tọa độ của đoạn ký đã lấy mẫu; ảnh camera và MediaPipe không bị lật.
"""
import numpy as np

from .landmarks import HAND_SLICES, MIN_NONZERO

REST_Y = .80      # cổ tay từ mức này trở xuống (y tăng dần xuống dưới) là tay buông nghỉ
MIN_GAP = .15
MIN_SAMPLES = 10  # mỗi tay phải thấy được ở ít nhất 10/30 mốc


def _valid(x):
    return np.stack([np.count_nonzero(x[:, hand], axis=1) >= MIN_NONZERO for hand in HAND_SLICES])


def _wrist_heights(x):
    """Trung vị y cổ tay (Left, Right), hoặc None nếu có tay thấy được quá ít."""
    valid = _valid(x)
    if valid.sum(1).min() < MIN_SAMPLES:
        return None
    return [float(np.median(x[seen, hand.start + 1])) for seen, hand in zip(valid, HAND_SLICES)]


def mirror(x):
    """Đổi chỗ hai tay và x thành 1 - x. Tay không thấy được vẫn giữ nguyên giá trị (thường là 0)."""
    y = np.zeros_like(x)
    for seen, source, target in zip(_valid(x), HAND_SLICES, reversed(HAND_SLICES)):
        points = x[:, source].reshape(len(x), 21, 3).copy()
        points[seen, :, 0] = 1 - points[seen, :, 0]
        y[:, target] = points.reshape(len(x), 63)
    return y


def canonical(x):
    """Chỉ lật khi tay Left giơ lên còn tay Right thấy được và đang buông nghỉ."""
    heights = _wrist_heights(x)
    if heights is not None:
        left, right = heights
        if right >= REST_Y and right - left >= MIN_GAP:
            return mirror(x)
    return x.copy()


def single_hand(x, wrists):
    """Chỉ có một tay và nó ở ô Left (tay phải ngoài khung hoặc bị gán nhầm): đưa về ô Right như lúc train.

    wrists: (n, 2, 3) x, y, độ tin cổ tay Pose (Left, Right) của các mẫu trong cửa sổ, cùng khung tọa độ với x.
    Trả (tensor, đã lật gương); None nếu cửa sổ không thuộc trường hợp này. Chỉ --live-signing dùng.
    """
    left, right = _valid(x)
    if left.sum() < 3 or right.sum() > 2:
        return None
    y = x.copy()
    y[:, HAND_SLICES[1]] = 0
    hand = np.median(x[left][:, HAND_SLICES[0]].reshape(-1, 21, 3)[:, 0, :2], axis=0)
    gaps = [np.median(np.linalg.norm(w[w[:, 2] >= .5][:, :2] - hand, axis=1)) if (w[:, 2] >= .5).any() else np.inf
            for w in np.asarray(wrists, np.float64).transpose(1, 0, 2)]
    if gaps[1] < .5 * gaps[0]:  # nằm ở cổ tay phải của Pose: MediaPipe gán nhầm bên, chỉ đổi ô
        y[:, HAND_SLICES[1]], y[:, HAND_SLICES[0]] = x[:, HAND_SLICES[0]], 0
        return y, False
    return mirror(y), True      # tay trái thật: lật gương thành người ký tay phải


def two_handed(x):
    heights = _wrist_heights(x)
    return heights is not None and all(y < REST_Y for y in heights)
