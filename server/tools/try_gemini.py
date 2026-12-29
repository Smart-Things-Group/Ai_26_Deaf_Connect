"""Thử Gemini trên laptop, không cần robot hay camera: python -m server.tools.try_gemini K01 K10

Dùng đúng phần ghép câu, thời hạn và kiểm tra câu trả về của server. Mỗi lần thử từ 2 từ trở lên gửi
mã và chữ của các từ đó tới Google. Lệnh này không thử camera, nhận diện hay âm thanh.
"""
import argparse
import logging
import sys
import time

from ..config import DEFAULTS, ENV_PATH, MODELS_PATH
from ..language.composer import Word, k12_composer
from ..language.gemini import GeminiWriter, load_settings
from ..recognition.classifier import load_classifier

MAX_WORDS = 8


def compose(labels, texts, writer):
    """Ghép các mã từ thành câu như server; báo ValueError nếu mã sai, trước khi gửi bất cứ gì."""
    labels = [label.upper() for label in labels]
    unknown = [label for label in labels if label not in texts]
    if unknown:
        raise ValueError("mã không hợp lệ: " + ", ".join(unknown))
    if not 1 <= len(labels) <= MAX_WORDS:
        raise ValueError("cần từ 1 đến %d từ" % MAX_WORDS)
    composer = k12_composer(writer, pause_s=0, max_words=MAX_WORDS)
    for label in labels:
        composer.add(Word(label, texts[label], 0, 0, 0), time.monotonic())
    while True:
        finished = composer.tick(time.monotonic(), False)
        if finished:
            return finished[0]
        time.sleep(0.02)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    texts = load_classifier(MODELS_PATH, DEFAULTS["model"]).texts
    parser = argparse.ArgumentParser(prog="python -m server.tools.try_gemini",
                                     description="Try Gemini with recognised words, without a camera")
    parser.add_argument("labels", nargs="*", help="word codes in signing order, for example: K01 K10")
    args = parser.parse_args()
    if not args.labels:
        print("Các mã từ:")
        for label, text in texts.items():
            print("  %s  %s" % (label, text))
        print("Ví dụ: python -m server.tools.try_gemini K01 K10")
        return 0

    settings = load_settings(ENV_PATH)
    if settings is None:
        print("Gemini đang TẮT: kiểm tra key, tên model và GEMINI_DATA_PROCESSING_APPROVED trong server/.env")
        return 2
    # In lý do câu bị từ chối (không in key).
    logging.basicConfig(level=logging.INFO, format="Log:       %(message)s", stream=sys.stdout)
    writer = GeminiWriter(*settings)
    writer.start()
    started = time.monotonic()
    try:
        sentence = compose(args.labels, texts, writer)
    except ValueError as exc:
        print("LỖI: %s" % exc)
        return 2
    finally:
        writer.stop()
    meaning = {"gemini": "câu do Gemini viết", "template": "câu theo mẫu trên laptop, KHÔNG gọi Gemini", "word": "chỉ có một từ nên KHÔNG gọi Gemini",
               "words": "KHÔNG dùng được câu của Gemini, giữ nguyên các từ (xem Log; không có Log là quá 3,5 giây)"}
    print("Từ gốc:    " + " · ".join(word.text for word in sentence.words))
    print("Kết quả:   " + sentence.text)
    print("Nguồn:     %s (%s)" % (sentence.source, meaning[sentence.source]))
    print("Thời gian: %.1f giây" % (time.monotonic() - started))
    return 0


if __name__ == "__main__":
    sys.exit(main())
