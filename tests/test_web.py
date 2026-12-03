"""Giao diện web: phục vụ file tĩnh, trao token chỉ cho trình duyệt trên cùng máy, không lộ file ngoài thư mục web."""
import http.client
import ipaddress
import json
import socket
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from server.api import http_api
from server.api.http_api import make_server
from server.recognition.hub import Hub
from tests.helpers import ScriptedClassifier, ScriptedTracker

TOKEN = "unit-test-token"
WEB = Path(__file__).resolve().parents[1] / "web"


class WebTest(unittest.TestCase):
    def start(self, web_root=WEB, trusted=(), public=False):
        hub = Hub(ScriptedClassifier("G01"), ScriptedTracker, sample_interval_ms=130, speak=lambda text: None)
        hub.start()
        server = make_server("127.0.0.1", 0, hub, lambda name: (False, None), TOKEN, web_root=web_root,
                             trusted_networks=trusted, public_view=public)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(hub.stop)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def get(self, port, path):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", path)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, response.getheader("Content-Type", ""), data

    def test_index_and_assets_are_served_without_token(self):
        port = self.start()
        status, kind, body = self.get(port, "/")
        self.assertEqual((status, kind), (200, "text/html; charset=utf-8"))
        self.assertIn("Hội thoại".encode("utf-8"), body)
        for name, kind_prefix in (("app.js", "text/javascript"), ("app.css", "text/css")):
            status, kind, body = self.get(port, "/web/" + name)
            self.assertEqual(status, 200, name)
            self.assertTrue(kind.startswith(kind_prefix), kind)
            self.assertEqual(body, (WEB / name).read_bytes())

    def test_token_is_given_to_local_browser_only(self):
        port = self.start()
        status, _, body = self.get(port, "/web/config.json")
        self.assertEqual((status, json.loads(body)), (200, {"token": TOKEN}))
        with mock.patch.object(http_api.ipaddress, "ip_address") as fake:
            fake.return_value.is_loopback = False
            status, _, body = self.get(port, "/web/config.json")
        self.assertEqual(status, 403)
        self.assertNotIn(TOKEN.encode(), body)

    def test_no_path_escape_or_unknown_files(self):
        port = self.start()
        for path in ("/web/../server/config.local.json", "/web/%2e%2e/README.md", "/web/sub/app.js",
                     "/web/missing.js", "/web/index.py", "/web/.env", "/other"):
            status, _, body = self.get(port, path)
            self.assertIn(status, (401, 404), path)
            self.assertNotIn(TOKEN.encode(), body)

    def test_api_still_requires_token(self):
        port = self.start()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("POST", "/v1/sessions", json.dumps({"client_id": "web"}))
        self.assertEqual(conn.getresponse().status, 401)
        conn.close()

    def api(self, port, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request(method, path, body, dict(headers or {}, Authorization="Bearer " + TOKEN))
        response = conn.getresponse()
        data = json.loads(response.read())
        conn.close()
        return response.status, data

    def test_state_follows_the_camera_client_session(self):
        port = self.start()
        status, _, body = self.get(port, "/web/state?after=0")
        state = json.loads(body)
        self.assertEqual((status, state["session"], state["connected"]), (200, None, False))
        _, data = self.api(port, "POST", "/v1/sessions", json.dumps({"client_id": "camera"}))
        session = data["session_id"]
        _, _, body = self.get(port, "/web/state?after=0")
        state = json.loads(body)
        self.assertEqual((state["session"], state["connected"], state["events"]), (session, True, []))
        self.assertIn("phase", state)
        self.assertIn("hands_visible", state)

    def test_viewer_does_not_keep_the_session_alive_or_block_a_new_client(self):
        hub = Hub(ScriptedClassifier("G01"), ScriptedTracker, session_timeout_s=0.2, speak=lambda text: None)
        session = hub.open_session("camera")
        time.sleep(0.3)
        self.assertFalse(hub.watch(0)["connected"])
        hub.open_session("another-camera")  # không bị SessionBusy dù trang web vẫn đang xem
        self.assertNotEqual(hub.watch(0)["session"], session)

    def test_preview_streams_the_jpeg_the_client_sent(self):
        port = self.start()
        _, data = self.api(port, "POST", "/v1/sessions", json.dumps({"client_id": "camera"}))
        jpeg = b"0.25"  # ScriptedTracker đọc thân ảnh là một số
        self.api(port, "POST", "/v1/sessions/%s/frames?after=0" % data["session_id"], jpeg,
                 {"X-Frame-Seq": "1", "X-Capture-Ms": "1000", "X-Frame-Age-Ms": "1"})
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        sock.sendall(b"GET /web/preview.mjpg HTTP/1.1\r\nHost: x\r\n\r\n")
        received = b""
        while jpeg not in received:
            chunk = sock.recv(4096)
            self.assertTrue(chunk, "stream closed before the frame")
            received += chunk
        sock.close()
        self.assertIn(b"multipart/x-mixed-replace", received)

    def test_state_and_preview_need_token_from_other_machines(self):
        port = self.start()
        with mock.patch.object(http_api.ipaddress, "ip_address") as fake:
            fake.return_value.is_loopback = False
            for path in ("/web/state?after=0", "/web/preview.mjpg", "/web/state?t=wrong&after=0"):
                self.assertEqual(self.get(port, path)[0], 401, path)
            self.assertEqual(self.get(port, "/web/state?t=%s&after=0" % TOKEN)[0], 200)

    def test_trusted_network_gets_token(self):
        port = self.start(trusted=["192.168.50.0/24"])
        real = ipaddress.ip_address
        with mock.patch.object(http_api.ipaddress, "ip_address") as fake:
            fake.side_effect = lambda text: real("192.168.50.23")
            status, _, body = self.get(port, "/web/config.json")
            self.assertEqual((status, json.loads(body)), (200, {"token": TOKEN}))
            self.assertEqual(self.get(port, "/web/state?after=0")[0], 200)
            fake.side_effect = lambda text: real("192.168.100.9")
            self.assertEqual(self.get(port, "/web/config.json")[0], 403)

    def test_public_view_needs_no_token_but_camera_api_still_does(self):
        port = self.start(public=True)
        with mock.patch.object(http_api.ipaddress, "ip_address") as fake:
            fake.return_value.is_loopback = False  # máy khác trong mạng, ngoài dải tin cậy
            self.assertEqual(self.get(port, "/")[0], 200)
            self.assertEqual(self.get(port, "/web/state?after=0")[0], 200)
            self.assertEqual(self.get(port, "/v1/audio/unknown.mp3")[0], 404)  # tới được route audio, không bị 401
            self.assertEqual(self.get(port, "/web/config.json")[0], 403)      # token vẫn không trao ra
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/v1/sessions", json.dumps({"client_id": "intruder"}))
            self.assertEqual(conn.getresponse().status, 401)
            conn.close()

    def test_web_can_be_disabled(self):
        port = self.start(web_root=None)
        self.assertEqual(self.get(port, "/")[0], 401)


if __name__ == "__main__":
    unittest.main()
