"""Phần bổ sung --extras: avatar Chữ -> Ký hiệu và Mô tả triệu chứng (giọng đọc trên máy)."""
import http.client
import json
import re
import struct
import threading
import unittest
from pathlib import Path

from server.api.http_api import make_server
from server.language import signs
from server.speech.offline import OfflineVoice

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
TESTSET = ROOT.parent / "experiments" / "avatar_spike" / "gloss_testset.json"


class FakePiper:
    def synthesize_wav(self, text, out):
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(22050)
        out.writeframes(b"\1\0" * len(text))


def ready_voice():
    voice = OfflineVoice(Path("model.onnx"), load=lambda path: FakePiper())
    voice._prepare()
    return voice


class ExtrasTest(unittest.TestCase):
    def start(self, **options):
        server = make_server("127.0.0.1", 0, None, lambda name: (False, None), "token", web_root=WEB, **options)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def call(self, method, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, None if body is None else json.dumps(body), {k.replace("_", "-"): v for k, v in headers.items()})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, response, data

    def page(self, path, text):
        return self.call("POST", path, {"text": text}, Origin="http://127.0.0.1:%d" % self.port, X_Requested_With="DeafConnect")

    def test_off_by_default(self):
        self.start()
        self.assertEqual(json.loads(self.call("GET", "/web/features.json")[2]), {"extras": False, "edition": "full", "offline_voice": False, "offline_stt": False})
        self.assertEqual(self.page("/v1/signs/gloss", "Tôi bị ho")[0], 401)
        self.assertEqual(self.page("/v1/voice/offline", "Tôi bị ho.")[0], 401)

    def test_gloss_route(self):
        self.start(extras=True)
        status, _, data = self.page("/v1/signs/gloss", "Tôi là bác sĩ, tôi giúp đỡ")
        self.assertEqual((status, [s["code"] for s in json.loads(data)["signs"]]), (200, ["K01", "K07", "K01", "K02"]))
        self.assertEqual(json.loads(self.page("/v1/signs/gloss", "Không nguy hiểm")[2])["word"], "không")
        self.assertEqual(self.page("/v1/signs/gloss", "ho " * 101)[0], 400)
        self.assertEqual(self.call("POST", "/v1/signs/gloss", {"text": "ho"}, X_Requested_With="DeafConnect")[0], 403)
        self.assertEqual(self.call("POST", "/v1/signs/gloss", {"text": "ho"}, Origin="http://evil.example", X_Requested_With="DeafConnect")[0], 403)

    def test_offline_voice(self):
        self.start(extras=True, offline_voice=ready_voice())
        status, response, data = self.page("/v1/voice/offline", "Tôi bị đau ở bụng.")
        self.assertEqual((status, response.getheader("Content-Type"), data[:4]), (200, "audio/wav", b"RIFF"))
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        self.assertEqual(self.page("/v1/voice/offline", "a" * 801)[0], 400)

    def test_missing_voice_never_uses_the_cloud_voice(self):
        called = []
        voice = OfflineVoice(ROOT / "missing.onnx", load=lambda path: path.read_bytes())
        with self.assertLogs("server.speech.offline", "WARNING"):
            voice._prepare()
        self.start(extras=True, offline_voice=voice, nova_synth=called.append)
        self.assertEqual(self.page("/v1/voice/offline", "Tôi bị ho.")[0], 503)
        self.assertEqual(called, [])

    def test_large_files_arrive_whole_and_are_revalidated(self):
        self.start(extras=True)
        for name in ("avatar.vrm", "signs.bin", "three.js"):
            status, response, data = self.call("GET", "/web/" + name)
            self.assertEqual((status, data), (200, (WEB / name).read_bytes()), name)
            status, _, data = self.call("GET", "/web/" + name, If_None_Match=response.getheader("ETag"))
            self.assertEqual((status, data), (304, b""), name)

    def test_symptom_page_files(self):
        self.start(extras=True)
        for name in ("symptom.html", "symptom.css", "symptom.js", "symptom_body.js", "symptom_shape.js", "symptom_icons.js", "symptom_catalog.json", "avatar.js", "signs.js"):
            self.assertEqual(self.call("GET", "/web/" + name)[0], 200, name)

    def test_symptom_catalog_is_complete(self):
        catalog = json.loads((WEB / "symptom_catalog.json").read_text("utf-8"))
        icons = json.loads((WEB / "symptom_icons.js").read_text("utf-8").split("export default ", 1)[1].rstrip().rstrip(";"))
        art = (WEB / "symptom_body.js").read_text("utf-8")
        self.assertEqual(catalog["review_status"], "UNREVIEWED")
        for region in catalog["regions"]:
            self.assertGreaterEqual(len(region["symptoms"]), 6, region["id"])
            self.assertLessEqual(len(region["symptoms"]), 9, region["id"])
            self.assertEqual(len({s["id"] for s in region["symptoms"]}), len(region["symptoms"]), region["id"])
            if region["views"]:
                self.assertRegex(art, r"'?%s'?[:,]" % region["id"])
            for item in region["symptoms"]:
                name = region["id"] + "/" + item["id"]
                self.assertIn(item["icon"], icons, name)
                self.assertTrue(item.get("ask") or item["facts"], name)
                self.assertLessEqual(set(re.findall(r"{(\w+)}", item["say"])), {"r", "R", "at"}, name)
                if item["mark"]:
                    self.assertRegex(art, r"\b%s: \['#" % item["mark"], name)


class SignDataTest(unittest.TestCase):
    def test_every_sign_and_join_is_in_the_data(self):
        head = json.loads((WEB / "signs.json").read_text("utf-8"))
        size = (WEB / "signs.bin").stat().st_size // struct.calcsize("<h")
        pose, arm = len(head["bones"]) * 4 + len(head["face"]), len(head["arm"]) * 4
        self.assertLessEqual(set(signs.LEXICON), set(head["signs"]))
        for item in head["signs"].values():
            self.assertLessEqual(item["off"] + item["n"] * pose, size)
        for a in head["signs"]:
            for b in head["signs"]:
                if a == b == "REST":
                    continue
                item = head["joins"][a + ">" + b]
                self.assertLessEqual(item["off"] + item["n"] * arm, size)
        for code, (meaning, _) in signs.LEXICON.items():
            self.assertEqual(head["signs"][code]["meaning"], meaning)

    @unittest.skipUnless(TESTSET.is_file(), "chỉ có trong repo chính")
    def test_sentence_set(self):
        data = json.loads(TESTSET.read_text("utf-8"))
        for text, codes in data["accept"]:
            self.assertEqual([s["code"] for s in signs.parse(text)["signs"]], codes, text)
        for text in data["reject"]:
            result = signs.parse(text)
            self.assertEqual((result["status"], result["signs"]), ("reject", []), text)
            self.assertTrue(result["reason"], text)

    def test_spelling_variants_and_word_reported(self):
        self.assertEqual(signs.parse("BÁC SỸ giúp tôi")["status"], "ok")
        self.assertEqual(signs.parse("Tôi bị ngứa")["word"], "ngứa")
        self.assertEqual(signs.parse("Tiêu hóa")["signs"], signs.parse("Tiêu hoá")["signs"])

    def test_dictionary_signs(self):
        # từ điển 22-12-2026: có từ đã duyệt; từ «bỏ»/«cần quay lại» (buồn nôn, táo bón, đau tai, ...) không có
        self.assertEqual([s["code"] for s in signs.parse("Tôi bị sốt")["signs"]], ["K01", "sot-7275"])
        for text in ("Tôi buồn nôn", "Tôi bị táo bón", "Tôi đau tai", "Tôi mang thai"):
            self.assertEqual(signs.parse(text)["status"], "reject", text)
        self.assertEqual(signs.parse("Sốt bao nhiêu?")["status"], "ok")
        self.assertEqual(signs.parse("Sốt?")["reason"], "Chưa ký được câu hỏi.")
        self.assertEqual(signs.parse("Uống 2 viên thuốc")["word"], "2")
        self.assertEqual(signs.parse("ho 3 ngày")["word"], "3")


if __name__ == "__main__":
    unittest.main()
