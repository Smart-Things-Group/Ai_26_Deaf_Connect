"""Train V12 with the frozen V11 optimizer, epochs, class weights and seed."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "AI_edge/vsl"))
sys.path.insert(0, str(ROOT / "AI_edge"))

import numpy as np
import torch
import k12_v11_demo as old
from model import VSLBiLSTM

SIZES = {"A0": 126, "A1": 128, "A2": 151, "A3": 179, "A4": 167}
FOLDS = ("S01", "S02", "S03", "S04", "S05", "FINAL")
OLD_FACTORY = old.v.k.new_model


def train_one(arm, fold):
    torch.set_num_threads(1)
    if arm == "A4":  # criteria_A4_2026_12_06.md: tensor riêng, cùng sampler/augment
        with np.load(HERE / "tensors_a4" / (fold + ".npz")) as data:
            x0, x3, y, valid = None, data["A4"].copy(), data["y"].copy(), data["valid"].copy()
    else:
        with np.load(HERE / "tensors" / (fold + ".npz")) as data:
            x0, x3, y, valid = (data[k].copy() for k in ("A0", "A3", "y", "valid"))
    if arm == "A0":
        x = x0
    else:
        x = x3[valid]
        y = y[valid]
        if arm == "A1":
            x = np.concatenate([x[:, :, :126], x[:, :, 148:150]], axis=2)
        else:
            x = x[:, :, :SIZES[arm]]
    assert x.shape == (len(y), 30, SIZES[arm]) and np.isfinite(x).all()
    dest = HERE / "checkpoints"
    dest.mkdir(exist_ok=True)
    name = f"{arm}__41__{fold}"
    checkpoint = dest / (name + ".pt")
    if checkpoint.exists():
        print(json.dumps({"name": name, "status": "EXISTS", "sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest()}), flush=True)
        return
    factory = OLD_FACTORY if arm == "A0" else lambda: VSLBiLSTM(input_size=SIZES[arm], num_classes=13)
    old.v.k.new_model = factory
    old.v.OUT = old.base.OUT = HERE
    old.base.CURRENT_JOB = (arm, 41, fold)
    try:
        state, accuracy = old.base.fit(x, y, 41, epochs=40)
    finally:
        old.v.k.new_model = OLD_FACTORY
    torch.save({"state_dict": state, "job": (arm, 41, fold), "train_accuracy": accuracy, "train_samples": len(x)}, checkpoint)
    result = {"name": name, "samples": len(y), "train_accuracy": accuracy,
              "guard_97_percent": bool(accuracy >= old.v.stable.MIN_TRAIN_ACC),
              "sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest()}
    if arm == "A0":
        previous = old.OUT / "checkpoints" / f"loose__41__{fold}.pt"
        ref = torch.load(previous, map_location="cpu", weights_only=True)["state_dict"]
        result["v11_state_exact"] = all(torch.equal(state[key], ref[key]) for key in state)
        result["v11_max_abs_delta"] = max(float(torch.max(torch.abs(state[key].float() - ref[key].float()))) for key in state)
    (HERE / "training_results").mkdir(exist_ok=True)
    (HERE / "training_results" / (name + ".json")).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    assert json.loads((HERE / "training_results" / (name + ".json")).read_text(encoding="utf-8")) == result
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("arm", choices=SIZES)
    parser.add_argument("fold", choices=FOLDS)
    args = parser.parse_args()
    train_one(args.arm, args.fold)
