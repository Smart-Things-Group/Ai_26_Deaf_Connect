"""Đồ dùng chung: tracker/model giả lập thay phần chậm, còn phân đoạn và phiên là mã thật."""
import threading
import time

import numpy as np

from server.recognition.classifier import Prediction
from server.recognition.resampler import resample

STEP_MS = 140


class ScriptedTracker:
    """"JPEG" thử nghiệm là vị trí tay dạng chữ, ví dụ b"0.25"; b"none" là không thấy tay."""

    def __init__(self, gate=None):
        self.gate = gate
        self.closed = False
        self.tracked = []

    def track(self, jpeg, timestamp_ms):
        if self.gate:
            self.gate.wait(5)
        if jpeg == b"crash":
            raise RuntimeError("simulated tracker crash")
        self.tracked.append(timestamp_ms)
        x = np.zeros(126, np.float32)
        if jpeg.startswith(b"both:"):
            x[:] = float(jpeg[5:])
        elif jpeg != b"none":
            x[:63] = float(jpeg)
        return x

    def close(self):
        self.closed = True


class ScriptedClassifier:
    texts = {"G01": "Xin chào.", "G02": "Bạn tên gì?"}
    composes = False
    rolling = False
    resample = staticmethod(resample)

    def __init__(self, *labels):
        self.labels = list(labels) or ["G01"]
        self.calls = 0

    def predict(self, times, tensor):
        label = self.labels[min(self.calls, len(self.labels) - 1)]
        self.calls += 1
        return None if label is None else Prediction(label, [0.0, 0.0, 0.0])


def sign_frames(start_ms, step=STEP_MS):
    """Một lần ký: giơ tay đứng yên, chuyển động 5 mẫu, rồi nghỉ 4 mẫu."""
    positions = [.20, .20, .23, .26, .29, .32, .35, .35, .35, .35, .35]
    return [(start_ms + i * step, b"%.2f" % p) for i, p in enumerate(positions)]


def wait_until(condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        threading.Event().wait(0.005)
    return False
