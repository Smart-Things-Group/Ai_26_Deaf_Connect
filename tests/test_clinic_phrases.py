"""Danh mục 60 câu khám Nội (clinic_phrases.json): chưa câu nào được ký, và không làm đổi hành vi của các câu cũ."""
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from server.language import signs

DATA = json.loads(Path(signs.__file__).with_name("clinic_phrases.json").read_text(encoding="utf-8"))["phrases"]
FILL = {"[tên]": "Nguyễn Văn An", "[số]": "3"}


def spoken(sentence):
    """Câu như bác sĩ gõ: điền chỗ trống, bỏ chú thích trong ngoặc."""
    for slot, value in FILL.items():
        sentence = sentence.replace(slot, value)
    return re.sub(r"\s*\([^)]*\)", "", sentence)


class ClinicPhraseTest(unittest.TestCase):
    def test_list_is_well_formed(self):
        self.assertEqual(len(DATA), 60)
        self.assertEqual(len({item["code"] for item in DATA}), 60)
        self.assertEqual(len({item["say"] for item in DATA}), 60)
        for item in DATA:
            self.assertRegex(item["code"], r"^(TN|TC|VT|TS|KH|SK)\d{2}$")
            self.assertIn(item["group"], ("Chung", "TH", "HH", "CC"))
            self.assertIs(type(item["approved"]), bool)
            self.assertLessEqual(set(item["signs"]), set(signs.LEXICON))
            self.assertTrue(item["words"].strip(), item["code"])

    def test_nothing_is_signed_until_approved(self):
        self.assertFalse([item["code"] for item in DATA if item["approved"] or item["signs"]])

    def test_every_sentence_is_recognised_and_rejected_with_its_code(self):
        for item in DATA:
            if item.get("by_words"):
                continue
            for sentence in (item["say"], item.get("was")):
                if not sentence:
                    continue
                result = signs.parse(spoken(sentence))
                self.assertEqual((result["status"], result.get("catalog"), result["signs"]), ("reject", item["code"], []), sentence)
                self.assertIn(item["code"], result["reason"])
                self.assertIsNone(result["word"])

    def test_greeting_is_signed_word_by_word(self):
        self.assertEqual([item["code"] for item in DATA if item.get("by_words")], ["TN01"])
        for doctor in ("bác sĩ", "bác sỹ", "Bác Sỹ"):
            text = "Xin chào, tôi là %s." % doctor
            for result in (signs.parse(text), signs.coverage(text)):
                self.assertEqual([s["meaning"] for s in result["signs"]], ["chào", "Tôi", "Bác sĩ"], text)

    def test_punctuation_and_case_do_not_matter(self):
        self.assertEqual(signs.parse("BẠN CÓ SỐT KHÔNG")["catalog"], "TC01")
        self.assertEqual(signs.parse("  bạn   có sốt không ?? ")["catalog"], "TC01")
        self.assertEqual(signs.parse("Bạn tên là Lan, đúng không?")["catalog"], "TN02")

    def test_near_sentences_are_not_matched(self):
        for text in ("Bạn có sốt không, tôi nghĩ vậy", "Hôm nay bạn có sốt không", "Bạn có sốt hay không"):
            self.assertIsNone(signs.parse(text).get("catalog"), text)
            self.assertEqual(signs.parse(text)["status"], "reject", text)

        self.assertIsNone(signs.parse("Bạn có sốt").get("catalog"))   # câu kể, ký theo từ: bạn, sốt (29-12)

    def test_old_sentences_behave_as_before(self):
        self.assertEqual([s["code"] for s in signs.parse("Tôi đau bụng")["signs"]], ["K01", "K10"])
        self.assertEqual(signs.parse("Bụng tôi không đau")["status"], "reject")
        self.assertEqual(signs.parse("Bạn đau bụng không?")["reason"], "Chưa ký được câu hỏi.")

    def test_approved_sentence_with_signs_is_signed(self):
        row = {"code": "TC12", "group": "TH", "stage": "x", "say": "Bạn có ho không?", "words": "ho", "signs": ["K14"], "approved": True}
        with mock.patch.object(signs, "CLINIC", [row]), mock.patch.object(signs, "CLINIC_PATTERNS", signs._clinic_patterns()):
            result = signs.parse("Bạn có ho không?")
        self.assertEqual((result["status"], [s["code"] for s in result["signs"]], result["catalog"]), ("ok", ["K14"], "TC12"))

    def test_approved_without_signs_is_still_rejected(self):
        row = {"code": "TC12", "group": "TH", "stage": "x", "say": "Bạn có ho không?", "words": "ho", "signs": [], "approved": True}
        with mock.patch.object(signs, "CLINIC", [row]), mock.patch.object(signs, "CLINIC_PATTERNS", signs._clinic_patterns()):
            self.assertEqual(signs.parse("Bạn có ho không?")["status"], "reject")


if __name__ == "__main__":
    unittest.main()
