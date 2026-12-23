"""signs.coverage(): câu của bác sĩ ở phiên khám, avatar ký phần ký được (22-12-2026)."""
import unittest

from server.language import signs


def code_of(name):
    return next(code for code, (_, names) in signs.LEXICON.items() if name in names)


class CoverageTest(unittest.TestCase):
    def test_partial_sentence_signs_known_words(self):
        r = signs.coverage("Bạn đau bụng ở đâu?")
        self.assertEqual([s["code"] for s in r["signs"]], [code_of("đau bụng")])
        self.assertEqual(r["missing"], ["bạn", "ở", "đâu"])
        self.assertEqual((r["covered"], r["total"], r["blocked"], r["catalog"]), (1, 4, None, None))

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
        r = signs.coverage("Xin chào, tôi là bác sĩ.")
        self.assertEqual((r["signs"], r["catalog"]), ([], "TN01"))

    def test_empty_text(self):
        r = signs.coverage("   ")
        self.assertEqual((r["signs"], r["total"], r["covered"]), ([], 0, 0))

    def test_parse_unchanged(self):
        self.assertEqual(signs.parse("Bạn đau bụng")["status"], "reject")


if __name__ == "__main__":
    unittest.main()
