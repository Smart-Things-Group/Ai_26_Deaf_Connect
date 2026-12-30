"""K12 V11: bộ quét cửa sổ quyết định từ; bộ tách đoạn chỉ tìm chuyển động ký không ra từ nào.

Bộ quét không có đoạn "bị hủy" hay UNKNOWN, nên một mình nó không biết mình đã bỏ lỡ ký hiệu.
"""
import math

from .horizon_segmenter import STILL, Rejection
from .hand_fill import SHOW_S, place
from .landmarks import FRAME_SHAPE, HAND_SLICES, hand_present
from .recognizer import Outcome, Recognizer
from .rolling_decoder import LENGTHS_S, LOCKED, RollingDecoder, to_training_pose, to_training_view
from .segmenter import LOSS_MS, STALE_MS, Region, Sample

# V11 chỉ được khóa và kiểm tra ở 7 và 10 mẫu/giây. MediaPipe vẫn theo dõi tay trên mọi ảnh.
SAMPLE_MS = 100
# Tùy chọn --sample-ms: nhịp dày hơn giúp khi ký nhanh (experiments/backlight_spike, 27-12-2026). Mặc định giữ 100.
SAMPLE_CHOICES_MS = (50, 66, 100)
# Bước có nhãn muộn tối đa bằng cửa sổ ngắn nhất thì cửa sổ đó vẫn chứa phần cuối của đoạn.
REACH_MS = round(LENGTHS_S[0] * 1000)
KEEP_MS = 10000


class LostSign(Rejection):
    """Ký hiệu đã có nhãn nhưng chưa kịp hiện thì mất luồng ảnh: luôn là chỗ thiếu."""
    signing = True


def _ms(seconds):
    return int(round(seconds * 1000))


class RollingRecognizer(Recognizer):
    def __init__(self, tracker, classifier, on_interrupt=lambda rejected: None):
        super().__init__(tracker, classifier, on_interrupt)
        # Cấu hình bộ quét do server chọn (--scanner); mặc định V11 đã khoá.
        self._pose = bool(getattr(classifier, "uses_pose", False))
        # Lớp ẩn không hiện ra và không giải thích đoạn ký: giống một ký hiệu ngoài phạm vi.
        self._hidden = frozenset(getattr(classifier, "hidden", ()))
        self._decoder = RollingDecoder(classifier.probabilities, classifier.labels, self._on_step,
                                       config=getattr(classifier, "decoder_config", LOCKED), windowed=self._pose,
                                       score_many=classifier.probabilities_many if getattr(classifier, "scores_many", False) else None)
        self._sample_ms = getattr(classifier, "sample_ms", None) or SAMPLE_MS
        self._steps = []
        self._samples = []      # các mẫu đã đưa vào bộ quét, để ghi mốc của từ
        self._due = None
        self._hold = False      # sau gián đoạn: chờ tay yên hoặc ra khỏi khung, bỏ phần cuối của ký hiệu cũ
        self._absent_at = None
        self._segments = {}     # mã đoạn -> (đầu, cuối), gồm cả đoạn đang theo dõi
        self._unexplained = []  # đoạn có bằng chứng đang ký, chờ xem có từ nào khớp không
        self._gaps = []
        self._signs = []
        self._last_hand = [None, None]  # mẫu gần nhất thấy tay (tọa độ ảnh), để vẽ tay đang bị che
        self._last_pose = None

    @property
    def phase(self):
        if self._outcome and (self._resuming or self._outcome[0] == "stale_result"
                              or not self._hold and not self._decoder.pending):
            if self._outcome[1] == self._segmenter.started:
                return self._outcome[0]
        if self._hold:
            return "waiting_rest"
        return "in_motion" if self._decoder.pending or self._segmenter.is_active else "waiting_motion"

    def overlay(self, at):
        """Thêm "guessed": tay vừa bị che, vẽ theo cổ tay Pose (chỉ khi bật đoán tay)."""
        snapshot = super().overlay(at)
        if snapshot and self._last_pose is not None and self._decoder.config.fill_hidden_hands:
            now, guessed = (at / 1000, None, None, self._last_pose), []
            for side, last in enumerate(self._last_hand):
                if last and not self.hands[side] and now[0] - last[0] <= SHOW_S:
                    guessed.append(place(now, side, last, last, 0.).reshape(21, 3)[:, :2].tolist())
            snapshot = dict(snapshot, guessed=guessed)
        return snapshot

    def set_outcome(self, kind):
        self._outcome = (kind, self._segmenter.started)

    @property
    def signing(self):
        """Cụm chưa được đóng khi còn chuyển động, từ đang chờ hiện hoặc đoạn chưa rõ có từ hay không."""
        return self._segmenter.is_active or self._decoder.pending or bool(self._unexplained)

    def take_rejections(self):
        gaps, self._gaps = self._gaps, []
        return gaps

    def take_steps(self):
        steps, self._steps = self._steps, []
        return steps

    def take_near_misses(self):
        return self._decoder.take_near_misses()

    def _on_step(self, now, label, probability):
        # best: ký hiệu điểm cao nhất kể cả khi dưới ngưỡng (label rỗng); windows: số cửa sổ được dùng.
        self._steps.append({"source_ms": _ms(now), "label": label, "top_probability": probability,
                            "best": self._decoder.last_best, "windows": self._decoder.last_windows})

    def interrupt(self, reason="reject_camera_stale"):
        """Luồng ảnh bị đứt: bỏ từ chưa hiện. Không bao giờ coi đây là lúc ký xong."""
        busy = self.signing
        if self._segmenter.is_active:
            self._segmenter.reject(reason)
        self._collect_rejections(reason)
        self._gaps += [item for item in self._unexplained if not self._explained(item)]
        if self._decoder.pending and not any(item.signing for item in self._gaps):
            at = self._last_at
            self._gaps.append(LostSign(self._segmenter.started, reason, at, at, 0))
        self._unexplained, self._signs, self._samples, self._segments = [], [], [], {}
        self._decoder.reset()
        self._last_hand, self._last_pose = [None, None], None
        needs_rest = self._segmenter.needs_rest
        self._segmenter.clear()
        self._segmenter.needs_rest = needs_rest
        self._segmenter.restart()
        self._due = self._absent_at = None
        self._resuming, self._hold = True, False
        self._outcome = (reason, self._segmenter.started) if busy else None
        self._on_interrupt(self.take_rejections())

    def process(self, jpeg, at):
        if self._last_at is not None and at - self._last_at > STALE_MS:
            self.interrupt()
        self._segmenter.tick(at)
        if self._pose and (self._due is None or at >= self._due):
            # Ảnh này sẽ là mẫu của bộ quét (trừ khi đang chờ tay yên): cho Pose chạy song song với phần dò tay.
            want = getattr(self._tracker, "want_pose", None)
            if want:
                want(at)
        x = self._tracker.track(jpeg, at)
        self.hands = tuple(hand_present(x[hand]) for hand in HAND_SLICES)
        seen = self.hands_visible = any(self.hands)
        if self._resuming:
            self._resuming = False
            if self._outcome:
                self._outcome = None
            if seen:
                self._hold = self._segmenter.needs_rest = True
        self._last_at = at
        region = self._segmenter.observe(Sample(at, x, seen, math.nan))
        self._update_segments(region)
        self._collect_rejections("no_word")
        self._update_hold(at, seen)
        outcome = None if self._hold else self._recognise(at, x)
        self._settle_segments(at)
        return outcome

    def _update_hold(self, at, seen):
        self._absent_at = None if seen else at if self._absent_at is None else self._absent_at
        if self._hold and (seen and self._segmenter.state == STILL
                           or not seen and at - self._absent_at >= LOSS_MS):
            self._hold = False

    def _recognise(self, at, x):
        if self._due is not None and at < self._due:
            return None
        # Giữ nhịp cố định để ảnh đến lệch vài ms không làm mất thêm mẫu.
        step = self._sample_ms
        self._due = self._due + step if self._due is not None and at - self._due < 2 * step else at + step
        # Hệ số đổi khung theo đúng cỡ ảnh: ngang 640x480 -> 2,37; dọc 480x640 -> 1,33 (như Android).
        height, width = getattr(self._tracker, "shape", None) or FRAME_SHAPE
        values = to_training_view(x, width, height)
        self._samples = [s for s in self._samples if at - s.at <= KEEP_MS] + [Sample(at, values, any(self.hands), math.nan)]
        if self._pose:
            self._last_pose = pose = self._tracker.pose(at)
            for side, seen in enumerate(self.hands):
                if seen:
                    self._last_hand[side] = (at / 1000, x, None, pose)
            shown = self._decoder.add(at / 1000, values, to_training_pose(pose, width, height))
        else:
            shown = self._decoder.add(at / 1000, values)
        if not shown:
            return None
        sign, = shown  # sau khi hiện một từ phải qua thêm ít nhất SETTLE bước mới có từ tiếp theo
        if sign.label in self._hidden:
            return None
        self._signs.append(sign)
        start = _ms(sign.first_s) - REACH_MS
        samples = [s for s in self._samples if start <= s.at]
        region = Region(samples, _ms(sign.last_s), at, "v11_rolling_windows", self._segment_of(sign))
        self.set_outcome("accepted")
        # candidates: [(nhãn, điểm)] trong lúc ký, để AI phiên dịch biết model còn phân vân giữa ký hiệu nào.
        return Outcome("accepted", sign.label, region, [],
                       {"why": "rolling_windows", "candidates": self._decoder.candidates(sign.first_s, sign.last_s),
                        "threshold": self._decoder.config.threshold_for(sign.label)})

    # ---- Chuyển động ký không ra từ ----

    def _update_segments(self, region):
        if region:
            self._segments[region.segment_id] = (region.samples[0].at, region.samples[-1].at)
            item = Rejection(region.segment_id, "no_word", region.samples[0].at, region.samples[-1].at,
                             region.signing_ms)
            self._sort(item)
        if self._segmenter.is_active:
            self._segments[self._segmenter.started] = self._segmenter.active_span

    def _collect_rejections(self, reason):
        rejected, self._segmenter.rejections = self._segmenter.rejections, []
        for item in rejected:
            self._sort(item)

    def _sort(self, item):
        (self._unexplained if item.signing else self._gaps).append(item)

    def _settle_segments(self, at):
        """Chỉ kết luận khi bộ quét đã đi qua đoạn đó và không còn từ nào đang chờ hiện."""
        if self._decoder.pending:
            return
        clock = at if self._hold or self._decoder.clock is None else _ms(self._decoder.clock)
        ready = [item for item in self._unexplained if clock > item.end_ms + REACH_MS]
        self._unexplained = [item for item in self._unexplained if item not in ready]
        self._gaps += [item for item in ready if not self._explained(item)]
        self._signs = [sign for sign in self._signs if at - _ms(sign.last_s) <= KEEP_MS]
        self._segments = {n: span for n, span in self._segments.items() if at - span[1] <= KEEP_MS}

    @staticmethod
    def _overlaps(sign, start_ms, end_ms):
        return start_ms <= _ms(sign.last_s) and _ms(sign.first_s) <= end_ms + REACH_MS

    def _explained(self, item):
        return any(self._overlaps(sign, item.start_ms, item.end_ms) for sign in self._signs)

    def _segment_of(self, sign):
        return max((n for n, span in self._segments.items() if self._overlaps(sign, *span)), default=0)
