"""Bản port nguyên trạng của VslOnlineSignSegmenter.java (không chỉnh ngưỡng).

Vùng ký chỉ hoàn tất nhờ bằng chứng nghỉ/chu kỳ chuyển động nhìn thấy được.
Mất tay, mất ảnh và quá hạn chỉ hủy vùng, không bao giờ hoàn tất vùng.
"""
import math
from dataclasses import dataclass

import numpy as np

# Java so sánh float32 với float32; giữ đúng giá trị .014f/.007f, không phải double.
MOVING = float(np.float32(0.014))
QUIET = float(np.float32(0.007))
REST_MS, LOSS_MS, STALE_MS, MAX_MS = 250, 750, 500, 8000
LEAD_MS, HELD_POSE_MS, MIN_REGION_MS, CYCLE_QUIET_MS = 250, 150, 350, 120


@dataclass(eq=False)
class Sample:
    at: int
    values: np.ndarray
    visible: bool
    motion: float


@dataclass(eq=False)
class Region:
    samples: list
    boundary_at: int
    ready_at: int
    evidence: str
    segment_id: int = 0
    signing_ms: int = 0  # xem HorizonSegmenter


class Segmenter:
    def __init__(self):
        self.last_at = -1
        self.reason = "waiting_motion"
        self.clear()

    @property
    def is_active(self):
        return bool(self._active)

    def clear(self):
        self._active, self._lead = [], []
        self._onset = self._quiet_samples = self._renewed = 0
        self._quiet_at = self._quiet_last = self._loss_at = -1
        self.needs_rest = False

    def reject(self, reason):
        self.clear()
        self.needs_rest = True
        self.reason = reason

    def tick(self, now):
        if not self._active:
            return
        if self.last_at >= 0 and now - self.last_at > STALE_MS:
            self.reject("reject_camera_stale")
        elif self._loss_at >= 0 and now - self._loss_at >= LOSS_MS:
            self.reject("reject_hand_lost_unclear")

    def observe(self, s):
        if s.at <= self.last_at:
            self.reason = "duplicate_or_old_sample"
            return None
        self.last_at = s.at
        finite = math.isfinite(s.motion)
        if not self._active:
            self._observe_idle(s, finite)
            return None

        self._active.append(s)
        if s.at - self._active[0].at > MAX_MS:
            self.reject("reject_incomplete_deadline")
            return None
        if not s.visible:
            self._quiet_at = self._quiet_last = -1
            self._quiet_samples = self._renewed = 0
            if self._loss_at < 0:
                self._loss_at = s.at
            if s.at - self._loss_at >= LOSS_MS:
                self.reject("reject_hand_lost_unclear")
            return None
        self._loss_at = -1

        if not finite or s.motion > QUIET:
            return self._observe_motion(s, finite)

        if self._quiet_at < 0 or self._renewed > 0:
            self._quiet_at = s.at
            self._quiet_samples = 0
        self._renewed = 0
        self._quiet_samples += 1
        self._quiet_last = s.at
        self.reason = "checking_visible_rest"
        if s.at - self._quiet_at < REST_MS or self._quiet_samples < 2:
            return None
        return self._complete(self._quiet_at, s.at, "experimental_online_visible_motion_rest_v1")

    def _observe_idle(self, s, finite):
        if self.needs_rest:
            if s.visible and finite and s.motion <= QUIET:
                self.needs_rest = False
            return
        self._lead.append(s)
        while len(self._lead) > 1 and s.at - self._lead[0].at > LEAD_MS:
            self._lead.pop(0)
        self._onset = self._onset + 1 if s.visible and finite and s.motion >= MOVING else 0
        if self._onset >= 2:
            self._active, self._lead = self._lead, []
            self._quiet_at = self._loss_at = -1
            self.reason = "motion_onset"

    def _observe_motion(self, s, finite):
        if (finite and s.motion >= MOVING and self._quiet_samples >= 2
                and self._quiet_last - self._quiet_at >= CYCLE_QUIET_MS):
            self._renewed += 1
            if self._renewed < 2:
                self.reason = "checking_renewed_motion"
                return None
            following = [v for v in self._active if v.at >= self._quiet_last]
            completed = self._complete(self._quiet_at, s.at, "experimental_online_visible_motion_cycle_v1")
            self.clear()
            self._active = following
            self.reason = "completed_motion_cycle_next_active"
            return completed
        self._quiet_at = self._quiet_last = -1
        self._quiet_samples = self._renewed = 0
        self.reason = "in_motion"
        return None

    def _complete(self, boundary, ready, evidence):
        # Giữ 150 ms đầu của tư thế cuối; phần nghỉ còn lại chỉ để xác minh.
        region = [v for v in self._active if v.at <= boundary + HELD_POSE_MS]
        if (len(region) < 2 or sum(v.visible for v in region) < 3
                or region[-1].at - region[0].at < MIN_REGION_MS):
            self.reject("reject_short_or_partial")
            return None
        self.clear()
        self.reason = "completed_visible_motion_rest"
        return Region(region, boundary, ready, evidence)
