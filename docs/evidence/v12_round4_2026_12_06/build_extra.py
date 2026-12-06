"""Mẫu train thêm dạng cửa sổ server (criteria.md mục 1). Chỉ video ký của người train trong fold.

python build_extra.py [S01 S02 ...]   ->  extra/{fold}.npz (A3 179, A4 167, y, valid, cov), extra/{fold}.json
Lấy mẫu tay/Pose, canonical(), TRAIN_MIRROR, đặc trưng giống hệt build_tensors.py / build_tensors_a4.py (vòng loose).
"""
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
ROOT = HERE.parents[3]
sys.path[:0] = [str(V12), str(ROOT / "AI_edge/vsl")]
import k12_v11_demo as old
from pose_features import IDS_A4, SWAP_A4, features, features_a4, mirror_pose, sample_pose

v = old.v
LENGTHS = (.4, .6, .8, 1.1, 1.5, 2.)
STEP = .15
NEG_COV, POS_COV, POS_PURITY = .5, .8, .5
MAX_NEG, MAX_POS = 6, 3
FOLDS = ("S01", "S02", "S03", "S04", "S05", "FINAL")


def dense(id):
    t, p, s = v.dense(id)
    with np.load(V12 / "frames/original" / (id + ".npz")) as z:
        assert np.array_equal(t, z["t"])
        return t, p, s, z["p"].copy(), tuple(z["shape"])


def windows(t, a, b):
    """(start, end, cov, nhãn 'neg'|'pos') theo criteria mục 1."""
    out = []
    now = float(t[0]) + LENGTHS[0]
    while now <= float(t[-1]) + 1e-9:
        for L in LENGTHS:
            w0 = now - L
            if w0 < float(t[0]) - 1e-9:
                continue
            inter = max(0., min(now, b) - max(w0, a))
            cov = inter / (b - a)
            if cov < NEG_COV:
                out.append((w0, now, cov, "neg"))
            elif cov >= POS_COV and inter / L >= POS_PURITY:
                out.append((w0, now, cov, "pos"))
        now += STEP
    return out


def build(fold):
    meta, _ = v.dataset(fold)
    groups = v.ALL_GROUPS if fold == "FINAL" else v.fold_groups(fold)[0]
    if fold != "FINAL":
        assert not set(groups) & set(v.fold_groups(fold)[1])
    A3, A4, ys, records = [], [], [], []
    for i, m in enumerate(meta):
        if m["kind"] != "sign" or m["group"] not in groups:
            continue
        t, p, s, pose, shape = dense(m["id"])
        a, b = float(m["start_s"]), float(m["end_s"])
        train_flip = (m["group"], m["label"]) in v.v6.TRAIN_MIRROR
        found = []
        for w0, w1, cov, kind in windows(t, a, b):
            if kind == "neg" and m["label"] == "K12":
                continue
            if np.count_nonzero((t >= w0 - 1e-4) & (t <= w1 + 1e-4)) < 2:
                continue
            raw = v.k.sample(t, p, s, w0, w1)[0]
            if not np.count_nonzero(raw):
                continue
            found.append((w0, w1, cov, kind, raw))
        rng = np.random.default_rng([2207, i, FOLDS.index(fold)])
        chosen = []
        for kind, limit in (("neg", MAX_NEG), ("pos", MAX_POS)):
            pool = [f for f in found if f[3] == kind]
            for j in sorted(rng.choice(len(pool), min(limit, len(pool)), replace=False)) if pool else []:
                chosen.append(pool[j])
        for w0, w1, cov, kind, raw in chosen:
            hand, mirrored = v.v5.canonical(raw)
            flip = bool(mirrored) ^ train_flip
            if train_flip:
                hand = v.v4.mirror(hand)
            target = v.times_for(t, w0, w1)
            xy, seen, ok = sample_pose(t, pose, target)
            if flip:
                xy, seen = mirror_pose(xy, seen)
            f3 = features(hand, xy, seen, shape, "A3", ok)
            xy4, seen4, ok4 = sample_pose(t, pose, target, IDS_A4)
            if flip:
                xy4, seen4 = mirror_pose(xy4, seen4, SWAP_A4)
            f4 = features_a4(hand, xy4, seen4, shape, ok4)
            valid = f3 is not None and f4 is not None
            A3.append(f3 if valid else np.zeros((30, 179), np.float32))
            A4.append(f4 if valid else np.zeros((30, 167), np.float32))
            label = "UNKNOWN" if kind == "neg" else m["label"]
            ys.append(v.k.LABEL[label])
            records.append(dict(id=m["id"], group=m["group"], sign=m["label"], label=label, start_s=round(w0, 4),
                                end_s=round(w1, 4), cov=round(cov, 4), valid=valid))
    A3, A4, y = np.stack(A3), np.stack(A4), np.array(ys, np.int64)
    valid = np.array([r["valid"] for r in records])
    assert np.isfinite(A3).all() and np.isfinite(A4).all()
    assert {r["group"] for r in records} <= set(groups)
    dest = HERE / "extra"
    dest.mkdir(exist_ok=True)
    np.savez_compressed(dest / (fold + ".npz"), A3=A3, A4=A4, y=y, valid=valid)
    (dest / (fold + ".json")).write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    labels = [r["label"] for r in records]
    return dict(fold=fold, samples=len(y), unknown=labels.count("UNKNOWN"), sign=len(y) - labels.count("UNKNOWN"),
                invalid=int((~valid).sum()), groups=sorted({r["group"] for r in records}),
                sha256=hashlib.sha256((dest / (fold + ".npz")).read_bytes()).hexdigest())


if __name__ == "__main__":
    folds = sys.argv[1:] or list(FOLDS[:5])
    with ProcessPoolExecutor(len(folds)) as pool:
        reports = list(pool.map(build, folds))
    for r in reports:
        print(json.dumps(r), flush=True)
    (HERE / "extra_report.json").write_text(json.dumps(reports, indent=2, ensure_ascii=False), encoding="utf-8")
