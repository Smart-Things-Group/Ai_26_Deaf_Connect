"""NOVA route and synthesizer, without external API calls or user audio."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from server.api.http_api import make_server
from server.speech import nova

MP3 = b"ID3" + b"\0" * 2000


class NovaVoiceTest(unittest.TestCase):
    def test_settings_require_key_and_data_processing_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text("OPENAI_API_KEY=secret\nNOVA_TTS_DATA_PROCESSING_APPROVED=false\n", encoding="utf-8")
            self.assertIsNone(nova.load_settings(path))
            path.write_text("OPENAI_API_KEY=secret\nNOVA_TTS_DATA_PROCESSING_APPROVED=true\n", encoding="utf-8")
            self.assertEqual(nova.load_settings(path), "secret")

    def test_synthesis_requests_nova_and_checks_audio(self):
        response = mock.Mock(status=200)
        response.read.return_value = MP3
        connection = mock.Mock()
        connection.getresponse.return_value = response
        with mock.patch.object(nova.http.client, "HTTPSConnection", return_value=connection) as opened:
            self.assertEqual(nova.synthesize("Xin chào.", "private-key"), MP3)
        self.assertEqual(opened.call_args.args[0], "api.openai.com")
        args = connection.request.call_args.args
        self.assertEqual(args[:2], ("POST", "/v1/audio/speech"))
        payload = json.loads(args[2])
        self.assertEqual((payload["voice"], payload["model"]), ("nova", nova.MODEL))
        self.assertEqual(args[3]["Authorization"], "Bearer private-key")

    def test_web_route_needs_same_origin_and_real_configuration(self):
        server = make_server("127.0.0.1", 0, object(), lambda name: (False, None), "admin",
                             nova_synth=lambda text: MP3)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        def request(text, origin=True, marker=True):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {"Content-Type": "application/json"}
            if origin:
                headers["Origin"] = "http://127.0.0.1:%d" % port
            if marker:
                headers["X-Requested-With"] = "DeafConnect"
            conn.request("POST", "/v1/voice/nova", json.dumps({"text": text}), headers)
            response = conn.getresponse()
            status, data = response.status, response.read()
            conn.close()
            return status, data
        self.assertEqual(request("Xin chào.", origin=False)[0], 403)
        self.assertEqual(request("Xin chào.", marker=False)[0], 403)
        self.assertEqual(request("x" * 501)[0], 400)
        self.assertEqual(request("Xin chào."), (200, MP3))

    def test_say_route_uses_server_voice_and_names_it(self):
        spoken = []
        server = make_server("127.0.0.1", 0, object(), lambda name: (False, None), "admin",
                             nova_synth=lambda text: spoken.append(text) or MP3, voice_name="edge")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("POST", "/v1/voice/say", json.dumps({"text": " Tôi cần bác sĩ. "}),
                     {"Content-Type": "application/json", "Origin": "http://127.0.0.1:%d" % port,
                      "X-Requested-With": "DeafConnect"})
        response = conn.getresponse()
        self.assertEqual((response.status, response.getheader("X-Voice"), response.read()), (200, "edge", MP3))
        conn.close()
        self.assertEqual(spoken, ["Tôi cần bác sĩ."])
