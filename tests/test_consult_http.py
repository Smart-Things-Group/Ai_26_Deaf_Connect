"""Route phiên trò chuyện /v1/consult/* và trang /ky-hieu, /tro-chuyen (chỉ khi --extras), 22 và 29-12-2026."""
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
        opened = self.call("POST", "/v1/consult/open", {"client_id": "tab1"})[1]
        self.assertEqual(self.call("POST", "/v1/consult/join", {"client_id": "phone1"})[:2], (403, {"error": "code_required"}))
        doc = self.call("POST", "/v1/consult/join", {"client_id": "phone1", "code": opened["pair_code"]})[1]["doctor_token"]
        return doc, opened["patient_token"]

    def test_routes_absent_without_extras(self):
        self.start()
        for path in ("/ky-hieu", "/tro-chuyen", "/patient/", "/doctor"):
            self.assertEqual(self.call("GET", path)[0], 404, path)
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "tab1"})[0], 404)
        self.assertEqual(self.call("GET", "/v1/consult/phrases")[0], 404)

    def test_pages_served(self):
        self.start(extras=True, consult=ConsultRooms())
        for path, name in (("/ky-hieu", "index.html"), ("/ky-hieu?area=police", "index.html"), ("/tro-chuyen", "doctor.html")):
            status, data, response = self.call("GET", path)
            self.assertEqual((status, data), (200, (WEB / name).read_bytes()), path)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
        for path, target in (("/patient/?area=police", "/ky-hieu?area=police"), ("/patient", "/ky-hieu"), ("/doctor/", "/tro-chuyen")):
            status, _, response = self.call("GET", path)
            self.assertEqual((status, response.getheader("Location")), (302, target), "địa chỉ cũ vẫn vào được")

    def test_invite_has_scannable_qr(self):
        import cv2
        import numpy as np
        address = ["https://192.168.1.20:8443"]
        self.start(extras=True, consult=ConsultRooms(), lan_url=lambda: address[0])
        signer = self.call("POST", "/v1/consult/open", {"client_id": "tab1", "area": "police"})[1]
        status, value, _ = self.call("GET", "/v1/consult/invite", token=signer["patient_token"], origin=False)
        self.assertEqual((status, value["area"], value["code"], value["url"]),
                         (200, "police", signer["pair_code"], address[0] + "/tro-chuyen"), "trang mở bằng 127.0.0.1: mã chứa địa chỉ WiFi")
        image = np.array([[0 if c == "1" else 255 for c in row] for row in value["qr"]], np.uint8)
        image = cv2.copyMakeBorder(cv2.resize(image, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST), 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=255)
        text = cv2.QRCodeDetectorAruco().detectAndDecode(image)[0]
        self.assertTrue(text.startswith(address[0] + "/tro-chuyen#k="), text)
        joined = self.call("POST", "/v1/consult/join", {"client_id": "phone1", "key": text.split("#k=")[1]})
        self.assertEqual((joined[0], joined[1]["area"]), (200, "police"))
        self.assertEqual(self.call("GET", "/v1/consult/invite", token=signer["patient_token"])[:2], (409, {"error": "partner_joined"}))
        self.call("POST", "/v1/consult/release-partner", {}, token=signer["patient_token"])
        address[0] = None   # máy chưa nối WiFi: vẫn có mã 4 số, không có QR
        value = self.call("GET", "/v1/consult/invite", token=signer["patient_token"])[1]
        self.assertEqual((value["url"], value["qr"], len(value["code"])), (None, None, 4))

    def test_foreign_origin_and_missing_header_forbidden(self):
        self.start(extras=True, consult=ConsultRooms())
        bad = self.call("POST", "/v1/consult/open", {"client_id": "tab1"}, origin="http://evil.example")
        self.assertEqual(bad[:2], (403, {"error": "origin_forbidden"}))
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "tab1"}, header=False)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/phrases", origin="http://evil.example")[0], 403)

    def test_full_round_trip(self):
        doc, pat = self.opened()
        self.assertEqual(self.call("POST", "/v1/consult/events",
                                   {"kind": "message", "command_id": "m1", "text": "Bạn đau bụng ở đâu?", "mode": "sign"},
                                   token=doc)[0], 200)
        status, view, _ = self.call("GET", "/v1/consult/events?after=0&wait=0", token=pat)
        message = view["events"][-1]
        self.assertEqual((status, message["kind"], message["gloss"]["missing"]), (200, "message", ["ở", "đâu"]))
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
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "tab1"}, origin=False)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/phrases", origin=False, fetch_site="cross-site")[0], 403)

    def test_bad_token_401_and_wrong_role_403(self):
        doc, pat = self.opened()
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token="nope")[:2],
                         (401, {"error": "invalid_token"}))
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0")[0], 401)
        self.assertEqual(self.call("GET", "/v1/consult/invite", token=doc)[:2], (403, {"error": "wrong_role"}))
        self.assertEqual(self.call("POST", "/v1/consult/events",
                                   {"kind": "message", "command_id": "m1", "text": "a", "mode": "text"}, token=pat)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/events?after=x&wait=0", token=doc)[0], 400)

    def test_release_partner(self):
        doc, pat = self.opened()
        self.assertEqual(self.call("POST", "/v1/consult/release-partner", {}, token=doc)[0], 403)
        self.assertEqual(self.call("POST", "/v1/consult/release-partner", {}, token=pat)[0], 200)
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token=doc)[0], 401)
        code = self.call("GET", "/v1/consult/events?after=0&wait=0", token=pat)[1]["pair_code"]
        wrong = "0000" if code != "0000" else "1111"
        self.assertEqual(self.call("POST", "/v1/consult/join", {"client_id": "phone2", "code": wrong})[:2],
                         (403, {"error": "code_wrong"}))
        self.assertEqual(self.call("POST", "/v1/consult/join", {"client_id": "phone2", "code": code})[0], 200)

    def test_phrases_list(self):
        self.start(extras=True, consult=ConsultRooms())
        status, value, _ = self.call("GET", "/v1/consult/phrases")
        self.assertEqual((status, len(value["phrases"]), value["phrases"][0]["code"]), (200, 60, "TN01"))
        self.assertEqual(set(value["phrases"][0]), {"code", "group", "stage", "say"})

    def test_police_area_phrases_and_clips(self):
        self.start(extras=True, consult=ConsultRooms())
        self.assertEqual(self.call("GET", "/v1/consult/phrases?area=bank")[0], 400)
        value = self.call("GET", "/v1/consult/phrases?area=police")[1]["phrases"]
        self.assertEqual((value[0]["say"], value[0]["stage"]), ("Xin chào. Bạn tên là gì?", "tiếp nhận"))
        status, value, _ = self.call("POST", "/v1/consult/open", {"client_id": "tab1", "area": "police"})
        self.assertEqual((status, value["area"]), (201, "police"))
        self.assertEqual(self.call("POST", "/v1/consult/open", {"client_id": "tab1", "area": 5})[0], 400)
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
        self.assertEqual((status, value["missing"]), (200, ["ở", "đâu"]))
        status, value, _ = self.call("POST", "/v1/consult/preview", {"text": "Bác sĩ giúp đỡ bạn."}, token=doc)
        self.assertEqual([s["meaning"] for s in value["signs"]], ["Bác sĩ", "bạn", "Giúp đỡ"])
        self.assertEqual(self.call("POST", "/v1/consult/preview", {"text": "Đau bụng"}, token=pat)[0], 403)
        self.assertEqual(self.call("GET", "/v1/consult/events?after=0&wait=0", token=doc)[1]["seq"], before)


if __name__ == "__main__":
    unittest.main()
