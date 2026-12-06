"""Train A5 (criteria.md mục 2): tensors_a5/{fold}.npz, công thức V11 giữ nguyên.

python train_a5.py FOLD          -> checkpoints/A5__41__{FOLD}.pt, training_results/A5__41__{FOLD}.json
python train_a5.py all           -> S01..S05 song song (tiến trình con)
"""
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "AI_edge/vsl"), str(ROOT / "AI_edge")]
SIZE = 197


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def train_one(fold):
    import torch
    import k12_v11_demo as old
    from model import VSLBiLSTM
    torch.set_num_threads(1)
    source = V12 / "tensors_a5" / (fold + ".npz")
    with np.load(source) as d:
        valid = d["valid"].copy()
        x, y = d["A5"][valid].astype(np.float32), d["y"][valid].copy()
    assert x.shape == (len(y), 30, SIZE) and np.isfinite(x).all()
    dest = HERE / "checkpoints"
    dest.mkdir(exist_ok=True)
    name = f"A5__41__{fold}"
    checkpoint = dest / (name + ".pt")
    if checkpoint.exists():
        print(json.dumps({"name": name, "status": "EXISTS"}), flush=True)
        return
    factory = old.v.k.new_model
    old.v.k.new_model = lambda: VSLBiLSTM(input_size=SIZE, num_classes=13)
    old.v.OUT = old.base.OUT = HERE
    old.base.CURRENT_JOB = ("A5", 41, fold)
    try:
        state, accuracy = old.base.fit(x, y, 41, epochs=40)
    finally:
        old.v.k.new_model = factory
    torch.save({"state_dict": state, "job": ("A5", 41, fold), "train_accuracy": accuracy, "train_samples": len(x)}, checkpoint)
    result = {"name": name, "samples": len(y), "train_accuracy": accuracy,
              "guard_97_percent": bool(accuracy >= old.v.stable.MIN_TRAIN_ACC),
              "tensor_sha256": sha(source), "sha256": sha(checkpoint)}
    (HERE / "training_results").mkdir(exist_ok=True)
    (HERE / "training_results" / (name + ".json")).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


def run(fold):
    (HERE / "train_logs").mkdir(exist_ok=True)
    with (HERE / "train_logs" / f"A5__{fold}.log").open("w", encoding="utf-8") as out:
        code = subprocess.run([sys.executable, str(Path(__file__)), fold], stdout=out, stderr=subprocess.STDOUT).returncode
    print(json.dumps({"fold": fold, "returncode": code}), flush=True)
    return code


if __name__ == "__main__":
    if sys.argv[1] == "all":
        with ThreadPoolExecutor(5) as pool:
            codes = list(pool.map(run, ["S01", "S02", "S03", "S04", "S05"]))
        print("DONE", codes)
        sys.exit(max(codes))
    train_one(sys.argv[1])
