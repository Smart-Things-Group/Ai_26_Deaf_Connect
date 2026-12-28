"""Route phiên khám /v1/consult/* và trang /patient/, /doctor/ (chỉ khi --extras), 22-12-2026."""
import http.client
import json
import threading
import unittest
from pathlib import Path

from server.api.http_api import make_server
from server.consult.room import ConsultRooms

WEB = Path(__file__).resolve().parents[1] / "web"


class ConsultHttpTest(unittest.TestCase):
    def start(self, **options):
        server = make_server("127.0.0.1", 0, None, lambda name: (False, None), "token", web_root=WEB, **options)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]
        return server

    def call(self, method, path, body=None, token=None, origin=True, header=True, fetch_site=None):
        headers = {"Sec-Fetch-Site": fetch_site} if fetch_site else {}
        if origin:
            headers["Origin"] = origin if isinstance(origin, str) else "http://127.0.0.1:%d" % self.port
        if header:
            headers["X-Requested-With"] = "DeafConnect"
        if token:
            headers["Authorization"] = "Bearer " + token
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        try:
            value = json.loads(data)
        except ValueError:
            value = data
        return response.status, value, response

    def opened(self):
        self.start(extras=True, consult=ConsultRooms())
        opened = self.call("POST", "/v1/consult/open", {"client_id": "pc1"})[1]
        doc = opened["doctor_token"]
        self.assertEqual(self.call("POST", "/v1/consult/patient?wait=0", {"client_id": "ipad1"})[:2],
                         (403, {"error": "code_required"}))
        pat = self.call("POST", "/v1/consult/patient?wait=0",
                        {"client_id": "ipad1", "code": opened["pair_code"]})[1]["patient_token"]
        return doc, pat

    def test_routes_absent_without_extras(self):
        self.start()
        for path in ("/patient/", "/doctor/", "/patient", "/doctor"):
            self.assertEqual(self.call("GET", path)[0], 404, path)
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "pc1"})[0], 404)
        self.assertEqual(self.call("GET", "/v1/consult/phrases")[0], 404)

    def test_pages_served(self):
        self.start(extras=True, consult=ConsultRooms())
        status, data, response = self.call("GET", "/patient/")
        self.assertEqual((status, data), (200, (WEB / "index.html").read_bytes()))
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        self.assertEqual(self.call("GET", "/patient")[1], (WEB / "index.html").read_bytes())
        for path in ("/doctor", "/doctor/"):
            self.assertEqual(self.call("GET", path)[1], (WEB / "doctor.html").read_bytes())

    def test_foreign_origin_and_missing_header_forbidden(self):
        self.start(extras=True, consult=ConsultRooms())
        bad = self.call("POST", "/v1/consult/open", {"client_id": "pc1"}, origin="http://evil.example")
        self.assertEqual(bad[:2], (403, {"error": "origin_forbidden"}))
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "pc1"}, header=False)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/phrases", origin="http://evil.example")[0], 403)

    def test_full_round_trip(self):
        doc, pat = self.opened()
        self.assertEqual(self.call("POST", "/v1/consult/events",
                                   {"kind": "message", "command_id": "m1", "text": "Bạn đau bụng ở đâu?", "mode": "sign"},
                                   token=doc)[0], 200)
        status, view, _ = self.call("GET", "/v1/consult/events?after=0&wait=0", token=pat)
        message = view["events"][-1]
        self.assertEqual((status, message["kind"], message["gloss"]["missing"]), (200, "message", ["bạn", "ở", "đâu"]))
        status, posted, _ = self.call("POST", "/v1/consult/events",
                                      {"kind": "sign", "command_id": "s1", "ref": "e3", "text": "Tôi đau bụng",
                                       "words": ["tôi", "đau bụng"]}, token=pat)
        self.assertEqual(status, 200)
        view = self.call("GET", "/v1/consult/events?after=%d&wait=0" % message["seq"], token=doc)[1]
        self.assertEqual((view["events"][0]["status"], view["events"][0]["seq"]), ("unconfirmed", posted["seq"]))
        self.assertEqual(view["peers"], {"doctor": True, "patient": True})
        self.assertEqual(self.call("POST", "/v1/consult/end", {}, token=doc)[:2], (200, {"status": "closed"}))
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token=pat)[:2],
                         (410, {"error": "room_closed"}))

    def test_browser_get_without_origin_header(self):
        # Trình duyệt không gửi Origin với GET cùng nguồn; X-Requested-With (header riêng) vẫn bắt buộc.
        doc, _ = self.opened()
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token=doc, origin=False)[0], 200)
        self.assertEqual(self.call("GET", "/v1/consult/phrases", origin=False)[0], 200)
        self.assertEqual(self.call("GET", "/v1/consult/phrases", origin=False, header=False)[0], 403)
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "pc1"}, origin=False)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/phrases", origin=False, fetch_site="cross-site")[0], 403)

    def test_patient_without_room_gets_null(self):
        self.start(extras=True, consult=ConsultRooms())
        self.assertEqual(self.call("POST", "/v1/consult/patient?wait=0", {"client_id": "ipad1"})[:2], (200, {"room": None}))
        self.assertEqual(self.call("POST", "/v1/consult/patient?wait=99", {"client_id": "ipad1"})[0], 400)

    def test_bad_token_401_and_wrong_role_403(self):
        doc, pat = self.opened()
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token="nope")[:2],
                         (401, {"error": "invalid_token"}))
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0")[0], 401)
        self.assertEqual(self.call("POST", "/v1/consult/end", {}, token=pat)[:2], (403, {"error": "wrong_role"}))
        self.assertEqual(self.call("POST", "/v1/consult/events",
                                   {"kind": "message", "command_id": "m1", "text": "a", "mode": "text"}, token=pat)[0], 403)
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "pc2"})[:2],
                         (409, {"error": "room_open_elsewhere"}))
        self.assertEqual(self.call("GET", "/v1/consult/events?after=x&wait=0", token=doc)[0], 400)

    def test_release_patient(self):
        doc, pat = self.opened()
        self.assertEqual(self.call("POST", "/v1/consult/patient?wait=0", {"client_id": "ipad2"})[:2],
                         (409, {"error": "patient_taken"}))
        self.assertEqual(self.call("POST", "/v1/consult/release-patient", {}, token=doc)[0], 200)
        code = self.call("GET", "/v1/consult/events?after=0&wait=0", token=doc)[1]["pair_code"]
        self.assertRegex(code, r"^[0-9]{4}$")
        wrong = "0000" if code != "0000" else "1111"
        self.assertEqual(self.call("POST", "/v1/consult/patient?wait=0", {"client_id": "ipad2", "code": wrong})[:2],
                         (403, {"error": "code_wrong"}))
        self.assertEqual(self.call("POST", "/v1/consult/patient?wait=0", {"client_id": "ipad2", "code": code})[0], 200)

    def test_phrases_list(self):
        self.start(extras=True, consult=ConsultRooms())
        status, value, _ = self.call("GET", "/v1/consult/phrases")
        self.assertEqual((status, len(value["phrases"]), value["phrases"][0]["code"]), (200, 60, "TN01"))
        self.assertEqual(set(value["phrases"][0]), {"code", "group", "stage", "say"})

    def test_police_area_phrases_and_clips(self):
        self.start(extras=True, consult=ConsultRooms())
        value = self.call("GET", "/v1/consult/phrases?area=police")[1]["phrases"]
        self.assertEqual((value[0]["say"], value[0]["stage"]), ("Xin chào. Bạn tên là gì?", "tiếp nhận"))
        status, value, _ = self.call("POST", "/v1/consult/open", {"client_id": "pc1", "area": "police"})
        self.assertEqual((status, value["area"]), (201, "police"))
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "pc1", "area": 5})[0], 400)
        # mọi hình động mà trang dùng đều có trong web/ và được phục vụ đúng kiểu
        import re
        used = set()
        for name in ("areas.js", "report.js"):
            text = (WEB / name).read_text(encoding="utf-8")
            used |= set(re.findall(r'\["([a-z]+(?:_[a-z]+)+|roi|quen|tien|vi)", "', text)) | set(re.findall(r'\["\w+", "([a-z]+_[a-z]+)"', text))
        self.assertGreaterEqual(len(used), 26)
        self.assertEqual([n for n in sorted(used) if not (WEB / ("clip_%s.webp" % n)).is_file()], [])
        status, _, response = self.call("GET", "/web/clip_vi.webp")
        self.assertEqual((status, response.getheader("Content-Type")), (200, "image/webp"))
        self.assertTrue(response.getheader("ETag"))

    def test_preview_returns_coverage(self):
        doc, pat = self.opened()
        before = self.call("GET", "/v1/consult/events?after=0&wait=0", token=doc)[1]["seq"]
        status, value, _ = self.call("POST", "/v1/consult/preview", {"text": "Bạn đau bụng ở đâu?"}, token=doc)
        self.assertEqual((status, value["missing"]), (200, ["bạn", "ở", "đâu"]))
        self.assertEqual(self.call("POST", "/v1/consult/preview", {"text": "Đau bụng"}, token=pat)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token=doc)[1]["seq"], before)


if __name__ == "__main__":
    unittest.main()
