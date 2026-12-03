"""Port của hàm sample() trong DeafConnect/AI_edge/vsl/k12_candidate.py (dữ liệu train K12).

Khác SIGN candidate: từ 30 ảnh trở lên thì bám vào ảnh thật gần mốc nhất (có thể lặp ảnh),
và mọi khoảng trống chỉ được nội suy khi <= 150 ms, kể cả giữa hai ảnh liền kề.
"""
import numpy as np

from .landmarks import HAND_SLICES, hand_present

MAX_GAP_S = 0.150


def resample(samples):
    """Trả về (chỉ số hàng[30], tensor float32[30,126]).

    K12 đếm số hàng có tay chứ không đếm timestamp khác nhau, nên mỗi hàng có chỉ số riêng.
    """
    if len(samples) < 2:
        raise ValueError("need at least two samples")
    t = np.array([s.at for s in samples]) / 1000.0
    target = np.linspace(t[0], t[-1], 30)
    if len(samples) >= 30:
        target = t[np.abs(t[None] - target[:, None]).argmin(1)]
    x = np.zeros((30, 126), np.float32)
    for hand in HAND_SLICES:
        tracked = [s.values[hand] for s in samples if hand_present(s.values[hand])]
        ht = t[[hand_present(s.values[hand]) for s in samples]]
        for i, v in enumerate(target):
            r = int(np.searchsorted(ht, v))
            hit = next((j for j in (r - 1, r) if 0 <= j < len(ht) and abs(ht[j] - v) < 1e-5), None)
            if hit is not None:
                x[i, hand] = tracked[hit]
            elif 0 < r < len(ht) and ht[r] - ht[r - 1] <= MAX_GAP_S + 1e-6:
                a = (v - ht[r - 1]) / (ht[r] - ht[r - 1])
                x[i, hand] = (1 - a) * tracked[r - 1] + a * tracked[r]
    return np.arange(30), x
