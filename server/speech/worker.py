"""Một luồng duy nhất, ưu tiên thấp, cho mọi việc giọng nói chạy trên máy (đọc và nghe).

Trên Jetson, CPU là nút thắt của nhận diện ký hiệu. Vì vậy giọng nói chỉ chạy từng việc một, tối đa THREADS nhân,
và nhường CPU cho nhận diện (nice trên Linux; chỉ áp cho luồng này, không áp cho luồng nhận ảnh).
"""
import os
import threading
from concurrent.futures import ThreadPoolExecutor

THREADS = 2
NICE = 10


class SpeechBusy(Exception):
    pass


def _low_priority():
    if hasattr(os, "setpriority"):  # Linux: luồng con của ONNX tạo từ đây cũng kế thừa
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), NICE)
        except OSError:
            pass


class SpeechWorker:
    def __init__(self, waiting=4):
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="speech", initializer=_low_priority)
        self._slots = threading.BoundedSemaphore(waiting)

    def start(self, job):
        """Xếp việc nạp model, không chờ."""
        self._pool.submit(job)

    def run(self, job, *args):
        if not self._slots.acquire(blocking=False):
            raise SpeechBusy()
        try:
            return self._pool.submit(job, *args).result()
        finally:
            self._slots.release()


def free_memory_mb():
    """RAM còn dùng được (Linux); None nếu không biết."""
    try:
        with open("/proc/meminfo", encoding="ascii") as file:
            for line in file:
                if line.startswith("MemAvailable"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return None
