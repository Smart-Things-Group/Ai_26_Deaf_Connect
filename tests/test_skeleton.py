"""Overlay freshness, session isolation and reuse of inference outputs (no camera/model claims)."""
import time
import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from server.recognition.hub import Hub
from server.recognition.landmarks import HandPoseTracker, HandTracker, features
from tests.helpers import ScriptedClassifier, ScriptedTracker, wait_until


class OverlayTracker(ScriptedTracker):
    def overlay(self, at):
        return {"width": 640, "height": 480, "hands": [[[.2, .3]] * 21], "pose": []}


class SkeletonTest(unittest.TestCase):
    def test_hand_output_unchanged_and_missing_hands_clear(self):
        tracker = HandTracker.__new__(HandTracker)
        result = SimpleNamespace(hand_landmarks=[[SimpleNamespace(x=.2, y=.3, z=-.1)] * 21],
                                 handedness=[[SimpleNamespace(category_name="Left", score=.9)]])
        tracker._landmarker = SimpleNamespace(detect_for_video=lambda image, at: result)
        np.testing.assert_array_equal(tracker._hands(None, 100), features(result))
        self.assertEqual(tracker.overlay_hands, [[[.2, .3]] * 21])
        result.hand_landmarks = []
        tracker._hands(None, 200)
        self.assertEqual(tracker.overlay_hands, [])

    def test_reuses_pose_filters_low_confidence_and_expires(self):
        tracker = HandPoseTracker.__new__(HandPoseTracker)
        tracker.shape = (640, 480)
        tracker.overlay_hands = []
        values = np.ones((33, 5), np.float32) * .8
        values[12, 3] = .2
        values[13, 4] = .2
        future = Future()
        future.set_result(values)
        tracker._pending = (100, future)
        self.assertIs(tracker.pose(100), values)
        snapshot = tracker.overlay(100)
        self.assertEqual((snapshot["width"], snapshot["height"]), (480, 640))
        self.assertIsNone(snapshot["pose"][12])
        self.assertIsNone(snapshot["pose"][13])
        self.assertAlmostEqual(snapshot["pose"][11][0], .8)
        self.assertEqual(tracker.overlay(351)["pose"], [])
        self.assertEqual(values[12, 3], np.float32(.2))

    def test_state_is_per_session_and_expires_from_received_time(self):
        hub = Hub(ScriptedClassifier(), OverlayTracker)
        hub.start()
        self.addCleanup(hub.stop)
        session = hub.open_session("camera")
        received = time.monotonic()
        hub.submit(session, 1, 100, b".2", received=received)
        self.assertTrue(wait_until(lambda: hub.processed == 1))
        with patch("server.recognition.hub.time.monotonic", return_value=received + .1):
            self.assertEqual(hub.poll(session, 0)["skeleton"]["frame_seq"], 1)
            self.assertEqual(hub.watch(0)["skeleton"]["hands"], [[[.2, .3]] * 21])
        with patch("server.recognition.hub.time.monotonic", return_value=received + .6):
            self.assertIsNone(hub.poll(session, 0)["skeleton"])
            self.assertIsNone(hub.watch(0)["skeleton"])
        other = hub.open_session("camera")
        self.assertIsNone(hub.poll(other, 0)["skeleton"])
        hub.close_session(other)
        self.assertIsNone(hub.watch(0)["skeleton"])

    def test_error_clears_previous_overlay(self):
        hub = Hub(ScriptedClassifier(), OverlayTracker, sample_interval_ms=0)
        hub.start()
        self.addCleanup(hub.stop)
        session = hub.open_session("camera")
        hub.submit(session, 1, 100, b".2")
        self.assertTrue(wait_until(lambda: hub.processed == 1))
        self.assertIsNotNone(hub.poll(session, 0)["skeleton"])
        hub.submit(session, 2, 200, b"crash")
        self.assertTrue(wait_until(lambda: hub.processed == 2))
        self.assertIsNone(hub.poll(session, 0)["skeleton"])
