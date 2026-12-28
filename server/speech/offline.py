"""Giọng đọc chạy hẳn trên máy (Piper, vi_VN-vais1000) cho Mô tả triệu chứng, Hội thoại và Nhận diện ký hiệu.

Không gửi ra Internet, không ghi tệp, không ghi log. Riêng Mô tả triệu chứng không bao giờ thay bằng giọng cloud khi lỗi.
Cài: pip install -r requirements-voice.txt, rồi python -m server.tools.setup_voice (tải model một lần).
"""
import io
import logging
import os
import wave

from .worker import THREADS, SpeechBusy, SpeechWorker

log = logging.getLogger(__name__)
MODEL_NAME = "vi_VN-vais1000-medium.onnx"
MAX_TEXT = 800


def _slow_scale():
    """Câu nhanh của bệnh nhân đọc chậm hơn (chủ dự án 28-12-2026). 1,0 = tốc độ gốc của giọng; đổi bằng
    DEAFCONNECT_SLOW_LENGTH_SCALE (từ 1,0 đến 2,0)."""
    try:
        return min(2.0, max(1.0, float(os.environ.get("DEAFCONNECT_SLOW_LENGTH_SCALE", "1.5"))))
    except ValueError:
        return 1.5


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

    def wav(self, text, slow=False):
        return self._worker.run(_synthesize, self._voice, text, _slow_scale() if slow else None)


def _config(length_scale):
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        try:
            from piper import SynthesisConfig
        except ImportError:   # chưa cài Piper (chỉ gặp khi chạy test với giọng giả)
            from types import SimpleNamespace as SynthesisConfig
    return SynthesisConfig(length_scale=length_scale)


def _synthesize(voice, text, length_scale=None):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        if length_scale is None:
            voice.synthesize_wav(text, out)
        else:
            voice.synthesize_wav(text, out, syn_config=_config(length_scale))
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
