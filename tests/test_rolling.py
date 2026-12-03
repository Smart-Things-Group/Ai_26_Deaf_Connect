"""K12 V11: quét cửa sổ liên tục, đối chiếu với Python gốc của DeafConnect, và cảnh báo thiếu ký hiệu.

Dữ liệu đối chiếu là landmark TRAIN: chỉ chứng minh hai bản code giống nhau, không phải độ chính xác.
"""
import json
import unittest
from pathlib import Path

import numpy as np

from server.language.composer import PhraseComposer
from server.recognition import rolling_decoder as rd
from server.recognition.classifier import load_classifier
from server.recognition.hub import Hub
from server.recognition.rolling_decoder import RollingDecoder, to_training_view
from server.recognition.rolling_recognizer import RollingRecognizer
from tests.helpers import ScriptedTracker, wait_until
from tests.replay_segmentation import wide
from tests.test_language import Job, Writer

ROOT = Path(__file__).resolve().parents[1]
MODELS_PATH = ROOT / "server" / "models"
LABELS = tuple("K%02d" % n for n in range(1, 13)) + ("UNKNOWN",)
FRAME = 33  # khoảng 30 ảnh/giây


def certain(label, p=.95):
    result = np.full(13, (1 - p) / 12)
    result[LABELS.index(label)] = p
    return result


class ReferenceTest(unittest.TestCase):
    def test_every_step_and_output_matches_the_28_android_parity_streams(self):
        classifier = load_classifier(MODELS_PATH, "k12_v11")
        with np.load(Path(__file__).parent / "fixtures" / "k12_rolling.npz") as data:
            outputs = json.loads(str(data["outputs"]))
            self.assertEqual(len(outputs), 28)
            self.assertEqual({label for found in outputs for label in found}, set(LABELS[:12]))
            for n, expected in enumerate(outputs):
                steps = []
                decoder = RollingDecoder(classifier.probabilities, classifier.labels,
                                         lambda now, label, p: steps.append(LABELS.index(label) if label else -1))
                shown = [s for t, x in zip(data["t%d" % n], data["x%d" % n]) for s in decoder.add(float(t), x)]
                shown += decoder.finish()
                self.assertEqual(steps, data["y%d" % n].tolist(), "stream %d" % n)
                self.assertEqual([s.label for s in shown], expected, "stream %d" % n)

    def test_settings_equal_the_locked_selection(self):
        lock = json.loads((MODELS_PATH / "k12_v11/selection_lock.json").read_text(encoding="utf-8"))["decoder"]
        self.assertEqual(lock, {
            "mode": "mean", "threshold": rd.THRESHOLD, "stable_ticks": rd.STABLE, "settle_ticks": rd.SETTLE,
            "release_ticks": rd.RELEASE, "step_s": rd.STEP_S, "lengths_s": list(rd.LENGTHS_S),
            "min_frames": rd.MIN_SAMPLES,
            "compound": {"enabled": True, "parts": {k: list(v) for k, v in rd.COMPOUND.items()},
                         "min_length_s": rd.COMPOUND_LENGTH_S, "min_probability": rd.COMPOUND_P,
                         "clear_ticks": rd.COMPOUND_CLEAR}})

    def test_v11_is_locked_with_its_own_threshold_and_words(self):
        v9b, v11 = load_classifier(MODELS_PATH, "k12_v9b"), load_classifier(MODELS_PATH, "k12_v11")
        self.assertEqual((v11.threshold, v11.texts, v11.labels), (rd.THRESHOLD, v9b.texts, LABELS))
        self.assertEqual((v9b.rolling, v11.rolling, v11.hand_rules), (False, True, True))


class TrainingViewTest(unittest.TestCase):
    def test_robot_frame_is_mapped_back_to_the_9_16_training_view(self):
        original = np.random.default_rng(1).uniform(.1, .9, 126).astype(np.float32)
        camera = wide(original[None])[0]
        np.testing.assert_allclose(to_training_view(camera, 640, 480), original, atol=1e-6)

    def test_missing_hand_stays_zero_and_input_is_not_changed(self):
        x = np.zeros(126, np.float32)
        x[:63] = .25
        before = x.copy()
        y = to_training_view(x, 640, 480)
        self.assertFalse(y[63:].any())
        np.testing.assert_array_equal(x, before)
        np.testing.assert_allclose(to_training_view(x, 9, 16), x)


class DecoderTest(unittest.TestCase):
    """Chỉ kiểm tra luật hiện ký hiệu, với nhãn từng bước cho trước."""

    def run_steps(self, *labels):
        decoder = RollingDecoder(None, LABELS)
        return [(n, sign.label) for n, label in enumerate(labels)
                for sign in [decoder.decode(label, n * rd.STEP_S)] if sign]

    def test_sign_is_shown_after_five_more_steps(self):
        self.assertEqual(self.run_steps("K03", *[None] * 8), [(5, "K03")])

    def test_newer_sign_replaces_one_that_is_still_waiting(self):
        self.assertEqual(self.run_steps("K01", None, "K03", *[None] * 8), [(7, "K03")])

    def test_held_sign_is_not_repeated_but_returns_after_three_steps_away(self):
        self.assertEqual(self.run_steps(*["K03"] * 20), [(5, "K03")])
        self.assertEqual([x[1] for x in self.run_steps(*["K03"] * 7, *[None] * 3, *["K03"] * 7)], ["K03", "K03"])

    def test_ending_of_the_compound_sign_is_blocked_until_two_empty_steps(self):
        self.assertEqual(self.run_steps(*["K12"] * 6, *["K10"] * 9), [(5, "K12")])
        self.assertEqual([x[1] for x in self.run_steps(*["K12"] * 6, None, None, *["K10"] * 9)], ["K12", "K10"])

    def test_gap_over_half_a_second_drops_the_waiting_sign(self):
        decoder = RollingDecoder(lambda x: certain("K03"), LABELS)
        x = np.full(126, .3, np.float32)
        shown = [s for n in range(8) for s in decoder.add(n * .1, x)]
        self.assertEqual((shown, decoder.pending), ([], True))
        self.assertEqual((decoder.add(2.0, x), decoder.pending), ([], False))


class PositionClassifier:
    """Nhãn phụ thuộc vị trí tay (đổi về khung train). Phần quét cửa sổ và ghép câu là mã thật."""
    composes = rolling = True
    labels = LABELS
    texts = {"K01": "Tôi", "K10": "Đau bụng"}

    def __init__(self):
        self.calls = 0

    def probabilities(self, tensor):
        self.calls += 1
        y = tensor[-1, 1]  # y không bị đổi khi đổi khung hình
        if abs(tensor[-4, 1] - y) > .002:
            return certain("UNKNOWN")  # tay chỉ lướt qua vị trí của ký hiệu
        return certain("K01" if .395 <= y <= .405 else "K10" if .595 <= y <= .605 else "UNKNOWN")


def hold(start, position, ms, step=FRAME):
    jpeg = position if isinstance(position, bytes) else b"%.3f" % position
    return [(at, jpeg) for at in range(start, start + ms, step)]


def move(start, first, last, ms, step=FRAME):
    count = ms // step
    return [(start + n * step, b"%.3f" % (first + (last - first) * n / max(1, count - 1))) for n in range(count)]


def after(frames):
    return frames[-1][0] + FRAME


def script(*parts):
    """Mỗi phần là (hàm, tham số...); thời gian nối tiếp nhau."""
    frames = []
    for make, *args in parts:
        frames += make(after(frames) if frames else 1000, *args)
    return frames


SIGN = ((hold, .2, 600), (move, .2, .4, 600), (hold, .4, 1500))  # ra "Tôi"


class RollingRecognizerTest(unittest.TestCase):
    def make(self):
        self.interrupted = []
        self.classifier = PositionClassifier()
        return RollingRecognizer(ScriptedTracker(), self.classifier, self.interrupted.append)

    def feed(self, recognizer, frames):
        outcomes, gaps = [], []
        for at, jpeg in frames:
            outcome = recognizer.process(jpeg, at)
            gaps += [g for g in recognizer.take_rejections() if g.signing]
            outcomes += [outcome] if outcome else []
        return outcomes, gaps

    def test_one_sign_gives_one_word_linked_to_its_movement(self):
        recognizer = self.make()
        outcomes, gaps = self.feed(recognizer, script(*SIGN))
        self.assertEqual(([(o.kind, o.label) for o in outcomes], gaps), ([("accepted", "K01")], []))
        region = outcomes[0].region
        self.assertEqual(region.segment_id, 1)
        self.assertLess(region.samples[0].at, region.boundary_at)
        self.assertLessEqual(region.boundary_at, region.ready_at)
        self.assertEqual(recognizer.phase, "accepted")

    def test_30_fps_is_thinned_to_the_validated_10_samples_per_second(self):
        recognizer, seen = self.make(), []
        add = recognizer._decoder.add
        recognizer._decoder.add = lambda t, x: seen.append(t) or add(t, x)
        self.feed(recognizer, hold(1000, .2, 5000))
        self.assertLessEqual(abs(len(seen) - 50), 1)
        for step in (100, 143):  # camera đã chậm sẵn: không được bỏ thêm mẫu
            recognizer, seen = self.make(), []
            add = recognizer._decoder.add
            recognizer._decoder.add = lambda t, x: seen.append(t) or add(t, x)
            frames = [(900, b"none")] + hold(1000, .2, 5000, step)
            self.feed(recognizer, frames)
            self.assertEqual(len(seen), len(frames))

    def test_signing_movement_without_a_word_is_reported_once(self):
        frames = script((hold, .2, 600), (move, .2, .5, 900), (hold, .5, 2500))
        outcomes, gaps = self.feed(self.make(), frames)
        self.assertEqual((outcomes, [(g.segment_id, g.reason) for g in gaps]), ([], [(1, "no_word")]))

    def test_phrase_stays_open_until_a_movement_is_explained(self):
        recognizer = self.make()
        waiting = []
        for at, jpeg in script((hold, .2, 600), (move, .2, .5, 900), (hold, .5, 2500)):
            recognizer.process(jpeg, at)
            waiting.append(recognizer.signing)
            if any(g.signing for g in recognizer.take_rejections()):
                break
        first = waiting.index(True)
        self.assertTrue(all(waiting[first:-1]))
        self.assertFalse(waiting[-1])

    def test_waiting_sign_is_lost_and_reported_when_the_stream_stops(self):
        recognizer = self.make()
        for at, jpeg in script(*SIGN):
            self.assertIsNone(recognizer.process(jpeg, at))
            recognizer.take_rejections()
            if recognizer._decoder.pending:
                break
        recognizer.interrupt()
        self.assertTrue(any(g.signing and g.reason == "reject_camera_stale" for g in self.interrupted[-1]))
        self.assertEqual((recognizer.phase, recognizer.signing), ("reject_camera_stale", False))
        self.assertEqual(self.feed(recognizer, hold(at + 5000, b"none", 3000)), ([], []))

    def test_tail_after_an_interruption_is_not_a_sign_until_hands_rest(self):
        recognizer = self.make()
        self.feed(recognizer, hold(1000, .2, 500))
        # Tay rung nhẹ quanh vị trí "Tôi", không đứng yên: có thể là phần cuối của ký hiệu bị đứt.
        tail = [(3000 + n * FRAME, b"0.396" if n % 2 else b"0.404") for n in range(60)]
        self.assertEqual(self.feed(recognizer, tail)[0], [])
        self.assertEqual(recognizer.phase, "waiting_rest")
        outcomes, _ = self.feed(recognizer, hold(after(tail), .4, 2000))
        self.assertEqual([o.label for o in outcomes], ["K01"])

    def test_hands_out_of_view_also_end_the_wait_after_an_interruption(self):
        recognizer = self.make()
        self.feed(recognizer, [(1000, b"0.396"), (1033, b"0.404"), (1066, b"0.396")])
        self.assertEqual(recognizer.phase, "waiting_rest")
        self.feed(recognizer, hold(1100, b"none", 900))
        self.assertEqual(recognizer.phase, "waiting_motion")


class RollingHubTest(unittest.TestCase):
    def run_phrase(self, *parts):
        self.spoken, self.writer = [], Writer(Job("Câu đoán thêm."))
        hub = Hub(PositionClassifier(), ScriptedTracker, sample_interval_ms=1,
                  composer_factory=lambda: PhraseComposer(self.writer, pause_s=.4, timeout_s=1.0),
                  speak=lambda text: self.spoken.append(text) or "/v1/audio/x.mp3")
        hub.start()
        self.addCleanup(hub.stop)
        session = hub.open_session("robot")
        # 10 ảnh/giây: gửi đủ nhanh để khoảng chờ thật (0,4 s) vẫn ngắn hơn giới hạn mất ảnh (0,5 s).
        for seq, (at, jpeg) in enumerate(script(*[part + (100,) for part in parts])):
            before = hub.processed
            self.assertEqual(hub.submit(session, seq, at, jpeg), "queued")
            self.assertTrue(wait_until(lambda: hub.processed > before))

        def sentences():
            return [e for e in hub.poll(session, 0)["events"] if e["kind"] == "sentence"]

        self.assertTrue(wait_until(sentences, 5))
        sentence, = sentences()
        return sentence

    def test_two_signs_make_one_complete_phrase(self):
        sentence = self.run_phrase(*SIGN, (move, .4, .6, 600), (hold, .6, 1500))
        self.assertEqual((sentence["words"], sentence["incomplete"], sentence["source"], sentence["segments"]),
                         (["Tôi", "Đau bụng"], False, "gemini", [1, 2]))

    def test_movement_without_a_word_keeps_words_and_never_calls_gemini(self):
        sentence = self.run_phrase(*SIGN, (move, .4, .7, 900), (hold, .7, 500), (move, .7, .6, 600), (hold, .6, 1500))
        self.assertEqual((sentence["words"], sentence["incomplete"], sentence["source"], sentence["gaps"]),
                         (["Tôi", "Đau bụng"], True, "words", [{"segment": 2, "reason": "no_word"}]))
        self.assertEqual((self.writer.received, self.spoken), ([], ["Tôi. Đau bụng. Chưa nhận đủ."]))


if __name__ == "__main__":
    unittest.main()
