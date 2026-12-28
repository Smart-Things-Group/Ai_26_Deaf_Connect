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
    def __init__(self):
        self.scales = []

    def synthesize_wav(self, text, out, syn_config=None):
        self.scales.append(None if syn_config is None else syn_config.length_scale)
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

    def page(self, path, text, **body):
        return self.call("POST", path, dict(body, text=text), Origin="http://127.0.0.1:%d" % self.port, X_Requested_With="DeafConnect")

    def test_off_by_default(self):
        self.start()
        self.assertEqual(json.loads(self.call("GET", "/web/features.json")[2]), {"extras": False, "edition": "full", "offline_voice": False, "offline_stt": False, "vsl_order": False})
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

    def test_gloss_replays_signed_words_without_reordering(self):
        # DCV-109: Xem lại ở màn Hội thoại phát đúng từ đã ký; không sắp lại, không gọi Gemini.
        from server.language.vsl_order import VslOrderer
        self.start(extras=True, vsl_order=VslOrderer(None, None, []))
        result = json.loads(self.page("/v1/signs/gloss", "Gọi điện cho bác sĩ.", words=["Gọi điện", "Bác sĩ"])[2])
        self.assertEqual([s["code"] for s in result["signs"]], ["K05", "K07"])
        self.assertEqual(self.page("/v1/signs/gloss", "a", words=[])[0], 400)
        self.assertEqual(json.loads(self.page("/v1/signs/gloss", "a", words=["từ lạ"])[2])["status"], "reject")

    def test_text_to_sign_screen_uses_the_same_nnkh_order_as_the_doctor_page(self):
        # Chủ dự án 28-12-2026: màn Chữ -> Ký hiệu dùng chung bước sắp thứ tự NNKH (quy tắc + Gemini) với trang bác sĩ.
        from server.language.vsl_order import VslOrderer
        self.start(extras=True, vsl_order=VslOrderer(None, None, []))   # không có Gemini: sắp theo quy tắc
        result = json.loads(self.page("/v1/signs/gloss", "Gọi điện cho bác sĩ.")[2])
        self.assertEqual([s["code"] for s in result["signs"]], ["K07", "K05"], "tân ngữ trước động từ")
        self.assertEqual(result["order_source"], "rules")
        one = json.loads(self.page("/v1/signs/gloss", "Ho")[2])
        self.assertNotIn("order_source", one, "một ký hiệu: không cần sắp")

    def test_offline_voice(self):
        self.start(extras=True, offline_voice=ready_voice())
        status, response, data = self.page("/v1/voice/offline", "Tôi bị đau ở bụng.")
        self.assertEqual((status, response.getheader("Content-Type"), data[:4]), (200, "audio/wav", b"RIFF"))
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        self.assertEqual(self.page("/v1/voice/offline", "a" * 801)[0], 400)

    def test_quick_phrases_are_read_slower_only_when_the_page_asks(self):
        voice = ready_voice()
        self.start(extras=True, offline_voice=voice)

        def say(**extra):
            return self.call("POST", "/v1/voice/offline", dict({"text": "Tôi bị đau."}, **extra),
                             X_Requested_With="DeafConnect", Origin="http://127.0.0.1:%d" % self.port)[0]
        self.assertEqual([say(), say(pace="slow"), say(pace="fast"), say(pace=1.5)], [200] * 4)
        self.assertEqual(voice._voice.scales, [None, None, 1.5, None, None])   # đầu tiên là lần đọc khởi động

    def test_slow_scale_can_be_set_and_is_clamped(self):
        import os
        from server.speech import offline
        for value, expected in (("1.3", 1.3), ("9", 2.0), ("0.2", 1.0), ("abc", 1.5), ("", 1.5)):
            os.environ["DEAFCONNECT_SLOW_LENGTH_SCALE"] = value
            try:
                self.assertEqual(offline._slow_scale(), expected, value)
            finally:
                del os.environ["DEAFCONNECT_SLOW_LENGTH_SCALE"]
        self.assertEqual(offline._slow_scale(), 1.5)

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

    def test_signer_buttons_have_icons(self):
        # DCV-105: mọi nút trên màn của người ký có biểu tượng, và tên biểu tượng phải có trong icons.css.
        css = (WEB / "icons.css").read_text("utf-8")
        known = set(re.findall(r'\[data-ic="([\w-]+)"\]\{--ic:', css))
        for name in ("index.html", "symptom.html", "report.html"):
            html = (WEB / name).read_text("utf-8")
            self.assertIn("/web/icons.css", html, name)
            for button in re.findall(r"<button\b.*?</button>", html, re.S):
                self.assertTrue("data-ic=" in button or "<svg" in button, "%s: %s" % (name, button[:90]))
            self.assertLessEqual(set(re.findall(r'data-ic="([\w-]+)"', html)), known, name)
        for name in ("symptom.js", "report.js"):
            table = re.search(r"(?:const|var) ICONS ?= ?\{(.*?)\};", (WEB / name).read_text("utf-8"), re.S).group(1)
            icons = set(re.findall(r""": ?["']([\w-]+)["']""", table))
            self.assertGreater(len(icons), 8, name)
            self.assertLessEqual(icons, known, name)
        for name in ("app.js", "avatar.js"):
            for line in re.findall(r"dataset\.ic = ([^;]+);", (WEB / name).read_text("utf-8")):
                self.assertLessEqual(set(re.findall(r'"([\w-]+)"', line)), known, line)
        phrases = re.findall(r'\["[^"\]]+\.", "([\w-]+)"\]', (WEB / "patient.js").read_text("utf-8") + (WEB / "areas.js").read_text("utf-8"))
        self.assertGreater(len(phrases), 25)
        self.assertLessEqual(set(phrases), known)

    def test_belly_symptoms_have_sign_clips(self):
        # DCV-104: vùng bụng chọn bằng hình động; mỗi mã phải có trong danh mục và có tệp hình động nhiều khung.
        source = (WEB / "symptom.js").read_text("utf-8")
        table = re.search(r"const CLIPS=\{abdomen:\{(.*?)\}\};", source).group(1)
        clips = dict(re.findall(r"(\w+):'(\w+)'", table))
        catalog = json.loads((WEB / "symptom_catalog.json").read_text("utf-8"))
        belly = next(r for r in catalog["regions"] if r["id"] == "abdomen")
        self.assertEqual(set(clips), {"pain", "nausea", "vomit", "diarrhea", "constipation"})
        self.assertLessEqual(set(clips), {s["id"] for s in belly["symptoms"]})
        for name in clips.values():
            data = (WEB / ("clip_%s.webp" % name)).read_bytes()
            self.assertGreater(data.count(b"ANMF"), 10, name)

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
