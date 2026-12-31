"""signs.coverage(): câu của bác sĩ ở phiên khám, avatar ký phần ký được (22-12-2026)."""
import unittest

from server.language import signs


def code_of(name):
    return next(code for code, (_, names) in signs.LEXICON.items() if name in names)


class CoverageTest(unittest.TestCase):
    def test_partial_sentence_signs_known_words(self):
        r = signs.coverage("Bạn đau bụng ở đâu?")
        self.assertEqual([s["code"] for s in r["signs"]], [signs.YOU, code_of("đau bụng")])
        self.assertEqual(r["missing"], ["ở", "đâu"])
        self.assertEqual((r["covered"], r["total"], r["blocked"], r["catalog"]), (2, 4, None, None))

    def test_full_sentence_same_codes_as_parse(self):
        text = "Tôi là bác sĩ, tôi giúp đỡ"
        r = signs.coverage(text)
        self.assertEqual(r["signs"], signs.parse(text)["signs"])
        self.assertEqual((r["missing"], r["covered"], r["total"]), ([], 4, 4))

    def test_negation_blocks_avatar(self):
        r = signs.coverage("Không nguy hiểm")
        self.assertEqual(r["signs"], [])
        self.assertTrue(r["blocked"])

    def test_number_and_degree_block_avatar(self):
        for text in ("Uống 2 viên", "Đau rất nhiều"):
            r = signs.coverage(text)
            self.assertTrue(r["blocked"], text)
            self.assertEqual(r["signs"], [], text)

    def test_unapproved_clinic_sentence_has_no_signs(self):
        r = signs.coverage("Bạn có sốt không?")
        self.assertEqual((r["signs"], r["catalog"]), ([], "TC01"))

    def test_both_spellings_of_doctor_give_the_same_sign(self):
        for text in ("Xin chào, tôi là bác sĩ.", "Bác sĩ giúp bạn", "Bạn gọi bác sĩ", "Bạn cần bác sĩ"):
            first, second = signs.coverage(text), signs.coverage(text.replace("ĩ", "ỹ"))
            self.assertIn("K07", [s["code"] for s in first["signs"]], text)
            self.assertEqual(first["signs"], second["signs"], text)

    def test_empty_text(self):
        r = signs.coverage("   ")
        self.assertEqual((r["signs"], r["total"], r["covered"]), ([], 0, 0))

    def test_you_is_a_sign_but_friend_is_not(self):
        self.assertEqual([s["code"] for s in signs.parse("Bạn đau bụng")["signs"]], [signs.YOU, code_of("đau bụng")])
        for text in ("Bạn bè đau bụng", "Bạn học đau bụng", "Tôi kết bạn"):
            self.assertIn("bạn", signs.coverage(text)["missing"], text)

    def test_missing_person_never_flips_who_helps(self):
        """«Anh giúp tôi» thiếu «anh» sẽ thành «tôi giúp»: chỉ gửi chữ."""
        for text in ("Anh giúp tôi", "Mẹ gọi điện cho bác sĩ", "Bạn bè giúp tôi"):
            r = signs.coverage(text)
            self.assertEqual(r["signs"], [], text)
            self.assertTrue(r["blocked"], text)

    def test_pronoun_alone_is_not_signed(self):
        for text in ("Bạn mất đồ gì?", "Bạn uống nước", "Tôi viết"):
            r = signs.coverage(text)
            self.assertEqual((r["signs"], r["blocked"]), ([], None), text)


if __name__ == "__main__":
    unittest.main()
