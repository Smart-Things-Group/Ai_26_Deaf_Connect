"""Giao thức qua socket localhost thật và kho âm thanh TTS."""
import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from server.api.http_api import make_server
from server.recognition.hub import Hub
from server.speech.tts import AudioStore, audio_id
from tests.helpers import ScriptedClassifier, ScriptedTracker, sign_frames, wait_until

TOKEN = "unit-test-token"
MP3 = b"ID3" + b"\0" * 2000


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.audio = {}  # id -> MP3, None nghĩa là đang tạo
        self.hub = Hub(ScriptedClassifier("G01"), ScriptedTracker, sample_interval_ms=130,
                       speak=lambda text: "/v1/audio/abc.mp3")
        self.hub.start()
        self.server = make_server("127.0.0.1", 0, self.hub, self.lookup, TOKEN)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.hub.stop)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def lookup(self, name):
        return name in self.audio, self.audio.get(name)

    def call(self, method, path, body=None, token=TOKEN, connection=None, **headers):
        conn = connection or http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {name.replace("_", "-"): value for name, value in headers.items()}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        data = response.read()
        if connection is None:
            conn.close()
        if response.getheader("Content-Type", "").startswith("application/json"):
            data = json.loads(data.decode("utf-8"))
        return response.status, data

    def open(self, client="robot"):
        status, data = self.call("POST", "/v1/sessions", json.dumps({"client_id": client}))
        self.assertEqual(status, 201)
        return data["session_id"]

    def frame(self, session, seq, at, jpeg, after=0, age=10, **options):
        return self.call("POST", "/v1/sessions/%s/frames?after=%d" % (session, after), jpeg,
                         X_Frame_Seq=str(seq), X_Capture_Ms=str(at), X_Frame_Age_Ms=str(age), **options)

    def test_full_exchange_on_one_persistent_connection(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        session = self.open()
        for seq, (at, jpeg) in enumerate(sign_frames(1000)):
            status, data = self.frame(session, seq, at, jpeg, connection=conn)
            self.assertEqual((status, data["frame"]), (200, "queued"))
            self.assertTrue(wait_until(lambda: self.hub.processed == seq + 1))
        status, data = self.call("GET", "/v1/sessions/%s/events?after=0" % session, connection=conn)
        self.assertEqual((status, [e["text"] for e in data["events"]]), (200, ["Xin chào."]))
        self.assertEqual(data["events"][0]["audio"], "/v1/audio/abc.mp3")

    def test_retrying_the_same_frame_is_harmless(self):
        session = self.open()
        self.assertEqual(self.frame(session, 0, 1000, b"0.2")[1]["frame"], "queued")
        self.assertEqual(self.frame(session, 0, 1000, b"0.2")[1]["frame"], "duplicate")

    def test_frame_already_old_on_the_robot_is_dropped(self):
        session = self.open()
        self.assertEqual(self.frame(session, 0, 1000, b"0.2", age=501)[1]["frame"], "stale")
        self.assertEqual(self.hub.processed, 0)

    def test_token_is_required_everywhere_except_health(self):
        self.assertEqual(self.call("GET", "/v1/health", token=None)[0], 200)
        for token in (None, "wrong", "khóa-sai".encode("utf-8").decode("latin-1")):
            self.assertEqual(self.call("POST", "/v1/sessions", "{}", token=token)[0], 401)
            self.assertEqual(self.call("GET", "/v1/audio/G01.mp3", token=token)[0], 401)

    def test_unknown_session_returns_409_so_client_reopens(self):
        self.assertEqual(self.frame("old-session", 0, 1000, b"0.2")[0], 409)
        self.assertEqual(self.call("GET", "/v1/sessions/old-session/events")[0], 409)

    def test_second_robot_gets_423(self):
        self.open("robot-a")
        self.assertEqual(self.call("POST", "/v1/sessions", '{"client_id":"robot-b"}')[0], 423)

    def test_delete_session_lets_another_robot_in(self):
        session = self.open("robot-a")
        self.assertEqual(self.call("DELETE", "/v1/sessions/" + session)[0], 200)
        self.open("robot-b")

    def test_bad_requests_are_rejected_and_server_survives(self):
        session = self.open()
        path = "/v1/sessions/%s/frames" % session
        self.assertEqual(self.call("POST", path, b"x")[0], 400)
        self.assertEqual(self.frame(session, -1, 1000, b"x")[0], 400)
        self.assertEqual(self.frame(session, 1, 10 ** 30, b"x")[0], 400)
        self.assertEqual(self.frame(session, 1, 1000, b"x", age="nan")[0], 400)
        self.assertEqual(self.frame(session, 1, 1000, b"")[0], 400)
        for body in ("not json", "[]", '{"client_id":""}', '{"client_id":5}'):
            self.assertEqual(self.call("POST", "/v1/sessions", body)[0], 400)
        self.assertEqual(self.call("GET", "/v1/nothing")[0], 404)
        with socket.create_connection(("127.0.0.1", self.port), 5) as raw:
            raw.sendall(("POST %s HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer %s\r\n"
                         "Content-Length: 99999999\r\n\r\n" % (path, TOKEN)).encode())
            self.assertIn(b" 413 ", raw.recv(200))
        self.assertEqual(self.call("GET", "/v1/health")[0], 200)

    def test_port_already_in_use_reports_the_real_error(self):
        with self.assertRaises(OSError):
            make_server("127.0.0.1", self.port, self.hub, self.lookup, TOKEN)

    def test_idle_connection_does_not_block_other_requests(self):
        with socket.create_connection(("127.0.0.1", self.port), 5) as idle:
            idle.sendall(b"POST /v1/sessions HTTP/1.1\r\n")
            started = time.monotonic()
            self.open()
            self.assertLess(time.monotonic() - started, 1)

    def test_audio_is_503_until_ready_and_never_serves_other_files(self):
        self.audio["abc"] = None
        self.assertEqual(self.call("GET", "/v1/audio/abc.mp3")[0], 503)
        self.audio["abc"] = MP3
        self.assertEqual(self.call("GET", "/v1/audio/abc.mp3"), (200, MP3))
        for name in ("UNKNOWN.mp3", "../config.json", "..%2fconfig.json"):
            self.assertEqual(self.call("GET", "/v1/audio/" + name)[0], 404)


class AudioStoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "cache"
        self.calls = []

    def store(self, synthesize, fixed=("Xin chào.",), **options):
        store = AudioStore(fixed, self.folder, synthesize, **options)
        self.addCleanup(store.stop)
        store.start()
        return store

    @staticmethod
    def ready(store, text):
        return store.lookup(audio_id(text))[1]

    def synthesize(self, text):
        self.calls.append(text)
        return MP3

    def test_fixed_audio_is_cached_on_disk_and_reused(self):
        for _ in range(2):
            store = self.store(self.synthesize)
            self.assertTrue(wait_until(lambda: self.ready(store, "Xin chào.") == MP3))
        self.assertEqual(self.calls, ["Xin chào."])

    def test_new_sentence_is_spoken_but_never_written_to_disk(self):
        store = self.store(self.synthesize, fixed=())
        path = store.request("Tôi bị đau bụng.")
        self.assertEqual(path, "/v1/audio/%s.mp3" % audio_id("Tôi bị đau bụng."))
        self.assertTrue(wait_until(lambda: self.ready(store, "Tôi bị đau bụng.")))
        store.request("Tôi bị đau bụng.")
        time.sleep(0.1)
        self.assertEqual((self.calls, list(self.folder.glob("*"))), (["Tôi bị đau bụng."], []))

    def test_new_sentence_goes_before_remaining_fixed_audio(self):
        gate = threading.Event()
        self.addCleanup(gate.set)

        def synthesize(text):
            self.calls.append(text)
            gate.wait(5)
            return MP3

        store = self.store(synthesize, fixed=("A", "B", "C"))
        self.assertTrue(wait_until(lambda: self.calls == ["A"]))
        store.request("Câu mới")
        gate.set()
        self.assertTrue(wait_until(lambda: len(self.calls) == 4))
        self.assertEqual(self.calls[1], "Câu mới")

    def test_fixed_failure_is_retried_and_others_still_work(self):
        def synthesize(text):
            self.calls.append(text)
            if text == "A" and self.calls.count("A") < 3:
                raise OSError("network down")
            return MP3

        with self.assertLogs("server.speech.tts", "WARNING"):
            store = self.store(synthesize, fixed=("A", "B"), retry_s=0.02)
            self.assertTrue(wait_until(lambda: self.ready(store, "A") and self.ready(store, "B")))
        self.assertEqual(self.calls.count("A"), 3)

    def test_missing_voice_module_is_reported_once_and_never_retried(self):
        # Exe không đóng gói giọng Edge: trước đây 64 cảnh báo mỗi phút, mãi mãi (log đầy, mất dòng khởi động).
        def synthesize(text):
            self.calls.append(text)
            raise ModuleNotFoundError("No module named 'edge_tts'", name="edge_tts")

        with self.assertLogs("server.speech.tts", "WARNING") as logs:
            store = self.store(synthesize, fixed=("A", "B", "C"), retry_s=0.02)
            store.request("Câu mới.")
            self.assertTrue(wait_until(lambda: store.size == 0 and self.calls))
            time.sleep(0.3)    # nhiều lần chờ thử lại (0,02 s) nếu vẫn còn xếp hàng
        self.assertEqual(len(self.calls), 1, self.calls)
        self.assertEqual(len(logs.output), 1, logs.output)
        self.assertIn("tts_unavailable", logs.output[0])
        self.assertIn("edge_tts", logs.output[0])
        self.assertNotIn("Câu mới", logs.output[0])

    def test_failed_sentence_is_given_up_and_its_text_is_not_logged(self):
        def synthesize(text):
            self.calls.append(text)
            raise OSError("cannot speak " + text)

        with self.assertLogs("server.speech.tts", "WARNING") as logs:
            store = self.store(synthesize, fixed=())
            store.request("Nội dung riêng")
            self.assertTrue(wait_until(lambda: not store.lookup(audio_id("Nội dung riêng"))[0]))
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("Nội dung riêng", " ".join(logs.output))

    def test_non_mp3_result_is_never_cached(self):
        with self.assertLogs("server.speech.tts", "WARNING"):
            store = self.store(lambda text: self.calls.append(text) or b"<html>error</html>", retry_s=10)
            self.assertTrue(wait_until(lambda: self.calls))
            time.sleep(0.1)
        self.assertIsNone(self.ready(store, "Xin chào."))
        self.assertEqual(list(self.folder.glob("*")), [])

    def test_memory_and_queue_are_bounded_when_tts_hangs(self):
        release = threading.Event()
        self.addCleanup(release.set)
        store = self.store(lambda text: release.wait(10) and MP3, fixed=())
        for number in range(500):
            store.request("Câu %d" % number)
        self.assertLessEqual(store.size, 60)
        self.assertFalse(store.lookup(audio_id("Câu 100"))[0])
        self.assertEqual(store.lookup(audio_id("Câu 499")), (True, None))

    def test_hanging_tts_does_not_delay_recognition(self):
        release = threading.Event()
        self.addCleanup(release.set)
        store = self.store(lambda text: release.wait(10) and MP3)
        hub = Hub(ScriptedClassifier("G01"), ScriptedTracker, sample_interval_ms=130, speak=store.request)
        hub.start()
        self.addCleanup(hub.stop)
        session = hub.open_session("robot")
        for seq, (at, jpeg) in enumerate(sign_frames(1000)):
            hub.submit(session, seq, at, jpeg)
            self.assertTrue(wait_until(lambda: hub.processed == seq + 1, 1))
        self.assertEqual(len(hub.poll(session, 0)["events"]), 1)
        self.assertIsNone(self.ready(store, "Xin chào."))


if __name__ == "__main__":
    unittest.main()


class EdgeRetryTest(unittest.TestCase):
    """Dịch vụ Edge hay lỗi "không có âm thanh" ngẫu nhiên (đo 11-12): nút đọc câu thử lại trước khi báo lỗi."""

    def test_retries_until_audio_arrives(self):
        from server.speech.tts import edge_synthesize_retry
        calls = []

        def flaky(text):
            calls.append(text)
            if len(calls) < 3:
                raise RuntimeError("NoAudioReceived")
            return MP3

        self.assertEqual(edge_synthesize_retry("Đau mắt", synthesize=flaky, sleep=lambda s: None), MP3)
        self.assertEqual(len(calls), 3)

    def test_gives_up_after_attempts(self):
        from server.speech.tts import edge_synthesize_retry

        def broken(text):
            raise RuntimeError("NoAudioReceived")

        with self.assertRaises(RuntimeError):
            edge_synthesize_retry("Đau mắt", attempts=3, synthesize=broken, sleep=lambda s: None)
