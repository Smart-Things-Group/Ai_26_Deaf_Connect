"""Hai ký hiệu liên tiếp, ghép từ landmark TRAIN S01-S03. So sánh trước/sau; không phải độ chính xác hay camera thật.

Chạy: .venv/Scripts/python.exe -m tests.replay_sequences --output logs/THU_MUC

Mỗi chuỗi: giữ tư thế đầu 0,5 s -> ký hiệu A (đúng mốc đã duyệt) -> giữ yên HOLD_MS -> chuyển tay 0,2 s
-> ký hiệu B -> giữ yên 0,8 s. Thêm nhiễu tracking nhỏ. Chuyển tay và khoảng giữ là nhân tạo.
"Trước" dùng Segmenter gốc; "sau" dùng Recognizer hiện tại. Model, tiền xử lý và ngưỡng giống nhau.
"""
import argparse
import collections
import json
import random
from pathlib import Path

import numpy as np

from server.config import MODELS_PATH
from server.language.composer import PhraseComposer, Word
from server.recognition.classifier import load_classifier
from server.recognition.horizon_segmenter import is_signing
from server.recognition.landmarks import HAND_SLICES, hand_present, visible
from server.recognition.recognizer import Recognizer
from server.recognition.segmenter import Segmenter
from tests.replay_segmentation import GEOMETRIES, load, segment

MODEL = "k12_v9b"  # model dùng bộ tách đoạn; V11 dùng bộ quét cửa sổ
HOLD_MS, STEP_MS, NOISE = 400, 1000 / 60, .001


def blend(a, b, w):
    x = np.zeros_like(a)
    for hand in HAND_SLICES:
        if hand_present(a[hand]) and hand_present(b[hand]):
            x[hand] = (1 - w) * a[hand] + w * b[hand]
        else:
            x[hand] = a[hand] if w < .5 else b[hand]
    return x


def join(a, b, rng):
    times, poses = [], []

    def hold(pose, ms):
        start = times[-1] + STEP_MS if times else 0.0
        for k in range(int(ms / STEP_MS)):
            times.append(start + k * STEP_MS)
            poses.append(pose)

    def play(t, p):
        start = times[-1] + STEP_MS
        times.extend(start + (t - t[0]))
        poses.extend(p)

    hold(a[1][0], 500)
    play(*a)
    hold(a[1][-1], HOLD_MS)
    start = times[-1] + STEP_MS
    for k in range(12):
        times.append(start + k * STEP_MS)
        poses.append(blend(a[1][-1], b[1][0], (k + 1) / 13))
    play(*b)
    hold(b[1][-1], 800)
    poses = np.array(poses, np.float32)
    noise = rng.normal(0, NOISE, poses.shape).astype(np.float32)
    return np.array(times), np.where(poses != 0, poses + noise, 0).astype(np.float32)


class Landmarks:
    """Tracker trả landmark đã lưu theo timestamp."""

    def __init__(self, table):
        self.track = lambda jpeg, at: table[at]

    def close(self):
        pass


class NoGemini:
    def submit(self, words):
        return None


def after(classifier, times, points, indexes):
    table = {int(round(times[i])): points[i] for i in indexes}
    composer = PhraseComposer(NoGemini(), pause_s=2.0)
    recognizer = Recognizer(Landmarks(table), classifier, composer.interrupt)
    labels, regions = [], 0
    for at in sorted(table):
        outcome = recognizer.process(b"", at)
        for item in recognizer.take_rejections():
            if item.signing:
                composer.missed(item.segment_id, item.reason, item.end_ms)
        if outcome:
            regions += 1
            region = outcome.region
            if outcome.kind == "accepted":
                labels.append(outcome.label)
                composer.add(Word(outcome.label, outcome.label, region.samples[0].at, region.boundary_at,
                                  region.ready_at, region.segment_id), at / 1000)
            elif is_signing(region.signing_ms):
                composer.missed(region.segment_id, outcome.kind, region.samples[-1].at)
    sentences = composer.tick(at / 1000 + 10, False)
    return labels, regions, any(s.incomplete for s in sentences)


def before(classifier, times, points, indexes):
    regions, _ = segment(Segmenter, times, points, indexes)
    found = [classifier.predict(*classifier.resample(region.samples)) for region in regions]
    return [p.label for p in found if p and p.label != "UNKNOWN"], len(regions), False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    classifier = load_classifier(MODELS_PATH, MODEL)
    by_signer = collections.defaultdict(list)
    for row, times, points in load():
        if row["label"] == "UNKNOWN":
            continue
        keep = (times >= float(row["start_s"]) * 1000 - .1) & (times <= float(row["end_s"]) * 1000 + .1)
        if keep.sum() > 2 and visible(points[keep][0]) and visible(points[keep][-1]):
            by_signer[row["group"]].append((row["label"], times[keep], points[keep]))
    chooser, report = random.Random(20261129), {}
    cases = {"different": [], "same_sign_two_takes": []}
    for items in by_signer.values():
        for n, (label, t, p) in enumerate(items):
            other = [x for x in items if x[0] != label]
            again = [x for m, x in enumerate(items) if x[0] == label and m != n]
            cases["different"].append(((label, t, p), chooser.choice(other)))
            if again:
                cases["same_sign_two_takes"].append(((label, t, p), chooser.choice(again)))
    print("columns: sequences, exact, one_missing, none, wrong_word, extra_repeat, regions | "
          "not exact and some word shown: flagged incomplete / total | exact but flagged")
    for kind, pairs in cases.items():
        for geometry, change in GEOMETRIES.items():
            for fps in (10, 15, 20, 30):
                for name, run in (("before", before), ("after", after)):
                    c = collections.Counter()
                    for number, (a, b) in enumerate(pairs):
                        rng = np.random.default_rng(number)
                        times, points = join((a[1], change(a[2])), (b[1], change(b[2])), rng)
                        wanted = np.arange(times[0], times[-1], 1000 / fps)
                        indexes = sorted({int(np.argmin(np.abs(times - w))) for w in wanted})
                        labels, regions, incomplete = run(classifier, times, points, indexes)
                        expected, remaining = [a[0], b[0]], [a[0], b[0]]
                        extra = []
                        for label in labels:
                            if label in remaining:
                                remaining.remove(label)
                            else:
                                extra.append(label)
                        exact = labels == expected
                        c["sequences"] += 1
                        c["regions"] += regions
                        c["exact"] += exact
                        c["one_missing"] += not exact and len(remaining) == 1 and not extra
                        c["none"] += not labels
                        c["wrong_word"] += any(label not in expected for label in extra)
                        c["extra_repeat"] += any(label in expected for label in extra)
                        c["inexact_with_words"] += not exact and bool(labels)
                        c["inexact_flagged"] += not exact and bool(labels) and incomplete
                        c["exact_flagged"] += exact and incomplete
                    key = "%s | %s | %d FPS | %s" % (kind, geometry, fps, name)
                    report[key] = dict(c)
                    print("%-52s %s | %d/%d | %d" % (key, [c[k] for k in (
                        "sequences", "exact", "one_missing", "none", "wrong_word", "extra_repeat", "regions")],
                        c["inexact_flagged"], c["inexact_with_words"], c["exact_flagged"]))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "sequence_replay.json").write_text(json.dumps({
        "scope": "SYNTHETIC joins of TRAIN signs (model has seen them); comparison only, not accuracy or live signing",
        "model": MODEL, "hold_ms": HOLD_MS, "noise": NOISE, "results": report},
        ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
