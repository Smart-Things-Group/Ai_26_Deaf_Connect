"""Một luồng camera liên tục: landmark -> vùng ký -> 30 mẫu -> nhãn (theo AutoSignActivity)."""
import math
from dataclasses import dataclass, field

import numpy as np

from .classifier import UNKNOWN
from .horizon_segmenter import HorizonSegmenter
from .landmarks import HAND_SLICES, hand_present
from .segmenter import STALE_MS, Region, Sample


@dataclass
class Outcome:
    kind: str  # accepted | unknown | insufficient_landmarks
    label: str | None
    region: Region
    probabilities: list
    diagnostics: dict = field(default_factory=dict)  # chỉ để ghi trace


class Recognizer:
    def __init__(self, tracker, classifier, on_interrupt=lambda rejected: None):
        self._on_interrupt = on_interrupt
        self._tracker = tracker
        self._classifier = classifier
        self._segmenter = HorizonSegmenter()
        self._last_at = None
        self._resuming = True
        self._outcome = None  # (kind, reason lúc đó) để hiển thị tới khi trạng thái đổi
        self.hands_visible = False
        self.hands = (False, False)  # (ô Left, ô Right) của MediaPipe

    @property
    def last_motion(self):
        return self._segmenter.motion

    def overlay(self, at):
        snapshot = getattr(self._tracker, "overlay", None)
        return snapshot(at) if snapshot else None

    @property
    def evidence(self):
        return self._segmenter.state

    @property
    def segments_started(self):
        return self._segmenter.started

    def take_rejections(self):
        """Các đoạn vừa bị hủy; mỗi đoạn chỉ được trả về một lần."""
        rejected, self._segmenter.rejections = self._segmenter.rejections, []
        return rejected

    def take_steps(self):
        """Các bước quét để ghi trace; chỉ RollingRecognizer có."""
        return []

    def take_near_misses(self):
        """Ký hiệu gần đạt nhưng dưới ngưỡng (chỉ để ghi log); chỉ RollingRecognizer có."""
        return []

    @property
    def phase(self):
        if self._outcome and self._outcome[1] == self._segmenter.reason:
            return self._outcome[0]
        if self._segmenter.needs_rest and not self._segmenter.reason.startswith("reject_"):
            return "waiting_rest"
        return self._segmenter.reason

    def interrupt(self, reason="reject_camera_stale"):
        """Luồng ảnh bị đứt: hủy vùng đang dở, không nối sang phần sau.

        Khác Java ở một điểm: nếu ảnh đầu tiên sau khi đứt (hoặc đầu phiên) đã thấy tay
        thì phải thấy một nhịp nghỉ trước, để đuôi của một ký hiệu không bị coi là
        ký hiệu trọn vẹn. Java chỉ yêu cầu điều này khi đang có vùng dở dang.
        """
        if self._segmenter.is_active:
            self._segmenter.reject(reason)
            self._outcome = None
        else:
            needs_rest = self._segmenter.needs_rest
            self._segmenter.clear()
            self._segmenter.needs_rest = needs_rest
        self._segmenter.restart()
        self._resuming = True
        self._on_interrupt(self.take_rejections())

    @property
    def signing(self):
        return self._segmenter.is_active

    @property
    def interrupted(self):
        return self._resuming

    def process(self, jpeg, at):
        self._segmenter.tick(at)
        if self._last_at is not None and at - self._last_at > STALE_MS:
            self.interrupt()
        x = self._tracker.track(jpeg, at)
        self.hands = tuple(hand_present(x[hand]) for hand in HAND_SLICES)
        seen = any(self.hands)
        if self._resuming:
            self._resuming = False
            if seen:
                self._segmenter.needs_rest = True
        self._last_at, self.hands_visible = at, seen
        region = self._segmenter.observe(Sample(at, x, seen, math.nan))  # segmenter tự đo chuyển động
        if region is None:
            return None
        outcome = self._classify(region)
        self.set_outcome(outcome.kind)
        return outcome

    def set_outcome(self, kind):
        self._outcome = (kind, self._segmenter.reason)

    def _classify(self, region):
        rows, tensor = self._classifier.resample(region.samples)
        seen = [int(np.any(tensor[:, hand] != 0, axis=1).sum()) for hand in HAND_SLICES]
        diagnostics = {"tensor": {"rows": len(tensor), "left_rows": seen[0], "right_rows": seen[1],
                                  "source_start_ms": region.samples[0].at, "source_end_ms": region.samples[-1].at}}
        prediction = self._classifier.predict(rows, tensor)
        if prediction is None:
            diagnostics["why"] = "too_few_tracked_rows"
            return Outcome("insufficient_landmarks", None, region, [], diagnostics)
        diagnostics.update(top=prediction.top, top_probability=float(max(prediction.probabilities)))
        if prediction.label == UNKNOWN:
            below = prediction.top not in ("", UNKNOWN)
            diagnostics["why"] = "below_threshold" if below else "unknown_is_highest"
            return Outcome("unknown", None, region, prediction.probabilities, diagnostics)
        diagnostics["why"] = "at_or_above_threshold"
        return Outcome("accepted", prediction.label, region, prediction.probabilities, diagnostics)

    def close(self):
        self._tracker.close()
