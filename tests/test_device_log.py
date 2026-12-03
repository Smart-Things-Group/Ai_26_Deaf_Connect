"""So với tensor và logit ghi từ điện thoại Android thật (chỉ đọc; bỏ qua nếu không có log).

Đặt biến DEAF_CONNECT_DEVICE_LOG để dùng log khác.
"""
import os
import re
import unittest
from pathlib import Path

import numpy as np

from server.recognition.classifier import load_classifier
from server.recognition.resampler import resample
from server.recognition.segmenter import Sample

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT.parent / "android_app" / "build" / "relaxed-sign" / "live.log"
LOG = Path(os.environ.get("DEAF_CONNECT_DEVICE_LOG", str(DEFAULT)))


def floats(text):
    return np.array(text.split(","), np.float32)


@unittest.skipUnless(LOG.is_file(), "NOT_RUN: không có log thiết bị")
class DeviceLogTest(unittest.TestCase):
    def test_same_source_samples_give_same_tensor_label_and_logits(self):
        raw = LOG.read_bytes()
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")
        sources, tensors = {}, {}
        for m in re.finditer(r"source id=(\S+) sourceAtMs=(\d+) values=\[(.*?)\]", text):
            sources.setdefault(m[1], []).append(Sample(int(m[2]), floats(m[3]), True, 0.0))
        for m in re.finditer(r"tensor id=(\S+) row=(\d+) sourceAtMs=(\d+) values=\[(.*?)\]", text):
            tensors.setdefault(m[1], {})[int(m[2])] = (int(m[3]), floats(m[4]))
        results = re.findall(r"inference id=(\S+).*? logits=\[(.*?)\].*? top1=(\S+)", text)
        self.assertGreater(len(results), 0)
        classifier = load_classifier(ROOT / "server" / "models", "sign_candidate")
        for region, logits, label in results:
            times, tensor = resample(sources[region])
            rows = [tensors[region][i] for i in range(30)]
            self.assertEqual(times.tolist(), [row[0] for row in rows])
            np.testing.assert_array_equal(tensor, np.stack([row[1] for row in rows]))
            np.testing.assert_allclose(classifier.logits(tensor), floats(logits), atol=1e-5)
            self.assertEqual(classifier.predict(times, tensor).label, label)


if __name__ == "__main__":
    unittest.main()
