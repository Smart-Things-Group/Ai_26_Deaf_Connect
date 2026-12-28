"""Tạo MP3 trong luồng riêng; lỗi TTS không ảnh hưởng tới nhận diện.

Từ/câu cố định được lưu trên đĩa. Câu mới (do Gemini hoặc do ghép từ) có thể chứa thông tin
sức khỏe, nên chỉ giữ trong bộ nhớ và nội dung của nó không được ghi vào log.
"""
import asyncio
import hashlib
import logging
import threading
import time
from collections import OrderedDict, deque
from pathlib import Path

log = logging.getLogger(__name__)
VOICE = "vi-VN-HoaiMyNeural"
TIMEOUT_S = 20
MAX_MEMORY = 32
MAX_WAITING = 8
SENTENCE_ATTEMPTS = 2


def edge_synthesize(text):
    """Gọi dịch vụ edge-tts (cần Internet; gửi nội dung câu ra dịch vụ ngoài)."""
    import edge_tts

    async def collect():
        data = bytearray()
        async for chunk in edge_tts.Communicate(text, VOICE).stream():
            if chunk["type"] == "audio":
                data += chunk["data"]
        return bytes(data)

    async def bounded():
        return await asyncio.wait_for(collect(), TIMEOUT_S)

    return asyncio.run(bounded())


def edge_synthesize_retry(text, attempts=3, pause_s=0.4, synthesize=None, sleep=time.sleep):
    """Nút đọc câu (/v1/voice/say): dịch vụ Edge hay trả "không có âm thanh" ngẫu nhiên với cùng một câu
    (đo 11-12 trên laptop: thử lại thường được). Thử tối đa `attempts` lần rồi mới báo lỗi."""
    synthesize = synthesize or edge_synthesize
    for attempt in range(attempts):
        try:
            return synthesize(text)
        except Exception:
            if attempt == attempts - 1:
                raise
            log.info("voice_retry attempt=%d", attempt + 1)
            sleep(pause_s)


def is_mp3(data):
    return len(data) > 500 and (data[:3] == b"ID3" or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0))


def audio_id(text, voice=VOICE):
    return hashlib.sha256((voice + "\n" + text).encode("utf-8")).hexdigest()[:32]


class AudioStore:
    def __init__(self, fixed_texts, folder, synthesize=edge_synthesize, retry_s=60.0, voice=VOICE):
        self._voice = voice
        self._fixed = {audio_id(text, voice): text for text in fixed_texts}
        self._folder = Path(folder)
        self._synthesize = synthesize
        self._retry_s = retry_s
        self._condition = threading.Condition()
        self._fixed_ready = {}
        self._memory = OrderedDict()   # câu mới đã có MP3, bỏ câu cũ nhất khi đầy
        self._waiting = OrderedDict()  # câu mới đang chờ: id -> câu
        self._working = None           # id câu mới đang được tạo
        self._fixed_todo = deque(self._fixed)
        self._next_retry = 0.0
        self._stopping = False
        self._unavailable = False      # thiếu hẳn gói giọng (exe không đóng gói Edge): thử lại cũng vô ích

    def start(self):
        threading.Thread(target=self._run, name="tts", daemon=True).start()

    def stop(self):
        with self._condition:
            self._stopping = True
            self._condition.notify()

    @property
    def size(self):
        with self._condition:
            return len(self._memory) + len(self._waiting) + (self._working is not None)

    def request(self, text):
        """Xếp câu vào hàng chờ và trả về đường dẫn ngay, không đợi tạo xong."""
        name = audio_id(text, self._voice)
        with self._condition:
            if name in self._memory:
                self._memory.move_to_end(name)
            elif name not in self._fixed and name not in self._waiting and name != self._working:
                self._waiting[name] = text
                if len(self._waiting) > MAX_WAITING:
                    self._waiting.popitem(last=False)
                self._condition.notify()
        return "/v1/audio/%s.mp3" % name

    def lookup(self, name):
        """Trả về (có biết âm thanh này không, MP3 hoặc None nếu đang tạo)."""
        with self._condition:
            data = self._fixed_ready.get(name) or self._memory.get(name)
            return name in self._fixed or name in self._waiting or name == self._working or data is not None, data

    def _next(self):
        """Chọn việc tiếp theo; câu mới luôn đi trước âm thanh cố định."""
        with self._condition:
            while not self._stopping:
                if self._waiting:
                    name, text = self._waiting.popitem(last=False)
                    self._working = name
                    return name, text
                wait = self._next_retry - time.monotonic()
                if self._fixed_todo and wait <= 0:
                    name = self._fixed_todo.popleft()
                    return name, self._fixed[name]
                self._condition.wait(wait if self._fixed_todo else None)
        return None

    def _run(self):
        failed = []
        while True:
            job = self._next()
            if job is None:
                return
            name, text = job
            if name not in self._fixed:
                self._make_sentence(name, text)
                continue
            if not self._make_fixed(name, text):
                failed.append(name)
            with self._condition:
                if not self._fixed_todo and failed:
                    self._fixed_todo.extend(failed)
                    failed = []
                    self._next_retry = time.monotonic() + self._retry_s

    def _missing_module(self, exc):
        """Gói giọng không có trong bản đang chạy: ghi MỘT dòng, bỏ hàng chờ âm thanh cố định, không thử lại mỗi phút
        (trước đây 64 dòng cảnh báo mỗi phút làm log đầy và đẩy mất các dòng khởi động như .env)."""
        with self._condition:
            first, self._unavailable = not self._unavailable, True
            self._fixed_todo.clear()
        if first:
            log.warning("tts_unavailable: module %s is not installed, so pre-made sentence audio is off; "
                        "text, signing and offline voice still work", getattr(exc, "name", None) or "?")

    def _create(self, text):
        data = self._synthesize(text)
        if not is_mp3(data):
            raise ValueError("not MP3")
        return data

    def _make_sentence(self, name, text):
        data = None
        for _ in range(0 if self._unavailable else SENTENCE_ATTEMPTS):
            try:
                data = self._create(text)
                break
            except ModuleNotFoundError as exc:
                self._missing_module(exc)
                break
            except Exception as exc:
                log.warning("tts_failed id=%s type=%s; text still works", name[:8], type(exc).__name__)
            if self._stopping:
                break
        with self._condition:
            self._working = None
            if data is not None:
                self._memory[name] = data
                while len(self._memory) > MAX_MEMORY:
                    self._memory.popitem(last=False)

    def _make_fixed(self, name, text):
        path = self._folder / (name + ".mp3")
        try:
            data = path.read_bytes() if path.is_file() else b""
            if not is_mp3(data):
                data = self._create(text)
                if self._stopping:
                    return True  # đang tắt server thì không ghi file nữa
                self._folder.mkdir(parents=True, exist_ok=True)
                partial = path.with_suffix(".part")
                partial.write_bytes(data)
                partial.replace(path)
            with self._condition:
                self._fixed_ready[name] = data
            return True
        except ModuleNotFoundError as exc:
            self._missing_module(exc)
            return True   # không phải lỗi tạm thời: không xếp vào hàng thử lại
        except Exception as exc:
            log.warning("tts_failed id=%s type=%s; text still works", name[:8], type(exc).__name__)
            return False
