"""Cách nói thêm cho avatar (sign_phrases.json): chỉ dùng khi đã duyệt, và không cách nói nào được phép đổi nghĩa."""
import unittest
from unittest import mock

from server.language import signs

CLEAR = {
    "Bụng tôi đau": "K01 K10", "Tôi bị đau ở bụng": "K01 K10", "Tôi đau vùng bụng": "K01 K10", "Mắt tôi bị đau": "K01 K09",
    "Tôi thở khó khăn": "K01 K12", "Tôi hít thở khó": "K01 K12", "Tôi bị ói mửa": "K01 K13", "Tôi đi ngoài phân lỏng": "K01 K15",
    "Mũi tôi chảy nước": "K01 K16", "Tôi bị chảy mũi và ho": "K01 K16 K14", "Tôi cần hỗ trợ": "K01 K02", "Tôi bị bệnh": "K01 K11",
    "Gọi điện thoại cho bác sĩ": "K05 K07", "Bụng tôi đau và bị tiêu chảy": "K01 K10 K15",
    "Máu đang chảy, cần đi cấp cứu": "K06 K03", "Thầy thuốc giúp tôi": "K07 K02 K01",
}
UNSAFE = ("Bụng tôi không đau", "Bụng bạn đau", "Bụng con tôi đau", "Bụng tôi hết đau", "Bụng tôi đau không", "Bụng tôi đau quá",
          "Tôi bị nôn ra máu", "Tôi ho ra máu", "Tôi đi ngoài ra máu", "Tôi bị chảy máu cam", "Tôi bị bệnh gan", "Tôi thở bình thường",
          "Tôi buồn nôn", "Tôi đau dạ dày", "Tôi bị đau mắt đỏ", "Phòng cấp cứu", "Tôi đau bụng dưới", "Mắt tôi mờ",
          "Tôi nghẹt mũi", "Tôi không cần hỗ trợ", "Gọi điện thoại chưa", "Tôi hết đau ở bụng", "Tôi đau mắt trái")


def codes(text):
    return " ".join(s["code"] for s in signs.parse(text)["signs"])


class SignPhraseTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(signs, "PHRASES", signs.build_phrases(drafts=True))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_only_approved_wordings_are_used(self):
        row = {"say": "cụm thử", "signs": ["K14"], "group": "A"}
        for approved, used in ((False, False), ("true", False), (True, True)):
            with mock.patch.object(signs, "EXTRA", [{**row, "approved": approved}]):
                self.assertEqual((("cụm", "thử"), ("K14",)) in signs.build_phrases(), used)

    def test_list_is_well_formed(self):
        says = [item["say"] for item in signs.EXTRA]
        self.assertEqual(len(says), len(set(says)))
        known = {name for _, names in signs.LEXICON.values() for name in names}
        for item in signs.EXTRA:
            self.assertNotIn(item["say"], known)
            self.assertLessEqual(set(item["signs"]), set(signs.LEXICON))
            self.assertIs(type(item["approved"]), bool)
            self.assertEqual(item["group"] == "B", "note" in item, item["say"])

    def test_every_wording_gives_its_signs(self):
        for item in signs.EXTRA:
            self.assertEqual(codes(item["say"]), " ".join(item["signs"]), item["say"])

    def test_changed_meaning_is_always_rejected(self):
        for item in signs.EXTRA:
            for frame in ("không %s", "chưa %s", "hết %s", "mẹ %s", "hơi %s", "%s không", "%s chưa", "%s rất nhiều", "%s từ hôm qua",
                          "%s 3 ngày", "%s?", "nếu %s"):
                text = frame % item["say"]
                self.assertEqual(signs.parse(text)["status"], "reject", text)

    def test_sentences(self):
        for text, expected in CLEAR.items():
            self.assertEqual(codes(text), expected, text)
        for text in UNSAFE:
            self.assertEqual(signs.parse(text)["status"], "reject", text)


if __name__ == "__main__":
    unittest.main()
