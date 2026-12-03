# -*- coding: utf-8 -*-
"""Trạng thái dùng chung. Worker chỉ ghi vào đây; giao diện đọc bằng snapshot() trên main thread."""
import threading
import time
from collections import OrderedDict, deque

HISTORY_SIZE = 10
SEEN_SIZE = 200
MAX_PHRASES = 8
CAMERA_STALL_S = 2.0

PHASES = {
    "waiting_frame": "Đang chờ hình từ camera…",
    "waiting_motion": "Sẵn sàng · giữ tay trong khung và ký",
    "waiting_rest": "Giữ tay yên một nhịp trong khung rồi bắt đầu ký",
    "motion_onset": "Đang theo dõi động tác…",
    "in_motion": "Đang theo dõi động tác…",
    "insufficient_motion_evidence": "Chưa thấy rõ tay · giữ cả bàn tay trong khung",
    "checking_visible_rest": "Dừng tay nhẹ khi ký xong · giữ tay trong khung",
    "checking_renewed_motion": "Đang theo dõi ký hiệu tiếp theo…",
    "completed_motion_cycle_next_active": "Đang theo dõi ký hiệu tiếp theo…",
    "accepted": "Đã nhận · bạn có thể ký tiếp",
    "unknown": "Chưa nhận ra ký hiệu · hãy thử lại",
    "insufficient_landmarks": "Chưa thấy rõ tay · giữ tay trong khung rồi ký lại",
    "stale_result": "Kết quả đến quá muộn · hãy ký lại",
    "reject_hand_lost_unclear": "Mất dấu tay · giữ tay trong khung, dừng một nhịp rồi ký lại",
    "reject_camera_stale": "Hình bị gián đoạn · giữ tay yên một nhịp rồi ký lại",
    "reject_incomplete_deadline": "Chưa tách được ký hiệu · dừng tay nhẹ rồi ký lại",
    "reject_short_or_partial": "Động tác quá ngắn · hãy ký trọn ký hiệu",
    "processing_error": "Máy chủ gặp lỗi xử lý · hãy ký lại",
}

CAMERA_PROBLEMS = {
    "opening": "Đang mở camera…",
    "error": "Không đọc được camera · hãy đóng notebook đang dùng camera",
    "wrong_size": "Camera không trả về đúng cỡ ảnh (640×480, hoặc đủ rộng để cắt khung dọc)",
    "stalled": "Camera không có hình mới",
}

CONNECTION_PROBLEMS = {
    "connecting": "Đang kết nối tới laptop…",
    "lost": "Mất kết nối tới laptop · đang tự kết nối lại",
    "auth": "Kết nối bị từ chối · mã trong config.json không khớp với laptop",
    "busy": "Laptop đang kết nối với một robot khác · sẽ tự thử lại",
}


def guidance(snapshot):
    """Một câu hướng dẫn, ưu tiên vấn đề cần xử lý trước."""
    if snapshot["camera"] != "ok":
        return CAMERA_PROBLEMS.get(snapshot["camera"], "Đang kiểm tra camera…")
    if snapshot["connection"] != "ok":
        return CONNECTION_PROBLEMS.get(snapshot["connection"], "Đang kiểm tra kết nối…")
    return PHASES.get(snapshot["phase"], "Giữ tay trong khung")


class AppState(object):
    def __init__(self, audio_enabled=True):
        self._lock = threading.Lock()
        self._history = deque(maxlen=HISTORY_SIZE)
        self._seen = deque(maxlen=SEEN_SIZE)
        # Cụm chưa thành câu: (phiên, số cụm) -> {state, incomplete, words}. Phiên mới đánh số lại từ 1.
        self._phrases = OrderedDict()
        self._finished = deque(maxlen=SEEN_SIZE)  # cụm đã có câu; mỗi cụm chỉ được một câu
        self._latency = deque(maxlen=100)
        self._camera_frame_at = None
        self._fields = {
            "connection": "connecting",
            "camera": "opening",
            "phase": "waiting_frame",
            "hands_visible": False,
            "audio_note": "",
            "audio_enabled": audio_enabled,
        }

    def update(self, **fields):
        with self._lock:
            self._fields.update(fields)

    def camera_frame(self):
        with self._lock:
            self._fields["camera"] = "ok"
            self._camera_frame_at = time.monotonic()

    def set_audio_enabled(self, enabled):
        self.update(audio_enabled=enabled, audio_note="")

    @property
    def audio_enabled(self):
        with self._lock:
            return self._fields["audio_enabled"]

    @property
    def seen_count(self):
        with self._lock:
            return len(self._seen)

    def accept(self, events):
        """Thêm các sự kiện chưa từng nhận và trả về đúng những sự kiện được hiển thị."""
        fresh = []
        with self._lock:
            for item in events:
                if item["event_id"] in self._seen:
                    continue
                self._seen.append(item["event_id"])
                key = (self._session_of(item), item["phrase"])
                if item["phrase"] is not None and key in self._finished:
                    continue  # kết quả muộn hoặc lặp của cụm đã có câu: không hiện, không đọc lại
                fresh.append(item)
                if item["kind"] == "word":
                    self._add_word(key, item)
                    continue
                if item["phrase"] is not None:
                    self._phrases.pop(key, None)
                    self._finished.append(key)
                self._add_history(item["text"], item)
        return fresh

    @staticmethod
    def _session_of(item):
        return item["event_id"].rsplit(":", 1)[0]

    def _add_history(self, text, item):
        self._history.append({"text": text, "time": time.strftime("%H:%M:%S"), "event": item})

    def _add_word(self, key, item):
        if key not in self._phrases:
            for phrase in self._phrases.values():
                phrase["state"] = "pending"  # cụm mới đã bắt đầu nên các cụm trước đã đóng
            self._phrases[key] = {"state": "receiving", "incomplete": False, "words": []}
            while len(self._phrases) > MAX_PHRASES:
                self._keep_words(next(iter(self._phrases)))
        self._phrases[key]["words"].append(item)

    def _keep_words(self, key):
        """Không còn câu nào sẽ đến cho cụm này: giữ nguyên các từ đã nhận trong lịch sử, không đọc."""
        words = self._phrases.pop(key)["words"]
        self._finished.append(key)
        last = words[-1]
        self._add_history(" ".join(word["text"] + "." for word in words), {
            "event_id": "{}:phrase-{}".format(*key), "kind": "sentence", "phrase": key[1], "source": "interrupted",
            "words": [word["text"] for word in words], "incomplete": True, "audio": None, "local": True,
            "boundary_ms": last["boundary_ms"], "ready_ms": last["ready_ms"]})

    def update_phrases(self, session, phrases):
        """Trạng thái cụm do server báo. Chỉ cập nhật cụm đang có, không tạo hay mở lại cụm."""
        with self._lock:
            for status in phrases:
                phrase = self._phrases.get((session, status["phrase"]))
                if phrase is not None:
                    phrase["incomplete"] = phrase["incomplete"] or bool(status["incomplete"])
                    if status["state"] == "pending":
                        phrase["state"] = "pending"

    def clear_history(self):
        # Giữ danh sách event_id đã thấy để lần gửi lại không hiện chữ trở lại.
        with self._lock:
            self._history.clear()
            self._phrases.clear()

    def end_session(self):
        """Phiên cũ sẽ không gửi câu nữa: giữ các từ đã nhận thay vì xóa chúng."""
        with self._lock:
            for key in list(self._phrases):
                self._keep_words(key)

    def snapshot(self):
        with self._lock:
            result = dict(self._fields)
            result["history"] = list(self._history)
            result["phrases"] = [dict(phrase, phrase=key[1], words=list(phrase["words"]))
                                 for key, phrase in self._phrases.items()]
            frame_at = self._camera_frame_at
        if result["camera"] == "ok" and frame_at is not None and time.monotonic() - frame_at > CAMERA_STALL_S:
            result["camera"] = "stalled"
        return result

    def record_latency(self, kind, item, now=None):
        """Các mốc *_ms của sự kiện là đồng hồ robot, nên hiệu này chỉ dùng một đồng hồ."""
        now_ms = int(round((time.monotonic() if now is None else now) * 1000))
        with self._lock:
            self._latency.append((item["event_id"], kind, now_ms - item["boundary_ms"],
                                  now_ms - item["ready_ms"], now_ms))

    def take_latency(self):
        with self._lock:
            rows = list(self._latency)
            self._latency.clear()
        return rows
