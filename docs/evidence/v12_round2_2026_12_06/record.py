"""Ghi điểm cửa sổ của A1–A4 qua RollingRecognizer thật (criteria.md mục 1). Một lần chạy đường server cho mỗi video;
mỗi cửa sổ tính xác suất của cả 4 model fold giữ người. Bộ giải mã chạy theo A1 (chỉ để thời gian và reset giống server;
thời điểm cửa sổ, reset và luật bỏ cửa sổ không phụ thuộc model).

python record.py [--jobs 8] [--variants base,zoom_080,...] [--limit N]
Ra: records/{variant}__{view}__{fold}.npz (không đưa lên git).
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
ROOT = HERE.parents[3]
sys.path[:0] = [str(V12), str(ROOT / "AI_edge/vsl"), str(ROOT / "AI_edge"), str(ROOT / "jetson")]

import numpy as np
import torch
import k12_v11_demo as old
from model import VSLBiLSTM
from pose_features import features, features_a4, features_a5, mirror_pose, sample_pose, IDS, IDS_A4, SWAP, SWAP_A4
from server.recognition import rolling_decoder as rd
from server.recognition.hand_policy import canonical, mirror, two_handed
from server.recognition.rolling_recognizer import RollingRecognizer

ARMS = ("A1", "A2", "A3", "A4")  # --arms đổi được (v12_round5: A5)
SIZES = {"A1": 128, "A2": 151, "A3": 179, "A4": 167, "A5": 197}
LABELS = tuple(old.SIGNS) + ("UNKNOWN",)
POSE = V12.parent / "pose_feasibility_2026_12_05/frames"
OFFSET_MS = 1000


class RecordingDecoder(rd.RollingDecoder):
    """Như PoseDecoder của score_base.py; ghi (thời điểm, cửa sổ) mỗi bước và mỗi lần reset."""

    def __init__(self, score, labels, on_step):
        self.log = []
        super().__init__(score, labels, on_step)

    def reset(self):
        super().reset()
        self.log.append(None)

    def _window_scores(self, now):
        config, scores, windows = self.config, [], []
        for length in rd.LENGTHS_S:
            if now - length < self._first - rd.EARLY_S or length > config.max_length_s + rd.EPS:
                continue
            window = [s for s in self._samples if now - length - rd.EPS < s[0] <= now + rd.EPS]
            if len(window) < rd.MIN_SAMPLES:
                continue
            hands = sum(1 for s in window if any(s[2])) / len(window)
            if hands > 0 and hands + rd.EPS >= config.min_hand_fraction:
                target = np.linspace(window[0][0], window[-1][0], 30)
                stacked = self._score(rd.resample(window), target)
                if stacked is not None:
                    windows.append((length, stacked, hands))
                    scores.append((length, stacked[0], hands))
        self.log.append((now, windows))
        return scores


def record(job):
    variant, view, fold, limit, mirror2, out_dir, ckpt_dir, arms = job
    torch.set_num_threads(1)
    models = {}
    for arm in arms:
        ck = torch.load(Path(ckpt_dir) / f"{arm}__41__{fold}.pt", map_location="cpu", weights_only=True)
        m = VSLBiLSTM(input_size=SIZES[arm], num_classes=13)
        m.load_state_dict(ck["state_dict"])
        models[arm] = m.eval()

    def run(arm, x):
        with torch.no_grad():
            return torch.softmax(models[arm](torch.from_numpy(np.ascontiguousarray(x[None], np.float32))), 1).numpy()[0]

    meta, _ = old.v.dataset(fold)
    groups = old.v.fold_groups(fold)[1]
    rows = [m for m in meta if m["kind"] in ("sign", "whole") and m["group"] in groups]
    if variant != "base":
        rows = [m for m in rows if m["label"] != "UNKNOWN"]
    cache = V12 / "frames/replay_base" if variant == "base" else V12 / "frames/replay_variants" / variant
    if limit is not None:
        rows = rows[:limit]
    out = []
    for k, m in enumerate(rows):
        with np.load(cache / (m["id"] + ".npz")) as z:
            ms = z["t"].copy()
            hands = z["x"][:, view].copy()
            if variant != "base":
                pose = z["p"][:, view].copy()
        if variant == "base":
            with np.load(POSE / (m["id"] + ".npz")) as z:
                pose = z["p"][:, view + 1].copy()
                assert np.array_equal(ms, z["t"])
        shape = (640, 480) if view == 0 else (640, 360)
        kx = (shape[1] / shape[0]) / rd.TRAIN_ASPECT
        pose[:, :, 0] = (pose[:, :, 0] - .5) * kx + .5
        clock = ms / 1000
        pose_clock = (ms + OFFSET_MS) / 1000

        def stacked_probabilities(x, target=None):
            base = canonical(x)
            flipped = not np.array_equal(base, x)
            stacked = []
            for arm in arms:
                ids, swap = (IDS_A4, SWAP_A4) if arm in ("A4", "A5") else (IDS, SWAP)
                make = ((lambda h, a, b, c: features_a4(h, a, b, (640, 360), c)) if arm == "A4"
                        else (lambda h, a, b, c: features_a5(h, a, b, (640, 360), c)) if arm == "A5"
                        else (lambda h, a, b, c, arm=arm: features(h, a, b, (640, 360), arm, c)))
                xy, seen, ok = sample_pose(pose_clock, pose, target, ids)
                if flipped:
                    xy, seen = mirror_pose(xy, seen, swap)
                f = make(base, xy, seen, ok)
                if f is None:
                    return None
                p = run(arm, f)
                if mirror2 and two_handed(base):
                    oxy, oseen = mirror_pose(xy, seen, swap)
                    q = run(arm, make(mirror(base), oxy, oseen, ok))
                    if q[:12].max() > p[:12].max():
                        p = q
                stacked.append(p)
            return np.stack(stacked).astype(np.float32)

        class Model:
            labels, rolling, composes = LABELS, True, True
            probabilities = staticmethod(stacked_probabilities)

        class Landmarks:
            def __init__(self, table):
                self.table = table
                self.shape = shape

            def track(self, jpeg, at):
                return self.table[at]

        for hz in (15, 30):
            start = clock[0] + np.random.default_rng([7, k]).random() / hz
            indices = np.unique(np.abs(clock[None] - np.arange(start, clock[-1], 1 / hz)[:, None]).argmin(1))
            table = {int(ms[i]) + OFFSET_MS: hands[i] for i in indices}
            first = min(table)
            for n in range(1, hz // 2 + 1):
                table[first - round(n * 1000 / hz)] = np.zeros(126, np.float32)
            last = max(table)
            for n in range(1, 2 * hz + 1):
                table[last + round(n * 1000 / hz)] = np.zeros(126, np.float32)
            rec = RollingRecognizer(Landmarks(table), Model)
            rec._decoder = RecordingDecoder(Model.probabilities, Model.labels, rec._on_step)
            shown = []
            for at in sorted(table):
                outcome = rec.process(b"", at)
                if outcome:
                    shown.append(outcome.label)
            # Nén: mỗi bước = (thời điểm, số cửa sổ) hoặc reset (-1); cửa sổ nối liền.
            steps, lengths, probs, hand = [], [], [], []
            for item in rec._decoder.log:
                if item is None:
                    steps.append((-1.0, 0))
                    continue
                now, windows = item
                steps.append((now, len(windows)))
                for length, p, h in windows:
                    lengths.append(length)
                    probs.append(p)
                    hand.append(h)
            out.append(dict(id=m["id"], group=m["group"], expected=m["label"], hz=hz, shown_a1=shown,
                            steps=np.array(steps, np.float64).reshape(-1, 2),
                            lengths=np.array(lengths, np.float32),
                            probs=np.array(probs, np.float32).reshape(-1, len(arms), 13),
                            hands=np.array(hand, np.float32)))
    dest = Path(out_dir)
    dest.mkdir(exist_ok=True)
    name = f"{variant}__{('portrait_crop', 'rotated')[view]}__{fold}" + ("_smoke" if limit else "")
    meta_rows = [{k: v for k, v in r.items() if k not in ("steps", "lengths", "probs", "hands")} for r in out]
    arrays = {}
    for i, r in enumerate(out):
        for key in ("steps", "lengths", "probs", "hands"):
            arrays[f"{i}_{key}"] = r[key]
    np.savez_compressed(dest / (name + ".npz"), meta=json.dumps(meta_rows, ensure_ascii=False), **arrays)
    return name, len(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--variants", default="base,zoom_080,zoom_120,shift_left,shift_right")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-two-hand-mirror", action="store_true")  # v12_round3 criteria
    ap.add_argument("--out", default=str(HERE / "records"))
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--checkpoints", default=str(V12 / "checkpoints"))  # v12_round4: model train lại
    args = ap.parse_args()
    jobs = [(v, view, fold, args.limit, not args.no_two_hand_mirror, args.out, args.checkpoints, tuple(args.arms.split(","))) for v in args.variants.split(",") for view in (0, 1) for fold in old.v.PEOPLE]
    with ProcessPoolExecutor(args.jobs) as pool:
        for name, n in pool.map(record, jobs):
            print(json.dumps({"file": name, "videos": n}), flush=True)
