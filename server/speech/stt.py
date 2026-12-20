"""Lời nói tiếng Việt -> chữ, chạy hẳn trên máy (sherpa-onnx, Zipformer 30M int8) cho Mic của màn Hội thoại.

Model luôn cố ra chữ, kể cả từ tiếng ồn (189/200 tiếng ồn thật ra chữ giả), và tự thêm từ khi quanh câu có im lặng dài.
Vì vậy Silero VAD phải thấy giọng người trước, và chỉ phần có tiếng nói được đưa vào model.

Âm thanh chỉ ở trong bộ nhớ: không gửi ra Internet, không ghi tệp, không ghi log (kể cả chữ nhận được).
Cài: pip install -r requirements-voice.txt, rồi python -m server.tools.setup_voice (tải model một lần).
"""
import logging

import numpy as np

from .worker import THREADS, SpeechWorker, free_memory_mb

log = logging.getLogger(__name__)
MODEL_NAME = "zipformer-vi-30M-int8"
FILES = ("encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx", "tokens.txt")
VAD_FILE = "silero_vad.onnx"
RATE = 16000
VAD_THRESHOLD = 0.7
MIN_SPEECH_S = 0.1
MAX_GAIN = 20
MARGIN = int(0.3 * RATE)   # im lặng giữ lại mỗi bên: 0,3 s ít sai nhất trong 0 / 0,1 / 0,3 / 0,8
MAX_SECONDS = 12      # trang cắt câu ở 10 giây; câu dài hơn làm RAM tăng nhanh
MIN_FREE_MB = 800     # thiếu RAM thì không nạp, để nhận diện ký hiệu vẫn chạy


class OfflineRecognizer:
    def __init__(self, folder, worker=None, load=None, detect=None, free_mb=free_memory_mb):
        self._folder, self._worker = folder, worker or SpeechWorker()
        self._load, self._free_mb = load or _load_sherpa, free_mb
        self._detect = detect
        self._model = None

    @property
    def ready(self):
        return self._model is not None

    def start(self):
        self._worker.start(self._prepare)

    def _prepare(self):
        try:
            free = self._free_mb()
            if free is not None and free < MIN_FREE_MB:
                log.warning("Offline speech recognition OFF: only %d MB RAM free, needs %d", free, MIN_FREE_MB)
                return
            model = self._load(self._folder)
            if self._detect is None:
                self._detect = _load_vad(self._folder / VAD_FILE)
            _recognize(model, np.zeros(RATE, np.float32))  # lần đầu chậm hơn
            self._model = model
            log.info("Offline speech recognition ready: %s", self._folder.name)
        except Exception as exc:
            log.warning("Offline speech recognition unavailable (%s); typing still works", type(exc).__name__)

    def text(self, pcm, rate):
        """pcm: int16 little-endian, một kênh. Trả "" nếu không có giọng người."""
        return self._worker.run(self._text, pcm, rate)

    def _text(self, pcm, rate):
        samples = resample(np.frombuffer(pcm, "<i2").astype(np.float32) / 32768, rate)
        # Micro xa hoặc nhỏ tiếng: đưa về cùng mức, nếu không VAD bỏ mất lời nói (7/276 câu FLEURS).
        samples = samples * min(MAX_GAIN, 0.5 / max(float(np.abs(samples).max()), 1e-4))
        spans = self._detect(samples)
        if sum(end - start for start, end in spans) < MIN_SPEECH_S * RATE:
            return ""
        return _recognize(self._model, samples[max(0, spans[0][0] - MARGIN):spans[-1][1] + MARGIN])


def resample(samples, rate):
    """Về 16 kHz bằng FFT (bỏ phần trên 8 kHz nên không bị chồng phổ)."""
    if rate == RATE:
        return samples
    size = round(len(samples) * RATE / rate)
    spectrum = np.fft.rfft(samples)[:size // 2 + 1]
    return (np.fft.irfft(spectrum, size) * size / len(samples)).astype(np.float32)


def _recognize(model, samples):
    stream = model.create_stream()
    stream.accept_waveform(RATE, samples)
    model.decode_stream(stream)
    text = " ".join(stream.result.text.lower().split())  # model trả chữ IN HOA, không dấu câu
    return text[:1].upper() + text[1:] if any(c.isalpha() for c in text) else ""


def _load_sherpa(folder):
    import sherpa_onnx

    paths = [folder / name for name in FILES]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path.name)
    encoder, decoder, joiner, tokens = map(str, paths)
    return sherpa_onnx.OfflineRecognizer.from_transducer(encoder=encoder, decoder=decoder, joiner=joiner, tokens=tokens,
                                                         num_threads=THREADS)


def _load_vad(path):
    import sherpa_onnx

    if not path.is_file():
        raise FileNotFoundError(path.name)
    config = sherpa_onnx.VadModelConfig()
    config.silero_vad.model = str(path)
    config.silero_vad.threshold = VAD_THRESHOLD
    config.silero_vad.min_silence_duration = config.silero_vad.min_speech_duration = 0.1
    config.sample_rate = RATE
    vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=MAX_SECONDS * 2)

    def detect(samples):
        """Các khoảng (đầu, cuối) có giọng người, tính bằng số mẫu."""
        vad.reset()
        for start in range(0, len(samples) - 511, 512):
            vad.accept_waveform(samples[start:start + 512])
        vad.flush()
        spans = []
        while not vad.empty():
            spans.append((vad.front.start, vad.front.start + len(vad.front.samples)))
            vad.pop()
        return spans

    return detect
