"""Trace JSON (mỗi dòng một sự kiện) để truy nguyên từ ảnh tới câu.

Mốc *_ms có chữ "source" là đồng hồ robot. mono_ms, received_ms, started_ms là đồng hồ đơn điệu của laptop.
Không trừ hai đồng hồ cho nhau. wall_ms (giờ laptop) dùng để khớp với video quay ngoài.
Không ghi ảnh, landmark, token, key hay nội dung câu; chỉ ghi mã từ.
"""
import json
import logging
import logging.handlers
import math
import time

log = logging.getLogger("server.trace")
errors = logging.getLogger("server.trace_errors")  # không phải con của server.trace: đi vào server.log


def now_ms(at=None):
    return round((time.monotonic() if at is None else at) * 1000, 1)


def _plain(value):
    """Đổi kiểu của numpy sang kiểu Python."""
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(type(value).__name__)


def trace(event, **fields):
    """Chỉ để chẩn đoán: lỗi ở đây không bao giờ được làm mất một ký hiệu."""
    if not log.handlers:  # chưa bật trace
        return
    try:
        for name, value in fields.items():
            if isinstance(value, float):
                fields[name] = round(float(value), 5) if math.isfinite(value) else None
        line = json.dumps(dict({"event": event, "mono_ms": now_ms(), "wall_ms": int(time.time() * 1000)}, **fields),
                          ensure_ascii=False, separators=(",", ":"), default=_plain)
        log.info("%s", line)
    except Exception as exc:
        errors.warning("trace_failed event=%s type=%s", event, type(exc).__name__)


def enable(path, max_bytes=10000000, backups=4):
    """Giữ tối đa khoảng 50 MB rồi ghi đè phần cũ nhất."""
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    log.setLevel(logging.INFO)
    log.propagate = False
    log.addHandler(handler)
