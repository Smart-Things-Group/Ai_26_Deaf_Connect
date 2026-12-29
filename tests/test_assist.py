"""AI phiên dịch chế độ assist (04-12-2026): được sửa ký hiệu trong ứng viên của bộ nhận diện, trong khuôn mẫu có kiểm soát."""
import csv
import json
import tempfile
import unittest
from pathlib import Path

from server.language.composer import PhraseComposer, Word
from server.language.gemini import AssistResult, Rejected, build_assist_request, parse_assist_reply
from server.language import templates
from server.recognition.record import RecognitionLog


def word(label, *candidates, start=1000):
    return Word(label, templates.MEANINGS[label], start, start + 500, start + 600, 1, tuple(candidates))


def reply(sentence, signs, corrections=(), confidence="high"):
    content = json.dumps({"sentence": sentence, "signs": signs, "corrections": list(corrections),
                          "confidence": confidence}, ensure_ascii=False)
    return json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


# Ví dụ thật 04-12: ký "Cấp cứu", bộ nhận diện chọn "Tôi" nhưng "Cấp cứu" là ứng viên thứ hai.
EMERGENCY = [word("K01", ("K01", .55), ("K03", .35), ("K10", .05))]
FIX = {"position": 0, "from": "K01", "to": "K03", "reason": "ký hiệu hai tay, hay bị nhận thành Tôi"}


class ParseAssistTest(unittest.TestCase):
    def test_correction_to_a_candidate_is_used_and_declared(self):
        result = parse_assist_reply(reply("Cần cấp cứu", ["K03"], [FIX]), EMERGENCY)
        self.assertIsInstance(result, AssistResult)
        self.assertEqual((result.text, result.signs), ("Cần cấp cứu.", ["K03"]))
        self.assertEqual(result.corrections, [{"position": 0, "from": "Tôi", "to": "Cấp cứu",
                                                "reason": FIX["reason"]}])

    def test_keeping_the_recognised_sign_needs_no_correction(self):
        result = parse_assist_reply(reply("Tôi bị đau bụng.", ["K01", "K10"]),
                                    [word("K01", ("K01", .8)), word("K10", ("K10", .9), start=2000)])
        self.assertEqual((result.text, result.corrections), ("Tôi bị đau bụng.", []))

    def test_low_confidence_keeps_the_sentence_and_reports_it_separately(self):
        result = parse_assist_reply(reply("Cần cấp cứu.", ["K03"], [FIX], "low"), EMERGENCY)
        self.assertEqual((result.text, result.confidence), ("Cần cấp cứu.", "low"))

    def test_every_way_of_breaking_the_template_is_rejected(self):
        cases = {
            "label_not_a_candidate": reply("Bị khó thở.", ["K12"], [{"position": 0, "from": "K01", "to": "K12", "reason": "x"}]),
            "undeclared_correction": reply("Cần cấp cứu.", ["K03"]),
            "inconsistent_correction": reply("Cần cấp cứu.", ["K03"], [{"position": 0, "from": "K10", "to": "K03", "reason": "x"}]),
            "changed_count": reply("Tôi cần cấp cứu.", ["K01", "K03"]),
            "added_negation": reply("Không cần cấp cứu.", ["K03"], [FIX]),
            "missing_sign": reply("Cần giúp.", ["K03"], [FIX]),
            "added_person": reply("Mẹ tôi cần cấp cứu.", ["K03"], [FIX]),
            "invalid_response": b"{}",
        }
        for reason, data in cases.items():
            with self.subTest(reason=reason):
                with self.assertRaises(Rejected) as caught:
                    parse_assist_reply(data, EMERGENCY)
                self.assertEqual(str(caught.exception), reason)

    def test_sentence_may_follow_vietnamese_order_but_signs_keep_signing_order(self):
        words = [word("K07", ("K07", .8), ("K05", .1)), word("K05", ("K05", .7), ("K07", .2), start=2000)]
        result = parse_assist_reply(reply("Gọi bác sĩ.", ["K07", "K05"]), words)
        self.assertEqual((result.text, result.signs), ("Gọi bác sĩ.", ["K07", "K05"]))
        with self.assertRaises(Rejected):  # hoán đổi vị trí giả làm "sửa" thì không được
            parse_assist_reply(reply("Gọi bác sĩ.", ["K05", "K07"], [
                {"position": 0, "from": "K07", "to": "K05", "reason": "x"},
                {"position": 1, "from": "K05", "to": "K07", "reason": "x"}]), words)

    def test_doctor_is_only_refused_as_the_one_who_is_ill(self):
        words = [word("K01", ("K01", .8)), word("K11", ("K11", .8), start=2000), word("K07", ("K07", .8), start=3000)]
        ok = parse_assist_reply(reply("Tôi cần gọi bác sĩ vì bị ốm.", ["K01", "K11", "K07"]), words)
        self.assertEqual(ok.text, "Tôi cần gọi bác sĩ vì bị ốm.")
        for wrong in ("Bác sĩ bị ốm, tôi.", "Tôi thấy ốm, bác sĩ cần giúp."):
            with self.subTest(wrong=wrong), self.assertRaises(Rejected):
                parse_assist_reply(reply(wrong, ["K01", "K11", "K07"]), words)

    def test_a_confident_sign_cannot_be_changed(self):
        sure = [word("K01", ("K01", .95), ("K03", .04))]
        with self.assertRaises(Rejected) as caught:
            parse_assist_reply(reply("Cần cấp cứu.", ["K03"], [FIX]), sure)
        self.assertEqual(str(caught.exception), "changed_confident_sign")

    def test_request_sends_candidates_confusions_and_context_but_no_timing(self):
        body = json.loads(build_assist_request("m", EMERGENCY, ["Tôi bị ốm."]).decode("utf-8"))
        data = body["messages"][1]["content"]
        self.assertIn('"candidates"', data)
        self.assertIn("Cấp cứu", data)
        self.assertIn("Tôi bị ốm.", data)
        self.assertIn("known_confusions", data)
        for secret in ("start_ms", "boundary_ms", "ready_ms", "segment"):
            self.assertNotIn(secret, data)

    def test_request_only_presents_the_running_models_signs(self):
        a5 = ["K%02d" % n for n in range(1, 13)]
        data = json.loads(build_assist_request("m", EMERGENCY, (), a5).decode("utf-8"))["messages"][1]["content"]
        self.assertIn("chỉ biết 12 ký hiệu", data)
        self.assertNotIn("Mệt mỏi", data)
        self.assertNotIn('"K17"', data)
        a6 = ["K%02d" % n for n in range(1, 18) if n != 8]
        data = json.loads(build_assist_request("m", EMERGENCY, (), a6).decode("utf-8"))["messages"][1]["content"]
        self.assertIn("chỉ biết 16 ký hiệu", data)
        self.assertIn("K13, K14, K15, K16, K17)", data)
        self.assertIn('"a":"K12","b":"K17"', data)
        self.assertNotIn("Chữ viết", data)


class Job:
    def __init__(self, result):
        self.result, self.done, self.finished_at, self.id = result, True, 0.0, 1


class AssistWriter:
    mode = "assist"

    def __init__(self, result):
        self.result, self.calls = result, []

    def submit(self, words, context=()):
        self.calls.append(([w.label for w in words], list(context)))
        return Job(self.result)


class ComposerAssistTest(unittest.TestCase):
    def test_single_word_goes_to_ai_and_the_correction_reaches_the_sentence(self):
        writer = AssistWriter(AssistResult("Cần cấp cứu.", ["K03"], [{"position": 0, "from": "Tôi", "to": "Cấp cứu",
                                                                      "reason": "r"}], "medium"))
        composer = PhraseComposer(writer, pause_s=1.0, rules=templates)
        composer.add(EMERGENCY[0], 0.0)
        sentence, = composer.tick(2.0, False)
        self.assertEqual((sentence.text, sentence.source, sentence.confidence), ("Cần cấp cứu.", "ai", "medium"))
        self.assertEqual(sentence.corrections[0]["to"], "Cấp cứu")
        self.assertEqual(writer.calls, [(["K01"], [])])
        # Câu trước được gửi làm ngữ cảnh cho lần sau.
        composer.add(word("K11", ("K11", .9), start=9000), 3.0)
        composer.tick(5.0, False)
        self.assertEqual(writer.calls[1], (["K11"], ["Cần cấp cứu."]))

    def test_template_is_the_fallback_when_ai_fails(self):
        writer = AssistWriter(None)
        composer = PhraseComposer(writer, pause_s=1.0, rules=templates)
        composer.add(word("K11", ("K11", .9)), 0.0)
        sentence, = composer.tick(2.0, False)
        self.assertEqual((sentence.text, sentence.source), ("Tôi bị ốm.", "template"))

    def test_template_is_used_after_three_and_a_half_seconds_without_an_answer(self):
        # Chủ dự án 30-12-2026: Gemini không trả lời kịp thì dùng câu mẫu, không bắt người ký đợi.
        writer = AssistWriter(None)
        writer.submit = lambda words, context=(): job
        job = Job(None)
        job.done = False
        composer = PhraseComposer(writer, pause_s=1.0, rules=templates)
        composer.add(word("K11", ("K11", .9)), 0.0)
        self.assertEqual(composer.tick(1.0, False), [])
        self.assertEqual(composer.tick(4.4, False), [])
        sentence, = composer.tick(4.5, False)
        self.assertEqual((sentence.text, sentence.source), ("Tôi bị ốm.", "template"))

    def test_ai_may_say_toi_for_a_symptom_and_need_without_the_toi_sign(self):
        words = [word("K06", ("K06", .8)), word("K03", ("K03", .8), start=2000)]
        result = parse_assist_reply(reply("Tôi đang chảy máu, cần được cấp cứu.", ["K06", "K03"]), words)
        self.assertEqual(result.text, "Tôi đang chảy máu, cần được cấp cứu.")
        with self.assertRaises(Rejected):
            parse_assist_reply(reply("Mẹ tôi đang chảy máu, cần được cấp cứu.", ["K06", "K03"]), words)
        doctor = [word("K07", ("K07", .8)), word("K05", ("K05", .8), start=2000)]
        with self.assertRaises(Rejected):
            parse_assist_reply(reply("Tôi gọi bác sĩ.", ["K07", "K05"]), doctor)


class RecognitionLogTest(unittest.TestCase):
    def test_words_and_sentences_are_appended_with_a_header(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recognized.csv"
            record = RecognitionLog(path)
            record.write("word", "abcdef123456", phrase=1, label="K01", text="Tôi", candidates=[("K01", .55), ("K03", .35)],
                         source="model")
            record.write("sentence", "abcdef123456", phrase=1, label="K03", text="Cần cấp cứu.", words=["Tôi"],
                         source="ai", confidence="medium", corrections=[{"from": "Tôi", "to": "Cấp cứu"}])
            with open(path, encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
        self.assertEqual([r["kind"] for r in rows], ["word", "sentence"])
        self.assertEqual(rows[0]["candidates"], "K01 0.55; K03 0.35")
        self.assertEqual(rows[1]["corrections"], "Tôi->Cấp cứu")
        self.assertEqual(rows[0]["session"], "abcdef12")

    def test_names_threshold_and_near_misses_are_written(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recognized.csv"
            record = RecognitionLog(path)
            record.write("word", "abcdef123456", phrase=1, label="K12", text="Khó thở", candidates=[("K12", .72)],
                         candidates_named="Khó thở 0.72; Đau bụng 0.18", threshold="0.60", source="model")
            record.write("rejected", "abcdef123456", label="K01", text="Tôi", candidates_named="Tôi 0.44",
                         threshold="0.50", confidence="0.44", source="below_threshold")
            with open(path, encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
        self.assertEqual([(r["kind"], r["candidates_named"], r["threshold"]) for r in rows],
                         [("word", "Khó thở 0.72; Đau bụng 0.18", "0.60"), ("rejected", "Tôi 0.44", "0.50")])
        self.assertEqual(rows[1]["confidence"], "0.44")

    def test_file_with_the_old_header_is_moved_aside(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recognized.csv"
            path.write_text("time,session,kind\n2026,x,word\n", encoding="utf-8")
            RecognitionLog(path).write("word", "s", label="K01", text="Tôi")
            with open(path, encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            self.assertTrue(path.with_suffix(".old.csv").exists())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["threshold"], "")


if __name__ == "__main__":
    unittest.main()
