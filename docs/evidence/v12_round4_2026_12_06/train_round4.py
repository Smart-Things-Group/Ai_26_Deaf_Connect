"""Train A1–A4 vòng 4 (criteria.md mục 1): tensor cũ (không đổi) + extra/{fold}.npz, công thức V11 giữ nguyên.

python train_round4.py ARM FOLD        -> checkpoints/{ARM}__41__{FOLD}.pt, training_results/{ARM}__{FOLD}.json
python train_round4.py all [workers]   -> A1..A4 × S01..S05, chạy song song bằng tiến trình con
"""
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "AI_edge/vsl"), str(ROOT / "AI_edge")]

SIZES = {"A1": 128, "A2": 151, "A3": 179, "A4": 167}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def arm_slice(x3, arm):
    if arm == "A1":
        return np.concatenate([x3[:, :, :126], x3[:, :, 148:150]], axis=2)
    return x3[:, :, :SIZES[arm]]


def train_one(arm, fold):
    import torch
    import k12_v11_demo as old
    from model import VSLBiLSTM
    torch.set_num_threads(1)
    if arm == "A4":
        source = V12 / "tensors_a4" / (fold + ".npz")
        with np.load(source) as d:
            x, y, valid = d["A4"].copy(), d["y"].copy(), d["valid"].copy()
    else:
        source = V12 / "tensors" / (fold + ".npz")
        with np.load(source) as d:
            x, y, valid = d["A3"].copy(), d["y"].copy(), d["valid"].copy()
    old_x, old_y = x[valid], y[valid]
    with np.load(HERE / "extra" / (fold + ".npz")) as d:
        ex = d["A4" if arm == "A4" else "A3"].copy()
        ey, ev = d["y"].copy(), d["valid"].copy()
    ex, ey = ex[ev], ey[ev]
    if arm != "A4":
        old_x, ex = arm_slice(old_x, arm), arm_slice(ex, arm)
    x = np.concatenate([old_x, ex]).astype(np.float32)
    y = np.concatenate([old_y, ey])
    assert x.shape == (len(y), 30, SIZES[arm]) and np.isfinite(x).all()
    dest = HERE / "checkpoints"
    dest.mkdir(exist_ok=True)
    name = f"{arm}__41__{fold}"
    checkpoint = dest / (name + ".pt")
    if checkpoint.exists():
        print(json.dumps({"name": name, "status": "EXISTS"}), flush=True)
        return
    factory = old.v.k.new_model
    old.v.k.new_model = lambda: VSLBiLSTM(input_size=SIZES[arm], num_classes=13)
    old.v.OUT = old.base.OUT = HERE
    old.base.CURRENT_JOB = (arm, 41, fold)
    try:
        state, accuracy = old.base.fit(x, y, 41, epochs=40)
    finally:
        old.v.k.new_model = factory
    torch.save({"state_dict": state, "job": (arm, 41, fold), "train_accuracy": accuracy, "train_samples": len(x)}, checkpoint)
    result = {"name": name, "old_samples": len(old_y), "extra_samples": len(ey),
              "extra_unknown": int((ey == 12).sum()), "train_accuracy": accuracy,
              "guard_97_percent": bool(accuracy >= old.v.stable.MIN_TRAIN_ACC),
              "old_tensor_sha256": sha(source), "extra_sha256": sha(HERE / "extra" / (fold + ".npz")),
              "sha256": sha(checkpoint)}
    (HERE / "training_results").mkdir(exist_ok=True)
    (HERE / "training_results" / (name + ".json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


def run(job):
    arm, fold = job
    (HERE / "train_logs").mkdir(exist_ok=True)
    with (HERE / "train_logs" / f"{arm}__{fold}.log").open("w", encoding="utf-8") as out:
        code = subprocess.run([sys.executable, str(Path(__file__)), arm, fold], stdout=out, stderr=subprocess.STDOUT).returncode
    print(json.dumps({"arm": arm, "fold": fold, "returncode": code}), flush=True)
    return code


import numpy as np

if __name__ == "__main__":
    if sys.argv[1] == "all":
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 6
        jobs = [(a, f) for a in SIZES for f in ("S01", "S02", "S03", "S04", "S05")]
        with ThreadPoolExecutor(workers) as pool:
            codes = list(pool.map(run, jobs))
        print("DONE", codes)
        sys.exit(max(codes))
    train_one(sys.argv[1], sys.argv[2])
