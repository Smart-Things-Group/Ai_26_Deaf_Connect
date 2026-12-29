"""Ghép cụm từ và Gemini. Không gọi Internet: thay đúng lớp HTTP, còn lại là mã thật."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from server.language.composer import PhraseComposer, Word
from server.language.gemini import GeminiWriter, load_settings
from server.recognition.hub import Hub
from server.tools.try_gemini import compose
from tests.helpers import ScriptedClassifier, ScriptedTracker, sign_frames, wait_until

TOI, DAU, CUU = ("Tôi", "Đau bụng", "Cấp cứu")


def word(text, at=1000):
    return Word("K00", text, at, at + 500, at + 800)


def reply(text, status="complete", code=200):
    content = json.dumps({"text_vi": text, "status": status})
    return code, json.dumps({"choices": [{"message": {"content": content}}]}).encode("utf-8")


class Job:
    def __init__(self, result=None, done=True):
        self.result, self.done = result, done
        self.finished_at = 0.0 if done else None


class Writer:
    def __init__(self, *jobs):
        self.jobs, self.received = list(jobs), []

    def submit(self, words):
        self.received.append([w.text for w in words])
        return self.jobs.pop(0) if self.jobs else None


class ComposerTest(unittest.TestCase):
    def make(self, writer=None):
        return PhraseComposer(writer, pause_s=2.0, timeout_s=6.0, max_words=3)

    def test_single_word_is_spoken_directly_without_gemini(self):
        writer = Writer(Job("không được dùng"))
        composer = self.make(writer)
        composer.add(word(CUU), 0)
        self.assertEqual(composer.tick(1.9, False), [])
        sentence, = composer.tick(2.0, False)
        self.assertEqual((sentence.text, sentence.source, writer.received), ("Cấp cứu.", "word", []))

    def test_words_are_joined_by_gemini_and_originals_are_kept(self):
        writer = Writer(Job("Tôi bị đau bụng."))
        composer = self.make(writer)
        composer.add(word(TOI, 1000), 0)
        composer.add(word(DAU, 3000), 1)
        sentence, = composer.tick(3, False)
        self.assertEqual((sentence.text, sentence.source), ("Tôi bị đau bụng.", "gemini"))
        self.assertEqual([w.text for w in sentence.words], [TOI, DAU])
        self.assertEqual(writer.received, [[TOI, DAU]])

    def test_phrase_stays_open_while_the_person_is_still_signing(self):
        composer = self.make()
        composer.add(word(TOI), 0)
        self.assertEqual(composer.tick(5, True), [])
        self.assertEqual(len(composer.tick(5.1, False)), 1)

    def test_failed_busy_or_missing_gemini_falls_back_to_exact_words(self):
        for writer in (None, Writer(), Writer(Job(None))):
            composer = self.make(writer)
            composer.add(word(TOI), 0)
            composer.add(word(DAU), 0)
            sentence, = composer.tick(2, False)
            self.assertEqual((sentence.text, sentence.source), ("Tôi. Đau bụng.", "words"))

    def test_slow_gemini_times_out_and_late_answer_is_ignored(self):
        job = Job("Quá muộn", done=False)
        composer = self.make(Writer(job))
        composer.add(word(TOI), 0)
        composer.add(word(DAU), 0)
        self.assertEqual(composer.tick(2, False), [])
        self.assertEqual(composer.tick(7.9, False), [])
        sentence, = composer.tick(8, False)
        self.assertEqual((sentence.text, sentence.source), ("Tôi. Đau bụng.", "words"))
        job.done = True
        self.assertEqual(composer.tick(9, False), [])

    def test_sentences_keep_order_when_the_first_waits_for_gemini(self):
        job = Job("Tôi bị đau bụng.", done=False)
        composer = self.make(Writer(job))
        composer.add(word(TOI), 0)
        composer.add(word(DAU), 0)
        composer.tick(2, False)
        composer.add(word(CUU), 2.1)
        self.assertEqual(composer.tick(4.2, False), [])
        job.finished_at, job.done = 4.2, True
        first, second = composer.tick(4.3, False)
        self.assertEqual([first.text, second.text], ["Tôi bị đau bụng.", "Cấp cứu."])
        self.assertLess(first.phrase, second.phrase)

    def test_interrupted_phrase_is_never_sent_to_gemini(self):
        writer = Writer(Job("Câu đoán thêm."))
        composer = self.make(writer)
        composer.add(word(TOI), 0)
        composer.add(word(DAU), 0)
        composer.interrupt()
        sentence, = composer.tick(0.1, False)
        self.assertEqual((sentence.text, sentence.source, writer.received), ("Tôi. Đau bụng.", "interrupted", []))

    def test_phrase_length_is_bounded(self):
        composer = self.make()
        for _ in range(3):
            composer.add(word(TOI), 0)
        self.assertEqual(len(composer.tick(0, True)[0].words), 3)

    def test_repeated_sign_is_kept(self):
        composer = self.make()
        composer.add(word(DAU), 0)
        composer.add(word(DAU), 0)
        self.assertEqual(composer.tick(2, False)[0].text, "Đau bụng. Đau bụng.")


class GeminiTest(unittest.TestCase):
    def make(self, post, **options):
        writer = GeminiWriter("secret-key", "test-model", post=post, **options)
        writer.start()
        self.addCleanup(writer.stop)
        return writer

    def run_job(self, post, words=(TOI, DAU)):
        job = self.make(post).submit([word(w) for w in words])
        self.assertTrue(wait_until(lambda: job.done))
        return job.result

    def test_sends_only_labels_and_words(self):
        sent = []

        def post(body, api_key):
            sent.append((json.loads(body.decode("utf-8")), api_key))
            return reply("Tôi bị đau bụng.")

        self.assertEqual(self.run_job(post), "Tôi bị đau bụng.")
        body, key = sent[0]
        self.assertEqual((body["model"], key), ("test-model", "secret-key"))
        text = body["messages"][1]["content"]
        data = json.loads(text[text.index("["):])
        self.assertEqual(data, [{"label": "K00", "recognized_text": w, "state": "stable"} for w in (TOI, DAU)])
        self.assertNotIn("secret-key", json.dumps(body))

    def test_unusable_answers_are_rejected(self):
        answers = [reply("Tôi", "incomplete"), reply(""), reply("x" * 500), reply("Dòng 1\nDòng 2"),
                   (200, b"not json"), (200, b'{"choices":[]}'), (200, b"[]")]
        for answer in answers:
            with self.assertLogs("server.language.gemini", "WARNING"):
                self.assertIsNone(self.run_job(lambda body, key, a=answer: a), answer)

    def test_negation_that_was_not_signed_is_rejected(self):
        for text in ("Tôi không đau bụng.", "Tôi chưa đau bụng.", "Tôi hết đau bụng.", "Đừng đau bụng."):
            with self.assertLogs("server.language.gemini", "WARNING"):
                self.assertIsNone(self.run_job(lambda body, key, t=text: reply(t)), text)

    def test_errors_never_log_the_key_or_words(self):
        def post(body, key):
            raise OSError("failed with secret-key and Đau bụng")

        with self.assertLogs("server.language.gemini", "WARNING") as logs:
            self.assertIsNone(self.run_job(post))
        self.assertNotIn("secret-key", " ".join(logs.output))
        self.assertNotIn("Đau bụng", " ".join(logs.output))

    def test_quota_or_key_error_stops_further_calls_for_a_while(self):
        for code in (401, 403, 429):
            calls = []

            def post(body, key):
                calls.append(1)
                return code, b"{}"

            writer = self.make(post, cooldown_s=30)
            with self.assertLogs("server.language.gemini", "WARNING"):
                job = writer.submit([word(TOI), word(DAU)])
                self.assertTrue(wait_until(lambda: job.done))
            self.assertIsNone(writer.submit([word(TOI), word(DAU)]))
            self.assertEqual(len(calls), 1)

    def test_queue_is_bounded_when_gemini_hangs(self):
        release = threading.Event()
        self.addCleanup(release.set)
        writer = self.make(lambda body, key: release.wait(10) and reply("Xong."))
        started = time.monotonic()
        with self.assertLogs("server.language.gemini", "WARNING"):
            jobs = [writer.submit([word(TOI), word(DAU)]) for _ in range(50)]
        self.assertLess(time.monotonic() - started, 1)
        self.assertLessEqual(sum(job is not None for job in jobs), 3)


class SettingsTest(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ".env"
            path.write_text(text, encoding="utf-8")
            return load_settings(path)

    def test_requires_key_model_and_explicit_approval(self):
        full = "GEMINI_API_KEY=abc\nGEMINI_MODEL=m\nGEMINI_DATA_PROCESSING_APPROVED=true\n"
        self.assertEqual(self.load("﻿# note\n" + full), ("abc", "m"))
        self.assertEqual(self.load('GEMINI_API_KEY="abc"\nGEMINI_MODEL=\'m\'\nGEMINI_DATA_PROCESSING_APPROVED=TRUE'),
                         ("abc", "m"))
        for broken in (full.replace("true", "false"), full.replace("abc", ""), full.replace("=m", "="), ""):
            self.assertIsNone(self.load(broken))
        self.assertIsNone(load_settings("missing.env"))


class TryGeminiTest(unittest.TestCase):
    TEXTS = {"K01": TOI, "K07": "Bác sĩ", "K10": DAU, "K05": "Gọi điện", "K02": "Giúp đỡ"}

    def test_uses_the_same_rules_as_the_server(self):
        writer = Writer(Job("Tôi cần gọi điện nhờ giúp đỡ."))  # hai cách hiểu nên phải hỏi Gemini
        sentence = compose(["k05", "K02"], self.TEXTS, writer)
        self.assertEqual((sentence.text, sentence.source, writer.received),
                         ("Tôi cần gọi điện nhờ giúp đỡ.", "gemini", [["Gọi điện", "Giúp đỡ"]]))
        self.assertEqual(compose(["K05", "K02"], self.TEXTS, Writer(Job(None))).source, "template")
        single = Writer(Job("không được gọi"))
        self.assertEqual((compose(["K01"], self.TEXTS, single).source, single.received), ("word", []))

    def test_wrong_codes_are_refused_before_anything_is_sent(self):
        writer = Writer(Job("không được gọi"))
        for labels in (["K01", "K99"], ["UNKNOWN", "K01"], [], ["K01"] * 9):
            with self.assertRaises(ValueError):
                compose(labels, self.TEXTS, writer)
        self.assertEqual(writer.received, [])


class WordClassifier(ScriptedClassifier):
    composes = True
    texts = {"K01": TOI, "K10": DAU, "K03": CUU}


class HubPhraseTest(unittest.TestCase):
    def make(self, *labels, writer=None, pause_s=0.2):
        self.spoken = []
        hub = Hub(WordClassifier(*labels), ScriptedTracker, sample_interval_ms=1,
                  composer_factory=lambda: PhraseComposer(writer, pause_s=pause_s, timeout_s=1.0),
                  speak=lambda text: self.spoken.append(text) or "/v1/audio/x.mp3")
        hub.start()
        self.addCleanup(hub.stop)
        return hub, hub.open_session("robot")

    def send(self, hub, session, frames, seq):
        for number, (at, jpeg) in enumerate(frames, seq):
            hub.submit(session, number, at, jpeg)
            self.assertTrue(wait_until(lambda: hub.processed == number + 1))

    def events(self, hub, session, kind):
        return [e for e in hub.poll(session, 0)["events"] if e["kind"] == kind]

    def test_words_show_at_once_then_one_spoken_sentence_follows(self):
        hub, session = self.make("K01", "K10", writer=Writer(Job("Tôi bị đau bụng.")), pause_s=0.4)
        self.send(hub, session, sign_frames(1000), 0)
        self.send(hub, session, sign_frames(1000 + 11 * 140), 11)
        words = self.events(hub, session, "word")
        self.assertEqual([(w["text"], w["audio"], w["phrase"]) for w in words], [(TOI, None, 1), (DAU, None, 1)])
        self.assertEqual(self.spoken, [])
        self.assertTrue(wait_until(lambda: self.events(hub, session, "sentence")))
        sentence, = self.events(hub, session, "sentence")
        self.assertEqual((sentence["text"], sentence["source"], sentence["words"], sentence["phrase"]),
                         ("Tôi bị đau bụng.", "gemini", [TOI, DAU], 1))
        self.assertEqual(self.spoken, ["Tôi bị đau bụng."])
        self.assertEqual(sentence["boundary_ms"], words[-1]["boundary_ms"])

    def test_unknown_adds_no_word_and_no_sentence(self):
        hub, session = self.make("UNKNOWN")
        self.send(hub, session, sign_frames(1000), 0)
        time.sleep(0.5)
        self.assertEqual((hub.poll(session, 0)["events"], self.spoken), ([], []))

    def test_network_silence_mid_phrase_does_not_call_gemini(self):
        writer = Writer(Job("Câu đoán thêm."))
        hub, session = self.make("K01", "K10", writer=writer, pause_s=5)
        self.send(hub, session, sign_frames(1000), 0)
        self.send(hub, session, sign_frames(1000 + 11 * 140), 11)
        self.assertTrue(wait_until(lambda: self.events(hub, session, "sentence"), 3))
        self.assertEqual((self.events(hub, session, "sentence")[0]["source"], writer.received), ("interrupted", []))

    def test_new_session_does_not_inherit_words(self):
        hub, session = self.make("K01", "K10", pause_s=0.3)
        self.send(hub, session, sign_frames(1000), 0)
        session = hub.open_session("robot")
        hub.submit(session, 0, 9000, b"none")
        time.sleep(0.8)
        self.assertEqual((hub.poll(session, 0)["events"], self.spoken), ([], []))


if __name__ == "__main__":
    unittest.main()
