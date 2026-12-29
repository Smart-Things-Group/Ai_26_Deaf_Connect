"""Bác sĩ -> avatar: Gemini sắp thứ tự ký hiệu theo câu mẫu NNKH, bác sĩ xem trước (quyết định chủ dự án 27-12-2026)."""
import json
import threading
import unittest
from pathlib import Path

from server.api.http_api import make_server
from server.consult.room import ConsultRooms, RoomError
from server.language import signs
from server.language.gemini import Rejected
from server.language.vsl_order import (EXAMPLES_PATH, VslOrderer, apply_order, build_request, load_examples,
                                       parse_reply, pick_examples)

EXAMPLES = [
    {"id": 17, "vi": "Tôi không có xe máy nhưng có xe đạp.", "nnkh": "Tôi | xe máy | không | xe đạp | có.", "url": "u17"},
    {"id": 52, "vi": "Bạn thích con vật gì?", "nnkh": "Bạn | thích | con vật | gì?", "url": "u52"},
    {"id": 90, "vi": "Tôi thích ăn sầu riêng.", "nnkh": "Tôi | sầu riêng | ăn | thích.", "url": "u90"},
]
TEXT = "Tôi là bác sĩ, tôi giúp đỡ"


def reply(order, rule="Động từ đứng cuối", ids=(90,)):
    content = json.dumps({"order": order, "rule": rule, "example_ids": list(ids)}, ensure_ascii=False)
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


class ParseTest(unittest.TestCase):
    def test_permutation_accepted(self):
        order, rule, ids = parse_reply(reply([1, 0, 2]), 3, {90, 17})
        self.assertEqual((order, rule, ids), ([1, 0, 2], "Động từ đứng cuối", [90]))

    def test_added_dropped_or_repeated_positions_rejected(self):
        for bad in ([0, 1], [0, 1, 2, 3], [0, 0, 1], [0, 1, 5]):
            with self.assertRaises(Rejected):
                parse_reply(reply(bad), 3)

    def test_unknown_example_ids_dropped_and_garbage_rejected(self):
        self.assertEqual(parse_reply(reply([0, 1], ids=(999, 17)), 2, {17})[2], [17])
        with self.assertRaises(Rejected):
            parse_reply(b"not json", 2)

    def test_apply_order(self):
        gloss = {"signs": [{"code": "A"}, {"code": "B"}], "missing": []}
        self.assertEqual([s["code"] for s in apply_order(gloss, [1, 0])["signs"]], ["B", "A"])
        self.assertEqual([s["code"] for s in gloss["signs"]], ["A", "B"])

    def test_request_contains_only_sentence_meanings_and_examples(self):
        gloss = signs.coverage(TEXT)
        body = json.loads(build_request("m", TEXT, gloss, EXAMPLES))
        data = body["messages"][1]["content"]
        self.assertIn(TEXT, data)
        self.assertIn("Tôi | sầu riêng | ăn | thích.", data)
        self.assertEqual(body["response_format"]["json_schema"]["schema"]["required"], ["order", "rule", "example_ids"])

    def test_pick_examples_prefers_overlap_and_keeps_negation(self):
        many = [{"id": n, "vi": "câu số %d" % n, "nnkh": "câu | số"} for n in range(100, 160)] + EXAMPLES
        picked = [e["id"] for e in pick_examples("Tôi thích ăn cơm", many, limit=6)]
        self.assertIn(90, picked)
        self.assertIn(17, picked)   # mẫu có phủ định
        self.assertEqual(len(picked), 6)


class OrdererTest(unittest.TestCase):
    def test_orders_caches_and_reports_examples(self):
        calls = []

        def post(body, key):
            calls.append(json.loads(body))
            return 200, reply([1, 0, 2, 3])
        orderer = VslOrderer("k", "m", EXAMPLES, post=post)
        gloss = signs.coverage(TEXT)
        found = orderer.order(TEXT, gloss)
        self.assertEqual(found["order"], [1, 0, 2, 3])
        self.assertEqual([s["meaning"] for s in found["signs"]], ["Bác sĩ", "Tôi", "Tôi", "Giúp đỡ"])
        self.assertEqual(found["examples"][0]["nnkh"], "Tôi | sầu riêng | ăn | thích.")
        self.assertIs(orderer.order(TEXT, gloss), found)
        self.assertEqual(len(calls), 1)

    def test_bad_reply_or_network_error_falls_back_to_rules(self):
        text, gloss = "Bao giờ khám bệnh?", signs.coverage("Bao giờ khám bệnh?")

        def boom(body, key):
            raise OSError("down")
        for orderer in (VslOrderer("k", "m", EXAMPLES, post=lambda b, k: (200, reply([0, 0]))),
                        VslOrderer("k", "m", EXAMPLES, post=boom), VslOrderer("k", "m", [], post=boom),
                        VslOrderer(None, None, EXAMPLES, post=lambda b, k: self.fail("no call without a key"))):
            found = orderer.order(text, gloss)
            self.assertEqual((found["order"], found["source"]), ([1, 0], "rules"))
            self.assertIn("QIPEDC", found["rule"])
        never = VslOrderer("k", "m", EXAMPLES, post=lambda b, k: self.fail("no call for one sign"))
        self.assertIsNone(never.order("Cấp cứu", signs.coverage("Cấp cứu")))

    def test_gemini_order_that_breaks_a_rule_is_replaced(self):
        text, calls = "Bác sĩ khám bệnh cho bệnh nhân", []

        def post(body, key):
            calls.append(1)
            return 200, reply([2, 1, 0])   # bệnh nhân khám bác sĩ: đảo người
        found = VslOrderer("k", "m", EXAMPLES, post=post).order(text, signs.coverage(text))
        self.assertEqual((found["order"], found["source"], len(calls)), ([0, 2, 1], "rules", 2))

    def test_ambiguous_negation_is_kept_without_asking_gemini(self):
        text = "Không có sốt nhưng có ho"
        found = VslOrderer("k", "m", EXAMPLES, post=lambda b, k: self.fail("no call")).order(text, signs.coverage(text))
        self.assertEqual((found["order"], found["source"]), ([0, 1, 2], "kept"))
        self.assertIn("tách", found["rule"])

    def test_retries_once_after_bad_reply_or_busy_server(self):
        replies = [(200, reply([0, 1, 2])), (200, reply([1, 0, 2, 3]))]
        orderer = VslOrderer("k", "m", EXAMPLES, post=lambda b, k: replies.pop(0))
        self.assertEqual(orderer.order(TEXT, signs.coverage(TEXT))["order"], [1, 0, 2, 3])
        busy = [(503, b"{}"), (503, b"{}"), (200, reply([1, 0, 2, 3]))]
        self.assertEqual(VslOrderer("k", "m", EXAMPLES, post=lambda b, k: busy.pop(0)).order(TEXT, signs.coverage(TEXT))["source"], "rules")
        self.assertEqual(len(busy), 1)

    def test_quota_error_pauses_calls(self):
        calls = []

        def post(body, key):
            calls.append(1)
            return 429, b"{}"
        orderer = VslOrderer("k", "m", EXAMPLES, post=post, cooldown_s=60)
        self.assertEqual(orderer.order(TEXT, signs.coverage(TEXT))["source"], "rules")
        self.assertEqual(orderer.order(TEXT + ".", signs.coverage(TEXT + "."))["source"], "rules")
        self.assertEqual(len(calls), 1)

    def test_bundled_examples_have_gloss_order(self):
        examples = load_examples(EXAMPLES_PATH)
        self.assertGreater(len(examples), 20)
        self.assertTrue(all("|" in e["nnkh"] and e["vi"] and isinstance(e["id"], int) for e in examples))


class RoomOrderTest(unittest.TestCase):
    def opened(self):
        rooms = ConsultRooms()
        pat = rooms.open("tab1")
        doc = rooms.join("phone1", code=pat["pair_code"])
        return rooms, doc["doctor_token"], pat["patient_token"]

    def test_doctor_order_reorders_signs(self):
        rooms, doc, pat = self.opened()
        rooms.post(doc, "message", "m1", {"text": TEXT, "mode": "sign", "order": [1, 0, 2, 3]})
        last = rooms.events(pat, 0, wait_s=0)["events"][-1]
        self.assertEqual([s["meaning"] for s in last["gloss"]["signs"]], ["Bác sĩ", "Tôi", "Tôi", "Giúp đỡ"])
        self.assertEqual(last["gloss"]["order_source"], "nnkh_ai")
        self.assertNotIn("order", last)
        rooms.post(doc, "message", "m2", {"text": TEXT, "mode": "sign", "order": [0, 1, 2, 3]})
        self.assertEqual(rooms.events(pat, 0, wait_s=0)["events"][-1]["gloss"]["order_source"], "unchanged")

    def test_bad_order_rejected(self):
        rooms, doc, _ = self.opened()
        for n, order in enumerate(([0, 1], [0, 0, 1, 2], "0,1", [0, 1, 2, True], list(range(70)))):
            with self.assertRaises(RoomError) as cm:
                rooms.post(doc, "message", "b%d" % n, {"text": TEXT, "mode": "sign", "order": order})
            self.assertEqual(cm.exception.code, "invalid_order")
        with self.assertRaises(RoomError):
            rooms.post(doc, "message", "t1", {"text": TEXT, "mode": "text", "order": [0]})


class OrderHttpTest(unittest.TestCase):
    def start(self, orderer):
        from tests.test_consult_http import ConsultHttpTest
        helper = ConsultHttpTest()
        helper.addCleanup = self.addCleanup
        server = make_server("127.0.0.1", 0, None, lambda name: (False, None), "token",
                             web_root=Path(__file__).resolve().parents[1] / "web", extras=True,
                             consult=ConsultRooms(), vsl_order=orderer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        helper.port = server.server_address[1]
        return helper

    def doctor(self, helper):
        code = helper.call("POST", "/v1/consult/open", {"client_id": "tab1"})[1]["pair_code"]
        return helper.call("POST", "/v1/consult/join", {"client_id": "phone1", "code": code})[1]["doctor_token"]

    def test_order_endpoint_and_feature_flag(self):
        orderer = VslOrderer("k", "m", EXAMPLES, post=lambda b, k: (200, reply([1, 0, 2, 3])))
        h = self.start(orderer)
        self.assertTrue(h.call("GET", "/web/features.json")[1]["vsl_order"])
        doc = self.doctor(h)
        status, data, _ = h.call("POST", "/v1/consult/order", {"text": TEXT}, token=doc)
        self.assertEqual((status, data["available"], data["order"]), (200, True, [1, 0, 2, 3]))
        self.assertEqual(h.call("POST", "/v1/consult/order", {"text": ""}, token=doc)[0], 400)
        self.assertEqual(h.call("POST", "/v1/consult/order", {"text": TEXT})[0], 401)

    def test_without_gemini_order_unavailable(self):
        h = self.start(None)
        self.assertFalse(h.call("GET", "/web/features.json")[1]["vsl_order"])
        data = h.call("POST", "/v1/consult/order", {"text": TEXT}, token=self.doctor(h))[1]
        self.assertFalse(data["available"])
        self.assertEqual(len(data["signs"]), 4)



class GeminiLimitTest(unittest.TestCase):
    """Rà soát bảo mật 29-12: hai đường gọi mở cho mạng riêng, nên giới hạn lượt hỏi Gemini theo địa chỉ và số lần gọi cùng lúc."""

    def test_per_address_limit_falls_back_to_rules_without_calling_gemini(self):
        from unittest import mock
        from server.language import vsl_order as module
        calls = []

        def post(body, key):
            calls.append(1)
            return 200, reply([1, 0])
        orderer = VslOrderer("k", "m", EXAMPLES, post=post)
        texts = ["Gọi điện cho bác sĩ.", "Gọi điện cho bác sĩ!", "Gọi điện cho bác sĩ;"]
        with mock.patch.object(module, "CALLS_PER_MINUTE", 2):
            sources = [orderer.order(t, signs.coverage(t), client="10.0.0.5")["source"] for t in texts]
            other = orderer.order(texts[2], signs.coverage(texts[2]), client="10.0.0.6")["source"]
        self.assertEqual(sources, ["gemini", "gemini", "rules"])
        self.assertEqual(other, "gemini", "địa chỉ khác vẫn còn lượt")
        self.assertEqual(len(calls), 3)

    def test_busy_slots_fall_back_to_rules(self):
        orderer = VslOrderer("k", "m", EXAMPLES, post=lambda b, k: self.fail("no call while slots are busy"))
        for _ in range(2):
            orderer._slots.acquire()
        text = "Gọi điện cho bác sĩ."
        self.assertEqual(orderer.order(text, signs.coverage(text), client="10.0.0.5")["source"], "rules")

    def test_cache_ignores_spacing_and_case(self):
        calls = []

        def post(body, key):
            calls.append(1)
            return 200, reply([1, 0])
        orderer = VslOrderer("k", "m", EXAMPLES, post=post)
        for text in ("Gọi điện cho bác sĩ.", "gọi  điện cho  BÁC SĨ."):
            orderer.order(text, signs.coverage(text))
        self.assertEqual(len(calls), 1)

if __name__ == "__main__":
    unittest.main()
