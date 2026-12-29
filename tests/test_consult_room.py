"""ConsultRooms: phiên trò chuyện trong RAM giữa máy người ký ("patient") và người nghe ("doctor"), 22 và 29-12-2026."""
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

    def opened(self, area="health", **kw):
        rooms, now = make(**kw)
        doc, pat = self.pair(rooms, area)
        return rooms, now, doc, pat

    def pair(self, rooms, area="health"):
        opened = rooms.open("tab1", area)
        return rooms.join("phone1", code=opened["pair_code"])["doctor_token"], opened["patient_token"]

    def code(self, rooms, pat):
        return rooms.events(pat, 0, wait_s=0)["pair_code"]

    # --- mở phiên, vào phiên ---
    def test_signer_opens_and_resumes(self):
        rooms, _ = make()
        a, b = rooms.open("tab1"), rooms.open("tab1")
        self.assertEqual((a["patient_token"], a["room"], a["pair_code"]), (b["patient_token"], b["room"], b["pair_code"]))
        self.assertRegex(a["pair_code"], r"^[0-9]{4}$")
        police = rooms.open("tab1", "police")
        self.assertNotEqual(police["room"], a["room"], "đổi lĩnh vực thì mở phiên mới")
        self.err(410, "room_closed", rooms.events, a["patient_token"], 0, wait_s=0)

    def test_join_by_qr_key_or_code_once(self):
        for by in ("key", "code"):
            rooms, _ = make()
            signer = rooms.open("tab1", "police")["patient_token"]
            invite = rooms.invite(signer)
            self.assertEqual((invite["area"], len(invite["key"]) >= 20), ("police", True))
            got = rooms.join("phone1", **{by: invite[by]})
            self.assertEqual(got["area"], "police")
            self.assertIsNone(rooms.events(signer, 0, wait_s=0)["pair_code"], "đã có người nghe: không hiện mã")
            self.assertNotIn("pair_code", rooms.events(got["doctor_token"], 0, wait_s=0))
            self.err(409, "partner_joined", rooms.invite, signer)
            self.err(403, "wrong_role", rooms.invite, got["doctor_token"])
            if by == "key":
                self.assertEqual(rooms.join("phone1", key=invite["key"])["doctor_token"], got["doctor_token"], "quét lại trên cùng máy")
            self.err(403, "key_used" if by == "key" else "code_wrong", rooms.join, "phone2", **{by: invite[by]})
            self.assertEqual(rooms.join("phone1")["doctor_token"], got["doctor_token"], "cùng máy không cần mã")
        self.err(403, "code_required", rooms.join, "phone2")

    def test_joining_wakes_the_waiting_signer(self):
        rooms = ConsultRooms()
        opened = rooms.open("tab1")
        got = {}
        t = threading.Thread(target=lambda: got.update(rooms.events(opened["patient_token"], opened["seq"], wait_s=2)))
        t.start()
        time.sleep(0.1)
        start = time.monotonic()
        rooms.join("phone1", code=opened["pair_code"])
        t.join(3)
        self.assertLess(time.monotonic() - start, 0.6)
        self.assertEqual((got["events"][-1]["kind"], got["pair_code"]), ("partner_joined", None))

    def test_rooms_are_separate(self):
        rooms, _ = make()
        a, b = rooms.open("tab1"), rooms.open("tab2", "police")
        self.assertNotEqual(a["pair_code"], b["pair_code"])
        doc_b = rooms.join("phone1", code=b["pair_code"])["doctor_token"]
        self.assertEqual(rooms.events(a["patient_token"], 0, wait_s=0)["pair_code"], a["pair_code"])
        rooms.post(doc_b, "message", "m1", {"text": "Xin chào", "mode": "text"})
        self.assertNotIn("Xin chào", str(rooms.events(a["patient_token"], 0, wait_s=0)))
        self.assertIn("Xin chào", str(rooms.events(b["patient_token"], 0, wait_s=0)))

    def test_room_limit_and_abandoned_invites(self):
        rooms, now = make()
        for i in range(4):
            rooms.open("tab%d" % i)
        self.err(503, "rooms_full", rooms.open, "tab9")
        now[0] += 121   # không máy nào còn đọc sự kiện: mã chưa ai dùng thì tự đóng
        self.assertTrue(rooms.open("tab9")["patient_token"])

    def test_release_lets_someone_else_in_without_old_content(self):
        rooms, _, doc, pat = self.opened()
        rooms.post(pat, "sign", "s1", {"ref": "e1", "text": "Tôi đau bụng", "words": ["đau bụng"]})
        rooms.post(doc, "camera", "c1", {"on": True})
        self.err(403, "wrong_role", rooms.release_partner, doc)
        rooms.release_partner(pat)
        self.err(401, "invalid_token", rooms.events, doc, 0, wait_s=0)
        view = rooms.events(pat, 0, wait_s=0)
        self.assertEqual((view["camera"], bool(view["pair_code"])), (False, True))
        first = view["pair_code"]
        rooms.release_partner(pat)
        self.assertNotEqual(self.code(rooms, pat), first, "bấm Hiện mã mới khi chưa có ai cũng đổi mã")
        new = rooms.join("phone2", code=self.code(rooms, pat))["doctor_token"]
        self.assertEqual([e["kind"] for e in rooms.events(new, 0, wait_s=0)["events"]], ["partner_joined"])
        self.assertIn("Tôi đau bụng", str(rooms.events(pat, 0, wait_s=0)))

    # --- người nghe quay người ký bằng máy của mình ---
    def test_live_words_from_partner_camera_reach_only_the_signer(self):
        rooms, _, doc, pat = self.opened()
        live = {"words": ["Tôi", "Đau bụng"], "waiting": True}
        self.err(409, "camera_off", rooms.post, doc, "live", "l0", live)
        self.err(403, "wrong_role", rooms.post, pat, "live", "l0", live)
        seq = rooms.post(doc, "camera", "c1", {"on": True})
        self.err(400, "invalid_waiting", rooms.post, doc, "live", "l1", {"words": [], "waiting": 1})
        self.assertEqual(rooms.post(doc, "live", "l2", live), seq, "không vào nhật ký sự kiện")
        self.assertEqual(rooms.events(pat, seq, wait_s=0)["live"], live)
        self.assertNotIn("live", rooms.events(doc, seq, wait_s=0))
        rooms.post(doc, "sign", "s1", {"ref": "r", "text": "Tôi đau bụng.", "words": ["Tôi", "Đau bụng"]})
        self.assertIsNone(rooms.events(pat, seq, wait_s=0)["live"], "có câu thì hết chờ")
        rooms.post(doc, "live", "l3", live)
        rooms.post(doc, "camera", "c2", {"on": False})
        self.assertIsNone(rooms.events(pat, seq, wait_s=0)["live"])

    def test_partner_camera_sign_is_confirmed_by_signer(self):
        rooms, _, doc, pat = self.opened()
        body = {"ref": "e1", "text": "Tôi bị đau bụng.", "words": ["Tôi", "Đau bụng"]}
        self.err(409, "camera_off", rooms.post, doc, "sign", "s0", body)
        self.err(403, "wrong_role", rooms.post, pat, "camera", "c0", {"on": True})
        self.err(400, "invalid_on", rooms.post, doc, "camera", "c0", {"on": "x"})
        seq = rooms.post(doc, "camera", "c1", {"on": True})
        self.assertEqual(rooms.post(doc, "camera", "c2", {"on": True}), seq, "đang bật thì không báo lại")
        self.assertTrue(rooms.events(pat, 0, wait_s=0)["camera"])
        seq = rooms.post(doc, "sign", "s1", body)
        ev = rooms.events(pat, 0, wait_s=0)["events"][-1]
        self.assertEqual((ev["from"], ev["via"], ev["status"]), ("patient", "partner", "unconfirmed"))
        self.assertEqual([s["code"] for s in ev["replay"]["signs"]], ["K01", "K10"], "Xem lại dùng được")
        self.err(403, "wrong_role", rooms.post, doc, "sign_status", "s2", {"sign": seq, "value": "confirmed"})
        rooms.post(pat, "sign_status", "s3", {"sign": seq, "value": "confirmed"})
        self.assertEqual(rooms.events(doc, seq, wait_s=0)["events"][-1]["value"], "confirmed")
        rooms.post(pat, "sign", "s4", body)
        self.assertNotIn("via", rooms.events(doc, 0, wait_s=0)["events"][-1])
        rooms.post(doc, "camera", "c3", {"on": False})
        self.assertFalse(rooms.events(pat, 0, wait_s=0)["camera"])

    def test_doctor_message_carries_coverage(self):
        rooms, _, doc, pat = self.opened()
        rooms.post(doc, "message", "m1", {"text": "Bạn đau bụng ở đâu?", "mode": "sign"})
        last = rooms.events(pat, 0, wait_s=0)["events"][-1]
        self.assertEqual((last["kind"], last["from"]), ("message", "doctor"))
        self.assertEqual(last["gloss"]["missing"], ["ở", "đâu"])
        rooms.post(doc, "message", "m2", {"text": "Chờ một chút", "mode": "text"})
        self.assertNotIn("gloss", rooms.events(pat, 0, wait_s=0)["events"][-1])
        # Gửi trước khi trang nhận được thứ tự: máy chủ vẫn xếp theo quy tắc NNKH.
        rooms.post(doc, "message", "m3", {"text": "Bác sĩ giúp đỡ bạn.", "mode": "sign"})
        last = rooms.events(pat, 0, wait_s=0)["events"][-1]
        self.assertEqual([s["meaning"] for s in last["gloss"]["signs"]], ["Bác sĩ", "bạn", "Giúp đỡ"])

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
        self.err(403, "wrong_role", rooms.post, doc, "ack", "x2", {"message": 1, "value": "understood"})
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
        doc, pat = self.pair(rooms)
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
        doc = rooms.open("tab1")["patient_token"]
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
        doc, pat = self.pair(rooms)
        seq = rooms.events(pat, 0, wait_s=0)["seq"]
        got = {}
        t = threading.Thread(target=lambda: got.update(r=rooms.events(pat, seq, wait_s=2)))
        t.start()
        time.sleep(0.1)
        rooms.end(pat)   # người ký cũng kết thúc được
        t.join(3)
        self.assertEqual(got["r"]["events"][-1]["kind"], "room_closed")
        self.assertFalse(got["r"]["open"])
        self.err(410, "room_closed", rooms.events, pat, 0, wait_s=0)
        self.err(410, "room_closed", rooms.post, doc, "message", "z", {"text": "a", "mode": "text"})
        self.assertTrue(rooms.open("tab1")["patient_token"])  # phiên mới mở được ngay

    def test_wrong_codes_lock_only_the_guessing_address(self):
        rooms, now = make()
        a, b = rooms.open("tab1"), rooms.open("tab2")
        invites = [rooms.invite(r["patient_token"]) for r in (a, b)]
        wrong = next(c for c in ("0000", "1111", "2222") if c not in (invites[0]["code"], invites[1]["code"]))

        def guess(n):
            for _ in range(n):
                self.err(403, "code_wrong", rooms.join, "bad", code=wrong, address="10.0.0.9")

        guess(4)
        got = rooms.join("bad", code=invites[1]["code"], address="10.0.0.9")   # nhập đúng không xóa số lần sai
        self.assertEqual(got["room"], b["room"])
        guess(1)
        self.err(429, "code_locked", rooms.join, "bad2", code=invites[0]["code"], address="10.0.0.9")
        self.assertEqual(rooms.invite(a["patient_token"]), invites[0], "mã và khóa của phiên khác giữ nguyên")
        now[0] += 31
        guess(5)
        now[0] += 31
        self.err(429, "code_locked", rooms.join, "bad2", code=invites[0]["code"], address="10.0.0.9")   # lần hai: 60 giây
        self.assertEqual(rooms.join("pc1", code=invites[0]["code"], address="10.0.0.8")["room"], a["room"])

    def test_guessing_from_many_addresses_pauses_codes_but_not_qr(self):
        rooms, now = make()
        pat = rooms.open("tab1")["patient_token"]
        invite = rooms.invite(pat)
        wrong = "0000" if invite["code"] != "0000" else "1111"
        for n in range(40):
            self.err(403, "code_wrong", rooms.join, "bad", code=wrong, address="10.0.1.%d" % n)
        self.err(429, "code_locked", rooms.join, "pc1", code=invite["code"], address="10.0.0.8")
        rooms.join("phone1", key=invite["key"], address="10.0.0.7")
        rooms.release_partner(pat)
        now[0] += 601
        rooms.join("pc1", code=rooms.invite(pat)["code"], address="10.0.0.8")

    def test_one_address_cannot_take_every_room(self):
        rooms, _ = make()
        for n in range(2):
            rooms.open("bad%d" % n, address="10.0.0.9")
        self.err(503, "rooms_full", rooms.open, "bad2", address="10.0.0.9")
        rooms.open("bad1", address="10.0.0.9")   # vào lại phiên cũ vẫn được
        rooms.open("tab1", address="10.0.0.8")

    def test_role_of_token(self):
        rooms, _, doc, pat = self.opened()
        self.assertEqual((rooms.role(doc), rooms.role(pat)), ("doctor", "patient"))
        self.err(401, "invalid_token", rooms.role, "nope")
        rooms.end(doc)
        self.err(410, "room_closed", rooms.role, pat)

    # --- trình báo công an (DCV-107) ---
    def test_police_room_takes_report_and_danger(self):
        rooms, _, doc, pat = self.opened("police")
        report = {"event": "Bị lấy trộm", "items": "Điện thoại", "place": "Bến xe", "time": "Hôm nay", "text": "Tôi bị lấy trộm."}
        rooms.post(pat, "report", "c1", dict(report, extra="bỏ"))
        seq = rooms.post(pat, "danger", "c2", {"value": "now"})
        rooms.post(doc, "danger_ack", "c3", {"danger": seq})
        view = rooms.events(pat, 0, wait_s=0)
        self.assertEqual(view["area"], "police")
        found = {e["kind"]: e for e in view["events"]}
        self.assertEqual({k: found["report"][k] for k in report}, report)
        self.assertNotIn("extra", found["report"])
        self.assertEqual((found["danger"]["value"], found["danger_ack"]["danger"]), ("now", seq))
        self.err(400, "invalid_value", rooms.post, pat, "danger", "c4", {"value": "x"})
        self.err(400, "invalid_danger", rooms.post, doc, "danger_ack", "c7", {"danger": seq + 50})
        self.err(400, "invalid_event", rooms.post, pat, "report", "c5", dict(report, event=""))
        self.err(403, "wrong_role", rooms.post, doc, "danger", "c6", {"value": "now"})

    def test_health_room_refuses_report_and_unknown_area(self):
        rooms, _, doc, pat = self.opened()
        self.assertEqual(rooms.events(doc, 0, wait_s=0)["area"], "health")
        self.err(409, "wrong_area", rooms.post, pat, "danger", "c1", {"value": "now"})
        self.err(400, "invalid_area", make()[0].open, "tab1", area="bank")

    def test_idle_room_expires_after_1800s(self):
        rooms, now, doc, pat = self.opened()
        now[0] += 1799
        rooms.sweep()
        self.assertTrue(rooms.events(doc, 0, wait_s=0)["open"])
        now[0] += 1801
        rooms.sweep()
        self.err(410, "room_closed", rooms.events, doc, 0, wait_s=0)
        self.assertEqual(rooms.rooms, [])


if __name__ == "__main__":
    unittest.main()
