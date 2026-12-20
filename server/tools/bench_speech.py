"""Đo xem máy này (Jetson) có gánh được giọng đọc và nhận lời nói offline không.

python -m server.tools.bench_speech                    # RAM và thời gian đọc/nghe
python -m server.tools.bench_speech --video a.mp4      # thêm: tốc độ nhận diện ký hiệu khi đọc/nghe chạy cùng lúc

Câu để nghe do chính giọng đọc tạo ra nên không cần micro; vì vậy số này đo tải, KHÔNG đo độ chính xác với người thật.
Phần --video là trường hợp xấu nhất: đọc và nghe chạy liên tục không nghỉ trong khi một người đang ký.
"""
import argparse
import io
import json
import platform
import threading
import time
import wave

from ..config import MODELS_PATH
from ..speech.offline import MODEL_NAME as VOICE, OfflineVoice
from ..speech.stt import MODEL_NAME as STT, OfflineRecognizer
from ..speech.worker import SpeechWorker, free_memory_mb

TEXT = "Tôi bị đau bụng từ hôm qua, bây giờ vẫn còn đau và buồn nôn."


def memory_mb():
    try:
        with open("/proc/self/status", encoding="ascii") as file:
            return next(int(line.split()[1]) // 1024 for line in file if line.startswith("VmRSS"))
    except OSError:
        return None  # chỉ đo được trên Linux


def main():
    parser = argparse.ArgumentParser(prog="python -m server.tools.bench_speech")
    parser.add_argument("--video", help="video người ký, để đo nhận diện khi giọng nói chạy cùng")
    parser.add_argument("--model", default="k16_a6")
    parser.add_argument("--frames", type=int, default=300)
    args = parser.parse_args()
    report = {"machine": platform.node(), "platform": platform.platform(), "free_mb_before": free_memory_mb(), "rss_mb_before": memory_mb()}
    worker = SpeechWorker()
    voice = OfflineVoice(MODELS_PATH / "piper" / VOICE, worker=worker)
    recognizer = OfflineRecognizer(MODELS_PATH / STT, worker=worker)
    worker.run(voice._prepare)
    report["rss_mb_voice"] = memory_mb()
    worker.run(recognizer._prepare)
    report["rss_mb_voice_stt"] = memory_mb()
    if not voice.ready or not recognizer.ready:
        raise SystemExit("chưa nạp được: giọng đọc %s, nhận lời nói %s" % (voice.ready, recognizer.ready))

    def turn():
        start = time.perf_counter()
        wav = voice.wav(TEXT)
        spoken = time.perf_counter()
        with wave.open(io.BytesIO(wav)) as audio:
            pcm, rate = audio.readframes(audio.getnframes()), audio.getframerate()
        text = recognizer.text(pcm, rate)
        return {"audio_s": round(len(pcm) / 2 / rate, 1), "speak_s": round(spoken - start, 2),
                "recognize_s": round(time.perf_counter() - spoken, 2), "heard": text}

    report["turns"] = [turn() for _ in range(5)]
    report["rss_mb_after"], report["free_mb_after"] = memory_mb(), free_memory_mb()
    if args.video:
        from .bench_recognition import grab, run

        frames = grab(args.video, args.frames)
        report["sign_alone"] = run(args.model, frames, 30)
        stop, turns = threading.Event(), []

        def talk():
            while not stop.is_set():
                turns.append(turn())

        thread = threading.Thread(target=talk)
        thread.start()
        report["sign_with_speech"] = run(args.model, frames, 30)
        stop.set()
        thread.join()
        report["turns_during_sign"] = len(turns)
        report["turn_during_sign_max_s"] = max(t["speak_s"] + t["recognize_s"] for t in turns)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
