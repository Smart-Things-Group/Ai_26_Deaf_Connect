"""Xuất A5 FINAL sang server/models/k12_a5 (ONNX, metadata, parity.npz). Chủ dự án chọn A5 làm bản chính thức 07-12-2026.

Parity: cửa sổ thật lấy từ video ký và UNKNOWN (tay replay_base + Pose Lite đã trích), lấy mẫu 100 ms như server.
Xác suất tham chiếu tính bằng code lúc train (v12_pose_train_2026_12_05/pose_features.py) + PyTorch, không dùng
server/recognition/pose_a5.py, để kiểm tra cả bản port lẫn ONNX.

python export_a5.py
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
ROOT = HERE.parents[3]
JETSON = ROOT / "jetson"
sys.path[:0] = [str(V12), str(ROOT / "AI_edge/vsl"), str(ROOT / "AI_edge"), str(JETSON)]

import numpy as np
import torch
from model import VSLBiLSTM
from pose_features import IDS_A4, features_a5, mirror_pose, sample_pose, SWAP_A4
from server.recognition import rolling_decoder as rd
from server.recognition.hand_policy import canonical, mirror

OUT = JETSON / "server/models/k12_a5"
POSE = HERE.parent / "pose_feasibility_2026_12_05/frames"
CHECKPOINT = HERE / "checkpoints/A5__41__FINAL.pt"
SIZE = 197
THRESHOLDS = {"K01": .5, "K02": .4, "K03": .7, "K04": .5, "K05": .5, "K06": .4, "K07": .7, "K08": .6,
              "K09": .4, "K10": .5, "K11": .4, "K12": .7}
VIDEOS = ["S01_K01_T01", "S02_K02_T01", "S03_K10_T01", "S04_K12_T01", "S05_K04_T01", "S01_K09_T02", "A_UNKNOWN_IMG_7550"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def reference(model, hands, times, poses):
    x = canonical(hands)
    target = np.linspace(times[0], times[-1], 30)
    xy, seen, ok = sample_pose(np.asarray(times, np.float64), poses, target, IDS_A4)
    if not np.array_equal(x, hands):
        xy, seen = mirror_pose(xy, seen, SWAP_A4)
    f = features_a5(x, xy, seen, (640, 360), ok)
    if f is None:
        return np.full(13, np.nan, np.float32)
    with torch.no_grad():
        return torch.softmax(model(torch.from_numpy(f[None])), 1).numpy()[0].astype(np.float32)


def windows(model, video, flip):
    """Tay khung dọc cắt (view 0) và Pose cùng khung, đổi sang khung train như server; mẫu mỗi 100 ms."""
    with np.load(V12 / "frames/replay_base" / (video + ".npz")) as z:
        ms, hands = z["t"].copy(), z["x"][:, 0].copy()
    with np.load(POSE / (video + ".npz")) as z:
        pose = z["p"][:, 1].copy()
    picks = np.unique(np.abs(ms[None] - np.arange(ms[0], ms[-1], 100)[:, None]).argmin(1))
    samples = [(ms[i] / 1000, rd.to_training_view(hands[i], 480, 640), rd.to_training_pose(pose[i], 480, 640)) for i in picks]
    cases = []
    for end in range(3, len(samples), 3):
        for length in rd.LENGTHS_S[::2]:
            window = [s for s in samples[:end + 1] if samples[end][0] - length - rd.EPS < s[0]]
            if len(window) < rd.MIN_SAMPLES:
                continue
            x = rd.resample([(t, v, tuple(rd.hand_present(v[h]) for h in rd.HAND_SLICES)) for t, v, _ in window])
            if not x.any():
                continue
            if flip:
                x = mirror(x)
            times = np.array([s[0] for s in window])
            poses = np.stack([s[2] for s in window])
            cases.append((x, times, poses, reference(model, x, times, poses)))
    return cases


def main():
    checkpoint = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    model = VSLBiLSTM(input_size=SIZE, num_classes=13)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()
    OUT.mkdir(parents=True, exist_ok=True)
    onnx = OUT / "k12_a5.onnx"
    torch.onnx.export(model, torch.zeros(1, 30, SIZE), str(onnx), input_names=["input"], output_names=["logits"],
                      opset_version=17, dynamo=False)

    v11 = json.loads((JETSON / "server/models/k12_v11/candidate_metadata.json").read_text(encoding="utf-8"))
    meta = {
        "status": "DEMO_ONLY_NOT_PRODUCT",
        "official_since": "2026-12-07 (owner decision)",
        "train": ["S01", "S02", "S03", "S04", "S05", "U-A", "U-B", "U-C"],
        "independent_test": None,
        "evidence": "jetson/docs/evidence/v12_round5_2026_12_07 (result.md: nested by person, all 4 criteria passed offline)",
        "checkpoint_sha256": sha(CHECKPOINT),
        "selected": {"arm": "A5", "two_pass": False, "class_thresholds": THRESHOLDS,
                     "decoder": "rolling_decoder LOCKED except class_thresholds (STEP .15 s, LENGTHS .4-2.0 s, mean)"},
        "input": {"name": "input", "shape": [1, 30, SIZE], "dtype": "float32"},
        "output": {"name": "logits", "shape": [1, 13]},
        "labels": v11["labels"],
        "meanings": v11["meanings"],
        "features": "server/recognition/pose_a5.py (port of v12_pose_train_2026_12_05/pose_features.features_a5, IDS_A4)",
        "pose_task": {"file": "mediapipe/pose_landmarker_lite.task",
                      "sha256": "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a",
                      "mode": "VIDEO, defaults (1 pose, confidences 0.5), run on scanner samples"},
        "canonical_right_hand": "hand_policy.canonical() outside ONNX; Pose mirrored with it",
    }
    (OUT / "candidate_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cases = []
    for n, video in enumerate(VIDEOS):
        cases += windows(model, video, flip=n == 5)
    offsets = np.cumsum([0] + [len(c[1]) for c in cases])
    np.savez_compressed(OUT / "parity.npz", hands=np.stack([c[0] for c in cases]),
                        times=np.concatenate([c[1] for c in cases]), poses=np.concatenate([c[2] for c in cases]),
                        offsets=offsets, probabilities=np.stack([c[3] for c in cases]))
    flipped = sum(not np.array_equal(canonical(c[0]), c[0]) for c in cases)
    skipped = sum(not np.isfinite(c[3]).all() for c in cases)
    report = {"windows": len(cases), "flipped": int(flipped), "no_shoulders": int(skipped),
              **{name: sha(OUT / name) for name in ("k12_a5.onnx", "candidate_metadata.json", "parity.npz")}}
    (HERE / "export_a5.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
