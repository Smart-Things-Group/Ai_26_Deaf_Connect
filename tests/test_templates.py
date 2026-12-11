"""Mẫu câu K12 đã duyệt (docs/phrase_templates.md). Không gọi Internet."""
import itertools
import json
import time
import unittest

from server.config import DEFAULTS, MODELS_PATH
from server.language.composer import Word, k12_composer
from server.language.gemini import GeminiWriter
from server.language.templates import MEANINGS, common_sentences, render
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

    def test_unclear_words_have_no_template(self):
        for text in ("Tôi", "Nguy hiểm", "Gọi điện", "Bác sĩ", "Chữ viết"):
            self.check(None, text)
            if text != "Tôi":
                self.check(None, "Tôi", text)
                self.check(None, "Ốm đau", text)

    def test_symptoms_then_one_need(self):
        self.check("Tôi bị đau bụng và khó thở.", "Đau bụng", "Khó thở")
        self.check("Tôi bị đau bụng và đang chảy máu.", "Đau bụng", "Chảy máu")
        self.check("Tôi bị đau bụng, đau mắt và khó thở.", "Tôi", "Đau bụng", "Đau mắt", "Khó thở")
        self.check("Tôi bị đau bụng, cần giúp đỡ.", "Tôi", "Đau bụng", "Giúp đỡ")
        self.check("Tôi bị ốm, cần được cấp cứu.", "Ốm đau", "Cấp cứu")

    def test_other_orders_never_match(self):
        for texts in (("Giúp đỡ", "Tôi"), ("Giúp đỡ", "Đau bụng"), ("Đau bụng", "Tôi"), ("Giúp đỡ", "Cấp cứu"),
                      ("Đau bụng", "Khó thở", "Đau bụng"), ("Tôi", "Giúp đỡ", "Tôi"), ("Tôi", "Giúp đỡ", "Bác sĩ")):
            self.check(None, *texts)

    def test_immediate_repeats_are_said_once(self):
        self.check("Tôi bị ốm.", "Ốm đau", "Ốm đau")
        self.check("Tôi cần giúp đỡ.", "Tôi", "Tôi", "Giúp đỡ", "Giúp đỡ")
        self.check("Nguy hiểm.", "Nguy hiểm", "Nguy hiểm", "Nguy hiểm")

    def test_every_template_says_toi_and_loses_no_word(self):
        spoken = {"Ốm đau": "ốm"}
        for size in (1, 2, 3):
            for texts in itertools.product(TEXTS.values(), repeat=size):
                sentence = render(words(*texts))
                if sentence is None:
                    continue
                if sentence != texts[0] + ".":  # một từ không có mẫu, lặp lại: nói đúng từ đó một lần
                    self.assertTrue(sentence.startswith("Tôi "), (texts, sentence))
                for text in texts:
                    self.assertIn(spoken.get(text, text.lower()), sentence.lower(), (texts, sentence))
                self.assertTrue(sentence[0].isupper() and sentence.endswith("."), sentence)

    def test_common_sentences_are_prepared_for_speech(self):
        sentences = common_sentences()
        self.assertEqual((len(sentences), len(set(sentences))), (32, 32))
        a5 = common_sentences(load_classifier(MODELS_PATH, "k12_a5").texts)
        self.assertEqual((len(a5), len(set(a5))), (17, 17))  # A5 không tạo sẵn câu cho từ nó không nhận được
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

    def test_unclear_single_word_stays_as_it_is(self):
        sentence = self.finish(("Bác sĩ",))
        self.assertEqual((sentence.text, sentence.source, self.writer.received), ("Bác sĩ.", "word", []))

    def test_unmatched_phrase_goes_to_gemini_once_per_repeat_and_falls_back_to_all_words(self):
        texts = ("Nguy hiểm", "Nguy hiểm", "Cấp cứu")
        sentence = self.finish(texts, Job("Nguy hiểm, cần cấp cứu."))
        self.assertEqual((sentence.text, sentence.source), ("Nguy hiểm, cần cấp cứu.", "gemini"))
        self.assertEqual(self.writer.received, [["Nguy hiểm", "Cấp cứu"]])
        sentence = self.finish(texts, Job(None))
        self.assertEqual((sentence.text, sentence.source), ("Nguy hiểm. Nguy hiểm. Cấp cứu.", "words"))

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
