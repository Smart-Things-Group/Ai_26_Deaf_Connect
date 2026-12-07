"""Run from jetson/: python -m unittest discover -s docs/evidence/web_multi_session_spike_2026_12_06 -v"""

import unittest
from concurrent.futures import ThreadPoolExecutor

from server.recognition.hub import Hub, SessionBusy, SessionGone
from tests.helpers import ScriptedClassifier, ScriptedTracker, sign_frames, wait_until

from session_pool_spike import SessionPoolSpike


class SessionPoolSpikeTest(unittest.TestCase):
    def setUp(self):
        labels = {"phone-a": "G01", "phone-b": "G02", "phone-c": "G01"}
        self.pool = SessionPoolSpike(
            lambda client: Hub(ScriptedClassifier(labels[client]), ScriptedTracker,
                               sample_interval_ms=130, speak=lambda text: None),
            max_sessions=2,
        )
        self.addCleanup(self.pool.stop)

    def feed(self, session_id):
        hub = self.pool._for(session_id)
        for seq, (at, jpeg) in enumerate(sign_frames(1000)):
            before = hub.processed
            self.assertEqual(self.pool.submit(session_id, seq, at, jpeg), "queued")
            self.assertTrue(wait_until(lambda: hub.processed > before))

    def test_two_cameras_have_independent_recognition_and_close(self):
        a = self.pool.open_session("phone-a")
        b = self.pool.open_session("phone-b")
        self.assertNotEqual(a, b)
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(self.feed, sid) for sid in (a, b)]
            for future in futures:
                future.result()
        events_a = self.pool.poll(a, 0)["events"]
        events_b = self.pool.poll(b, 0)["events"]
        self.assertEqual([event["text"] for event in events_a], ["Xin chào."])
        self.assertEqual([event["text"] for event in events_b], ["Bạn tên gì?"])
        self.assertTrue(all(event["event_id"].startswith(a + ":") for event in events_a))
        self.assertTrue(all(event["event_id"].startswith(b + ":") for event in events_b))
        self.assertEqual([event["event_id"] for event in self.pool.poll(a, 0)["events"]],
                         [event["event_id"] for event in events_a])
        self.pool.close_session(a)
        with self.assertRaises(SessionGone):
            self.pool.poll(a, 0)
        self.assertEqual([event["event_id"] for event in self.pool.poll(b, 0)["events"]],
                         [event["event_id"] for event in events_b])
        c = self.pool.open_session("phone-c")
        self.assertNotIn(c, (a, b))

    def test_capacity_is_explicit(self):
        self.pool.open_session("phone-a")
        self.pool.open_session("phone-b")
        with self.assertRaises(SessionBusy):
            self.pool.open_session("phone-c")


if __name__ == "__main__":
    unittest.main(verbosity=2)
