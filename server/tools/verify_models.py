"""Kiểm tra file model của server: python -m server.tools.verify_models

Chỉ chứng minh model chạy đúng trên tensor cho trước, không chứng minh độ chính xác với camera.
"""
from pathlib import Path

from ..config import MODELS_PATH
from ..recognition.classifier import MODELS, HandoffError, preflight, sha256


def check_hashes(folder):
    folder = Path(folder)
    count = 0
    for line in (folder / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        expected, name = line.split(maxsplit=1)
        if sha256(folder / name) != expected.lower():
            raise HandoffError("SHA256 mismatch: " + name)
        count += 1
    return count


def main():
    print("PASS: %d SHA256 entries" % check_hashes(MODELS_PATH))
    for name in sorted(MODELS):
        classifier, error = preflight(MODELS_PATH, name)
        print("PASS: %s, %d labels, threshold %s, reference tensors max error %.3g"
              % (name, len(classifier.labels), classifier.threshold, error))
    print("PASS: MediaPipe version and HandLandmarker start")
    print("NOT_RUN: recognition accuracy on a real camera")


if __name__ == "__main__":
    main()
