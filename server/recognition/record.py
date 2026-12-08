"""Nhật ký những gì đã nhận được trên Jetson: logs/recognized.csv, mỗi từ và mỗi câu một dòng.

Xem trực tiếp: tail -f logs/recognized.csv
kind: word (từ hiện ra), sentence (câu), rejected (ký hiệu điểm cao nhất nhưng dưới ngưỡng nên không thành từ;
confidence = điểm cao nhất của lần đó). candidates_named ghi tên ký hiệu thay cho mã; threshold là ngưỡng của ký hiệu.
Chỉ ghi nhãn, chữ, nguồn câu và chỗ AI sửa; không ghi ảnh, landmark hay token. Lỗi ghi không làm mất ký hiệu.
"""
import csv
import logging
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)
FIELDS = ("time", "session", "kind", "phrase", "label", "text", "words", "candidates", "source", "confidence",
          "corrections", "candidates_named", "threshold")


class RecognitionLog:
    def __init__(self, path, max_bytes=5000000):
        self._path, self._max_bytes = Path(path), max_bytes
        self._lock = threading.Lock()
        self._header_checked = False

    def _old_header(self):
        """File cũ có tiêu đề khác (trước khi thêm cột): đổi sang .old.csv để cột không bị lệch."""
        try:
            with open(self._path, encoding="utf-8", newline="") as stream:
                return next(csv.reader(stream), None) != list(FIELDS)
        except (OSError, UnicodeDecodeError):
            return False

    def write(self, kind, session, phrase=None, label="", text="", words=(), candidates=(), source="",
              confidence="", corrections=(), candidates_named="", threshold=""):
        row = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "session": (session or "")[:8],
            "kind": kind,
            "phrase": "" if phrase is None else phrase,
            "label": label,
            "text": text,
            "words": " | ".join(words),
            # ứng viên của bộ nhận diện: "K01 0.62; K03 0.31"
            "candidates": "; ".join("%s %.2f" % (code, p) for code, p in candidates),
            "source": source,
            "confidence": confidence,
            "corrections": "; ".join("%s->%s" % (c.get("from", ""), c.get("to", "")) for c in corrections),
            # cùng ứng viên nhưng ghi tên: "Khó thở 0.72; Đau bụng 0.18"
            "candidates_named": candidates_named,
            "threshold": threshold,
        }
        try:
            with self._lock:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                if self._path.exists() and (self._path.stat().st_size > self._max_bytes
                                            or not self._header_checked and self._old_header()):
                    self._path.replace(self._path.with_suffix(".old.csv"))
                self._header_checked = True
                new = not self._path.exists()
                with open(self._path, "a", encoding="utf-8", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=FIELDS)
                    if new:
                        writer.writeheader()
                    writer.writerow(row)
        except OSError as exc:
            log.warning("recognition_log_failed %s", type(exc).__name__)
