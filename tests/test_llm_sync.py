"""DCV-106 (chủ dự án 28-12-2026): mọi chỗ gọi Gemini dùng chung một khối ngữ pháp NNKH, không để chỗ có chỗ không."""
import json
import unittest

from server.language import gemini, vsl_order
from server.language.templates import MEANINGS
from server.language.vsl_prompt import GRAMMAR, ORDER_NOTE, SIGNER_NOTE, role


class Word:
    def __init__(self, label, candidates=()):
        self.label, self.text, self.candidates = label, MEANINGS[label], list(candidates) or [(label, 0.8)]


def prompt(body):
    return json.loads(body.decode("utf-8"))["messages"][1]["content"]


class SharedGrammarTest(unittest.TestCase):
    def test_every_gemini_prompt_carries_the_same_grammar(self):
        strict = prompt(gemini.build_request("m", [Word("K07"), Word("K05")]))
        assist = prompt(gemini.build_assist_request("m", [Word("K07"), Word("K05")]))
        gloss = {"signs": [{"code": "K05", "meaning": "Gọi điện"}, {"code": "K07", "meaning": "Bác sĩ"}], "missing": []}
        order = prompt(vsl_order.build_request("m", "Gọi điện cho bác sĩ.", gloss, []))
        for name, text in (("strict", strict), ("assist", assist), ("order", order)):
            self.assertIn(GRAMMAR, text, name)
        self.assertIn(SIGNER_NOTE, assist)
        self.assertIn(ORDER_NOTE, order)

    def test_signer_prompts_list_the_whole_vocabulary(self):
        strict = prompt(gemini.build_request("m", [Word("K01")]))
        for code, meaning in MEANINGS.items():
            self.assertIn("%s = %s (" % (code, meaning), strict)

    def test_order_request_tells_gemini_each_sign_role(self):
        gloss = {"signs": [{"code": "K05", "meaning": "Gọi điện"}, {"code": "K07", "meaning": "Bác sĩ"}], "missing": []}
        data = prompt(vsl_order.build_request("m", "Gọi điện cho bác sĩ.", gloss, []))
        signs = json.loads(data[data.rindex("{\"doctor_sentence\""):])["signs"]
        self.assertEqual([s["role"] for s in signs], ["động từ", "danh từ (tân ngữ hoặc chủ ngữ)"])
        self.assertEqual(role("khong-co-7494"), "phủ định")
        self.assertEqual(role("khong-ro-ma-nay"), "")


def reply(content):
    return json.dumps({"choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]}).encode("utf-8")


class AddedDoctorTest(unittest.TestCase):
    """Gemini thật 28-12: [Chảy máu, Gọi điện] -> "Tôi đang chảy máu, gọi bác sĩ." Bác sĩ không được ký thì không được có."""

    def test_assist_rejects_a_doctor_that_was_not_signed(self):
        words = [Word("K06"), Word("K05")]
        bad = reply({"sentence": "Tôi đang chảy máu, gọi bác sĩ.", "signs": ["K06", "K05"], "corrections": [], "confidence": "medium"})
        with self.assertRaises(gemini.Rejected):
            gemini.parse_assist_reply(bad, words)
        good = reply({"sentence": "Tôi đang chảy máu, cần gọi điện.", "signs": ["K06", "K05"], "corrections": [], "confidence": "high"})
        self.assertEqual(gemini.parse_assist_reply(good, words).text, "Tôi đang chảy máu, cần gọi điện.")

    def test_strict_rejects_it_too_and_keeps_a_signed_doctor(self):
        with self.assertRaises(gemini.Rejected):
            gemini.parse_reply(reply({"text_vi": "Tôi đang chảy máu, gọi bác sĩ.", "status": "complete"}), [Word("K06"), Word("K05")])
        self.assertEqual(gemini.parse_reply(reply({"text_vi": "Bác sĩ ơi, tôi cần giúp đỡ.", "status": "complete"}),
                                            [Word("K07"), Word("K02")]), "Bác sĩ ơi, tôi cần giúp đỡ.")


if __name__ == "__main__":
    unittest.main()
