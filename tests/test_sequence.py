"""Chuỗi ký liên tục: cụm thiếu ký hiệu, thời hạn Gemini, cụm chờ trên giao diện và trace.

Tracker, model và Gemini được giả lập; phân đoạn, hub, ghép cụm và AppState là mã thật. Không phải camera thật.
"""
import json
import time
import unittest

import numpy as np

from server.language.composer import PhraseComposer, Word
from server.language.gemini import GeminiWriter
from server.recognition.hub import Hub
from server.recognition.recognizer import Recognizer
from server.trace import trace
from tests.helpers import STEP_MS, ScriptedTracker, sign_frames, wait_until
from tests.test_language import Job, WordClassifier, Writer, reply
from yanshee_client.state import AppState

LENGTH = 11 * STEP_MS


def word(text, start=1000, segment=1):
    return Word("K00", text, start, start + 500, start + 800, segment)


def path(start, positions):
    return [(start + i * STEP_MS, p if isinstance(p, bytes) else b"%.2f" % p) for i, p in enumerate(positions)]


def lost_sign(start):
    """Đang ký thì mất tay quá 750 ms."""
    return sign_frames(start)[:7] + path(start + 7 * STEP_MS, [b"none"] * 8)


class ComposerGapTest(unittest.TestCase):
    def make(self, *jobs):
        self.writer = Writer(*jobs)
        return PhraseComposer(self.writer, pause_s=2.0, timeout_s=6.0)

    def test_missing_sign_keeps_the_accepted_words_and_never_calls_gemini(self):
        composer = self.make(Job("Câu đoán thêm."))
        composer.add(word("Tôi"), 0)
        composer.missed(2, "unknown", 2600)
        composer.add(word("Đau bụng", 3000, 3), 1)
        sentence, = composer.tick(3, False)
        self.assertEqual((sentence.text, sentence.source, sentence.incomplete, sentence.gaps, self.writer.received),
                         ("Tôi. Đau bụng.", "words", True, [{"segment": 2, "reason": "unknown"}], []))

    def test_missing_sign_after_the_last_word_also_marks_the_phrase(self):
        composer = self.make(Job("Câu đoán thêm."))
        composer.add(word("Tôi"), 0)
        composer.add(word("Đau bụng"), 1)
        composer.missed(3, "reject_hand_lost_unclear", 6000)
        sentence, = composer.tick(3, False)
        self.assertEqual((sentence.incomplete, sentence.source, self.writer.received), (True, "words", []))

    def test_missing_first_sign_marks_the_phrase_only_when_it_is_close(self):
        for start, incomplete in ((3000, True), (3001, False)):
            composer = self.make(Job("Tôi đau bụng."))
            composer.missed(1, "unknown", 1000)
            composer.add(word("Tôi", start, 2), 0)
            composer.add(word("Đau bụng", start + 1500, 3), 1)
            sentence, = composer.tick(3, False)
            self.assertEqual((sentence.incomplete, sentence.source), (incomplete, "words" if incomplete else "gemini"))

    def test_gap_belongs_to_one_phrase_only(self):
        composer = self.make(Job("Tôi đau bụng."))
        composer.add(word("Tôi"), 0)
        composer.missed(2, "unknown", 2000)
        first, = composer.tick(2, False)
        composer.add(word("Tôi", 9000, 3), 9)
        composer.add(word("Đau bụng", 9900, 4), 9)
        second, = composer.tick(11, False)
        self.assertEqual((first.source, first.incomplete, second.source, second.incomplete),
                         ("word", True, "gemini", False))

    def test_gap_without_any_word_makes_no_sentence(self):
        composer = self.make()
        composer.missed(1, "unknown", 1000)
        self.assertEqual((composer.tick(9, False), composer.snapshot()), ([], []))

    def test_snapshot_separates_receiving_and_pending_phrases(self):
        composer = self.make(Job("Tôi đau bụng.", done=False))
        composer.add(word("Tôi"), 0)
        composer.add(word("Đau bụng"), 0)
        composer.tick(2, False)
        composer.add(word("Cấp cứu", 9000), 2.1)
        composer.missed(5, "unknown", 9900)
        self.assertEqual(composer.snapshot(), [{"phrase": 1, "state": "pending", "incomplete": False},
                                               {"phrase": 2, "state": "receiving", "incomplete": True}])


class DeadlineTest(unittest.TestCase):
    """Cụm đóng lúc 2 s, hạn 6 s: kết quả phải xong trước hoặc đúng lúc 8 s."""

    def finish(self, finished_at, tick_at):
        job = Job("Câu của Gemini.", done=False)
        composer = PhraseComposer(Writer(job), pause_s=2.0, timeout_s=6.0)
        composer.add(word("Tôi"), 0)
        composer.add(word("Đau bụng"), 0)
        self.assertEqual(composer.tick(2, False), [])
        job.finished_at, job.done = finished_at, True
        sentence, = composer.tick(tick_at, False)
        self.assertEqual(composer.tick(tick_at + 5, False), [])  # chỉ xuất đúng một lần
        return sentence.source, sentence.text

    def test_result_finished_after_the_deadline_but_before_the_next_tick_is_not_used(self):
        self.assertEqual(self.finish(8.01, 8.5), ("words", "Tôi. Đau bụng."))

    def test_result_finished_in_time_is_used_even_if_the_next_tick_is_late(self):
        self.assertEqual(self.finish(8.0, 9.5), ("gemini", "Câu của Gemini."))

    def test_job_without_a_finish_time_is_not_trusted(self):
        self.assertEqual(self.finish(None, 2.5), ("words", "Tôi. Đau bụng."))

    def test_real_writer_records_when_each_job_finished(self):
        for post in (lambda body, key: reply("Tôi đau bụng."), lambda body, key: (500, b"")):
            writer = GeminiWriter("secret-key", "m", post=post)
            writer.start()
            self.addCleanup(writer.stop)
            before = time.monotonic()
            job = writer.submit([word("Tôi"), word("Đau bụng")])
            self.assertTrue(wait_until(lambda: job.done))
            self.assertTrue(before <= job.finished_at <= time.monotonic())


class HubCase(unittest.TestCase):
    def make(self, *labels, jobs=(), pause_s=.25, timeout_s=1.0):
        self.spoken, self.writer = [], Writer(*jobs)
        self.hub = Hub(WordClassifier(*labels), ScriptedTracker, sample_interval_ms=1,
                       composer_factory=lambda: PhraseComposer(self.writer, pause_s=pause_s, timeout_s=timeout_s),
                       speak=lambda text: self.spoken.append(text) or "/v1/audio/x.mp3")
        self.hub.start()
        self.addCleanup(self.hub.stop)
        self.session, self.seq = self.hub.open_session("robot"), 0

    def send(self, frames):
        for at, jpeg in frames:
            before = self.hub.processed
            self.assertEqual(self.hub.submit(self.session, self.seq, at, jpeg), "queued")
            self.seq += 1
            self.assertTrue(wait_until(lambda: self.hub.processed > before))

    def events(self, kind):
        return [e for e in self.hub.poll(self.session, 0)["events"] if e["kind"] == kind]

    def sentence(self):
        self.assertTrue(wait_until(lambda: self.events("sentence"), 3))
        sentence, = self.events("sentence")
        return sentence


class HubSequenceTest(HubCase):
    def test_two_different_signs_are_complete_and_use_gemini(self):
        self.make("K01", "K10", jobs=[Job("Tôi đau bụng.")])
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH))
        sentence = self.sentence()
        self.assertEqual((sentence["source"], sentence["incomplete"], sentence["gaps"], sentence["segments"]),
                         ("gemini", False, [], [1, 2]))

    def test_the_same_sign_made_twice_stays_twice(self):
        self.make("K10", "K10")
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH))
        sentence = self.sentence()
        self.assertEqual((sentence["words"], sentence["segments"]), (["Đau bụng"] * 2, [1, 2]))

    def test_long_unknown_between_two_signs_makes_the_phrase_incomplete(self):
        self.make("K01", "UNKNOWN", "K10", jobs=[Job("Câu đoán thêm.")])
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + sign_frames(1000 + 2 * LENGTH))
        sentence = self.sentence()
        self.assertEqual((sentence["text"], sentence["source"], sentence["incomplete"], sentence["gaps"]),
                         ("Tôi. Đau bụng.", "words", True, [{"segment": 2, "reason": "unknown"}]))
        self.assertEqual((self.writer.received, self.spoken), ([], ["Tôi. Đau bụng. Chưa nhận đủ."]))

    def test_brief_unknown_movement_between_two_signs_is_not_a_missing_sign(self):
        self.make("K01", "UNKNOWN", "K10", jobs=[Job("Tôi đau bụng.")])
        brief = path(1000 + LENGTH, [.35, .35, .40, .45, .45, .45, .45, .45, .45])
        after = [(at, b"%.2f" % (float(jpeg) + .25)) for at, jpeg in sign_frames(1000 + LENGTH + 9 * STEP_MS)]
        self.send(sign_frames(1000) + brief + after)
        sentence = self.sentence()
        self.assertEqual((self.hub._classifier.calls, sentence["source"], sentence["incomplete"]), (3, "gemini", False))

    def test_sign_lost_mid_way_keeps_the_accepted_words_and_reports_why(self):
        self.make("K01", "K10", jobs=[Job("Câu đoán thêm.")])
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + lost_sign(1000 + 2 * LENGTH))
        sentence = self.sentence()
        self.assertEqual((sentence["words"], sentence["source"], sentence["gaps"], self.writer.received),
                         (["Tôi", "Đau bụng"], "words", [{"segment": 3, "reason": "reject_hand_lost_unclear"}], []))

    def test_short_hand_loss_inside_a_sign_is_not_a_missing_sign(self):
        self.make("K01", "K10", jobs=[Job("Tôi đau bụng.")])
        frames = sign_frames(1000 + LENGTH)
        frames[4] = (frames[4][0], b"none")
        self.send(sign_frames(1000) + frames)
        self.assertEqual((self.sentence()["source"], len(self.events("word"))), ("gemini", 2))

    def test_still_hand_after_the_signs_is_a_normal_pause(self):
        self.make("K01", "K10", jobs=[Job("Tôi đau bụng.")], pause_s=.6)
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + path(1000 + 2 * LENGTH, [.35] * 20))
        self.assertEqual((self.sentence()["source"], self.sentence()["incomplete"]), ("gemini", False))

    def test_lowering_hands_out_of_view_is_not_a_missing_sign(self):
        self.make("K01", "K10", jobs=[Job("Tôi đau bụng.")], pause_s=.6)
        lower = path(1000 + 2 * LENGTH, [.35, .55, .75, .86, .93] + [b"none"] * 8)
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + lower)
        self.assertEqual(self.hub.poll(self.session, 0)["phase"], "reject_hand_lost_unclear")
        self.assertEqual((self.sentence()["source"], self.sentence()["incomplete"]), ("gemini", False))

    def test_moving_lowered_hands_for_a_long_time_is_not_a_missing_sign(self):
        self.make("K01", "K10", jobs=[Job("Tôi đau bụng.")], pause_s=.6)
        fidget = path(1000 + 2 * LENGTH, [.35, .60] + [.86, .92] * 5 + [b"none"] * 8)
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + fidget)
        self.assertEqual(self.hub.poll(self.session, 0)["phase"], "reject_hand_lost_unclear")
        self.assertEqual((self.sentence()["source"], self.sentence()["incomplete"]), ("gemini", False))

    def test_old_and_repeated_frames_add_nothing(self):
        self.make("K01")
        frames = sign_frames(1000)
        self.send(frames)
        for seq, (at, jpeg) in enumerate(frames):
            self.assertEqual(self.hub.submit(self.session, seq, at, jpeg), "duplicate")
        self.sentence()
        self.assertEqual(len(self.events("word")), 1)

    def test_stream_interruption_mid_sign_names_the_lost_segment(self):
        self.make("K01", "K10", jobs=[Job("Câu đoán thêm.")], pause_s=5)
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + sign_frames(1000 + 2 * LENGTH)[:7])
        sentence = self.sentence()  # server không nhận ảnh quá 500 ms
        self.assertEqual((sentence["source"], sentence["incomplete"], self.writer.received), ("interrupted", True, []))
        self.assertIn({"segment": 3, "reason": "reject_camera_stale"}, sentence["gaps"])

    def test_result_that_arrives_too_late_is_a_missing_sign(self):
        self.make("K01", "K10")
        self.send(sign_frames(1000))
        for at, jpeg in sign_frames(1000 + LENGTH):
            before = self.hub.processed
            self.hub.submit(self.session, self.seq, at, jpeg, received=time.monotonic() - 1.6)
            self.seq += 1
            self.assertTrue(wait_until(lambda: self.hub.processed > before))
        sentence = self.sentence()
        self.assertEqual((sentence["words"], sentence["incomplete"]), (["Tôi"], True))

    def test_new_phrase_during_slow_gemini_is_kept_and_the_late_answer_is_dropped(self):
        job = Job("Trả lời muộn.", done=False)
        self.make("K01", "K10", "K03", jobs=[job], pause_s=.2, timeout_s=.6)
        self.send(sign_frames(1000) + sign_frames(1000 + LENGTH))
        self.assertTrue(wait_until(lambda: self.hub.poll(self.session, 0)["phrases"] ==
                                   [{"phrase": 1, "state": "pending", "incomplete": False}]))
        self.send(sign_frames(1000 + 2 * LENGTH))
        self.assertEqual(self.events("word")[-1]["phrase"], 2)
        self.assertTrue(wait_until(lambda: len(self.events("sentence")) == 2, 3))
        job.finished_at, job.done = time.monotonic(), True
        time.sleep(.3)
        self.assertEqual([(e["phrase"], e["text"]) for e in self.events("sentence")],
                         [(1, "Tôi. Đau bụng."), (2, "Cấp cứu.")])
        self.assertEqual(self.spoken, ["Tôi. Đau bụng.", "Cấp cứu."])
        self.assertEqual(self.hub.poll(self.session, 0)["phrases"], [])

    def test_reconnect_does_not_continue_the_old_phrase(self):
        self.make("K01", "K10", pause_s=5)
        self.send(sign_frames(1000))
        self.session, self.seq = self.hub.open_session("robot"), 0
        self.send(sign_frames(1000 + LENGTH))
        self.assertEqual([(e["text"], e["phrase"]) for e in self.events("word")], [("Đau bụng", 1)])


class TraceTest(HubCase):
    def rows(self, logs):
        return [json.loads(r.getMessage()) for r in logs.records if r.name == "server.trace"]

    def test_every_word_can_be_traced_from_frame_to_sentence(self):
        with self.assertLogs("server.trace", "INFO") as logs:
            self.make("K01", "UNKNOWN", "K10")
            self.send(sign_frames(1000) + sign_frames(1000 + LENGTH) + sign_frames(1000 + 2 * LENGTH))
            sentence = self.sentence()
        rows = self.rows(logs)
        by = lambda event: [row for row in rows if row["event"] == event]
        self.assertEqual({row["session"] for row in rows if "session" in row}, {self.session})
        self.assertTrue(all("mono_ms" in row and "wall_ms" in row for row in rows))
        frame = by("frame")[5]
        self.assertEqual((frame["frame"], frame["source_ms"], frame["left"], frame["right"]), (5, 1700, True, False))
        self.assertLessEqual(frame["received_ms"], frame["started_ms"])
        self.assertLessEqual(frame["started_ms"], frame["mono_ms"])
        self.assertIn(frame["evidence"], ("moving", "still", "drift", "insufficient"))
        self.assertEqual([row["segment"] for row in by("segment_started")], [1, 2, 3])
        results = by("segment_result")
        self.assertEqual([(r["segment"], r["result"], r["label"], r["missing_sign"]) for r in results],
                         [(1, "accepted", "K01", False), (2, "unknown", None, True), (3, "accepted", "K10", False)])
        self.assertEqual((results[0]["tensor"]["rows"], results[0]["tensor"]["right_rows"]), (30, 0))
        self.assertLess(results[0]["tensor"]["source_start_ms"], results[0]["tensor"]["source_end_ms"])
        words = by("word_accepted")
        self.assertEqual([(w["segment"], w["phrase"], w["event_id"]) for w in words],
                         [(1, 1, self.session + ":1"), (3, 1, self.session + ":2")])
        closed, = by("phrase_closed")
        self.assertEqual((closed["phrase"], closed["segments"], closed["incomplete"], closed["why"]), (1, [1, 3], True, "pause"))
        final, = by("sentence")
        self.assertEqual((final["event_id"], final["source"]), (sentence["event_id"], "words"))

    def test_rejected_segment_and_gemini_outcome_have_reasons(self):
        with self.assertLogs("server.trace", "INFO") as logs:
            self.make("K01", "K10", jobs=[Job("Muộn.", done=False)], timeout_s=.3)
            self.send(sign_frames(1000) + sign_frames(1000 + LENGTH))
            self.sentence()
            self.send(lost_sign(1000 + 2 * LENGTH))
        rows = self.rows(logs)
        rejected, = [row for row in rows if row["event"] == "segment_rejected"]
        self.assertEqual((rejected["segment"], rejected["reason"], rejected["missing_sign"]),
                         (3, "reject_hand_lost_unclear", True))
        self.assertEqual([row["outcome"] for row in rows if row["event"] == "gemini_outcome"], ["timeout"])

    def test_a_value_that_cannot_be_traced_never_stops_recognition(self):
        with self.assertLogs("server.trace", "INFO") as logs, self.assertLogs("server.trace_errors") as errors:
            trace("ok", value=np.bool_(True), count=np.int64(3), missing=float("nan"))
            trace("broken", value=object())
        self.assertEqual([(r["value"], r["count"], r["missing"]) for r in self.rows(logs) if r["event"] == "ok"],
                         [(True, 3, None)])
        self.assertEqual(len(logs.records), 1)  # trace.jsonl chỉ chứa JSON
        self.assertIn("trace_failed event=broken", errors.output[0])

    def test_real_writer_traces_completion_without_key_or_text(self):
        with self.assertLogs("server.trace", "INFO") as logs, self.assertLogs("server.language.gemini", "INFO"):
            writer = GeminiWriter("secret-key", "m", post=lambda body, key: reply("Tôi đau bụng."))
            writer.start()
            self.addCleanup(writer.stop)
            job = writer.submit([word("Tôi"), word("Đau bụng")])
            self.assertTrue(wait_until(lambda: job.done and logs.records))
        row, = self.rows(logs)
        self.assertEqual((row["event"], row["job"], row["ok"]), ("gemini_finished", job.id, True))
        self.assertNotIn("secret-key", " ".join(logs.output))
        self.assertNotIn("bụng", json.dumps(row, ensure_ascii=False))


class RecognizerRejectionTest(unittest.TestCase):
    def test_rejection_reports_id_reason_and_signing_evidence_once(self):
        recognizer = Recognizer(ScriptedTracker(), WordClassifier("K01"))
        for at, jpeg in lost_sign(1000):
            recognizer.process(jpeg, at)
        rejected, = recognizer.take_rejections()
        self.assertEqual((rejected.segment_id, rejected.reason, rejected.signing), (1, "reject_hand_lost_unclear", True))
        self.assertEqual(recognizer.take_rejections(), [])


class ClientCase(unittest.TestCase):
    def event(self, number, kind, phrase, text, session="s", **extra):
        item = {"event_id": "%s:%d" % (session, number), "cursor": number, "kind": kind, "phrase": phrase,
                "text": text, "words": [text], "source": "model", "audio": None, "incomplete": False,
                "start_ms": 1, "boundary_ms": 2, "ready_ms": 3, "age_ms": 0}
        item.update(extra)
        return item

    def words(self, phrases):
        return [(p["phrase"], p["state"], [w["text"] for w in p["words"]]) for p in phrases]

    def setUp(self):
        self.state = AppState()
        self.state.accept([self.event(1, "word", 1, "Tôi"), self.event(2, "word", 1, "Đau bụng"),
                           self.event(3, "word", 2, "Cấp cứu")])


class ClientPhraseTest(ClientCase):
    def test_previous_phrase_stays_visible_while_it_waits(self):
        self.assertEqual(self.words(self.state.snapshot()["phrases"]),
                         [(1, "pending", ["Tôi", "Đau bụng"]), (2, "receiving", ["Cấp cứu"])])

    def test_sentence_replaces_only_its_own_phrase(self):
        self.state.accept([self.event(4, "sentence", 1, "Tôi bị đau bụng.")])
        shown = self.state.snapshot()
        self.assertEqual((self.words(shown["phrases"]), [h["text"] for h in shown["history"]]),
                         ([(2, "receiving", ["Cấp cứu"])], ["Tôi bị đau bụng."]))

    def test_second_sentence_or_late_word_of_a_finished_phrase_is_ignored(self):
        first = self.event(4, "sentence", 1, "Tôi. Đau bụng.")
        self.assertEqual(self.state.accept([first, first]), [first])
        self.assertEqual(self.state.accept([self.event(5, "sentence", 1, "Trả lời muộn."),
                                            self.event(6, "word", 1, "Tôi")]), [])
        shown = self.state.snapshot()
        self.assertEqual(([h["text"] for h in shown["history"]], len(shown["phrases"])), (["Tôi. Đau bụng."], 1))

    def test_server_status_closes_and_flags_phrases_but_cannot_revive_a_finished_one(self):
        self.state.update_phrases("s", [{"phrase": 2, "state": "pending", "incomplete": True},
                                        {"phrase": 9, "state": "receiving", "incomplete": False}])
        self.assertEqual([(p["phrase"], p["state"], p["incomplete"]) for p in self.state.snapshot()["phrases"]],
                         [(1, "pending", False), (2, "pending", True)])
        self.state.accept([self.event(4, "sentence", 2, "Cấp cứu.")])
        self.state.update_phrases("s", [{"phrase": 2, "state": "pending", "incomplete": True}])
        self.assertEqual([p["phrase"] for p in self.state.snapshot()["phrases"]], [1])

    def test_reconnect_keeps_accepted_words_once_and_does_not_mix_sessions(self):
        self.state.end_session()
        self.state.end_session()
        self.state.accept([self.event(1, "word", 1, "Ốm đau", session="new"), self.event(2, "word", 1, "Đau bụng")])
        shown = self.state.snapshot()
        self.assertEqual([h["text"] for h in shown["history"]], ["Tôi. Đau bụng.", "Cấp cứu."])
        self.assertTrue(all(h["event"]["incomplete"] and h["event"]["audio"] is None for h in shown["history"]))
        self.assertEqual(self.words(shown["phrases"]), [(1, "receiving", ["Ốm đau"])])

    def test_everything_is_bounded(self):
        for n in range(500):
            self.state.accept([self.event(100 + n, "word", 10 + n, "Tôi")])
        shown = self.state.snapshot()
        self.assertLessEqual(len(shown["phrases"]), 8)
        self.assertLessEqual(len(shown["history"]), 10)


class ClientPhraseUiTest(ClientCase):
    def setUp(self):
        import tkinter
        from yanshee_client.ui import MainWindow
        super().setUp()
        self.root = tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.window = MainWindow(self.root, self.state, on_close=lambda: None, fullscreen=False)

    def test_both_phrases_then_the_sentence_with_its_original_words_are_visible(self):
        self.window.refresh()
        self.assertIn("Cấp cứu", self.window.sentence.cget("text"))
        self.assertIn("Tôi · Đau bụng", self.window.history.cget("text"))
        self.assertEqual(len(self.state.take_latency()), 3)
        self.state.accept([self.event(4, "sentence", 1, "Tôi bị đau bụng.", source="gemini", words=["Tôi", "Đau bụng"])])
        self.window.refresh()
        self.assertIn("Cấp cứu", self.window.sentence.cget("text"))
        history = self.window.history.cget("text")
        self.assertIn("Tôi bị đau bụng.", history)
        self.assertIn("Tôi · Đau bụng", history)

    def test_missing_sign_is_announced_while_signing_and_after(self):
        self.state.update_phrases("s", [{"phrase": 2, "state": "receiving", "incomplete": True}])
        self.window.refresh()
        self.assertIn("Chưa nhận đủ", self.window.source.cget("text"))
        self.state.accept([self.event(4, "sentence", 1, "Tôi. Đau bụng.", source="words"),
                           self.event(5, "sentence", 2, "Cấp cứu.", source="word", incomplete=True)])
        self.window.refresh()
        self.assertEqual(self.window.sentence.cget("text"), "Cấp cứu.")
        self.assertIn("Chưa nhận đủ", self.window.source.cget("text"))

    def test_waiting_phrase_is_shown_large_when_nothing_newer_exists(self):
        self.state.accept([self.event(4, "sentence", 1, "Xong."),])
        self.state.update_phrases("s", [{"phrase": 2, "state": "pending", "incomplete": False}])
        self.window.refresh()
        self.assertIn("Cấp cứu", self.window.sentence.cget("text"))
        self.assertIn("chờ", self.window.source.cget("text"))


if __name__ == "__main__":
    unittest.main()
