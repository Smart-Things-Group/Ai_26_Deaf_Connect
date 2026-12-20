"""Giọng đọc và nhận lời nói trên máy cho Hội thoại / Nhận diện ký hiệu (--extras)."""
import http.client
import json
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from server.api.http_api import make_server
from server.speech.offline import OfflineVoice
from server.speech.stt import MIN_FREE_MB, OfflineRecognizer, resample
from server.speech.worker import SpeechBusy, SpeechWorker
from tests.test_extras import ready_voice

MP3 = b"ID3" + b"\0" * 2000
PCM = b"\1\0" * 16000


class FakeSherpa:
    def __init__(self, text="TÔI BỊ ĐAU  BỤNG"):
        self.text, self.heard = text, []

    def create_stream(self):
        stream = SimpleNamespace(result=SimpleNamespace(text=""))
        stream.accept_waveform = lambda rate, samples: self.heard.append((rate, len(samples)))
        return stream

    def decode_stream(self, stream):
        stream.result.text = self.text


def everything(samples):
    return [(0, len(samples))]


def ready_recognizer(model=None, detect=everything, **options):
    recognizer = OfflineRecognizer(Path("stt"), load=lambda folder: model or FakeSherpa(), detect=detect, free_mb=lambda: None, **options)
    recognizer._prepare()
    return recognizer


class BrokenVoice:
    ready = True

    def __init__(self, error):
        self.error = error

    def wav(self, text):
        raise self.error


class SpeechRouteTest(unittest.TestCase):
    def start(self, **options):
        server = make_server("127.0.0.1", 0, None, lambda name: (False, None), "token", web_root=Path("web"), **options)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def post(self, path, body, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        own = {"Origin": "http://127.0.0.1:%d" % self.port, "X-Requested-With": "DeafConnect"}
        conn.request("POST", path, body, {**own, **{k.replace("_", "-"): v for k, v in headers.items()}})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, response.getheader("X-Voice"), data

    def say(self, text="Tôi bị ho."):
        return self.post("/v1/voice/say", json.dumps({"text": text}))

    def test_conversation_uses_the_offline_voice_first(self):
        called = []
        self.start(extras=True, offline_voice=ready_voice(), nova_synth=called.append, voice_name="edge")
        for _ in range(12):   # không gọi dịch vụ ngoài nên không giới hạn 10 câu/phút
            status, voice, data = self.say()
            self.assertEqual((status, voice, data[:4]), (200, "offline", b"RIFF"))
        self.assertEqual(called, [])

    def test_offline_voice_works_without_any_online_voice(self):
        self.start(extras=True, offline_voice=ready_voice())
        self.assertEqual(self.say()[:2], (200, "offline"))

    def test_online_voice_is_the_fallback(self):
        not_loaded = OfflineVoice(Path("missing.onnx"))
        self.start(extras=True, offline_voice=not_loaded, nova_synth=lambda text: MP3, voice_name="edge")
        self.assertEqual(self.say(), (200, "edge", MP3))
        self.start(extras=True, offline_voice=BrokenVoice(OSError("x")), nova_synth=lambda text: MP3, voice_name="edge")
        with self.assertLogs("server.api.http_api", "WARNING") as logs:
            self.assertEqual(self.say("Tôi bị ho."), (200, "edge", MP3))
            self.assertNotIn("ho", logs.output[0].split("type=")[1])
        self.start(extras=True, offline_voice=BrokenVoice(SpeechBusy()), nova_synth=lambda text: MP3)
        self.assertEqual(self.say()[0], 429)

    def test_speech_to_text(self):
        model = FakeSherpa()
        self.start(extras=True, speech_recognizer=ready_recognizer(model))
        with self.assertNoLogs("server", "DEBUG"):
            status, _, data = self.post("/v1/speech/recognize", PCM, X_Sample_Rate="48000")
        self.assertEqual((status, json.loads(data)), (200, {"text": "Tôi bị đau bụng"}))
        self.assertEqual(model.heard[-1], (16000, 5333))

    def test_speech_rejects_bad_requests(self):
        self.start(extras=True, speech_recognizer=ready_recognizer())
        send = lambda body=PCM, **headers: self.post("/v1/speech/recognize", body, **{"X_Sample_Rate": "16000", **headers})[0]
        self.assertEqual(send(), 200)
        self.assertEqual(send(Origin="http://evil.example"), 403)
        self.assertEqual(send(X_Requested_With="x"), 403)
        self.assertEqual(send(X_Sample_Rate="96000"), 400)
        self.assertEqual(send(X_Sample_Rate="x"), 400)
        self.assertEqual(send(b"\0" * 100), 400)
        self.assertEqual(send(PCM + b"\0"), 400)
        self.assertEqual(send(Content_Length=str(16000 * 2 * 12 + 2)), 413)

    def test_speech_off(self):
        self.start(extras=True)
        self.assertEqual(self.post("/v1/speech/recognize", PCM, X_Sample_Rate="16000")[0], 503)
        self.start(speech_recognizer=ready_recognizer())   # không --extras (8090): đường này không tồn tại
        self.assertEqual(self.post("/v1/speech/recognize", PCM, X_Sample_Rate="16000")[0], 401)


class SpeechLoadTest(unittest.TestCase):
    def test_noise_never_becomes_text(self):
        model = FakeSherpa("KHÔNG")
        for spans in ([], [(8000, 8000 + 1599)]):
            recognizer = ready_recognizer(model, detect=lambda samples: spans)
            model.heard.clear()
            self.assertEqual((recognizer.text(PCM, 16000), model.heard), ("", []))

    def test_only_the_spoken_part_is_recognised(self):
        model = FakeSherpa()
        ready_recognizer(model, detect=lambda samples: [(6000, 7000), (8000, 10000)]).text(PCM, 16000)
        self.assertEqual(model.heard[-1], (16000, 10000 - 6000 + 2 * 4800))

    def test_resample_keeps_pitch_and_level(self):
        time_48k = np.arange(48000) / 48000
        got = resample(np.sin(2 * np.pi * 440 * time_48k).astype(np.float32), 48000)
        np.testing.assert_allclose(got, np.sin(2 * np.pi * 440 * np.arange(16000) / 16000), atol=1e-3)

    def test_low_memory_keeps_recognition_off(self):
        loaded = []
        recognizer = OfflineRecognizer(Path("stt"), load=loaded.append, free_mb=lambda: MIN_FREE_MB - 1)
        with self.assertLogs("server.speech.stt", "WARNING"):
            recognizer._prepare()
        self.assertEqual((recognizer.ready, loaded), (False, []))

    def test_one_job_at_a_time_and_a_short_queue(self):
        worker, active, seen = SpeechWorker(waiting=3), [], []

        def job():
            active.append(1)
            seen.append(len(active))
            time.sleep(0.1)
            active.pop()

        results = []

        def ask():
            try:
                worker.run(job)
                results.append("ok")
            except SpeechBusy:
                results.append("busy")

        threads = [threading.Thread(target=ask) for _ in range(5)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((max(seen), results.count("ok"), results.count("busy")), (1, 3, 2))


if __name__ == "__main__":
    unittest.main()
