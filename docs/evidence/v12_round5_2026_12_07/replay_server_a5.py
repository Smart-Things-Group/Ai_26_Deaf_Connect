"""Kiểm tra đường server của k12_a5 trên video (khung cơ bản), trước khi lên Jetson.

Khác bộ ghi lúc đánh giá (record.py): ở đây chạy đúng code server: RollingRecognizer -> RollingDecoder(windowed) ->
Classifier._pose_probabilities -> pose_a5.window_features, Pose chỉ lấy ở mẫu của bộ quét (HandPoseTracker.pose),
không phải mọi ảnh như lúc đánh giá. Chỉ phần logits thay bằng model fold (người được chấm không có trong train),
để so được với result.json "all_in_sample" (cấu hình ALL, mỗi người chấm bằng model fold).

python replay_server_a5.py  -> replay_server_a5.json
"""
import collections
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
ROUND2 = HERE.parent / "v12_round2_2026_12_06"
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROUND2), str(V12), str(ROOT / "AI_edge/vsl"), str(ROOT / "AI_edge"), str(ROOT / "jetson")]
os.environ.setdefault("V12_ARMS", "A5")
os.environ.setdefault("V12_RECORDS", str(HERE / "records"))

import numpy as np

POSE = HERE.parent / "pose_feasibility_2026_12_05/frames"
OFFSET_MS = 1000
VIEWS = ("portrait_crop", "rotated")


def run(job):
    view, fold = job
    import torch
    import k12_v11_demo as old
    import choose_config as cc
    from model import VSLBiLSTM
    from server.config import MODELS_PATH
    from server.recognition.classifier import load_classifier
    from server.recognition.rolling_recognizer import RollingRecognizer

    torch.set_num_threads(1)
    model = VSLBiLSTM(input_size=197, num_classes=13)
    model.load_state_dict(torch.load(HERE / f"checkpoints/A5__41__{fold}.pt", map_location="cpu", weights_only=True)["state_dict"])
    model.eval()
    classifier = load_classifier(MODELS_PATH, "k12_a5")
    thresholds = dict(classifier.decoder_config.class_thresholds)

    def logits(x):
        with torch.no_grad():
            return model(torch.from_numpy(np.ascontiguousarray(np.asarray(x, np.float32).reshape(1, 30, 197))))[0].numpy()

    classifier.logits = logits
    with np.load(Path(os.environ["V12_RECORDS"]) / f"base__{view}__{fold}.npz") as z:
        meta = json.loads(str(z["meta"]))
        recorded = {}
        for i, m in enumerate(meta):
            row = dict(m, steps=z[f"{i}_steps"], lengths=z[f"{i}_lengths"], probs=z[f"{i}_probs"])
            recorded[(m["id"], m["hz"])] = cc.shown_for(cc.steps_of(row, (0,)), thresholds)

    meta, _ = old.v.dataset(fold)
    groups = old.v.fold_groups(fold)[1]
    rows = [m for m in meta if m["kind"] in ("sign", "whole") and m["group"] in groups]
    index = VIEWS.index(view)
    shape = (640, 480) if index == 0 else (640, 360)
    out = []
    for k, m in enumerate(rows):
        with np.load(V12 / "frames/replay_base" / (m["id"] + ".npz")) as z:
            ms, hands = z["t"].copy(), z["x"][:, index].copy()
        with np.load(POSE / (m["id"] + ".npz")) as z:
            pose = z["p"][:, index + 1].copy()
            assert np.array_equal(ms, z["t"])
        clock = ms / 1000
        for hz in (15, 30):
            start = clock[0] + np.random.default_rng([7, k]).random() / hz  # như record.py
            picks = np.unique(np.abs(clock[None] - np.arange(start, clock[-1], 1 / hz)[:, None]).argmin(1))
            table = {int(ms[i]) + OFFSET_MS: i for i in picks}
            first, last = min(table), max(table)
            empty = {first - round(n * 1000 / hz): None for n in range(1, hz // 2 + 1)}
            empty.update({last + round(n * 1000 / hz): None for n in range(1, 2 * hz + 1)})
            table.update(empty)

            class Tracker:
                def __init__(self):
                    self.shape, self.current = shape, None

                def track(self, jpeg, at):
                    self.current = table[at]
                    return np.zeros(126, np.float32) if self.current is None else hands[self.current]

                def pose(self, at):
                    return np.zeros((33, 5), np.float32) if self.current is None else pose[self.current]

            rec = RollingRecognizer(Tracker(), classifier)
            shown = [o.label for o in (rec.process(b"", at) for at in sorted(table)) if o]
            out.append({"id": m["id"], "view": view, "fold": fold, "hz": hz, "expected": m["label"],
                        "server": shown, "recorded": recorded[(m["id"], hz)]})
    return out


def tally(rows, key):
    out = collections.defaultdict(collections.Counter)
    for r in rows:
        c, shown = out[f"{r['view']}|{r['hz']}"], r[key]
        if r["expected"] == "UNKNOWN":
            c["unk_n"] += 1
            c["unk"] += bool(shown)
        else:
            c["n"] += 1
            c["correct"] += shown == [r["expected"]]
            c["wrong"] += sum(x != r["expected"] for x in shown)
    return {k: dict(v) for k, v in sorted(out.items())}


if __name__ == "__main__":
    jobs = [(view, fold) for view in VIEWS for fold in ("S01", "S02", "S03", "S04", "S05")]
    rows = []
    with ProcessPoolExecutor(8) as pool:
        for part in pool.map(run, jobs):
            rows += part
            print(json.dumps({"rows": len(rows), "done": part[0]["view"] + "|" + part[0]["fold"]}), flush=True)
    same = sum(r["server"] == r["recorded"] for r in rows)
    report = {"rows": len(rows), "same_as_recorded": same,
              "server": tally(rows, "server"), "recorded": tally(rows, "recorded"),
              "different": [r for r in rows if r["server"] != r["recorded"]]}
    (HERE / "replay_server_a5.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("rows", "same_as_recorded", "server", "recorded")}, indent=1))
