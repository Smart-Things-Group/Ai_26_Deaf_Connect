"""Phân đoạn theo chuyển động trong một khoảng thời gian cố định, không phụ thuộc FPS.

Segmenter gốc (Java) so hai ảnh liền nhau. Ngưỡng của nó được dùng trên Android với mẫu cách nhau
khoảng 150 ms, nên ở 20-30 FPS cùng một động tác cho số đo nhỏ hơn nhiều lần. Ở đây giữ nguyên hai
ngưỡng, nhưng đo trong các khoảng thời gian cố định: MOVE_MS để thấy chuyển động, STILL_MS để thấy tay yên.

Vẫn giữ các luật an toàn: chỉ hoàn tất khi thấy tay nghỉ; mất tay, mất ảnh và quá hạn chỉ hủy vùng.
"""
import math
from dataclasses import dataclass

import numpy as np

from .hand_policy import REST_Y
from .landmarks import HAND_SLICES, hand_present
from .segmenter import CYCLE_QUIET_MS, LOSS_MS, MAX_MS, MIN_REGION_MS, MOVING, QUIET, REST_MS, Segmenter

# Chọn trên S01-S03 (train) chỉ theo mốc đã duyệt, không dùng kết quả model: tests/replay_segmentation.py --select
MOVE_MS, STILL_MS = 100, 50
OBSERVED_LOSS_MS = 150  # có ảnh không thấy tay ở giữa: giống giới hạn nội suy của model
SPARSE_GAP_MS = 250     # hai ảnh liền nhau đều thấy tay nhưng đến thưa

INSUFFICIENT, STILL, DRIFT, MOVING_STATE = "insufficient", "still", "drift", "moving"


def _rms(pairs):
    """RMS trên mọi tọa độ của các tay so được, như motion() gốc; NaN nếu không có tay nào."""
    parts = [(a - b)[(a != 0) | (b != 0)] for a, b in pairs]
    if not parts:
        return math.nan
    d = np.concatenate(parts).astype(np.float64)
    return float(math.sqrt(np.dot(d, d) / d.size)) if d.size else math.nan


def displacement(a, b):
    """Độ lệch giữa hai tư thế, chỉ tính các tay có ở cả hai."""
    return _rms([(a[hand], b[hand]) for hand in HAND_SLICES if hand_present(a[hand]) and hand_present(b[hand])])


class MotionWindow:
    """Lịch sử ngắn của từng tay. update() trả về (số đo, trạng thái bằng chứng)."""

    def __init__(self, move_ms=MOVE_MS, still_ms=STILL_MS):
        # Tốc độ tối đa được coi là yên (QUIET/still_ms) không được vượt tốc độ tối thiểu
        # của chuyển động (MOVING/move_ms), nếu không một động tác chậm sẽ vừa động vừa yên.
        if not move_ms <= 2 * still_ms <= 2 * move_ms:  # MOVING = 2 * QUIET
            raise ValueError("still_ms must be from move_ms / 2 to move_ms")
        self.move_ms, self.still_ms = move_ms, still_ms
        self.reset()

    def reset(self):
        self._history = ([], [])     # mỗi tay: [(at, 63 giá trị)]
        self._missed = [False, False]  # đã có ảnh không thấy tay kể từ mẫu cuối

    def update(self, at, values):
        move_from, still_from = at - self.move_ms, at - self.still_ms
        pairs, spread, unknown_move, unknown_still = [], [], False, False
        for index, hand in enumerate(HAND_SLICES):
            history, current = self._history[index], values[hand]
            limit = OBSERVED_LOSS_MS if self._missed[index] else SPARSE_GAP_MS
            if not hand_present(current):
                self._missed[index] = True
                if history and at - history[-1][0] > OBSERVED_LOSS_MS:
                    history.clear()  # mất tay đủ lâu: không nối chuyển động qua khoảng này
                if history:
                    unknown_move = unknown_still = True
                continue
            if history and at - history[-1][0] > limit:
                history.clear()
            self._missed[index] = False
            history.append((at, current))
            while len(history) > 2 and history[1][0] <= move_from:
                history.pop(0)
            if history[0][0] <= move_from:
                pairs.append((current, self._at(history, move_from)))
            else:
                unknown_move = True  # tay vừa xuất hiện, chưa đủ lịch sử
            if history[0][0] <= still_from:
                # Đứng yên nghĩa là yên trong cả khoảng, không chỉ ở hai đầu.
                poses = [self._at(history, still_from)] + [pose for when, pose in history if still_from < when < at]
                spread += [_rms([(current, pose)]) for pose in poses]
            else:
                unknown_still = True
        value = _rms(pairs)
        if spread and not unknown_still and max(spread) <= QUIET:
            return value, STILL  # xét trước: sau khi dừng, value còn tính cả lúc tay chưa dừng
        if math.isfinite(value) and value >= MOVING:
            return value, MOVING_STATE
        if unknown_move or unknown_still or not spread:
            return value, INSUFFICIENT
        return value, DRIFT

    @staticmethod
    def _at(history, target):
        """Tư thế tại đúng mốc target, nội suy giữa hai mẫu thật ở hai bên."""
        n = next(i for i in range(1, len(history)) if history[i][0] >= target)
        (t0, a), (t1, b) = history[n - 1], history[n]
        weight = (target - t0) / (t1 - t0)
        return (1 - weight) * a + weight * b


def is_signing(signing_ms):
    """Đoạn có đủ bằng chứng đang ký: tay giơ cao và chuyển động ít nhất bằng một vùng ký ngắn nhất.

    Dùng lại MIN_REGION_MS và REST_Y đã có, không dùng kết quả hay xác suất của model. Nhờ vậy hạ tay
    sau khi ký và cử động ngắn không bị coi là một ký hiệu bị bỏ lỡ.
    """
    return signing_ms >= MIN_REGION_MS


@dataclass(frozen=True)
class Rejection:
    segment_id: int
    reason: str
    start_ms: int
    end_ms: int
    signing_ms: int

    @property
    def signing(self):
        return is_signing(self.signing_ms)


class HorizonSegmenter(Segmenter):
    """Cùng giao diện và các giới hạn thời gian với Segmenter, nhưng tự tính bằng chứng chuyển động."""

    def __init__(self, move_ms=MOVE_MS, still_ms=STILL_MS):
        self.window = MotionWindow(move_ms, still_ms)
        self.started = 0  # số đoạn đã bắt đầu, cũng là mã của đoạn đang theo dõi
        self.rejections = []
        self.signing_ms = 0
        self.motion, self.state = math.nan, INSUFFICIENT
        super().__init__()

    def clear(self):
        super().clear()
        self._anchor = self._first = None  # tư thế ngay trước và ở mẫu đầu của chuỗi chuyển động
        self._moving = 0
        self._still = None  # (mốc tay bắt đầu yên, mẫu yên đầu, mẫu yên cuối, số mẫu yên)
        self._last_pose = None

    def reject(self, reason):
        if self._active:
            self.rejections.append(Rejection(self.started, reason, self._active[0].at, self._active[-1].at,
                                             self.signing_ms))
        super().reject(reason)

    def _complete(self, boundary, ready, evidence):
        segment_id, signing_ms = self.started, self.signing_ms
        region = super()._complete(boundary, ready, evidence)
        if region:
            region.segment_id, region.signing_ms = segment_id, signing_ms
        return region

    @property
    def active_span(self):
        return self._active[0].at, self._active[-1].at

    def restart(self):
        """Luồng ảnh bị đứt: không so tư thế trước và sau khoảng đứt."""
        self.window.reset()

    def observe(self, s):
        if s.at <= self.last_at:
            self.reason = "duplicate_or_old_sample"
            return None
        self.last_at = s.at
        self.motion, self.state = self.window.update(s.at, s.values)
        region = self._observe_active(s) if self._active else self._observe_waiting(s)
        if s.visible and self.state != MOVING_STATE:
            self._last_pose = s.values
        return region

    def _moved(self, s):
        """Có bằng chứng chuyển động thật: rời tư thế cũ VÀ còn đi tiếp sau mẫu đầu tiên.

        Một ảnh bị lệch rồi trở lại không rời tư thế cũ; tay nhảy một lần rồi yên thì không đi tiếp.
        """
        if not s.visible or self.state != MOVING_STATE:
            self._moving, self._anchor, self._first = 0, None, None
            return False
        if self._moving == 0:
            self._anchor, self._first, self._first_at = self._last_pose, s.values, s.at
        self._moving += 1
        if self._moving < 2 or self._anchor is None:
            return False
        return (displacement(self._anchor, s.values) >= MOVING
                and displacement(self._first, s.values) >= QUIET)

    def _observe_waiting(self, s):
        if self.needs_rest:
            if s.visible and self.state == STILL:
                self.needs_rest = False
            return None
        self._lead.append(s)
        # Bằng chứng ở mẫu chuyển động đầu tiên bắt đầu từ trước đó một khoảng move_ms.
        moved = self._moved(s)
        start = (self._first_at if self._moving else s.at) - self.window.move_ms
        while len(self._lead) > 1 and self._lead[1].at <= start:
            self._lead.pop(0)
        if moved:
            self._active, self._lead = self._lead, []
            self._begin("motion_onset")
        return None

    def _begin(self, reason):
        self._loss_at, self._still = -1, None
        self._moving, self._anchor, self._first = 0, None, None
        self.started += 1
        self.signing_ms = 0
        self.reason = reason

    def _observe_active(self, s):
        if s.visible and self.state in (MOVING_STATE, DRIFT):
            raised = min(float(s.values[hand.start + 1]) for hand in HAND_SLICES if hand_present(s.values[hand])) < REST_Y
            if raised:
                # Giới hạn mỗi bước để một khoảng thiếu ảnh không được tính là đang ký.
                self.signing_ms += min(s.at - self._active[-1].at, OBSERVED_LOSS_MS)
        self._active.append(s)
        if s.at - self._active[0].at > MAX_MS:
            self.reject("reject_incomplete_deadline")
            return None
        if not s.visible:
            self._still = None
            self._moved(s)
            if self._loss_at < 0:
                self._loss_at = s.at
            if s.at - self._loss_at >= LOSS_MS:
                self.reject("reject_hand_lost_unclear")
            return None
        self._loss_at = -1
        moved = self._moved(s)
        if self.state == STILL:
            return self._observe_still(s)
        if self._still is None:
            self.reason = "in_motion" if self.state != INSUFFICIENT else "insufficient_motion_evidence"
            return None
        since, first, last, count = self._still
        rested = count >= 2 and last - first >= CYCLE_QUIET_MS
        if moved and rested:
            following = [v for v in self._active if v.at >= last]
            region = self._complete(since, s.at, "fixed_horizon_visible_motion_cycle_v1")
            self.clear()
            self._active = following
            self._begin("completed_motion_cycle_next_active")
            return region
        if self.state == INSUFFICIENT and s.at - last <= OBSERVED_LOSS_MS:
            return None  # chưa rõ: không cộng thêm thời gian nghỉ, nhưng cũng chưa xóa
        if rested and (self.state == MOVING_STATE or s.at - last <= self.window.move_ms):
            self.reason = "checking_renewed_motion"  # tăng tốc phải đi qua mức lưng chừng
            return None
        self._still = None
        self.reason = "in_motion"
        return None

    def _observe_still(self, s):
        if self._still is None or self.reason == "checking_renewed_motion":
            # Mẫu yên đầu tiên cho biết tay đã yên từ still_ms trước, nên vùng ký kết thúc ở đó.
            # Thời gian nghỉ thì chỉ tính từ mẫu này, như Segmenter gốc, để không nới luật 120/250 ms.
            self._still = (max(self._active[0].at, s.at - self.window.still_ms), s.at, s.at, 0)
        since, first, _, count = self._still
        self._still = (since, first, s.at, count + 1)
        self.reason = "checking_visible_rest"
        if s.at - first < REST_MS or count + 1 < 2:
            return None
        return self._complete(since, s.at, "fixed_horizon_visible_motion_rest_v1")
