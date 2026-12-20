"""Giọng đọc chạy hẳn trên máy (Piper, vi_VN-vais1000) cho Mô tả triệu chứng, Hội thoại và Nhận diện ký hiệu.

Không gửi ra Internet, không ghi tệp, không ghi log. Riêng Mô tả triệu chứng không bao giờ thay bằng giọng cloud khi lỗi.
Cài: pip install -r requirements-voice.txt, rồi python -m server.tools.setup_voice (tải model một lần).
"""
import io
import logging
import wave

from .worker import THREADS, SpeechBusy, SpeechWorker

log = logging.getLogger(__name__)
MODEL_NAME = "vi_VN-vais1000-medium.onnx"
MAX_TEXT = 800


VoiceBusy = SpeechBusy


class OfflineVoice:
    def __init__(self, model_path, load=None, worker=None):
        self._path, self._load = model_path, load or _load_piper
        self._voice = None
        self._worker = worker or SpeechWorker()

    @property
    def ready(self):
        return self._voice is not None

    def start(self):
        """Nạp model ở luồng riêng để server không phải chờ."""
        self._worker.start(self._prepare)

    def _prepare(self):
        try:
            voice = self._load(self._path)
            _synthesize(voice, "Xin chào.")   # lần đọc đầu chậm hơn nhiều, chạy trước khi người dùng bấm
            self._voice = voice
            log.info("Offline voice ready: %s", self._path.name)
        except Exception as exc:
            log.warning("Offline voice unavailable (%s); text still works", type(exc).__name__)

    def wav(self, text):
        return self._worker.run(_synthesize, self._voice, text)


def _synthesize(voice, text):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        voice.synthesize_wav(text, out)
    return buffer.getvalue()


def _load_piper(path):
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    if not path.is_file():
        raise FileNotFoundError(path.name)
    import onnxruntime

    voice = PiperVoice.load(str(path))
    options = onnxruntime.SessionOptions()   # Piper mặc định dùng mọi nhân CPU: giới hạn lại
    options.intra_op_num_threads = THREADS
    voice.session = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
    return voice
