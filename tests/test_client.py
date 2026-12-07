"""Client robot chạy với server HTTP thật trên localhost (không cần robot)."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import numpy as np

from server.api.http_api import make_server
from server.recognition.hub import Hub
from tests.helpers import STEP_MS, ScriptedClassifier, ScriptedTracker, sign_frames, wait_until
from yanshee_client.audio import AudioWorker
from yanshee_client.camera import CameraWorker, Frame, FrameSlot
from yanshee_client.config import ConfigError, load_config
from yanshee_client.net import ApiClient, NetworkWorker
from yanshee_client.state import AppState, guidance

TOKEN = "unit-test-token"
MP3 = b"ID3" + b"\0" * 2000
# Trình phát giả: ghi một dòng vào file mỗi lần được gọi, rồi chạy thêm argv[2] giây.
FAKE_PLAYER = ("import sys,time;open(sys.argv[1],'a').write('start\\n');time.sleep(float(sys.argv[2]));"
               "open(sys.argv[1],'a').write('end\\n')")


def make_config(port=1, **overrides):
    config = {"server_url": "http://127.0.0.1:%d" % port, "token": TOKEN, "camera_index": 0,
              "send_fps": 30, "jpeg_quality": 80, "audio_enabled": True,
              "audio_player": ["mpg123", "-q"], "speech_max_age_s": 8}
    config.update(overrides)
    return config


def event(number, age_ms=0, text="Xin chào."):
    return {"event_id": "s:%d" % number, "cursor": number, "kind": "sentence", "phrase": number,
            "words": [text], "source": "model", "text": text, "audio": "/v1/audio/G01.mp3",
            "start_ms": 1000, "boundary_ms": 2000, "ready_ms": 2300, "age_ms": age_ms}


class Backend:
    """Server thật, có thể tắt rồi bật lại trên cùng cổng."""

    def __init__(self, *labels):
        self.labels, self.port, self.audio = labels, 0, {"abc": MP3}
        self.start()

    def start(self):
        self.hub = Hub(ScriptedClassifier(*self.labels), ScriptedTracker, sample_interval_ms=1,
                       speak=lambda text: "/v1/audio/abc.mp3")
        self.hub.start()
        self.server = make_server("127.0.0.1", self.port, self.hub,
                                  lambda name: (name in self.audio, self.audio.get(name)), TOKEN)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02})
        self.thread.start()

    def stop(self):
        if not self.thread.is_alive():
            return
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.hub.stop()


class ConfigTest(unittest.TestCase):
    def load(self, content):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.json")
            Path(path).write_bytes(content)
            return load_config(path)

    def test_file_saved_by_windows_notepad_with_bom_and_defaults(self):
        config = self.load(b"\xef\xbb\xbf" + b'{"server_url":"http://10.0.0.5:8000/","token":"abc"}')
        self.assertEqual((config["server_url"], config["camera_index"]), ("http://10.0.0.5:8000", 0))

    def test_https_camera_client_accepts_certificate_path(self):
        config = self.load(b'{"server_url":"https://127.0.0.1:8443/","token":"abc",'
                           b'"tls_ca_file":"cert.pem"}')
        self.assertEqual((config["server_url"], config["tls_ca_file"]),
                         ("https://127.0.0.1:8443", "cert.pem"))

    def test_mistakes_are_reported_clearly(self):
        for content in (b"{", b"[]", b'{"server_url":"http://x:1"}', b'{"server_url":"https://x","token":"a"}',
                        b'{"server_url":"http://x:1","token":"a","send_fps":0}',
                        b'{"server_url":"http://x:1","token":"a","send_fps":"fast"}',
                        b'{"server_url":"http://x:1","token":"a","audio_player":"mpg123 -q"}',
                        b'{"server_url":"http://x:1","token":"a","tokne":"typo"}'):
            with self.assertRaises(ConfigError, msg=content):
                self.load(content)
        with self.assertRaises(ConfigError):
            load_config("missing-file.json")


class StateTest(unittest.TestCase):
    def test_repeated_delivery_is_shown_once_but_new_event_with_same_text_is_shown(self):
        state = AppState()
        self.assertEqual(len(state.accept([event(1)])), 1)
        self.assertEqual(state.accept([event(1)]), [])
        self.assertEqual(len(state.accept([event(1), event(2)])), 1)
        self.assertEqual([item["text"] for item in state.snapshot()["history"]], ["Xin chào.", "Xin chào."])

    def word(self, number, text, phrase):
        return dict(event(number, text=text), kind="word", audio=None, phrase=phrase)

    def draft(self, state):
        return [word["text"] for phrase in state.snapshot()["phrases"] for word in phrase["words"]]

    def test_words_form_a_draft_that_its_sentence_replaces(self):
        state = AppState()
        state.accept([self.word(1, "Tôi", 1), self.word(2, "Đau bụng", 1), self.word(2, "Đau bụng", 1)])
        self.assertEqual((self.draft(state), state.snapshot()["history"]), (["Tôi", "Đau bụng"], []))
        state.accept([dict(event(3, text="Tôi bị đau bụng."), phrase=1, source="gemini", words=["Tôi", "Đau bụng"])])
        shown = state.snapshot()["history"][0]
        self.assertEqual((self.draft(state), shown["text"], shown["event"]["source"], shown["event"]["words"]),
                         ([], "Tôi bị đau bụng.", "gemini", ["Tôi", "Đau bụng"]))

    def test_late_sentence_does_not_erase_the_next_phrase(self):
        state = AppState()
        state.accept([self.word(1, "Tôi", 1), self.word(2, "Cấp cứu", 2)])
        state.accept([dict(event(3), phrase=1)])
        self.assertEqual(self.draft(state), ["Cấp cứu"])

    def test_clear_button_removes_unfinished_words(self):
        state = AppState()
        state.accept([self.word(1, "Tôi", 1)])
        state.clear_history()
        self.assertEqual((self.draft(state), state.snapshot()["history"]), ([], []))

    def test_clearing_screen_does_not_bring_back_a_redelivered_event(self):
        state = AppState()
        state.accept([event(1)])
        state.clear_history()
        state.accept([event(1)])
        self.assertEqual(state.snapshot()["history"], [])

    def test_history_and_seen_ids_are_bounded(self):
        state = AppState()
        for number in range(1000):
            state.accept([event(number)])
        self.assertLessEqual(len(state.snapshot()["history"]), 10)
        self.assertLessEqual(state.seen_count, 300)

    def test_latency_is_measured_on_the_robot_clock_only(self):
        state = AppState()
        state.accept([event(1)])
        state.record_latency("text", event(1), now=2.75)
        self.assertEqual(state.take_latency(), [("s:1", "text", 750, 450, 2750)])
        self.assertEqual(state.take_latency(), [])

    def test_guidance_shows_the_most_urgent_problem_first(self):
        state = AppState()
        state.update(camera="error", connection="lost")
        self.assertIn("camera", guidance(state.snapshot()).lower())
        state.update(camera="ok")
        self.assertIn("kết nối", guidance(state.snapshot()).lower())
        state.update(connection="ok", phase="reject_hand_lost_unclear")
        self.assertIn("tay", guidance(state.snapshot()).lower())
        state.update(phase="phase_from_a_newer_server")
        self.assertTrue(guidance(state.snapshot()))


class FakeCapture:
    def __init__(self, frames, opened=True):
        self.frames, self.opened, self.released = list(frames), opened, False

    def isOpened(self):
        return self.opened

    def set(self, *args):
        return True

    def read(self):
        time.sleep(0.002)
        return (True, self.frames.pop(0)) if self.frames else (False, None)

    def release(self):
        self.released = True


class CameraTest(unittest.TestCase):
    def test_slot_keeps_only_the_newest_frame_and_gives_it_once(self):
        slot = FrameSlot()
        slot.put(Frame(1, 1.0, "old"))
        slot.put(Frame(2, 2.0, "new"))
        self.assertEqual(slot.take(0).image, "new")
        self.assertIsNone(slot.take(0))

    def test_camera_reopens_after_failure_and_sequence_keeps_rising(self):
        image = np.zeros((480, 640, 3), np.uint8)
        captures = [FakeCapture([], opened=False), FakeCapture([image] * 3), FakeCapture([image] * 10000)]
        created, seqs = [], []

        class Slot(FrameSlot):
            def put(self, frame):
                seqs.append(frame.seq)

        def opener(index):
            created.append(captures[len(created)])
            return created[-1]

        state, stop = AppState(), threading.Event()
        worker = CameraWorker(make_config(), Slot(), state, stop, opener=opener, retry_s=0.01)
        worker.start()
        self.assertTrue(wait_until(lambda: len(seqs) > 10))
        self.assertEqual(state.snapshot()["camera"], "ok")
        stop.set()
        worker.join(2)
        self.assertEqual(seqs, list(range(len(seqs))))
        self.assertTrue(all(c.released for c in created))

    def test_wrong_resolution_is_reported_and_not_sent(self):
        small, slot, state, stop = np.zeros((240, 320, 3), np.uint8), FrameSlot(), AppState(), threading.Event()
        worker = CameraWorker(make_config(), slot, state, stop,
                              opener=lambda index: FakeCapture([small]), retry_s=0.01)
        worker.start()
        self.assertTrue(wait_until(lambda: state.snapshot()["camera"] == "wrong_size"))
        stop.set()
        worker.join(2)
        self.assertIsNone(slot.take(0))


class NetworkTest(unittest.TestCase):
    def make(self, *labels, **config):
        self.backend = Backend(*labels)
        self.addCleanup(self.backend.stop)
        self.state, self.slot, self.stop = AppState(), FrameSlot(), threading.Event()
        self.spoken = []
        self.worker = NetworkWorker(
            make_config(self.backend.port, **config), self.slot, self.state, self.stop,
            on_event=lambda item, age_s: self.spoken.append((item["event_id"], age_s)),
            encode=lambda image: image, retry_s=0.05, poll_s=0.1)
        self.worker.start()
        self.addCleanup(self.finish)
        self.seq = 0
        return self.worker

    def finish(self):
        self.stop.set()
        self.worker.join(5)
        self.assertFalse(self.worker.is_alive())

    def connected(self):
        return self.state.snapshot()["connection"] == "ok"

    def show(self, frames):
        """Đưa ảnh vào như camera thật. Mốc chụp luôn là đồng hồ hiện tại của robot."""
        for _, jpeg in frames:
            before = self.backend.hub.processed
            self.slot.put(Frame(self.seq, time.monotonic(), jpeg))
            self.seq += 1
            self.assertTrue(wait_until(lambda: self.backend.hub.processed > before))
            time.sleep(0.11)

    def texts(self):
        return [item["text"] for item in self.state.snapshot()["history"]]

    def test_event_is_shown_and_spoken_once_even_without_more_frames(self):
        self.make("G02")
        self.assertTrue(wait_until(self.connected))
        self.show(sign_frames(0))
        self.assertTrue(wait_until(lambda: self.texts() == ["Bạn tên gì?"]))
        time.sleep(0.4)
        self.assertEqual((self.texts(), len(self.spoken)), (["Bạn tên gì?"], 1))

    def test_lost_response_does_not_duplicate_text_or_speech(self):
        worker = self.make("G01")
        self.assertTrue(wait_until(self.connected))
        real, lost = worker.api.request, []

        def lose_first_event_response(method, path, body=None, headers=None):
            result = real(method, path, body, headers)
            if result.get("events") and len(lost) < 2:
                lost.append(path)
                raise OSError("response lost")
            return result

        worker.api.request = lose_first_event_response
        self.show(sign_frames(0))
        self.assertTrue(wait_until(lambda: len(self.spoken) == 1))
        time.sleep(0.3)
        self.assertEqual((len(lost), self.texts(), len(self.spoken)), (2, ["Xin chào."], 1))

    def test_server_restart_mid_sign_reconnects_without_joining_segments(self):
        self.make("G01")
        self.assertTrue(wait_until(self.connected))
        frames = sign_frames(0)
        self.show(frames[:5])
        self.backend.stop()
        self.assertTrue(wait_until(lambda: self.state.snapshot()["connection"] == "lost"))
        self.backend.start()
        self.assertTrue(wait_until(self.connected))
        self.show(frames[5:])
        self.assertEqual(self.texts(), [])
        self.show(sign_frames(0))
        self.assertTrue(wait_until(lambda: self.texts() == ["Xin chào."]))

    def feed(self):
        """Camera giả chạy liên tục, khoảng 200 ảnh/giây."""
        def run():
            seq = 0
            while not self.stop.wait(0.005):
                self.slot.put(Frame(seq, time.monotonic(), b"0.20"))
                seq += 1
        thread = threading.Thread(target=run)
        thread.start()
        self.addCleanup(lambda: (self.stop.set(), thread.join()))

    def test_one_next_frame_is_encoded_while_the_previous_one_is_being_sent(self):
        worker = self.make()
        self.assertTrue(wait_until(self.connected))
        real, sending, release, encoded = worker.api.request, threading.Event(), threading.Event(), []
        self.addCleanup(release.set)

        def slow_server(method, path, body=None, headers=None):
            if "/frames" in path and not sending.is_set():
                encoded_before_send.append(len(encoded))
                sending.set()
                release.wait(5)
            return real(method, path, body, headers)

        encoded_before_send = []
        worker.api.request = slow_server
        worker.encode = lambda image: encoded.append(image) or image
        self.feed()
        self.assertTrue(sending.wait(3))
        self.assertTrue(wait_until(lambda: len(encoded) >= 2, 2), "next frame was not prepared during sending")
        time.sleep(0.2)
        # Server chậm: chỉ chuẩn bị sẵn một ảnh, không nén thừa trên Pi.
        self.assertEqual(len(encoded), 2)
        release.set()
        self.assertTrue(wait_until(lambda: len(encoded) > 5))

    def test_late_wakeups_do_not_lower_the_send_rate(self):
        worker = self.make(send_fps=10)
        self.assertTrue(wait_until(self.connected))
        stop = self.stop

        class LateEvent(object):  # hệ điều hành luôn đánh thức trễ 40 ms
            is_set = staticmethod(stop.is_set)

            @staticmethod
            def wait(timeout):
                return stop.wait(timeout + 0.04)

        worker._stop_event = LateEvent()
        worker.metrics_s = 2.0
        self.feed()
        self.assertTrue(wait_until(lambda: worker.last_metrics))
        self.assertTrue(9 < worker.last_metrics[0] < 11, worker.last_metrics)

    def test_encoding_error_is_reported_and_sending_recovers(self):
        worker = self.make()
        self.assertTrue(wait_until(self.connected))

        def broken(image):
            raise ValueError("JPEG encoding failed")

        worker.encode = broken
        self.feed()
        self.assertTrue(wait_until(lambda: self.state.snapshot()["connection"] == "lost"))
        worker.encode = lambda image: image
        before = self.backend.hub.processed
        self.assertTrue(wait_until(lambda: self.connected() and self.backend.hub.processed > before + 3))

    def test_an_unreachable_server_costs_at_most_one_encode_per_retry(self):
        worker = self.make()
        self.assertTrue(wait_until(self.connected))
        self.backend.stop()
        self.assertTrue(wait_until(lambda: self.state.snapshot()["connection"] == "lost"))
        encoded = []
        worker.encode = lambda image: encoded.append(image) or image
        self.feed()
        time.sleep(1.0)
        # Mỗi lần thử lại dùng tối đa một ảnh; nén liên tục 30 ảnh/giây sẽ vượt xa mức này.
        self.assertLessEqual(len(encoded), 6)

    def test_metrics_show_camera_rate_and_encoding_time(self):
        worker = self.make()
        worker.metrics_s = 0.5
        self.assertTrue(wait_until(self.connected))

        def slow_encode(image):
            time.sleep(0.01)
            return image

        worker.encode = slow_encode
        self.feed()
        self.assertTrue(wait_until(lambda: worker.camera_fps is not None))
        self.assertGreater(worker.camera_fps, worker.last_metrics[0])  # camera giả nhanh hơn mức gửi tối đa 30
        self.assertGreaterEqual(worker.encode_ms, 5)

    def test_old_frame_is_never_sent(self):
        self.make()
        self.assertTrue(wait_until(self.connected))
        self.slot.put(Frame(0, time.monotonic() - 0.6, b"0.2"))
        time.sleep(0.3)
        self.assertEqual(self.backend.hub.processed, 0)

    def test_actual_send_rate_is_reported_for_the_hardware_test(self):
        worker = self.make()
        worker.metrics_s = 0.2
        self.assertTrue(wait_until(self.connected))
        self.assertIsNone(worker.last_metrics)
        self.show(sign_frames(0)[:4])
        self.assertTrue(wait_until(lambda: worker.last_metrics))
        fps, rtt_ms = worker.last_metrics
        self.assertTrue(1 < fps < 30 and 0 <= rtt_ms < 1000, worker.last_metrics)

    def test_wrong_token_and_busy_server_are_distinguished(self):
        self.make(token="wrong")
        self.assertTrue(wait_until(lambda: self.state.snapshot()["connection"] == "auth"))
        self.finish()
        self.make()
        self.assertTrue(wait_until(self.connected))
        state, stop = AppState(), threading.Event()
        other = NetworkWorker(make_config(self.backend.port), FrameSlot(), state, stop,
                              on_event=lambda *a: None, encode=lambda i: i, retry_s=0.05, poll_s=0.1)
        other.start()
        self.assertTrue(wait_until(lambda: state.snapshot()["connection"] == "busy"))
        stop.set()
        other.join(5)

    def test_clean_exit_releases_the_session_for_another_client(self):
        self.make()
        self.assertTrue(wait_until(self.connected))
        self.finish()
        self.assertTrue(self.backend.hub.open_session("another-robot"))


class AudioTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = os.path.join(tmp.name, "player.log")
        self.state, self.stop = AppState(), threading.Event()

    def make(self, duration="0", fetch=lambda path: MP3, player=None):
        player = player or [sys.executable, "-c", FAKE_PLAYER, self.log, duration]
        self.worker = AudioWorker(make_config(audio_player=player), self.state, self.stop, fetch, retry_s=0.02)
        self.addCleanup(self.finish)
        return self.worker

    def finish(self):
        self.stop.set()
        if self.worker.is_alive():
            self.worker.join(5)

    def lines(self):
        return Path(self.log).read_text().split() if os.path.exists(self.log) else []

    def test_queue_is_bounded_and_keeps_the_newest(self):
        worker = self.make()
        for number in range(50):
            worker.offer(event(number), 0)
        self.assertLessEqual(worker.pending, 3)
        worker.start()
        self.assertTrue(wait_until(lambda: self.lines().count("end") == 3, 10))
        self.assertEqual([r[0] for r in self.state.take_latency()], ["s:47", "s:48", "s:49"])

    def test_word_event_without_audio_is_not_spoken(self):
        worker = self.make()
        worker.offer(dict(event(1), audio=None), 0)
        self.assertEqual(worker.pending, 0)
        worker.start()

    def test_old_event_is_not_spoken(self):
        worker = self.make()
        worker.offer(event(1), 9)
        worker.start()
        time.sleep(0.4)
        self.assertEqual(self.lines(), [])

    def test_audio_not_ready_is_retried_until_available(self):
        attempts = []

        def fetch(path):
            attempts.append(path)
            if len(attempts) < 3:
                raise OSError("503 audio_not_ready")
            return MP3

        worker = self.make(fetch=fetch)
        worker.start()
        worker.offer(event(1), 0)
        self.assertTrue(wait_until(lambda: "end" in self.lines()))
        worker.offer(event(2), 0)
        self.assertTrue(wait_until(lambda: self.lines().count("end") == 2))
        self.assertEqual(len(attempts), 3)

    def test_muting_stops_current_speech_and_drops_the_queue(self):
        worker = self.make(duration="20")
        worker.start()
        worker.offer(event(1), 0)
        worker.offer(event(2), 0)
        self.assertTrue(wait_until(lambda: "start" in self.lines()))
        self.state.set_audio_enabled(False)
        self.assertTrue(wait_until(lambda: not worker.playing, 3))
        self.state.set_audio_enabled(True)
        time.sleep(0.3)
        self.assertEqual(self.lines(), ["start"])

    def test_exit_kills_player_and_removes_temp_files(self):
        worker = self.make(duration="20")
        worker.start()
        worker.offer(event(1), 0)
        self.assertTrue(wait_until(lambda: "start" in self.lines()))
        folder = worker.folder
        self.assertTrue(os.path.isdir(folder))
        self.stop.set()
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(os.path.exists(folder))

    def test_missing_player_is_reported_and_worker_survives(self):
        worker = self.make(player=["no-such-audio-player"])
        worker.start()
        worker.offer(event(1), 0)
        self.assertTrue(wait_until(lambda: self.state.snapshot()["audio_note"]))
        self.assertTrue(worker.is_alive())


class ApiClientTest(unittest.TestCase):
    def test_oversized_response_is_refused(self):
        backend = Backend()
        self.addCleanup(backend.stop)
        backend.audio["abc"] = b"ID3" + b"\0" * 3000000
        with self.assertRaises(ValueError):
            ApiClient(make_config(backend.port)).download("/v1/audio/abc.mp3")


if __name__ == "__main__":
    unittest.main()
