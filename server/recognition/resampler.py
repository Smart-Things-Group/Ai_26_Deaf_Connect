"""Bản port nguyên trạng của SignRegionResampler.java: vùng ký -> 30 mẫu x 126 giá trị."""
import math

import numpy as np

from .landmarks import HAND_SLICES, hand_present

STEPS = 30
ADJACENT_GAP_MS = 250   # hai mẫu liền kề đều thấy tay
OBSERVED_LOSS_GAP_MS = 150  # có mẫu mất tay xen giữa


def resample(samples):
    """Trả về (timestamps[30], tensor float32[30,126]). Không lặp mẫu, không nối khoảng mất tay dài."""
    if len(samples) < 2:
        raise ValueError("need at least two samples")
    start, end = samples[0].at, samples[-1].at
    if end - start < 29:
        raise ValueError("sign region too short")
    # Math.round của Java là floor(x + 0.5); round() của Python làm tròn về số chẵn.
    targets = [start + math.floor((end - start) * j / 29.0 + 0.5) for j in range(STEPS)]
    if len(samples) >= STEPS:
        return _nearest_distinct(samples, targets)
    return _interpolate(samples, targets)


def _nearest_distinct(samples, targets):
    chosen, previous = [], -1
    for j, target in enumerate(targets):
        last_allowed = len(samples) - (STEPS - j)
        previous = min(range(previous + 1, last_allowed + 1), key=lambda k: abs(samples[k].at - target))
        chosen.append(samples[previous])
    return np.array([s.at for s in chosen], np.int64), np.stack([s.values for s in chosen]).astype(np.float32)


def _interpolate(samples, targets):
    out = np.zeros((STEPS, 126), np.float32)
    for hand in HAND_SLICES:
        tracked = [k for k, s in enumerate(samples) if hand_present(s.values[hand])]
        for j, target in enumerate(targets):
            left = next((k for k in reversed(tracked) if samples[k].at <= target), None)
            right = next((k for k in tracked if samples[k].at >= target), None)
            if left is None or right is None:
                continue
            a, b = samples[left], samples[right]
            if left == right:
                out[j, hand] = a.values[hand]
            elif b.at - a.at <= (ADJACENT_GAP_MS if right == left + 1 else OBSERVED_LOSS_GAP_MS):
                factor = np.float32(target - a.at) / np.float32(b.at - a.at)
                out[j, hand] = (np.float32(1) - factor) * a.values[hand] + factor * b.values[hand]
    return np.array(targets, np.int64), out
