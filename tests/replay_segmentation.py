"""Chọn và so sánh cách phân đoạn trên landmark TRAIN đã lưu. Không phải độ chính xác, không phải camera thật.

Chạy: .venv/Scripts/python.exe -m tests.replay_segmentation --output logs/THU_MUC [--select]

Chỉ đọc S01-S03 (ký hiệu) và U-A (không ký hiệu) của bộ K12; không đọc bộ G01/G02 (P03), S04, S05, U-B, U-C.
--select: chọn (MOVE_MS, STILL_MS) chỉ theo mốc đã duyệt, không dùng kết quả model. Quy tắc chọn được đặt trước khi chạy.
"""
import argparse
import collections
import csv
import json
import random
from pathlib import Path

import numpy as np

from server.config import MODELS_PATH, ROOT
from server.recognition.classifier import load_classifier
from server.recognition.horizon_segmenter import MOVE_MS, STILL_MS, HorizonSegmenter
from server.recognition.landmarks import motion, visible
from server.recognition.segmenter import Sample, Segmenter

MODEL = "k12_v9b"  # model dùng bộ tách đoạn; V11 dùng bộ quét cửa sổ
OUTPUTS = ROOT.parent / "AI_edge/dataset/VSL_2011_12g_5p/outputs"
MANIFEST = OUTPUTS / "k12_candidate_v9b_group_balanced_2026_11_29/source_manifest.csv"
LANDMARKS = OUTPUTS / "k12_candidate_2026_11_29/landmarks"
SIGNERS = ("S01", "S02", "S03")
# MOVE_MS >= 100: ít nhất một khoảng ảnh ở 10 FPS. Giới hạn này được thêm sau vòng 3 (75/38 có điểm cao hơn một chút):
# rút ngắn tiếp nghĩa là nới tốc độ được coi là "yên". STILL_MS từ một nửa MOVE_MS tới bằng MOVE_MS.
CANDIDATES = tuple((move, int(-(-move * ratio // 1))) for move in (100, 125, 150, 175) for ratio in (.5, .75, 1))
STREAMS = ("10", "15", "20", "30", "20-uneven", "30-uneven")
MIN_IOU = .5


def load():
    rows = []
    with MANIFEST.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["group"] in SIGNERS or row["group"] == "U-A":
                with np.load(LANDMARKS / (row["id"] + ".npz")) as data:
                    rows.append((row, data["times"] * 1000, data["points"].reshape(-1, 126).astype(np.float32)))
    return rows


def wide(points):
    """Đổi tọa độ 9:16 sang khung 4:3 cùng chiều cao (mô phỏng, không phải ảnh robot)."""
    x = points.reshape(-1, 2, 21, 3).copy()
    seen = np.abs(x).sum((2, 3)) > 0
    x[seen, :, 0] = .5 + (x[seen, :, 0] - .5) * .421875
    x[seen, :, 2] *= .421875
    return x.reshape(-1, 126)


GEOMETRIES = {"9:16": lambda points: points, "4:3-simulated": wide}


def pick(times, stream, name):
    """Chọn khung thật gần nhất. Video nguồn 30 FPS nên 20 FPS xen kẽ 33 và 67 ms."""
    fps, uneven = int(stream.split("-")[0]), stream.endswith("uneven")
    rng, at, wanted = random.Random(name + stream), times[0], []
    while at <= times[-1]:
        wanted.append(at)
        at += 1000.0 / fps * (rng.uniform(.5, 1.7) if uneven else 1)
    return sorted({int(np.argmin(np.abs(times - value))) for value in wanted})


def segment(make, times, points, indexes):
    segmenter, previous, regions, rejects, reason = make(), None, [], collections.Counter(), None
    for i in indexes:
        at = int(round(times[i]))
        segmenter.tick(at)
        region = segmenter.observe(Sample(at, points[i], visible(points[i]), motion(previous, points[i])))
        previous = points[i]
        if region:
            regions.append(region)
        if segmenter.reason != reason and segmenter.reason.startswith("reject_"):
            rejects[segmenter.reason] += 1
        reason = segmenter.reason
    return regions, rejects


def iou(region, start, end):
    a, b = region.samples[0].at, region.samples[-1].at
    return max(0, min(b, end) - max(a, start)) / (max(b, end) - min(a, start))


def evaluate(rows, make, classifier=None):
    """Kết quả theo (hình học, luồng ảnh)."""
    table = {}
    for geometry, change in GEOMETRIES.items():
        for stream in STREAMS:
            c, errors, lengths = collections.Counter(), [], []
            per_signer = collections.defaultdict(lambda: [0, 0])
            for row, times, points in rows:
                points = change(points)
                regions, rejects = segment(make, times, points, pick(times, stream, row["id"]))
                c.update(rejects)
                labels = []
                if classifier:
                    for region in regions:
                        prediction = classifier.predict(*classifier.resample(region.samples))
                        c["model_calls"] += 1
                        if prediction and prediction.label != "UNKNOWN":
                            labels.append(prediction.label)
                if row["label"] == "UNKNOWN":
                    c["ua_regions"] += len(regions)
                    c["ua_wrong_signs"] += len(labels)
                    continue
                start, end = float(row["start_s"]) * 1000, float(row["end_s"]) * 1000
                scores = [iou(region, start, end) for region in regions]
                best = max(scores, default=0)
                hit = best >= MIN_IOU and sum(score > 0 for score in scores) == 1
                c["clips"] += 1
                c["regions"] += len(regions)
                c["clips_without_region"] += not regions
                c["one_matching_region"] += hit
                c["split_signs"] += sum(score > 0 for score in scores) > 1
                c["regions_outside_sign"] += sum(score == 0 for score in scores)
                per_signer[row["group"]][0] += hit
                per_signer[row["group"]][1] += 1
                if hit:
                    region = regions[scores.index(best)]
                    errors.append((region.samples[0].at - start, region.samples[-1].at - end))
                lengths += [r.samples[-1].at - r.samples[0].at for r in regions]
                if classifier:
                    right = row["label"] in labels
                    wrong = any(label != row["label"] for label in labels)
                    c["only_right_word"] += right and not wrong
                    c["any_wrong_word"] += wrong
                    c["repeated_right_word"] += labels.count(row["label"]) > 1
                    c["only_unknown"] += bool(regions) and not labels
            result = dict(sorted((key, int(value)) for key, value in c.items()))
            result["hit_rate_by_signer"] = {k: round(v[0] / v[1], 4) for k, v in sorted(per_signer.items())}
            if errors:
                result["median_start_end_error_ms"] = [round(float(v)) for v in np.median(errors, axis=0)]
            if lengths:
                result["median_region_ms"] = round(float(np.median(lengths)))
            table["%s %s" % (geometry, stream)] = result
    return table


def mean_hit(table, signers=SIGNERS):
    return float(np.mean([result["hit_rate_by_signer"][s] for result in table.values() for s in signers]))


def extras(table):
    return sum(result["regions_outside_sign"] + result["split_signs"] for result in table.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--select", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = load()

    if args.select:
        signs = [row for row in rows if row[0]["label"] != "UNKNOWN"]
        tables = {h: evaluate(signs, lambda h=h: HorizonSegmenter(*h)) for h in CANDIDATES}

        def best(signers):
            # Làm tròn 0,1%: chênh lệch nhỏ hơn được coi là bằng nhau, khi đó chọn ít đoạn thừa hơn.
            return max(CANDIDATES, key=lambda h: (round(mean_hit(tables[h], signers), 3), -extras(tables[h])))

        report = {
            "scope": "TRAIN landmarks S01-S03 only; model outputs not used; not accuracy",
            "rule": "max mean rate of exactly one region with IoU>=0.5 over signers, streams and both geometries; "
                    "tie: fewer split/outside regions",
            "candidates": {"%d/%d" % h: {"mean_hit": round(mean_hit(t), 4), "extra_regions": extras(t)} for h, t in tables.items()},
            "selected_move_still_ms": best(SIGNERS),
            "leave_one_signer_out": {
                s: {"selected_on_others": best([o for o in SIGNERS if o != s]),
                    "hit_on_held_signer": round(mean_hit(tables[best([o for o in SIGNERS if o != s])], (s,)), 4)}
                for s in SIGNERS},
            "old_frame_delta_mean_hit": round(mean_hit(evaluate(signs, Segmenter)), 4),
            "tables": {"%d/%d" % h: t for h, t in tables.items()},
        }
        (args.output / "segmentation_selection.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "tables"}, ensure_ascii=False, indent=2))
        return

    classifier = load_classifier(MODELS_PATH, MODEL)
    report = {"scope": "TRAIN landmarks (S01-S03, U-A; the model has seen them): comparison only, not accuracy",
              "model": MODEL, "move_ms": MOVE_MS, "still_ms": STILL_MS,
              "before_frame_delta": evaluate(rows, Segmenter, classifier),
              "after_fixed_horizon": evaluate(rows, HorizonSegmenter, classifier)}
    (args.output / "segmentation_before_after.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    keys = ("clips", "regions", "model_calls", "clips_without_region", "one_matching_region", "split_signs",
            "regions_outside_sign", "only_right_word", "any_wrong_word", "repeated_right_word", "only_unknown",
            "ua_regions", "ua_wrong_signs")
    print("columns:", ", ".join(keys), "| median region ms | median start/end error ms")
    for stream in report["before_frame_delta"]:
        for name in ("before_frame_delta", "after_fixed_horizon"):
            r = report[name][stream]
            print("%-24s %-6s %s | %s | %s" % (stream, name.split("_")[0], [r.get(k, 0) for k in keys],
                                              r.get("median_region_ms"), r.get("median_start_end_error_ms")))


if __name__ == "__main__":
    main()
