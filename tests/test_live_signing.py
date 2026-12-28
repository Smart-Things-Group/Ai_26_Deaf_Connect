"""--live-signing: từ hai tay phải thấy hai tay, "Tôi" chỉ ngực nhanh, chờ ngắn hơn trước khi ra từ. Điểm model là giả."""
import unittest
from pathlib import Path

import numpy as np

from server.recognition import rolling_decoder as rd
from server.recognition.classifier import LIVE_CHOOSER, LIVE_FOLDER, LIVE_MODELS, HandoffError, load_classifier, vote
from server.recognition.hand_policy import single_hand

LABELS = tuple("K%02d" % n for n in range(1, 18) if n != 8) + ("UNKNOWN",)


def hands(left, right):
    x = np.zeros(126, np.float32)
    for seen, hand in ((left, rd.HAND_SLICES[0]), (right, rd.HAND_SLICES[1])):
        if seen:
            x[hand] = .5
    return x


def play(config, score, left=True, right=True, seconds=2.0, sign_until=9.0):
    """[(từ, lúc ra)]; mẫu mỗi 0,1 s; sau sign_until không thấy tay."""
    steps = []
    decoder = rd.RollingDecoder(score, LABELS, on_step=lambda now, *_: steps.append(now), config=config, windowed=True)
    out = []
    for i in range(int(seconds * 10) + 1):
        t = i / 10
        seen = t <= sign_until
        out += [(s.label, s.shown_s) for s in decoder.add(t, hands(left and seen, right and seen))]
    return out


def always(label, p=.99):
    def score(tensor, window):
        q = np.full(len(LABELS), (1 - p) / (len(LABELS) - 1))
        q[LABELS.index(label)] = p
        return q
    return score


def only_short(label, p=.99, start=1.0, end=1.65):
    """Ký nhanh giữa lúc đứng yên: chỉ cửa sổ nằm gọn trong động tác mới khớp, cửa sổ dài hơn thì không."""
    def score(tensor, window):
        q = np.zeros(len(LABELS))
        q[LABELS.index(label) if window[0][0] >= start - .05 and window[-1][0] <= end else -1] = p
        return q
    return score


class LiveSigningTest(unittest.TestCase):
    base, live = rd.DecoderConfig(), rd.live_signing(rd.DecoderConfig())

    def test_two_handed_sign_needs_both_hands(self):
        for label in ("K02", "K03", "K04", "K06", "K07", "K11", "K15", "K17"):
            self.assertEqual([w for w, _ in play(self.base, always(label), right=False)], [label])
            self.assertEqual(play(self.live, always(label), right=False), [])
            self.assertEqual(play(self.live, always(label), left=False), [])
            self.assertEqual([w for w, _ in play(self.live, always(label))], [label])

    def test_one_handed_sign_still_works_with_one_hand(self):
        for label in ("K01", "K05", "K09", "K10", "K12", "K13", "K14", "K16"):
            for side in (dict(right=False), dict(left=False)):
                self.assertEqual([w for w, _ in play(self.live, always(label), **side)], [label])

    def test_quick_toi_is_shown_and_other_words_are_not_loosened(self):
        self.assertEqual(play(self.base, only_short("K01"), seconds=3), [])
        self.assertEqual([w for w, _ in play(self.live, only_short("K01"), seconds=3)], ["K01"])
        self.assertEqual(play(self.live, only_short("K01", p=.8), seconds=3), [])
        self.assertEqual(play(self.live, only_short("K10"), seconds=3), [])

    def test_word_comes_out_sooner(self):
        slow, fast = play(self.base, always("K10"))[0][1], play(self.live, always("K10"))[0][1]
        self.assertAlmostEqual(slow - fast, .30, places=6)

    def test_scores_from_the_model_are_not_modified(self):
        kept = np.full(len(LABELS), .05)
        play(self.live, lambda tensor, window: kept, right=False)
        np.testing.assert_array_equal(kept, np.full(len(LABELS), .05))

    def test_defaults_are_unchanged(self):
        self.assertEqual((rd.LOCKED.settle, rd.LOCKED.two_hand_labels, rd.LOCKED.quick_labels), (rd.SETTLE, (), ()))

    def test_only_hand_in_the_left_slot_becomes_the_trained_right_hand(self):
        x = np.zeros((30, 126), np.float32)
        x[:, rd.HAND_SLICES[0]] = np.tile([.7, .5, .1], 21)
        at_left, at_right = np.zeros((9, 2, 3)), np.zeros((9, 2, 3))
        at_left[:], at_right[:] = [[.7, .5, 1], [.2, .9, 1]], [[.2, .9, 1], [.7, .5, 1]]
        y, flipped = single_hand(x, at_left)      # tay trái thật: lật gương
        self.assertTrue(flipped)
        np.testing.assert_allclose(y[:, 63:66], np.tile([.3, .5, .1], (30, 1)), atol=1e-6)
        z, flipped = single_hand(x, at_right)     # tay phải bị gán nhầm: chỉ đổi ô
        self.assertFalse(flipped)
        np.testing.assert_array_equal(z[:, 63:], x[:, :63])
        self.assertFalse(y[:, :63].any() or z[:, :63].any())

    def test_right_hand_or_two_hands_are_left_alone(self):
        x = np.zeros((30, 126), np.float32)
        x[:, rd.HAND_SLICES[1]] = .5
        self.assertIsNone(single_hand(x, np.ones((9, 2, 3))))
        x[:, rd.HAND_SLICES[0]] = .5
        self.assertIsNone(single_hand(x, np.ones((9, 2, 3))))

    def test_vote_word_from_one_model_known_from_all(self):
        word, a, b = np.array([.9, .05, .05]), np.array([.1, .8, .1]), np.array([0, .1, .9])
        out = vote(word, [a, b, word])
        self.assertAlmostEqual(float(out.sum()), 1)
        self.assertAlmostEqual(float(out[2]), (.1 + .9 + .05) / 3)
        self.assertEqual(int(out.argmax()), 0)                      # từ của model chọn từ, không phải của A6
        self.assertAlmostEqual(float(out[0] / out[1]), .9 / .05)
        np.testing.assert_array_equal(word, [.9, .05, .05])
        nothing = np.array([0., 0., 1.])
        np.testing.assert_array_equal(vote(nothing, [a, a, nothing]), nothing)

    def test_locked_voting_models_load_and_change_nothing_until_added(self):
        models = Path(__file__).resolve().parents[1] / "server" / "models"
        clf, x = load_classifier(models, "k16_a6"), np.random.default_rng(0).normal(size=(30, 317)).astype(np.float32)
        alone = clf._decide(x)
        with self.assertRaises(HandoffError):
            clf.add_voters(models / LIVE_FOLDER, {LIVE_CHOOSER: "0" * 64}, LIVE_CHOOSER)
        np.testing.assert_array_equal(clf._decide(x), alone)
        clf.add_voters(models / LIVE_FOLDER, LIVE_MODELS, LIVE_CHOOSER)
        mixed = clf._decide(x)
        self.assertAlmostEqual(float(mixed.sum()), 1, places=5)
        self.assertGreater(float(np.abs(mixed - alone).max()), 1e-6)


if __name__ == "__main__":
    unittest.main()
