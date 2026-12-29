"""Mẫu câu K12 đã duyệt (docs/phrase_templates.md). Không gọi Internet."""
import itertools
import json
import re
import time
import unittest

from server.config import DEFAULTS, MODELS_PATH
from server.language.composer import Word, k12_composer
from server.language.gemini import DOCTOR_AS_SUBJECT, NEGATION, PERSON, GeminiWriter
from server.language.templates import MEANINGS, STATES, common_sentences, fallback, render
from server.recognition.classifier import MODELS, load_classifier
from server.recognition.hub import Hub
from server.tools.try_gemini import compose
from tests.helpers import STEP_MS, ScriptedClassifier, ScriptedTracker, sign_frames, wait_until
from tests.test_language import Job, Writer, reply
from yanshee_client.ui import describe_history, describe_source

TEXTS = load_classifier(MODELS_PATH, DEFAULTS["model"]).texts
CODE = {text: label for label, text in MEANINGS.items()}  # mọi từ, gồm 5 từ của k16_a6


def words(*texts):
    return [Word(CODE[text], text, 1000 * n, 1000 * n + 500, 1000 * n + 800, n + 1) for n, text in enumerate(texts)]


class RenderTest(unittest.TestCase):
    def check(self, expected, *texts):
        self.assertEqual(render(words(*texts)), expected, texts)

    def test_meanings_match_every_k12_model(self):
        for name, spec in MODELS.items():
            if spec.composes:
                texts = load_classifier(MODELS_PATH, name).texts
                self.assertLessEqual(texts.items(), MEANINGS.items(), name)
        self.assertEqual(set(load_classifier(MODELS_PATH, "k12_a5").texts), {"K%02d" % n for n in range(1, 13)})
        self.assertEqual(set(load_classifier(MODELS_PATH, "k16_a6").texts),
                         {"K%02d" % n for n in range(1, 18)} - {"K08"})

    def test_five_new_symptoms_of_round_6(self):
        # Chủ dự án duyệt 11-12-2026; Mệt mỏi nói là "thấy mệt".
        for text, expected in {"Nôn ói": "Tôi bị nôn ói.", "Ho": "Tôi bị ho.", "Tiêu chảy": "Tôi bị tiêu chảy.",
                               "Sổ mũi": "Tôi bị sổ mũi.", "Mệt mỏi": "Tôi thấy mệt."}.items():
            self.check(expected, text)
        self.check("Tôi bị ho và sổ mũi.", "Ho", "Sổ mũi")
        self.check("Tôi bị nôn ói, cần được cấp cứu.", "Nôn ói", "Cấp cứu")
        self.check("Tôi bị tiêu chảy và thấy mệt, cần giúp đỡ.", "Tôi", "Tiêu chảy", "Mệt mỏi", "Giúp đỡ")

    def test_symptoms_and_needs_are_said_as_toi_even_without_signing_toi(self):
        # Chủ dự án 08-12-2026: người ký nói về chính mình; từ "Tôi" còn hay bị nhận sai.
        for text, expected in {"Giúp đỡ": "Tôi cần giúp đỡ.", "Cấp cứu": "Tôi cần được cấp cứu.", "Ốm đau": "Tôi bị ốm.",
                               "Đau bụng": "Tôi bị đau bụng.", "Đau mắt": "Tôi bị đau mắt.",
                               "Chảy máu": "Tôi đang chảy máu.", "Khó thở": "Tôi bị khó thở."}.items():
            self.check(expected, text)
            self.check(expected, "Tôi", text)

    def test_demo_script_19_with_or_without_toi(self):
        self.check("Tôi đang chảy máu, cần được cấp cứu.", "Chảy máu", "Cấp cứu")
        self.check("Tôi đang chảy máu, cần được cấp cứu.", "Tôi", "Chảy máu", "Cấp cứu")

    def test_words_without_a_template(self):
        for texts in (("Tôi",), ("Chữ viết",), ("Tôi", "Chữ viết"), ("Ốm đau", "Chữ viết")):
            self.check(None, *texts)
            self.assertIsNone(fallback(words(*texts)), texts)

    def test_doctor_phone_and_danger(self):
        # Chủ dự án 30-12-2026: thêm mẫu cho mọi từ; trật tự theo tài liệu QIPEDC 2020 (tân ngữ trước động từ).
        for texts, expected in {
                ("Bác sĩ",): "Tôi cần bác sĩ.", ("Gọi điện",): "Tôi cần gọi điện.", ("Nguy hiểm",): "Nguy hiểm.",
                ("Tôi", "Nguy hiểm"): "Tôi đang gặp nguy hiểm.",
                ("Tôi", "Bác sĩ", "Gọi điện"): "Tôi cần gọi điện cho bác sĩ.",
                ("Gọi điện", "Bác sĩ"): "Tôi cần gọi điện cho bác sĩ.",
                ("Bác sĩ", "Tôi", "Giúp đỡ"): "Tôi cần bác sĩ giúp đỡ.",
                ("Bác sĩ", "Cấp cứu"): "Tôi cần bác sĩ cấp cứu.",
                ("Cấp cứu", "Gọi điện"): "Tôi cần gọi điện cấp cứu.",
                ("Gọi điện", "Bác sĩ", "Cấp cứu"): "Tôi cần gọi điện cho bác sĩ và cần được cấp cứu.",
                ("Đau bụng", "Bác sĩ"): "Tôi bị đau bụng, cần bác sĩ.",
                ("Bác sĩ", "Tôi", "Đau bụng"): "Bác sĩ ơi, tôi bị đau bụng.",
                ("Nguy hiểm", "Giúp đỡ"): "Nguy hiểm, tôi cần giúp đỡ.",
                ("Khó thở", "Nguy hiểm", "Cấp cứu"): "Tôi bị khó thở, đang gặp nguy hiểm, cần được cấp cứu.",
        }.items():
            self.check(expected, *texts)

    def test_long_phrase(self):
        self.check("Tôi bị đau bụng, nôn ói, tiêu chảy và thấy mệt, cần bác sĩ giúp đỡ.",
                   "Tôi", "Đau bụng", "Nôn ói", "Tiêu chảy", "Mệt mỏi", "Bác sĩ", "Giúp đỡ")

    def test_two_readings_go_to_gemini_with_a_rule_sentence_in_reserve(self):
        for texts, expected in {
                ("Bác sĩ", "Tôi", "Gọi điện"): "Tôi cần bác sĩ gọi điện cho tôi.",
                ("Gọi điện", "Giúp đỡ"): "Tôi cần gọi điện và cần giúp đỡ.",
                ("Ho", "Bác sĩ", "Gọi điện", "Giúp đỡ"): "Tôi bị ho, cần gọi điện cho bác sĩ và cần giúp đỡ."}.items():
            self.check(None, *texts)
            self.assertEqual(fallback(words(*texts)), expected)

    def test_symptoms_then_one_need(self):
        self.check("Tôi bị đau bụng và khó thở.", "Đau bụng", "Khó thở")
        self.check("Tôi bị đau bụng và đang chảy máu.", "Đau bụng", "Chảy máu")
        self.check("Tôi bị đau bụng, đau mắt và khó thở.", "Tôi", "Đau bụng", "Đau mắt", "Khó thở")
        self.check("Tôi bị đau bụng, cần giúp đỡ.", "Tôi", "Đau bụng", "Giúp đỡ")
        self.check("Tôi bị ốm, cần được cấp cứu.", "Ốm đau", "Cấp cứu")

    def test_other_orders_say_the_same_thing(self):
        self.check("Tôi cần giúp đỡ.", "Giúp đỡ", "Tôi")
        self.check("Tôi bị đau bụng.", "Đau bụng", "Tôi")
        self.check("Tôi bị đau bụng, cần giúp đỡ.", "Giúp đỡ", "Đau bụng")
        self.check("Tôi cần giúp đỡ và cần được cấp cứu.", "Giúp đỡ", "Cấp cứu")
        self.check("Tôi bị đau bụng và khó thở.", "Đau bụng", "Khó thở", "Đau bụng")

    def test_immediate_repeats_are_said_once(self):
        self.check("Tôi bị ốm.", "Ốm đau", "Ốm đau")
        self.check("Tôi cần giúp đỡ.", "Tôi", "Tôi", "Giúp đỡ", "Giúp đỡ")
        self.check("Nguy hiểm.", "Nguy hiểm", "Nguy hiểm", "Nguy hiểm")

    def test_every_phrase_of_the_running_model_keeps_all_words_and_adds_nothing(self):
        part = {"Ốm đau": "ốm", "Mệt mỏi": "mệt"}
        states = {MEANINGS[label] for label in STATES}
        texts_a6 = load_classifier(MODELS_PATH, "k16_a6").texts.values()
        for size in (1, 2, 3, 4):
            for texts in itertools.product(texts_a6, repeat=size):
                sentence = fallback(words(*texts))
                if set(texts) == {"Tôi"}:
                    self.assertIsNone(sentence)
                    continue
                low, signed = " %s " % re.sub(r"[^\w ]", "", sentence.lower()), set(texts)
                missing = [text for text in signed if " %s " % part.get(text, text.lower()) not in low]
                extra = [text for text in set(texts_a6) - signed - {"Tôi"} if " %s " % part.get(text, text.lower()) in low]
                people = {person.lower() for person in PERSON.findall(sentence)} - {"tôi"}
                if (missing or extra or NEGATION.search(sentence) or DOCTOR_AS_SUBJECT.search(sentence)
                        or people - {text.lower() for text in signed} or not sentence.endswith(".")
                        or (signed & states and "tôi" not in low)):
                    self.fail((texts, sentence, missing, extra))
                self.assertIn(render(words(*texts)), (None, sentence))

    def test_common_sentences_are_prepared_for_speech(self):
        sentences = common_sentences()
        self.assertEqual((len(sentences), len(set(sentences))), (52, 52))
        a5 = common_sentences(load_classifier(MODELS_PATH, "k12_a5").texts)
        self.assertEqual((len(a5), len(set(a5))), (32, 32))  # A5 không tạo sẵn câu cho từ nó không nhận được
        self.assertNotIn("Tôi bị ho.", a5)
        self.assertIn("Tôi thấy mệt, cần được cấp cứu.", sentences)
        self.assertIn("Tôi cần giúp đỡ.", sentences)
        self.assertIn("Tôi đang chảy máu, cần được cấp cứu.", sentences)
        self.assertIn("Tôi bị ốm.", sentences)


class ComposerTemplateTest(unittest.TestCase):
    def finish(self, texts, *jobs, gap=False, interrupted=False):
        self.writer = Writer(*jobs)
        composer = k12_composer(self.writer, pause_s=2.0)
        for item in words(*texts):
            composer.add(item, 0)
        if gap:
            composer.missed(9, "unknown", 9000)
        if interrupted:
            composer.interrupt()
        sentence, = composer.tick(2, False)
        return sentence

    def test_template_is_used_without_gemini_and_original_words_are_kept(self):
        for texts, expected in ((("Giúp đỡ",), "Tôi cần giúp đỡ."), (("Tôi", "Ốm đau"), "Tôi bị ốm."),
                                (("Nguy hiểm", "Nguy hiểm"), "Nguy hiểm.")):
            sentence = self.finish(texts, Job("Câu của Gemini."))
            self.assertEqual((sentence.text, sentence.source, [w.text for w in sentence.words], self.writer.received),
                             (expected, "template", list(texts), []))

    def test_incomplete_or_interrupted_phrases_stay_literal(self):
        sentence = self.finish(("Giúp đỡ",), gap=True)
        self.assertEqual((sentence.text, sentence.source, sentence.incomplete), ("Giúp đỡ.", "word", True))
        sentence = self.finish(("Ốm đau", "Ốm đau"), Job("Không được dùng."), gap=True)
        self.assertEqual((sentence.text, sentence.source, self.writer.received), ("Ốm đau. Ốm đau.", "words", []))
        sentence = self.finish(("Tôi", "Giúp đỡ"), Job("Không được dùng."), interrupted=True)
        self.assertEqual((sentence.text, sentence.source, self.writer.received), ("Tôi. Giúp đỡ.", "interrupted", []))

    def test_single_word_without_a_template_stays_as_it_is(self):
        sentence = self.finish(("Tôi",))
        self.assertEqual((sentence.text, sentence.source, self.writer.received), ("Tôi.", "word", []))

    def test_ambiguous_phrase_goes_to_gemini_and_falls_back_to_the_rule_sentence(self):
        texts = ("Gọi điện", "Gọi điện", "Giúp đỡ")
        sentence = self.finish(texts, Job("Tôi cần gọi điện nhờ giúp đỡ."))
        self.assertEqual((sentence.text, sentence.source), ("Tôi cần gọi điện nhờ giúp đỡ.", "gemini"))
        self.assertEqual(self.writer.received, [["Gọi điện", "Giúp đỡ"]])
        sentence = self.finish(texts, Job(None))  # hết lượt, lỗi hoặc bị loại
        self.assertEqual((sentence.text, sentence.source), ("Tôi cần gọi điện và cần giúp đỡ.", "template"))
        self.assertEqual([word.text for word in sentence.words], list(texts))

    def test_rule_sentence_is_used_without_any_gemini(self):
        composer = k12_composer(None, pause_s=2.0)
        for item in words("Bác sĩ", "Tôi", "Gọi điện"):
            composer.add(item, 0)
        sentence, = composer.tick(2, False)
        self.assertEqual((sentence.text, sentence.source), ("Tôi cần bác sĩ gọi điện cho tôi.", "template"))

    def test_try_gemini_uses_the_same_templates(self):
        writer = Writer(Job("Không được dùng."))
        sentence = compose(["K01", "K02"], TEXTS, writer)
        self.assertEqual((sentence.text, sentence.source, writer.received), ("Tôi cần giúp đỡ.", "template", []))


class GeminiPersonTest(unittest.TestCase):
    def ask(self, text, *texts):
        self.sent = []

        def post(body, key):
            self.sent.append(json.loads(body.decode("utf-8")))
            return reply(text)

        writer = GeminiWriter("secret-key", "m", post=post)
        writer.start()
        self.addCleanup(writer.stop)
        job = writer.submit(words(*texts))
        self.assertTrue(wait_until(lambda: job.done))
        return job.result

    def test_person_that_was_not_signed_is_rejected(self):
        for text in ("Bạn cần bác sĩ giúp đỡ.", "Hãy giúp mình gọi bác sĩ.", "Anh ấy cần bác sĩ giúp.",
                     "Mẹ tôi cần bác sĩ giúp đỡ."):
            with self.assertLogs("server.language.gemini", "WARNING") as logs:
                self.assertIsNone(self.ask(text, "Bác sĩ", "Giúp đỡ"), text)
            self.assertIn("added_person", logs.output[0])

    def test_toi_is_implied_by_a_symptom_or_need(self):
        with self.assertLogs("server.language.gemini"):
            self.assertEqual(self.ask("Tôi cần bác sĩ giúp đỡ.", "Bác sĩ", "Giúp đỡ"), "Tôi cần bác sĩ giúp đỡ.")
        with self.assertLogs("server.language.gemini"):
            self.assertEqual(self.ask("Tôi gặp nguy hiểm, cần được cấp cứu.", "Nguy hiểm", "Cấp cứu"),
                             "Tôi gặp nguy hiểm, cần được cấp cứu.")
        with self.assertLogs("server.language.gemini", "WARNING"):  # không có triệu chứng hay nhu cầu
            self.assertIsNone(self.ask("Tôi gọi bác sĩ.", "Gọi điện", "Bác sĩ"))

    def test_toi_is_allowed_only_when_it_was_signed(self):
        with self.assertLogs("server.language.gemini"):
            self.assertEqual(self.ask("Tôi gọi bác sĩ.", "Tôi", "Gọi điện", "Bác sĩ"), "Tôi gọi bác sĩ.")
        with self.assertLogs("server.language.gemini", "WARNING"):
            self.assertIsNone(self.ask("Tôi gọi điện cho bạn.", "Tôi", "Gọi điện"))

    def rejected(self, reason, text, *texts):
        with self.assertLogs("server.language.gemini", "WARNING") as logs:
            self.assertIsNone(self.ask(text, *texts), text)
        self.assertIn(reason, logs.output[0])

    def test_real_gemini_mistakes_are_rejected(self):
        # Hai câu Gemini thật đã trả về ngày 30-11-2026.
        self.rejected("changed_role", "bác sĩ cần giúp đỡ", "Bác sĩ", "Giúp đỡ")
        self.rejected("changed_order", "Tôi cần giúp đỡ", "Giúp đỡ", "Tôi")

    def test_doctor_never_becomes_the_patient(self):
        self.rejected("changed_role", "Bác sĩ đang bị ốm.", "Bác sĩ", "Ốm đau")
        self.rejected("changed_role", "Gọi bác sĩ bị khó thở.", "Gọi điện", "Bác sĩ", "Khó thở")
        with self.assertLogs("server.language.gemini"):
            self.assertEqual(self.ask("Gọi bác sĩ, bị khó thở.", "Gọi điện", "Bác sĩ", "Khó thở"),
                             "Gọi bác sĩ, bị khó thở.")

    def test_only_capital_letter_and_final_dot_are_added(self):
        for text, expected in (("nguy hiểm, cần cấp cứu", "Nguy hiểm, cần cấp cứu."),
                               ("Nguy hiểm, cần cấp cứu!", "Nguy hiểm, cần cấp cứu!")):
            with self.assertLogs("server.language.gemini"):
                self.assertEqual(self.ask(text, "Nguy hiểm", "Cấp cứu"), expected)

    def test_every_signed_word_must_be_kept_in_order(self):
        self.rejected("changed_order", "Cần cấp cứu.", "Nguy hiểm", "Cấp cứu")
        self.rejected("changed_order", "Cấp cứu, nguy hiểm.", "Nguy hiểm", "Cấp cứu")
        self.rejected("changed_order", "Nguy hiểm, cấp cứu.", "Nguy hiểm", "Cấp cứu", "Nguy hiểm")
        with self.assertLogs("server.language.gemini"):
            self.assertEqual(self.ask("Nguy hiểm, cần cấp cứu.", "Nguy hiểm", "Cấp cứu"), "Nguy hiểm, cần cấp cứu.")
        with self.assertLogs("server.language.gemini"):
            self.assertEqual(self.ask("Bị ốm, gọi bác sĩ.", "Ốm đau", "Gọi điện", "Bác sĩ"), "Bị ốm, gọi bác sĩ.")

    def test_decomposed_vietnamese_letters_cannot_hide_a_person_or_negation(self):
        for text in ("Tôi cần bác sĩ.", "Không cần bác sĩ."):
            with self.assertLogs("server.language.gemini", "WARNING"):
                self.assertIsNone(self.ask(text, "Bác sĩ", "Giúp đỡ"), text)

    def test_prompt_has_the_approved_wording_but_still_sends_only_labels_and_words(self):
        with self.assertLogs("server.language.gemini"):
            self.ask("Cần bác sĩ giúp đỡ.", "Bác sĩ", "Giúp đỡ")
        content = self.sent[0]["messages"][1]["content"]
        for part in ('"Ốm đau" = "bị ốm"', '"Giúp đỡ" = "cần giúp đỡ"', "unless"):
            self.assertIn(part, content)
        self.assertEqual(json.loads(content[content.index("["):]),
                         [{"label": CODE[t], "recognized_text": t, "state": "stable"} for t in ("Bác sĩ", "Giúp đỡ")])


class K12Scripted(ScriptedClassifier):
    composes = True
    texts = TEXTS


class HubTemplateTest(unittest.TestCase):
    def test_robot_gets_the_word_first_then_the_natural_sentence_and_its_speech(self):
        spoken = []
        hub = Hub(K12Scripted("K01", "K11"), ScriptedTracker, sample_interval_ms=1,
                  composer_factory=lambda: k12_composer(None, pause_s=.2),
                  speak=lambda text: spoken.append(text) or "/v1/audio/x.mp3")
        hub.start()
        self.addCleanup(hub.stop)
        session = hub.open_session("robot")
        for seq, (at, jpeg) in enumerate(sign_frames(1000) + sign_frames(1000 + 11 * STEP_MS)):
            hub.submit(session, seq, at, jpeg)
            self.assertTrue(wait_until(lambda: hub.processed == seq + 1))
        self.assertTrue(wait_until(lambda: len(hub.poll(session, 0)["events"]) == 3))
        time.sleep(.1)
        events = hub.poll(session, 0)["events"]
        self.assertEqual([(e["kind"], e["text"], e["source"]) for e in events],
                         [("word", "Tôi", "model"), ("word", "Ốm đau", "model"), ("sentence", "Tôi bị ốm.", "template")])
        self.assertEqual((events[-1]["words"], spoken), (["Tôi", "Ốm đau"], ["Tôi bị ốm."]))


class ClientTemplateTest(unittest.TestCase):
    def test_template_sentence_always_shows_the_original_words(self):
        event = {"source": "template", "words": ["Tôi", "Ốm đau"], "incomplete": False}
        self.assertEqual(describe_source(event), "Từ nhận được: Tôi · Ốm đau  |  Câu theo mẫu, có thể sai")
        self.assertIn("(từ: Tôi · Ốm đau)", describe_history({"time": "10:00:00", "text": "Tôi bị ốm.", "event": event}))


if __name__ == "__main__":
    unittest.main()
