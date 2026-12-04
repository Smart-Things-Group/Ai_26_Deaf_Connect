"""Kiểm tra nhãn K01-K12 trên chính máy đang chạy: python -m server.tools.check_labels

So 4 nơi phải khớp nhau: thứ tự nhãn trong metadata model, nhãn và chữ server hiện, nghĩa dùng cho câu mẫu/AI,
và chạy chính file ONNX trên tensor đối chiếu (parity.npz) để xem mỗi nhãn ra đúng chỉ số không.
Chỉ đọc, không đổi gì. Bảng ảnh động tác (docs/sign_reference/index.html) chỉ có trên máy đã tạo nó.
"""
import json
from pathlib import Path

import numpy as np

from ..config import MODELS_PATH, ROOT
from ..language import templates
from ..recognition.classifier import load_classifier


def main():
    meta = json.loads((Path(MODELS_PATH) / "k12_v11" / "candidate_metadata.json").read_text(encoding="utf-8"))
    classifier = load_classifier(MODELS_PATH, "k12_v11")
    labels, meanings = meta["labels"], meta["meanings"]
    problems = []
    print("  thứ tự  nhãn   metadata      server hiện   câu mẫu/AI")
    for index, label in enumerate(labels):
        server_text = classifier.texts.get(label, "-")
        template_text = templates.MEANINGS.get(label, "-")
        ok = label == "UNKNOWN" or meanings.get(label) == server_text == template_text
        problems += [] if ok else [label]
        print("  %5d   %-7s %-13s %-13s %-13s %s" % (index, label, meanings.get(label, "-"), server_text, template_text,
                                                     "" if ok else "<-- LỆCH"))
    if list(classifier.labels) != labels:
        problems.append("thứ tự nhãn server khác metadata")
    # Tensor đối chiếu (PyTorch lúc xuất model): ONNX đang chạy phải ra đúng nhãn, theo đúng thứ tự trên.
    with np.load(Path(MODELS_PATH) / "k12_v11" / "parity.npz") as data:
        cases = list(zip(data["x"], data["probabilities"]))
    agree, seen = 0, []
    for x, expected in cases:
        got = int(np.argmax(classifier.probabilities(x)))
        agree += got == int(np.argmax(expected))
        seen.append(labels[int(np.argmax(expected))])
    print("\nONNX trên %d tensor đối chiếu: %d/%d ra đúng nhãn (các nhãn có trong tensor: %s); sai số lớn nhất %.2g"
          % (len(cases), agree, len(cases), ", ".join(sorted(set(seen))), classifier.check_parity()))
    if agree != len(cases):
        problems.append("ONNX lệch tensor đối chiếu")
    reference = ROOT / "docs" / "sign_reference" / "index.html"
    print("\nBảng ảnh động tác:", reference if reference.exists() else "không có trên máy này (chỉ tạo trên laptop)")
    print("\nKẾT QUẢ:", "PASS, nhãn khớp ở mọi nơi" if not problems else "LỖI: " + ", ".join(problems))


if __name__ == "__main__":
    main()
