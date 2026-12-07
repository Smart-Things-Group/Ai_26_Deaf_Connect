"""Opt-in API: two camera sessions and capability-scoped phone access."""

import http.client
import json
import ssl
import threading
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from server.api.http_api import make_server
from server.recognition.hub import Hub, SessionGone
from server.recognition.session_pool import LockedClassifier, SessionPool
from tests.helpers import ScriptedClassifier, ScriptedTracker, sign_frames, wait_until
from yanshee_client.net import ApiClient


class MultiSessionTest(unittest.TestCase):
    def setUp(self):
        labels = iter(("G01", "G02", "G01"))
        self.pool = SessionPool(lambda source: Hub(ScriptedClassifier(next(labels)), ScriptedTracker,
                                                   sample_interval_ms=130, speak=lambda text: None),
                                max_sessions=2)
        self.server = make_server("127.0.0.1", 0, self.pool, lambda name: (False, None),
                                  "admin-secret", web_root=None)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.pool.stop)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, token=None, origin=None, extra=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if origin:
            headers["Origin"] = origin
        headers.update(extra or {})
        conn.request(method, path, body, headers)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, json.loads(data)

    def phone(self, name):
        status, data = self.call("POST", "/v1/phone-sessions", json.dumps({"client_id": name}),
                                 origin="http://127.0.0.1:%d" % self.port)
        self.assertEqual(status, 201)
        return data["session_id"], data["session_token"]

    def feed(self, sid, token):
        hub = self.pool._entry(sid).hub
        for seq, (at, jpeg) in enumerate(sign_frames(1000)):
            before = hub.processed
            status, data = self.call("POST", "/v1/sessions/%s/frames?after=0" % sid, jpeg,
                                     token=token, extra={"Content-Type": "image/jpeg",
                                                         "X-Frame-Seq": str(seq),
                                                         "X-Capture-Ms": str(at),
                                                         "X-Frame-Age-Ms": "1"})
            self.assertEqual((status, data["frame"]), (200, "queued"))
            self.assertTrue(wait_until(lambda: hub.processed > before))

    def test_two_phone_sessions_isolate_frames_events_and_tokens(self):
        a, token_a = self.phone("phone-a")
        b, token_b = self.phone("phone-b")
        self.assertNotEqual((a, token_a), (b, token_b))
        self.assertEqual(self.call("GET", "/v1/sessions/%s/events?after=0" % b, token=token_a)[0], 401)
        self.assertEqual(self.call("POST", "/v1/phone-sessions", '{"client_id":"phone-c"}',
                                   origin="http://127.0.0.1:%d" % self.port)[0], 423)
        with ThreadPoolExecutor(max_workers=2) as workers:
            for future in (workers.submit(self.feed, a, token_a), workers.submit(self.feed, b, token_b)):
                future.result()
        events_a = self.call("GET", "/v1/sessions/%s/events?after=0" % a, token=token_a)[1]["events"]
        events_b = self.call("GET", "/v1/sessions/%s/events?after=0" % b, token=token_b)[1]["events"]
        self.assertEqual([e["text"] for e in events_a], ["Xin chào."])
        self.assertEqual([e["text"] for e in events_b], ["Bạn tên gì?"])
        self.assertTrue(all(e["event_id"].startswith(a + ":") for e in events_a))
        self.assertTrue(all(e["event_id"].startswith(b + ":") for e in events_b))
        self.assertEqual(self.call("DELETE", "/v1/sessions/" + a, token=token_a)[0], 200)
        self.assertEqual(self.call("GET", "/v1/sessions/%s/events?after=0" % b, token=token_b)[0], 200)

    def test_phone_creation_rejects_foreign_origin_and_usb_view_is_separate(self):
        self.assertEqual(self.call("POST", "/v1/phone-sessions", '{"client_id":"bad"}',
                                   origin="http://example.com")[0], 403)
        phone, token = self.phone("phone-a")
        status, usb = self.call("POST", "/v1/sessions", '{"client_id":"usb"}', token="admin-secret")
        self.assertEqual(status, 201)
        self.assertNotEqual(usb["session_id"], phone)
        self.assertEqual(self.pool.watch(0)["session"], usb["session_id"])
        self.assertEqual(self.call("GET", "/v1/sessions/%s/events?after=0" % phone, token=token)[0], 200)

    def test_usb_reconnect_replaces_only_its_own_session(self):
        phone, token = self.phone("phone-a")
        first = self.call("POST", "/v1/sessions", '{"client_id":"usb"}', token="admin-secret")[1]["session_id"]
        second = self.call("POST", "/v1/sessions", '{"client_id":"usb"}', token="admin-secret")[1]["session_id"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.pool.watch(0)["session"], second)
        self.assertEqual(self.call("GET", "/v1/sessions/%s/events?after=0" % first, token="admin-secret")[0], 409)
        self.assertEqual(self.call("GET", "/v1/sessions/%s/events?after=0" % phone, token=token)[0], 200)


class HttpsClientTest(unittest.TestCase):
    def test_usb_client_verifies_https_server_certificate(self):
        try:
            from server.tools.create_local_tls import create
        except ImportError:
            self.skipTest("cryptography is only needed to generate this test certificate")
        with tempfile.TemporaryDirectory() as temporary:
            create("192.168.50.1", temporary)
            cert_path = Path(temporary) / "server.crt"
            key_path = Path(temporary) / "server.key"
            ca_path = Path(temporary) / "ca.crt"
            hub = Hub(ScriptedClassifier("G01"), ScriptedTracker)
            server = make_server("127.0.0.1", 0, hub, lambda name: (False, None), "admin-secret")
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(str(cert_path), str(key_path))
            server.socket = context.wrap_socket(server.socket, server_side=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                client = ApiClient({"server_url": "https://127.0.0.1:%d" % server.server_address[1],
                                    "token": "admin-secret", "tls_ca_file": str(ca_path)})
                self.assertEqual(client.request("GET", "/v1/health")["status"], "ok")
                client.close()
            finally:
                server.shutdown()
                server.server_close()


class LockedClassifierTest(unittest.TestCase):
    def test_rolling_probability_calls_are_serialized(self):
        class Model:
            active = 0
            maximum = 0

            def probabilities(self, tensor):
                self.active += 1
                self.maximum = max(self.maximum, self.active)
                time.sleep(0.005)
                self.active -= 1
                return tensor

        model = Model()
        guarded = LockedClassifier(model)
        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(list(workers.map(guarded.probabilities, range(20))), list(range(20)))
        self.assertEqual(model.maximum, 1)


class SessionExpiryTest(unittest.TestCase):
    def test_idle_phone_releases_capacity_without_touching_new_session(self):
        pool = SessionPool(lambda source: Hub(ScriptedClassifier("G01"), ScriptedTracker),
                           max_sessions=1, idle_s=0.05)
        self.addCleanup(pool.stop)
        old, _ = pool.open_phone_session("phone-a")
        time.sleep(0.07)
        new, token = pool.open_phone_session("phone-b")
        self.assertNotEqual(old, new)
        with self.assertRaises(SessionGone):
            pool.poll(old, 0)
        self.assertTrue(pool.authorize(new, token))

if __name__ == "__main__":
    unittest.main()
