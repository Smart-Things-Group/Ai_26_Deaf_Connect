"""Đoán khung xương tay lúc bị che (chỉ --live-signing). Số đo: experiments/backlight_spike/README.md.

Pose vẫn ước lượng cổ tay khi bàn tay bị che, nên: dáng bàn tay nội suy giữa lần thấy trước và sau, vị trí đi theo cổ tay Pose.
Chỉ đoán khi có tay ở trước chỗ mất; không bao giờ tạo ra bàn tay chưa từng thấy trong cửa sổ.
"""
import numpy as np

from .landmarks import HAND_SLICES

MAX_GAP_S = .80    # khoảng mất dài nhất được đoán khi tay đã hiện lại
MAX_TAIL_S = .30   # tay chưa hiện lại: chỉ đoán tiếp chừng này
SHOW_S = .40       # màn hình: vẽ tay đang bị che tối đa chừng này
LOW, HIGH = .3, .7  # độ tin cổ tay Pose: dưới LOW thì nối thẳng, trên HIGH thì theo Pose


def _trust(pose, side):
    return 0. if pose is None else float(np.clip((pose[15 + side, 3] - LOW) / (HIGH - LOW), 0, 1))


def place(sample, side, before, after, w):
    """63 số của một mẫu bị che; before/after: mẫu (t, tay, thấy, Pose) có tay; w: 0 = giống before, 1 = giống after."""
    hand = HAND_SLICES[side]
    a, b = before[1][hand].reshape(21, 3), after[1][hand].reshape(21, 3)
    line = (1 - w) * a[0] + w * b[0]
    shape = (1 - w) * (a - a[0]) + w * (b - b[0])
    trust = min(_trust(s[3], side) for s in (sample, before, after))
    if trust > 0:
        wrist = lambda s: s[3][15 + side, :2]
        moved = wrist(sample) + (1 - w) * (a[0, :2] - wrist(before)) + w * (b[0, :2] - wrist(after))
        line = np.r_[trust * moved + (1 - trust) * line[:2], line[2]]
    return (shape + line).ravel()


def fill(window, max_gap_s=MAX_GAP_S, max_tail_s=MAX_TAIL_S):
    """Cửa sổ [(t, 126 số, (thấy Left, thấy Right), Pose)] -> bản mới có thêm mẫu tay được đoán; mẫu thấy thật giữ nguyên."""
    out = [(s[0], s[1], list(s[2]), s[3]) for s in window]
    changed = set()
    for side, hand in enumerate(HAND_SLICES):
        ok = [i for i, s in enumerate(window) if s[2][side]]
        for n, i in enumerate(ok):
            last = n + 1 == len(ok)
            j = len(window) if last else ok[n + 1]
            if j == i + 1 or not last and window[j][0] - window[i][0] > max_gap_s + 1e-6:
                continue
            for k in range(i + 1, j):
                if last and window[k][0] - window[i][0] > max_tail_s + 1e-6:
                    break
                w = 0. if last else (window[k][0] - window[i][0]) / (window[j][0] - window[i][0])
                if k not in changed:
                    changed.add(k)
                    out[k] = (out[k][0], out[k][1].copy(), out[k][2], out[k][3])
                out[k][1][hand] = place(window[k], side, window[i], window[i if last else j], w)
                out[k][2][side] = True
    return [(t, x, tuple(seen), pose) for t, x, seen, pose in out]
