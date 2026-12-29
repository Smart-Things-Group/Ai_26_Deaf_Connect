"""Quy tắc trật tự ký hiệu NNKH (tài liệu QIPEDC 2020, trang 25-28)."""
import unittest

from server.language import signs, vsl_grammar as G


def arranged(text):
    gloss = signs.coverage(text)
    plan = G.arrange(text, [s["code"] for s in gloss["signs"]])
    return [gloss["signs"][n]["meaning"].split(" /")[0] for n in plan["order"]], plan


class ArrangeTest(unittest.TestCase):
    def check(self, rows):
        for text, expected in rows:
            with self.subTest(text):
                self.assertEqual(" | ".join(arranged(text)[0]), expected)

    def test_question_sign_last(self):
        self.check([("Bao giờ khám bệnh?", "khám | bao giờ?"),
                    ("Bao giờ sốt, ho?", "sốt | Ho | bao giờ?"),
                    ("Sốt lúc nào?", "sốt | lúc nào"),
                    ("Lúc nào mệt, nghỉ ngơi.", "lúc nào | mệt | nghỉ ngơi"),
                    ("Mỗi ngày đi vệ sinh bao nhiêu lần?", "mỗi ngày | đi vệ sinh | bao nhiêu?")])

    def test_you_as_object_and_owner(self):
        self.check([("Bác sĩ giúp đỡ bạn.", "Bác sĩ | bạn | Giúp đỡ"),
                    ("Bạn giúp tôi.", "bạn | Tôi | Giúp đỡ"),
                    ("Bác sĩ khám bệnh cho bạn.", "Bác sĩ | bạn | khám"),
                    ("Bác sĩ khám bụng cho bạn.", "Bác sĩ | bạn | bụng | khám"),
                    ("Bác sĩ gọi điện cho gia đình của bạn.", "Bác sĩ | bạn | gia đình | Gọi điện"),
                    ("Gia đình bạn gọi điện cho bác sĩ.", "bạn | gia đình | Bác sĩ | Gọi điện")])

    def test_negation_after_what_it_negates(self):
        self.check([("Bệnh nhân không có sốt.", "bệnh nhân | sốt | không có"),
                    ("Đau bụng, không có sốt.", "Đau bụng | sốt | không có"),
                    ("Không có sốt. Ho.", "sốt | không có | Ho"),
                    ("Bệnh nhân không hiểu bác sĩ", "bệnh nhân | Bác sĩ | không hiểu")])

    def test_negation_with_several_ideas_is_never_moved(self):
        for text in ("Không có sốt, ho", "Không có sốt nhưng có ho", "Không có sốt và ho", "Không có đau bụng, nghỉ ngơi"):
            with self.subTest(text):
                _, plan = arranged(text)
                self.assertTrue(plan["ambiguous"])
                self.assertEqual(plan["order"], sorted(plan["order"]))

    def test_object_before_verb(self):
        self.check([("Bác sĩ khám bệnh cho bệnh nhân", "Bác sĩ | bệnh nhân | khám"),
                    ("Khám phổi và tim", "phổi | tim | khám"),
                    ("Khám phổi, xét nghiệm máu", "phổi | khám | máu | xét nghiệm"),
                    ("Gọi điện cho bác sĩ", "Bác sĩ | Gọi điện"),
                    ("Hẹn bác sĩ lúc nào?", "Bác sĩ | hẹn | lúc nào")])

    def test_noun_that_may_be_the_next_subject_stays(self):
        self.check([("Khám bệnh rồi tôi gọi điện", "khám | Tôi | Gọi điện"),
                    ("Gọi điện cho bác sĩ khám bệnh", "Gọi điện | Bác sĩ | khám")])

    def test_lists_and_sentences_keep_their_order(self):
        self.check([("Khó thở, nguy hiểm, cần cấp cứu", "Khó thở | Nguy hiểm | Cấp cứu"),
                    ("Tuần trước sốt. Bao giờ khám bệnh?", "tuần trước | sốt | khám | bao giờ?")])

    def test_order_is_always_a_permutation_and_allowed_by_its_own_rules(self):
        words = ["bác sĩ", "không có", "khám bệnh", "phổi", "bao giờ", "sốt", "gọi điện cho", "lúc nào", "tuần trước"]
        for a in words:
            for b in words:
                for c in words:
                    for mark in (" ", ", ", " và "):
                        text = a + mark + b + " " + c + "?"
                        gloss = signs.coverage(text)
                        plan = G.arrange(text, [s["code"] for s in gloss["signs"]])
                        self.assertEqual(sorted(plan["order"]), list(range(len(gloss["signs"]))), text)
                        self.assertTrue(G.allows(plan, plan["order"]), text)

    def test_codes_that_do_not_match_the_text_are_left_alone(self):
        self.assertIsNone(G.arrange("Bao giờ khám bệnh?", ["K01", "K02"]))

    def test_question_without_question_sign_is_flagged(self):
        for text, flagged in (("Bạn bị sốt à?", True), ("Bạn sốt?", True), ("Bạn sốt.", False), ("Sốt lúc nào?", False),
                              ("Bạn sốt không?", False)):   # câu cuối đã bị chặn, chỉ gửi chữ
            with self.subTest(text):
                self.assertEqual(bool(G.question_note(text, signs.coverage(text))), flagged)



class SubjectStaysBeforeVerbTest(unittest.TestCase):
    """Gemini thật 28-12: "Tôi là bác sĩ, tôi giúp đỡ bạn." -> Tôi | Bác sĩ | Giúp đỡ | Tôi (ngược nghĩa) phải bị loại."""

    def test_subject_cannot_move_behind_its_verb(self):
        text = "Tôi là bác sĩ, tôi giúp đỡ bạn."
        plan = G.arrange(text, [s["code"] for s in signs.coverage(text)["signs"]])
        self.assertTrue(G.allows(plan, [0, 1, 2, 4, 3]))
        self.assertFalse(G.allows(plan, [0, 1, 2, 3, 4]))
        self.assertFalse(G.allows(plan, [0, 1, 4, 3, 2]))

    def test_time_may_still_move(self):
        text = "Bác sĩ hẹn bệnh nhân tuần sau."
        plan = G.arrange(text, [s["code"] for s in signs.coverage(text)["signs"]])
        self.assertEqual(plan["order"], [0, 2, 1, 3, 4])
        self.assertTrue(G.allows(plan, [0, 2, 3, 4, 1]))

if __name__ == "__main__":
    unittest.main()
