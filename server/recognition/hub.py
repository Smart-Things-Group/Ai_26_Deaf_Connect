"""Phiên kết nối, ô chờ một ảnh và luồng nhận diện duy nhất.

Luồng HTTP chỉ đặt ảnh vào ô chờ và đọc sự kiện; không bao giờ chờ MediaPipe/ONNX.
"""
import functools
import logging
import math
import statistics
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field

from ..language.composer import Word, spoken_text
from ..trace import now_ms, trace
from .horizon_segmenter import is_signing
from .landmarks import BadFrame
from .recognizer import Recognizer
from .rolling_recognizer import RollingRecognizer
from .segmenter import MOVING, QUIET, STALE_MS

log = logging.getLogger(__name__)
STALE_S = STALE_MS / 1000.0
MAX_RESULT_AGE_S = 1.5  # AutoSignActivity bỏ kết quả quá 1500 ms


SUMMARY_MS = 5000


class _TrackingLog:
    """Khoảng 5 giây ghi một dòng khi có thấy tay. Chỉ ghi số tổng hợp, không ghi landmark."""

    def __init__(self):
        self._rows = []  # (timestamp, (thấy Left, thấy Right), chuyển động)

    def add(self, at, hands, motion):
        self._rows.append((at, hands, motion))
        elapsed = at - self._rows[0][0]
        if elapsed < SUMMARY_MS:
            return
        rows, self._rows = self._rows, []
        seen = [row[1] for row in rows]
        if not any(map(any, seen)):
            return

        def percent(count):
            return 100 * count // len(rows)

        motions = [row[2] for row in rows if math.isfinite(row[2])] or [0.0]
        log.info("tracking frames=%d hands=%d%% left=%d%% right=%d%% both=%d%% gap_ms=%d motion_median=%.4f motion_max=%.4f moving=%d quiet=%d",
                 len(rows), percent(sum(map(any, seen))), percent(sum(h[0] for h in seen)),
                 percent(sum(h[1] for h in seen)), percent(sum(map(all, seen))), elapsed // (len(rows) - 1),
                 statistics.median(motions), max(motions),
                 sum(m >= MOVING for m in motions), sum(m <= QUIET for m in motions))


class _Rate:
    """Số ảnh mỗi giây trong khoảng window_s gần nhất. Chỉ để giao diện hiện tốc độ, không ảnh hưởng nhận diện."""

    def __init__(self, window_s=2.0):
        self._window_s = window_s
        self._times = deque()

    def tick(self, now):
        self._times.append(now)
        self._drop(now)

    def _drop(self, now):
        while self._times and now - self._times[0] > self._window_s:
            self._times.popleft()

    def per_second(self, now):
        self._drop(now)
        if len(self._times) < 2:
            return 0.0
        span = max(self._times[-1] - self._times[0], 1e-6)
        return round((len(self._times) - 1) / span, 1)


class SessionGone(Exception):
    """Phiên không còn hiệu lực (server khởi động lại hoặc có phiên mới)."""


class SessionBusy(Exception):
    """Đang có robot khác kết nối."""


@dataclass
class _Session:
    client_id: str
    events: deque
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    last_contact: float = 0.0
    last_seq: int = -1
    last_captured: int = -1
    last_queued: int | None = None
    counter: int = 0
    phase: str = "waiting_frame"
    hands_visible: bool = False
    skeleton: dict | None = None
    skeleton_received: float = 0.0
    phrases: list = field(default_factory=list)  # các cụm chưa thành câu
    camera_rate: _Rate = field(default_factory=_Rate)     # ảnh camera gửi tới
    processed_rate: _Rate = field(default_factory=_Rate)  # ảnh đã qua nhận diện


class Hub:
    def __init__(self, classifier, tracker_factory, sample_interval_ms=25,
                 session_timeout_s=5.0, max_events=50, composer_factory=None, speak=lambda text: None,
                 record=lambda kind, session, **fields: None):
        # record: ghi từng từ và câu vào nhật ký (logs/recognized.csv); lỗi ghi không được làm mất ký hiệu.
        self._record = record
        # composer_factory: cần cho model nhận từng từ. speak(text) xếp TTS và trả về đường dẫn MP3 ngay.
        if classifier.composes and composer_factory is None:
            raise ValueError("this model recognises words, so a composer is required")
        self._composer_factory = composer_factory if classifier.composes else None
        self._speak = speak
        self._classifier = classifier
        self._tracker_factory = tracker_factory
        self._sample_interval_ms = sample_interval_ms
        self._session_timeout_s = session_timeout_s
        self._max_events = max_events
        self._condition = threading.Condition()
        self._session = None
        self._waiting = None  # tối đa một ảnh: (session, at, jpeg, received, seq)
        self._preview = threading.Condition()  # ảnh xem trước cho giao diện web, tách khỏi khóa nhận diện
        self._preview_frame = (0, None)        # (số thứ tự xem trước, JPEG)
        self._last_frame_at = None             # lúc nhận ảnh camera gần nhất, để web báo camera không gửi hình
        self._stopping = False
        self._thread = None
        self.processed = 0
        self.replaced = 0

    # ---- Gọi từ luồng HTTP ----

    def open_session(self, client_id):
        now = time.monotonic()
        with self._condition:
            current = self._session
            if (current and current.client_id != client_id
                    and now - current.last_contact < self._session_timeout_s):
                raise SessionBusy()
            self._session = _Session(client_id, deque(maxlen=self._max_events), last_contact=now)
            self._waiting = None
            log.info("session_opened id=%s", self._session.id)
            trace("session_opened", session=self._session.id)
            return self._session.id

    def close_session(self, session_id):
        with self._condition:
            self._current(session_id)
            trace("session_closed", session=session_id)
            self._session = self._waiting = None
            self._condition.notify()

    def submit(self, session_id, seq, captured_ms, jpeg, received=None):
        with self._condition:
            session = self._current(session_id)
            if seq <= session.last_seq or captured_ms <= session.last_captured:
                return self._unused(session, seq, captured_ms, "duplicate")
            session.last_seq, session.last_captured = seq, captured_ms
            session.camera_rate.tick(time.monotonic())
            with self._preview:
                self._preview_frame = (self._preview_frame[0] + 1, jpeg)
                self._last_frame_at = time.monotonic()
                self._preview.notify_all()
            if (session.last_queued is not None
                    and captured_ms - session.last_queued < self._sample_interval_ms):
                return self._unused(session, seq, captured_ms, "skipped")
            session.last_queued = captured_ms
            if self._waiting is not None:
                self.replaced += 1
                old = self._waiting
                self._unused(old[0], old[4], old[1], "replaced_by_newer")
            self._waiting = (session, captured_ms, jpeg, time.monotonic() if received is None else received, seq)
            self._condition.notify()
            return "queued"

    @staticmethod
    def _unused(session, seq, captured_ms, reason):
        trace("frame_unused", session=session.id, frame=seq, source_ms=captured_ms, reason=reason)
        return reason

    def poll(self, session_id, after):
        now = time.monotonic()
        with self._condition:
            session = self._current(session_id)
            events = [dict(event, age_ms=int((now - created) * 1000))
                      for created, event in session.events if event["cursor"] > after]
            return {"events": events, "phase": session.phase, "hands_visible": session.hands_visible,
                    "phrases": session.phrases, "skeleton": self._skeleton(session, now), **self._rates(session, now)}

    @staticmethod
    def _skeleton(session, now):
        age_ms = int((now - session.skeleton_received) * 1000)
        if session.skeleton is None or age_ms > 500:
            return None
        return dict(session.skeleton, age_ms=max(0, age_ms))

    @staticmethod
    def _rates(session, now):
        return {"camera_fps": session.camera_rate.per_second(now),
                "processed_fps": session.processed_rate.per_second(now)}

    def watch(self, after):
        """Cho giao diện web xem phiên đang chạy, không tính là client liên lạc và không lấy ảnh."""
        now = time.monotonic()
        # Số từ model đang chạy nhận được, để chân trang web ghi đúng (12 với k12_a5, 16 với k16_a6).
        sign_count = len(getattr(self._classifier, "texts", {}) or {})
        with self._condition:
            session = self._session
            if session is None:
                return {"session": None, "events": [], "phase": "waiting_frame", "hands_visible": False,
                        "phrases": [], "connected": False, "camera_fps": 0.0, "processed_fps": 0.0,
                        "sign_count": sign_count, "skeleton": None}
            events = [dict(event, age_ms=int((now - created) * 1000))
                      for created, event in session.events if event["cursor"] > after]
            last = self._last_frame_at
            return {"session": session.id, "events": events, "phase": session.phase,
                    "hands_visible": session.hands_visible, "phrases": list(session.phrases),
                    "connected": now - session.last_contact < self._session_timeout_s,
                    "frame_age_ms": None if last is None else int((now - last) * 1000),
                    "sign_count": sign_count, "skeleton": self._skeleton(session, now), **self._rates(session, now)}

    def latest_frame(self, after_seq=-1, timeout=1.0):
        """Ảnh JPEG mới nhất (để xem trước), chờ tối đa timeout nếu chưa có ảnh mới hơn after_seq."""
        deadline = time.monotonic() + timeout
        with self._preview:
            while self._preview_frame[1] is None or self._preview_frame[0] <= after_seq:
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self._preview.wait(left)
            return self._preview_frame

    @property
    def has_waiting_frame(self):
        with self._condition:
            return self._waiting is not None

    def _current(self, session_id):
        if self._session is None or self._session.id != session_id:
            raise SessionGone()
        self._session.last_contact = time.monotonic()
        return self._session

    # ---- Luồng nhận diện ----

    def start(self):
        self._thread = threading.Thread(target=self._run, name="recognition", daemon=True)
        self._thread.start()

    def stop(self):
        with self._condition:
            self._stopping = True
            self._condition.notify()
        if self._thread:
            self._thread.join(timeout=10)

    def _run(self):
        owner = recognizer = composer = current = None
        last_received = 0.0
        while True:
            with self._condition:
                if self._waiting is None and not self._stopping:
                    self._condition.wait(0.1)
                if self._stopping:
                    break
                item, self._waiting = self._waiting, None
                if current is not self._session:
                    # Phiên mới không nhận từ hay câu đang chờ của phiên cũ.
                    current = self._session
                    composer = self._composer_factory() if current and self._composer_factory else None
                    if composer:
                        composer.session = current.id
            if recognizer and owner is not current:
                recognizer = self._close(recognizer)
            if recognizer is None:
                tracking = _TrackingLog()
            if item is None:
                if recognizer and not recognizer.interrupted and time.monotonic() - last_received > STALE_S:
                    recognizer.interrupt()
                    self._publish(owner, recognizer, None, composer)
                self._finish_sentences(current, recognizer, composer)
                continue
            session, at, jpeg, received, seq = item
            started = time.monotonic()
            if session is not current:
                continue
            try:
                if recognizer is None:
                    kind = RollingRecognizer if self._classifier.rolling else Recognizer
                    recognizer = kind(self._tracker_factory(), self._classifier,
                                      functools.partial(self._interrupted, session, composer))
                    owner = session
                elif received - last_received > STALE_S:
                    recognizer.interrupt()
                last_received = received
                segments = recognizer.segments_started
                outcome = recognizer.process(jpeg, at)
                skeleton = recognizer.overlay(at)
                with self._condition:
                    session.skeleton = dict(skeleton, frame_seq=seq) if skeleton else None
                    session.skeleton_received = received
                trace("frame", session=session.id, frame=seq, source_ms=at, received_ms=now_ms(received),
                      started_ms=now_ms(started), left=recognizer.hands[0], right=recognizer.hands[1],
                      motion=recognizer.last_motion, evidence=recognizer.evidence, phase=recognizer.phase,
                      segment=recognizer.segments_started if recognizer.signing else None)
                for step in recognizer.take_steps():
                    trace("step", session=session.id, **step)
                self._note_near_misses(session, recognizer)
                if recognizer.segments_started != segments:
                    trace("segment_started", session=session.id, segment=recognizer.segments_started, source_ms=at)
                tracking.add(at, recognizer.hands, recognizer.last_motion)
                if outcome:
                    outcome = self._finish(recognizer, outcome, received)
                self._publish(session, recognizer, outcome, composer)
            except BadFrame as exc:
                with self._condition:
                    session.skeleton = None
                trace("frame_unused", session=session.id, frame=seq, source_ms=at, reason="bad_frame")
                log.warning("bad_frame at_ms=%d reason=%s", at, exc)
            except Exception:
                log.exception("recognition_failed at_ms=%d; current sign discarded", at)
                trace("recognition_failed", session=session.id, frame=seq, source_ms=at)
                recognizer = self._close(recognizer)
                if composer:
                    composer.interrupt()
                with self._condition:
                    session.skeleton = None
                    session.phase = "processing_error"
            finally:
                self._finish_sentences(current, recognizer, composer)
                with self._condition:
                    session.processed_rate.tick(time.monotonic())
                self.processed += 1
        self._close(recognizer)

    @staticmethod
    def _close(recognizer):
        if recognizer:
            try:
                recognizer.close()
            except Exception:
                log.exception("tracker_close_failed")
        return None

    @staticmethod
    def _finish(recognizer, outcome, received):
        region = outcome.region
        if outcome.kind == "accepted" and time.monotonic() - received > MAX_RESULT_AGE_S:
            outcome.kind = "stale_result"
            recognizer.set_outcome(outcome.kind)
        log.info("region result=%s label=%s start_ms=%d boundary_ms=%d ready_ms=%d samples=%d evidence=%s p=%s",
                 outcome.kind, outcome.label, region.samples[0].at, region.boundary_at, region.ready_at,
                 len(region.samples), region.evidence, ["%.4f" % p for p in outcome.probabilities])
        return outcome

    @staticmethod
    def _trace_rejected(session, rejected):
        for item in rejected:
            trace("segment_rejected", session=session.id, segment=item.segment_id, reason=item.reason,
                  source_start_ms=item.start_ms, source_end_ms=item.end_ms, signing_ms=item.signing_ms,
                  missing_sign=item.signing)

    def _interrupted(self, session, composer, rejected):
        self._trace_rejected(session, rejected)
        trace("stream_interrupted", session=session.id)
        if composer:
            composer.interrupt(rejected)

    def _note_missing(self, session, recognizer, outcome, composer):
        """Báo cho bộ ghép câu các đoạn có bằng chứng đang ký nhưng không ra từ nào."""
        rejected = recognizer.take_rejections()
        self._trace_rejected(session, rejected)
        missed = [(item.segment_id, item.reason, item.end_ms) for item in rejected if item.signing]
        if outcome:
            region = outcome.region
            # Kết quả quá muộn là một ký hiệu đã nhận ra nhưng phải bỏ, nên luôn là chỗ thiếu.
            missing = outcome.kind == "stale_result" or outcome.kind != "accepted" and is_signing(region.signing_ms)
            trace("segment_result", session=session.id, segment=region.segment_id, result=outcome.kind,
                  label=outcome.label if outcome.kind == "accepted" else None,
                  source_start_ms=region.samples[0].at, source_boundary_ms=region.boundary_at,
                  source_ready_ms=region.ready_at, samples=len(region.samples), rule=region.evidence,
                  signing_ms=region.signing_ms, missing_sign=missing, **outcome.diagnostics)
            if missing:
                missed.append((region.segment_id, outcome.kind, region.samples[-1].at))
        if composer:
            for segment, reason, end_ms in missed:
                composer.missed(segment, reason, end_ms)

    def _publish(self, session, recognizer, outcome, composer):
        with self._condition:
            if session is not self._session:
                return  # phiên đã bị thay trong lúc xử lý
            changed = session.phase != recognizer.phase
            session.phase, session.hands_visible = recognizer.phase, recognizer.hands_visible
        if changed:
            log.info("phase %s", session.phase)
        self._note_missing(session, recognizer, outcome, composer)
        if outcome is None or outcome.kind != "accepted":
            return
        region = outcome.region
        word = Word(outcome.label, self._classifier.texts[outcome.label],
                    region.samples[0].at, region.boundary_at, region.ready_at, region.segment_id,
                    tuple(outcome.diagnostics.get("candidates", ())))
        kind, phrase = ("word", composer.add(word, time.monotonic())) if composer else ("sentence", None)
        event_id = self._add_event(session, kind, phrase, word.text, [word], "model")
        threshold = outcome.diagnostics.get("threshold")
        score = dict(word.candidates).get(word.label)
        log.info("NHẬN %s%s%s | %s", word.text, "" if score is None else " %.2f" % score,
                 "" if threshold is None else " (ngưỡng %.2f)" % threshold, self._named(word.candidates))
        self._safe_record("word", session.id, phrase=phrase, label=word.label, text=word.text,
                          candidates=word.candidates, candidates_named=self._named(word.candidates),
                          threshold="" if threshold is None else "%.2f" % threshold, source="model")
        trace("word_accepted", session=session.id, segment=word.segment, phrase=phrase, label=word.label,
              event_id=event_id, source_boundary_ms=word.boundary_ms, source_ready_ms=word.ready_ms)

    def _finish_sentences(self, session, recognizer, composer):
        if composer is None:
            return
        for sentence in composer.tick(time.monotonic(), bool(recognizer and recognizer.signing)):
            log.info("sentence phrase=%d source=%s labels=%s", sentence.phrase, sentence.source,
                     ",".join(word.label for word in sentence.words))
            event_id = self._add_event(session, "sentence", sentence.phrase, sentence.text, sentence.words,
                                       sentence.source, sentence)
            self._safe_record("sentence", session.id, phrase=sentence.phrase,
                              label=",".join(word.label for word in sentence.words), text=sentence.text,
                              words=[word.text for word in sentence.words], source=sentence.source,
                              confidence=sentence.confidence, corrections=sentence.corrections)
            trace("sentence", session=session.id, phrase=sentence.phrase, source=sentence.source, event_id=event_id,
                  incomplete=sentence.incomplete)
        with self._condition:
            session.phrases = composer.snapshot()

    def _named(self, candidates):
        """"Khó thở 0.72; Đau bụng 0.18" — tên ký hiệu thay cho mã, để người đánh giá đọc trực tiếp."""
        texts = getattr(self._classifier, "texts", {}) or {}
        return "; ".join("%s %.2f" % (texts.get(code, code), p) for code, p in candidates)

    def _note_near_misses(self, session, recognizer):
        """Ký hiệu có điểm cao nhất nhưng dưới ngưỡng nên không thành từ: chỉ ghi log, không đổi kết quả."""
        texts = getattr(self._classifier, "texts", {}) or {}
        for item in recognizer.take_near_misses():
            name = texts.get(item.label, item.label)
            others = [(code, p) for code, p in item.candidates if code != item.label][:2]
            log.info("LOẠI %s %.2f < ngưỡng %.2f trong %.1f s (%d bước)%s", name, item.peak, item.threshold,
                     item.last_s - item.first_s + .15, item.steps,
                     " | " + self._named(others) if others else "")
            trace("near_miss", session=session.id, label=item.label, peak=item.peak, threshold=item.threshold,
                  steps=item.steps, source_start_ms=round(item.first_s * 1000), source_end_ms=round(item.last_s * 1000),
                  candidates=[list(c) for c in item.candidates])
            self._safe_record("rejected", session.id, label=item.label, text=name, candidates=item.candidates,
                              candidates_named=self._named(item.candidates), threshold="%.2f" % item.threshold,
                              confidence="%.2f" % item.peak, source="below_threshold")

    def _safe_record(self, kind, session, **fields):
        try:
            self._record(kind, session, **fields)
        except Exception:
            log.warning("record_failed kind=%s", kind)

    def _add_event(self, session, kind, phrase, text, words, source, sentence=None):
        """Thêm sự kiện và trả về event_id; None nếu phiên đã bị thay."""
        with self._condition:
            if session is not self._session:
                return None
            session.counter += 1
            session.events.append((time.monotonic(), {
                "event_id": "%s:%d" % (session.id, session.counter),
                "cursor": session.counter,
                "kind": kind,      # word: hiện ngay, không đọc; sentence: hiện và đọc
                "phrase": phrase,
                "text": text,
                "words": [word.text for word in words],
                "source": source,  # model | word | template | gemini | ai | words | interrupted
                # Của AI phiên dịch (chế độ assist), KHÔNG phải điểm của model nhận diện.
                "ai_corrections": list(getattr(sentence, "corrections", []) or []),
                "ai_confidence": getattr(sentence, "confidence", "") or "",
                "incomplete": bool(sentence and sentence.incomplete),
                "gaps": sentence.gaps if sentence else [],
                "segments": [word.segment for word in words],
                "audio": self._speak(spoken_text(sentence) if sentence else text) if kind == "sentence" else None,
                "start_ms": words[0].start_ms,
                "boundary_ms": words[-1].boundary_ms,
                "ready_ms": words[-1].ready_ms,
            }))
            return session.events[-1][1]["event_id"]
