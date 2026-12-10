"""Phiên, hàng đợi, gián đoạn và sự kiện phía server."""
import threading
import time
import unittest

from server.recognition.hub import Hub, SessionBusy, SessionGone
from server.recognition.recognizer import Recognizer
from tests.helpers import ScriptedClassifier, ScriptedTracker, sign_frames, wait_until


def feed(recognizer, frames):
    return [o for o in (recognizer.process(jpeg, at) for at, jpeg in frames) if o]


class RecognizerTest(unittest.TestCase):
    def make(self, *labels):
        self.classifier = ScriptedClassifier(*labels)
        return Recognizer(ScriptedTracker(), self.classifier)

    def test_same_label_signed_twice_gives_two_outcomes(self):
        outcomes = feed(self.make("G01", "G01"), sign_frames(1000) + sign_frames(1000 + 11 * 140))
        self.assertEqual([o.label for o in outcomes], ["G01", "G01"])
        self.assertLess(outcomes[0].region.boundary_at, outcomes[1].region.samples[0].at + 1)

    def test_unknown_and_insufficient_landmarks_have_no_label(self):
        recognizer = self.make("UNKNOWN", None)
        outcomes = feed(recognizer, sign_frames(1000) + sign_frames(1000 + 11 * 140))
        self.assertEqual([(o.kind, o.label) for o in outcomes],
                         [("unknown", None), ("insufficient_landmarks", None)])

    def test_capture_gap_discards_active_region_and_tail_of_sign(self):
        recognizer = self.make()
        frames = sign_frames(1000)
        head, tail = frames[:4], [(at + 600, jpeg) for at, jpeg in frames[4:]]
        self.assertEqual(feed(recognizer, head), [])
        self.assertEqual(recognizer.phase, "motion_onset")
        self.assertEqual(feed(recognizer, tail), [])
        self.assertEqual(self.classifier.calls, 0)

    def test_tail_of_sign_after_idle_interruption_is_not_a_sign(self):
        recognizer = self.make()
        self.assertEqual(feed(recognizer, [(0, b"none"), (140, b"none")]), [])
        moving_tail = [(2000 + i * 140, b"%.2f" % p) for i, p in
                       enumerate([.2, .23, .26, .29, .32, .32, .32, .32])]
        self.assertEqual(feed(recognizer, moving_tail), [])
        self.assertEqual(len(feed(recognizer, sign_frames(2000 + 8 * 140))), 1)

    def test_hands_absent_after_interruption_do_not_require_rest_first(self):
        recognizer = self.make()
        frames = [(0, b"none")] + [(140 + i * 140, b"%.2f" % p) for i, p in
                                   enumerate([.2, .23, .26, .29, .32, .32, .32, .32])]
        self.assertEqual(len(feed(recognizer, frames)), 1)

    def test_user_is_told_when_rest_is_needed_after_start(self):
        recognizer = self.make()
        feed(recognizer, [(0, b"0.2")])
        self.assertEqual(recognizer.phase, "waiting_rest")
        feed(recognizer, [(140, b"0.2")])
        self.assertEqual(recognizer.phase, "waiting_motion")


class HubTest(unittest.TestCase):
    def make(self, *labels, gate=None, start=True, **options):
        self.trackers = []

        def factory():
            self.trackers.append(ScriptedTracker(gate))
            return self.trackers[-1]

        hub = Hub(ScriptedClassifier(*labels), factory, sample_interval_ms=130, **options)
        self.addCleanup(hub.stop)
        if gate:
            self.addCleanup(gate.set)
        if start:
            hub.start()
        return hub

    def send(self, hub, session, frames, first_seq=0):
        for seq, (at, jpeg) in enumerate(frames, first_seq):
            before = hub.processed
            self.assertEqual(hub.submit(session, seq, at, jpeg), "queued")
            self.assertTrue(wait_until(lambda: hub.processed > before))

    def test_event_is_redelivered_until_acknowledged_with_stable_id(self):
        hub = self.make("G02")
        session = hub.open_session("robot")
        self.send(hub, session, sign_frames(1000))
        first = hub.poll(session, 0)["events"]
        again = hub.poll(session, 0)["events"]
        self.assertEqual([e["text"] for e in first], ["Bạn tên gì?"])
        self.assertEqual(first[0]["event_id"], again[0]["event_id"])
        self.assertEqual(hub.poll(session, first[0]["cursor"])["events"], [])

    def test_event_carries_no_confidence(self):
        hub = self.make("G01")
        session = hub.open_session("robot")
        self.send(hub, session, sign_frames(1000))
        event = hub.poll(session, 0)["events"][0]
        self.assertEqual(set(event), {"event_id", "cursor", "kind", "phrase", "text", "words", "source", "audio",
                                      "start_ms", "boundary_ms", "ready_ms", "age_ms",
                                      "incomplete", "gaps", "segments", "ai_corrections", "ai_confidence"})
        # Hai trường ai_* là của AI phiên dịch; điểm của model nhận diện không bao giờ nằm trong sự kiện.
        self.assertEqual((event["ai_corrections"], event["ai_confidence"]), ([], ""))

    def test_state_reports_camera_and_processed_frame_rates(self):
        # Chỉ để giao diện hiện tốc độ ảnh; không đổi việc nhận diện.
        hub = self.make()
        session = hub.open_session("robot")
        self.assertEqual((hub.poll(session, 0)["camera_fps"], hub.watch(0)["processed_fps"]), (0.0, 0.0))
        self.send(hub, session, [(1000 + i * 200, b"0.2") for i in range(4)])
        for state in (hub.poll(session, 0), hub.watch(0)):
            self.assertGreater(state["camera_fps"], 0)
            self.assertGreater(state["processed_fps"], 0)
            self.assertLessEqual(state["processed_fps"], state["camera_fps"] + 0.01)

    def test_frame_rate_counts_only_recent_frames(self):
        from server.recognition.hub import _Rate
        rate = _Rate(window_s=2.0)
        for i in range(31):
            rate.tick(10.0 + i / 30)
        self.assertAlmostEqual(rate.per_second(11.0), 30.0, delta=0.5)
        self.assertEqual(rate.per_second(20.0), 0.0)

    def test_unknown_makes_no_event(self):
        hub = self.make("UNKNOWN")
        session = hub.open_session("robot")
        self.send(hub, session, sign_frames(1000))
        result = hub.poll(session, 0)
        self.assertEqual((result["events"], result["phase"]), ([], "unknown"))

    def test_duplicate_and_old_frames_are_not_processed(self):
        hub = self.make()
        session = hub.open_session("robot")
        self.send(hub, session, [(1000, b"0.2"), (1200, b"0.2")])
        self.assertEqual(hub.submit(session, 1, 1200, b"0.2"), "duplicate")
        self.assertEqual(hub.submit(session, 0, 5000, b"0.2"), "duplicate")
        self.assertEqual(hub.submit(session, 9, 1100, b"0.2"), "duplicate")
        self.assertEqual(self.trackers[0].tracked, [1000, 1200])

    def test_frames_faster_than_sample_interval_are_skipped(self):
        hub = self.make()
        session = hub.open_session("robot")
        self.send(hub, session, [(1000, b"0.2")])
        self.assertEqual(hub.submit(session, 1, 1067, b"0.2"), "skipped")
        self.assertEqual(hub.submit(session, 2, 1134, b"0.2"), "queued")

    def test_slow_recognition_keeps_only_the_newest_waiting_frame(self):
        gate = threading.Event()
        hub = self.make(gate=gate)
        session = hub.open_session("robot")
        hub.submit(session, 0, 1000, b"0.2")
        self.assertTrue(wait_until(lambda: not hub.has_waiting_frame))
        started = time.monotonic()
        for seq in range(1, 200):
            hub.submit(session, seq, 1000 + seq * 140, b"0.2")
        self.assertLess(time.monotonic() - started, 1.0)
        gate.set()
        self.assertTrue(wait_until(lambda: hub.processed == 2))
        self.assertEqual(self.trackers[0].tracked, [1000, 1000 + 199 * 140])

    def test_network_silence_rejects_active_region_without_any_new_frame(self):
        hub = self.make()
        session = hub.open_session("robot")
        frames = sign_frames(1000)
        self.send(hub, session, frames[:5])
        self.assertTrue(wait_until(lambda: hub.poll(session, 0)["phase"] == "reject_camera_stale", 2))
        # Timestamp tiếp nối nhau, nhưng server đã im lặng > 500 ms nên không ghép.
        self.send(hub, session, frames[5:], first_seq=5)
        self.assertEqual(hub.poll(session, 0)["events"], [])

    def test_new_session_starts_clean_and_old_session_is_gone(self):
        hub = self.make()
        frames = sign_frames(1000)
        old = hub.open_session("robot")
        self.send(hub, old, frames[:6])
        new = hub.open_session("robot")
        with self.assertRaises(SessionGone):
            hub.submit(old, 6, frames[6][0], frames[6][1])
        self.send(hub, new, frames[6:])
        self.assertEqual(hub.poll(new, 0)["events"], [])
        self.assertTrue(self.trackers[0].closed)

    def test_result_from_replaced_session_is_not_published(self):
        gate = threading.Event()
        gate.set()
        hub = self.make(gate=gate)
        old = hub.open_session("robot")
        frames = sign_frames(1000)
        self.send(hub, old, frames[:8])
        gate.clear()
        hub.submit(old, 8, *frames[8])
        self.assertTrue(wait_until(lambda: not hub.has_waiting_frame))
        new = hub.open_session("robot")
        gate.set()
        self.assertTrue(wait_until(lambda: hub.processed == 9))
        self.assertEqual(hub.poll(new, 0)["events"], [])

    def test_event_ids_differ_across_server_restarts(self):
        ids = []
        for _ in range(2):
            hub = self.make()
            session = hub.open_session("robot")
            self.send(hub, session, sign_frames(1000))
            ids.append(hub.poll(session, 0)["events"][0]["event_id"])
        self.assertNotEqual(ids[0], ids[1])

    def test_second_robot_cannot_steal_a_live_session_but_can_after_timeout(self):
        hub = self.make(session_timeout_s=0.2)
        session = hub.open_session("robot-a")
        with self.assertRaises(SessionBusy):
            hub.open_session("robot-b")
        hub.poll(session, 0)
        time.sleep(0.25)
        hub.open_session("robot-b")

    def test_closing_session_frees_it_immediately(self):
        hub = self.make()
        hub.close_session(hub.open_session("robot-a"))
        hub.open_session("robot-b")

    def test_tracker_crash_discards_region_and_recognition_recovers(self):
        hub = self.make()
        session = hub.open_session("robot")
        frames = sign_frames(1000)
        with self.assertLogs("server.recognition.hub", "ERROR"):
            self.send(hub, session, frames[:5] + [(frames[5][0], b"crash")])
        self.send(hub, session, frames[6:], first_seq=6)
        self.assertEqual(hub.poll(session, 0)["events"], [])
        self.send(hub, session, sign_frames(1000 + 11 * 140), first_seq=20)
        self.assertEqual(len(hub.poll(session, 0)["events"]), 1)

    def test_result_finished_too_late_is_not_published(self):
        hub = self.make("G01")
        session = hub.open_session("robot")
        for seq, (at, jpeg) in enumerate(sign_frames(1000)):
            hub.submit(session, seq, at, jpeg, received=time.monotonic() - 1.6)
            self.assertTrue(wait_until(lambda: hub.processed == seq + 1))
            if hub.poll(session, 0)["phase"] == "stale_result":
                break
        result = hub.poll(session, 0)
        self.assertEqual((result["events"], result["phase"]), ([], "stale_result"))

    def test_log_explains_why_a_sign_was_dropped(self):
        hub = self.make()
        session = hub.open_session("robot")
        lost = [(1000 + (6 + i) * 140, b"none") for i in range(7)]
        with self.assertLogs("server.recognition.hub", "INFO") as logs:
            self.send(hub, session, sign_frames(1000)[:6] + lost)
        text = " ".join(logs.output)
        self.assertIn("phase motion_onset", text)
        self.assertIn("phase reject_hand_lost_unclear", text)

    def test_log_summarises_hand_visibility_and_motion_without_landmarks(self):
        hub = self.make()
        session = hub.open_session("robot")
        # 40 khung cach 140 ms: 20 khung tay di chuyen .02 moi khung, 20 khung khong thay tay.
        moving = [(1000 + i * 140, b"%.2f" % (.1 + .02 * i)) for i in range(20)]
        hidden = [(1000 + (20 + i) * 140, b"none") for i in range(20)]
        with self.assertLogs("server.recognition.hub", "INFO") as logs:
            self.send(hub, session, moving + hidden)
        line = next(x for x in logs.output if "tracking " in x)
        for part in ("frames=37", "hands=54%", "left=54%", "right=0%", "both=0%", "gap_ms=140", "motion_median=0.0143", "moving=19", "quiet=0"):
            self.assertIn(part, line)

    def test_log_shows_how_often_both_hands_are_visible(self):
        hub = self.make()
        session = hub.open_session("robot")
        frames = [(1000 + i * 140, b"both:0.30" if i < 10 else b"0.30") for i in range(40)]
        with self.assertLogs("server.recognition.hub", "INFO") as logs:
            self.send(hub, session, frames)
        line = next(x for x in logs.output if "tracking " in x)
        for part in ("hands=100%", "left=100%", "right=27%", "both=27%"):
            self.assertIn(part, line)

    def test_no_tracking_summary_when_nobody_is_there(self):
        hub = self.make()
        session = hub.open_session("robot")
        with self.assertLogs("server.recognition.hub", "INFO") as logs:
            self.send(hub, session, [(1000 + i * 140, b"none") for i in range(80)])
            hub.open_session("robot")
        self.assertFalse([x for x in logs.output if "tracking " in x])

    def test_event_history_is_bounded(self):
        hub = self.make(max_events=3)
        session = hub.open_session("robot")
        for n in range(5):
            self.send(hub, session, sign_frames(1000 + n * 11 * 140), first_seq=n * 11)
        self.assertEqual([e["cursor"] for e in hub.poll(session, 0)["events"]], [3, 4, 5])


if __name__ == "__main__":
    unittest.main()
