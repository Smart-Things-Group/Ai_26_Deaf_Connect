"""ConsultRooms: phiên khám trong RAM giữa máy bác sĩ và iPad bệnh nhân (22-12-2026)."""
import threading
import time
import unittest

from server.consult.room import ConsultRooms, RoomError


def make(**kw):
    now = [1000.0]
    rooms = ConsultRooms(clock=lambda: now[0], **kw)
    return rooms, now


class RoomTest(unittest.TestCase):
    def err(self, status, error, fn, *a, **kw):
        with self.assertRaises(RoomError) as cm:
            fn(*a, **kw)
        self.assertEqual((cm.exception.status, cm.exception.code), (status, error))

    def opened(self, **kw):
        rooms, now = make(**kw)
        doc = rooms.open("pc1")
        pat = rooms.claim_patient("ipad1", code=doc["pair_code"], wait_s=0)
        return rooms, now, doc["doctor_token"], pat["patient_token"]

    def code(self, rooms, doc):
        return rooms.events(doc, 0, wait_s=0)["pair_code"]

    def test_open_twice_same_client_returns_same_token(self):
        rooms, _ = make()
        a, b = rooms.open("pc1"), rooms.open("pc1")
        self.assertEqual(a["doctor_token"], b["doctor_token"])
        self.assertEqual(a["room"], b["room"])

    def test_second_doctor_needs_takeover(self):
        rooms, _ = make()
        old = rooms.open("pc1")["doctor_token"]
        self.err(409, "room_open_elsewhere", rooms.open, "pc2")
        new = rooms.open("pc2", takeover=True)["doctor_token"]
        self.assertNotEqual(old, new)
        self.err(401, "invalid_token", rooms.events, old, 0, wait_s=0)
        kinds = [e["kind"] for e in rooms.events(new, 0, wait_s=0)["events"]]
        self.assertIn("doctor_takeover", kinds)

    def test_patient_waits_then_joins(self):
        rooms = ConsultRooms()
        self.assertIsNone(rooms.claim_patient("ipad1", wait_s=0.05))
        got = {}

        def claim():
            try:
                rooms.claim_patient("ipad1", wait_s=3)
            except RoomError as exc:
                got["err"] = (exc.status, exc.code)
        t = threading.Thread(target=claim)
        t.start()
        time.sleep(0.1)
        doc = rooms.open("pc1")
        t.join(3)
        self.assertEqual(got["err"], (403, "code_required"), "có phiên: máy tính bảng phải nhập mã")
        got["r"] = rooms.claim_patient("ipad1", code=doc["pair_code"], wait_s=0)
        self.assertTrue(got["r"]["patient_token"])
        self.assertEqual(got["r"]["room"], doc["room"])
        kinds = [e["kind"] for e in rooms.events(doc["doctor_token"], 0, wait_s=0)["events"]]
        self.assertIn("patient_joined", kinds)

    def test_second_patient_rejected_until_release(self):
        rooms, _, doc, pat = self.opened()
        self.assertEqual(rooms.claim_patient("ipad1", wait_s=0)["patient_token"], pat)
        self.err(409, "patient_taken", rooms.claim_patient, "ipad2", wait_s=0)
        rooms.release_patient(doc)
        self.err(401, "invalid_token", rooms.events, pat, 0, wait_s=0)
        self.assertTrue(rooms.claim_patient("ipad2", code=self.code(rooms, doc), wait_s=0)["patient_token"])

    def test_doctor_message_carries_coverage(self):
        rooms, _, doc, pat = self.opened()
        rooms.post(doc, "message", "m1", {"text": "Bạn đau bụng ở đâu?", "mode": "sign"})
        last = rooms.events(pat, 0, wait_s=0)["events"][-1]
        self.assertEqual((last["kind"], last["from"]), ("message", "doctor"))
        self.assertEqual(last["gloss"]["missing"], ["bạn", "ở", "đâu"])
        rooms.post(doc, "message", "m2", {"text": "Chờ một chút", "mode": "text"})
        self.assertNotIn("gloss", rooms.events(pat, 0, wait_s=0)["events"][-1])

    def test_sign_arrives_unconfirmed_then_confirmed(self):
        rooms, _, doc, pat = self.opened()
        seq = rooms.post(pat, "sign", "s1", {"ref": "e7", "text": "Tôi đau bụng", "words": ["tôi", "đau bụng"]})
        ev = rooms.events(doc, 0, wait_s=0)["events"][-1]
        self.assertEqual((ev["kind"], ev["status"], ev["from"]), ("sign", "unconfirmed", "patient"))
        rooms.post(pat, "sign_status", "s2", {"sign": seq, "value": "confirmed"})
        ev = rooms.events(doc, seq, wait_s=0)["events"][-1]
        self.assertEqual((ev["kind"], ev["sign"], ev["value"]), ("sign_status", seq, "confirmed"))

    def test_sign_carries_replay_in_signed_order(self):
        # DCV-109: Xem lại phát đúng các từ đã nhận, đúng thứ tự ký, kể cả thứ tự khác ngữ pháp.
        rooms, _, doc, pat = self.opened()
        rooms.post(pat, "sign", "s1", {"ref": "e1", "text": "Tôi bị đau bụng.", "words": ["Đau bụng", "Tôi", "từ lạ"]})
        replay = rooms.events(pat, 0, wait_s=0)["events"][-1]["replay"]
        self.assertEqual([s["code"] for s in replay["signs"]], ["K10", "K01"])
        self.assertEqual(replay["missing"], ["từ lạ"])

    def test_every_word_the_model_can_output_can_be_replayed(self):
        from server.language import signs
        from server.language.templates import MEANINGS
        for code, meaning in MEANINGS.items():
            if code != "K08":   # K08 không có trong model k16_a6
                self.assertEqual([s["code"] for s in signs.from_words([meaning])["signs"]], [code], meaning)

    def test_phrase_source(self):
        rooms, _, doc, pat = self.opened()
        rooms.post(pat, "phrase", "p1", {"text": "Có."})
        rooms.post(pat, "phrase", "p2", {"text": "Tôi quên thẻ", "source": "typed"})
        self.assertEqual([e["source"] for e in rooms.events(doc, 0, wait_s=0)["events"] if e["kind"] == "phrase"], ["quick", "typed"])
        self.err(400, "invalid_source", rooms.post, pat, "phrase", "p3", {"text": "a", "source": "x"})

    def test_duplicate_command_returns_same_seq(self):
        rooms, _, doc, pat = self.opened()
        a = rooms.post(doc, "message", "same", {"text": "Xin chào", "mode": "text"})
        b = rooms.post(doc, "message", "same", {"text": "Xin chào", "mode": "text"})
        self.assertEqual(a, b)
        msgs = [e for e in rooms.events(pat, 0, wait_s=0)["events"] if e["kind"] == "message"]
        self.assertEqual(len(msgs), 1)

    def test_role_and_limits(self):
        rooms, _, doc, pat = self.opened()
        self.err(403, "wrong_role", rooms.post, pat, "message", "x1", {"text": "a", "mode": "text"})
        self.err(403, "wrong_role", rooms.post, doc, "sign", "x2", {"ref": "e", "text": "a", "words": ["a"]})
        self.err(400, "invalid_text", rooms.post, doc, "message", "x3", {"text": "a" * 501, "mode": "text"})
        self.err(400, "invalid_text", rooms.post, doc, "message", "x4", {"text": "  ", "mode": "text"})
        self.err(400, "invalid_mode", rooms.post, doc, "message", "x5", {"text": "a", "mode": "x"})
        items = [{"place": "Bụng", "label": "Đau", "text": "Đau bụng"}] * 21
        self.err(400, "invalid_items", rooms.post, pat, "symptoms", "x6", {"items": items})
        self.err(400, "invalid_command_id", rooms.post, doc, "message", "a b", {"text": "a", "mode": "text"})
        self.err(400, "invalid_words", rooms.post, pat, "sign", "x7", {"ref": "e", "text": "a", "words": ["a"] * 17})
        self.err(400, "invalid_kind", rooms.post, doc, "nope", "x8", {})
        self.err(401, "invalid_token", rooms.post, "bogus", "message", "x9", {"text": "a", "mode": "text"})
        self.assertGreater(rooms.post(pat, "symptoms", "x10", {"items": items[:20]}), 0)

    def test_patient_quick_phrase(self):
        # 23-12: bệnh nhân chọn câu nhanh -> bác sĩ thấy và nghe; chỉ máy tính bảng gửi được.
        rooms, _, doc, pat = self.opened()
        seq = rooms.post(pat, "phrase", "q1", {"text": " Tôi cần đi vệ sinh. ", "extra": 1})
        event = rooms.events(doc, seq - 1, wait_s=0)["events"][-1]
        self.assertEqual((event["kind"], event["from"], event["text"]), ("phrase", "patient", "Tôi cần đi vệ sinh."))
        self.assertNotIn("extra", event)
        self.err(403, "wrong_role", rooms.post, doc, "phrase", "q2", {"text": "Xin chào"})
        self.err(400, "invalid_text", rooms.post, pat, "phrase", "q3", {"text": "  "})
        self.err(400, "invalid_text", rooms.post, pat, "phrase", "q4", {"text": "x" * 501})

    def test_status_dedup(self):
        rooms, _, doc, pat = self.opened()
        body = {"activity": "signing", "camera": "on"}
        a = rooms.post(pat, "status", "st1", body)
        b = rooms.post(pat, "status", "st2", dict(body))
        self.assertEqual(a, b)
        c = rooms.post(pat, "status", "st3", {"activity": "watching", "camera": "paused"})
        self.assertGreater(c, b)
        self.err(400, "invalid_camera", rooms.post, pat, "status", "st4", {"activity": "idle", "camera": "x"})

    def test_long_poll_wakes_on_post(self):
        rooms = ConsultRooms()
        opened = rooms.open("pc1")
        doc = opened["doctor_token"]
        pat = rooms.claim_patient("ipad1", code=opened["pair_code"], wait_s=0)["patient_token"]
        seq = rooms.events(pat, 0, wait_s=0)["seq"]
        got = {}

        def wait():
            start = time.monotonic()
            got["r"] = rooms.events(pat, seq, wait_s=2)
            got["t"] = time.monotonic() - start
        t = threading.Thread(target=wait)
        t.start()
        time.sleep(0.1)
        rooms.post(doc, "message", "m1", {"text": "Xin chào", "mode": "text"})
        t.join(3)
        self.assertLess(got["t"], 0.6)
        self.assertEqual(got["r"]["events"][0]["kind"], "message")

    def test_waiter_cap_returns_immediately(self):
        rooms = ConsultRooms(max_waiters=1)
        doc = rooms.open("pc1")["doctor_token"]
        seq = rooms.events(doc, 0, wait_s=0)["seq"]
        t = threading.Thread(target=lambda: rooms.events(doc, seq, wait_s=1))
        t.start()
        time.sleep(0.1)
        start = time.monotonic()
        r = rooms.events(doc, seq, wait_s=1)
        self.assertLess(time.monotonic() - start, 0.3)
        self.assertEqual(r["events"], [])
        t.join(2)

    def test_reset_when_cursor_too_old(self):
        rooms, _, doc, pat = self.opened(max_events=3)
        for i in range(5):
            rooms.post(doc, "message", "m%d" % i, {"text": "câu %d" % i, "mode": "text"})
        r = rooms.events(pat, 1, wait_s=0)
        self.assertTrue(r["reset"])
        self.assertEqual(len(r["events"]), 3)
        self.assertFalse(rooms.events(pat, r["seq"] - 1, wait_s=0)["reset"])

    def test_peers_go_offline_after_5s(self):
        rooms, now, doc, pat = self.opened()
        self.assertEqual(rooms.events(doc, 0, wait_s=0)["peers"], {"doctor": True, "patient": True})
        now[0] += 6
        self.assertEqual(rooms.events(doc, 0, wait_s=0)["peers"], {"doctor": True, "patient": False})

    def test_end_wakes_waiters_and_invalidates_tokens(self):
        rooms = ConsultRooms()
        opened = rooms.open("pc1")
        doc = opened["doctor_token"]
        pat = rooms.claim_patient("ipad1", code=opened["pair_code"], wait_s=0)["patient_token"]
        seq = rooms.events(pat, 0, wait_s=0)["seq"]
        got = {}
        t = threading.Thread(target=lambda: got.update(r=rooms.events(pat, seq, wait_s=2)))
        t.start()
        time.sleep(0.1)
        rooms.end(doc)
        t.join(3)
        self.assertEqual(got["r"]["events"][-1]["kind"], "room_closed")
        self.assertFalse(got["r"]["open"])
        self.err(410, "room_closed", rooms.events, pat, 0, wait_s=0)
        self.err(410, "room_closed", rooms.post, doc, "message", "z", {"text": "a", "mode": "text"})
        self.assertTrue(rooms.open("pc2")["doctor_token"])  # phiên mới mở được ngay

    def test_takeover_does_not_reveal_earlier_events(self):
        rooms, _, doc, pat = self.opened()
        rooms.post(doc, "message", "m1", {"text": "Bạn đau bụng ở đâu?", "mode": "text"})
        rooms.post(pat, "sign", "s1", {"ref": "e1", "text": "Tôi đau bụng", "words": ["đau bụng"]})
        new = rooms.open("pc2", takeover=True)["doctor_token"]
        view = rooms.events(new, 0, wait_s=0)
        self.assertEqual([e["kind"] for e in view["events"]], ["doctor_takeover"])
        self.assertNotIn("Tôi đau bụng", str(view))
        rooms.post(pat, "sign", "s2", {"ref": "e2", "text": "Tôi bị ho", "words": ["ho"]})
        self.assertEqual(rooms.events(new, 0, wait_s=0)["events"][-1]["text"], "Tôi bị ho")

    def test_new_patient_after_release_sees_only_new_events(self):
        rooms, _, doc, pat = self.opened()
        rooms.post(doc, "message", "m1", {"text": "Bạn đau bụng ở đâu?", "mode": "text"})
        rooms.release_patient(doc)
        other = rooms.claim_patient("ipad2", code=self.code(rooms, doc), wait_s=0)["patient_token"]
        kinds = [e["kind"] for e in rooms.events(other, 0, wait_s=0)["events"]]
        self.assertEqual(kinds, ["patient_joined"])
        self.assertTrue(any(e["kind"] == "message" for e in rooms.events(doc, 0, wait_s=0)["events"]))

    def test_pairing_code(self):
        rooms, now = make()
        opened = rooms.open("pc1")
        code = opened["pair_code"]
        self.assertRegex(code, r"^[0-9]{4}$")
        self.err(403, "code_required", rooms.claim_patient, "tab1", wait_s=0)
        wrong = "0000" if code != "0000" else "1111"
        self.err(403, "code_wrong", rooms.claim_patient, "tab1", code=wrong, wait_s=0)
        pat = rooms.claim_patient("tab1", code=code, wait_s=0)["patient_token"]
        self.assertEqual(rooms.claim_patient("tab1", wait_s=0)["patient_token"], pat, "tải lại: cùng máy không cần mã")
        doc = opened["doctor_token"]
        self.assertIsNone(rooms.events(doc, 0, wait_s=0)["pair_code"], "ghế đã có máy: không hiện mã")
        self.assertNotIn("pair_code", rooms.events(pat, 0, wait_s=0), "máy tính bảng không thấy mã")
        rooms.release_patient(doc)
        fresh = self.code(rooms, doc)
        self.assertRegex(fresh, r"^[0-9]{4}$")
        self.err(401, "invalid_token", rooms.events, pat, 0, wait_s=0)

    def test_code_rotates_and_locks_after_five_wrong(self):
        rooms, now = make()
        opened = rooms.open("pc1")
        doc, code = opened["doctor_token"], opened["pair_code"]
        wrong = "0000" if code != "0000" else "1111"
        for _ in range(5):
            self.err(403, "code_wrong", rooms.claim_patient, "bad", code=wrong, wait_s=0)
        self.err(429, "code_locked", rooms.claim_patient, "tab1", code=code, wait_s=0)
        now[0] += 31
        new = self.code(rooms, doc)
        self.assertNotEqual(new, code, "sai 5 lần thì đổi mã")
        self.err(403, "code_wrong", rooms.claim_patient, "tab1", code=code, wait_s=0)
        self.assertTrue(rooms.claim_patient("tab1", code=new, wait_s=0)["patient_token"])

    def test_role_of_token(self):
        rooms, _, doc, pat = self.opened()
        self.assertEqual((rooms.role(doc), rooms.role(pat)), ("doctor", "patient"))
        self.err(401, "invalid_token", rooms.role, "nope")
        rooms.end(doc)
        self.err(410, "room_closed", rooms.role, pat)

    # --- trình báo công an (DCV-107) ---
    def test_police_room_takes_report_and_danger(self):
        rooms, _ = make()
        doc = rooms.open("pc1", area="police")
        pat = rooms.claim_patient("tab1", code=doc["pair_code"], wait_s=0)
        self.assertEqual((doc["area"], pat["area"]), ("police", "police"))
        report = {"event": "Bị lấy trộm", "items": "Điện thoại", "place": "Bến xe", "time": "Hôm nay", "text": "Tôi bị lấy trộm."}
        rooms.post(pat["patient_token"], "report", "c1", dict(report, extra="bỏ"))
        seq = rooms.post(pat["patient_token"], "danger", "c2", {"value": "now"})
        rooms.post(doc["doctor_token"], "danger_ack", "c3", {"danger": seq})
        view = rooms.events(pat["patient_token"], 0, wait_s=0)
        self.assertEqual(view["area"], "police")
        found = {e["kind"]: e for e in view["events"]}
        self.assertEqual({k: found["report"][k] for k in report}, report)
        self.assertNotIn("extra", found["report"])
        self.assertEqual((found["danger"]["value"], found["danger_ack"]["danger"]), ("now", seq))
        self.err(400, "invalid_value", rooms.post, pat["patient_token"], "danger", "c4", {"value": "x"})
        self.err(400, "invalid_danger", rooms.post, doc["doctor_token"], "danger_ack", "c7", {"danger": seq + 50})
        self.err(400, "invalid_event", rooms.post, pat["patient_token"], "report", "c5", dict(report, event=""))
        self.err(403, "wrong_role", rooms.post, doc["doctor_token"], "danger", "c6", {"value": "now"})

    def test_health_room_refuses_report_and_unknown_area(self):
        rooms, _, doc, pat = self.opened()
        self.assertEqual(rooms.events(doc, 0, wait_s=0)["area"], "health")
        self.err(409, "wrong_area", rooms.post, pat, "danger", "c1", {"value": "now"})
        self.err(400, "invalid_area", make()[0].open, "pc1", area="bank")

    def test_idle_room_expires_after_1800s(self):
        rooms, now, doc, pat = self.opened()
        now[0] += 1799
        rooms.sweep()
        self.assertTrue(rooms.events(doc, 0, wait_s=0)["open"])
        now[0] += 1801
        rooms.sweep()
        self.err(410, "room_closed", rooms.events, doc, 0, wait_s=0)
        self.assertIsNone(rooms.claim_patient("ipad1", wait_s=0))


if __name__ == "__main__":
    unittest.main()
