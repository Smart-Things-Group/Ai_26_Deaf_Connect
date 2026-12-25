"""Model Demo 5 từ, lần 2 (criteria.md mục 0-1): tensor A6 vòng 6, nhãn đổi thành 5 từ + K12 ẩn + UNKNOWN.

python train.py check            # kiểm tra đổi nhãn trên mọi fold (criteria mục 5)
python train.py FOLD             # FOLD = S01..S11 | FINAL
python train.py all [N]          # 11 fold, N tiến trình song song (mặc định 8)
Ra: checkpoints/D5H__41__{FOLD}.pt, training_results/, calibration/, train_logs/.
"""
import copy
import hashlib
import json
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROUND6 = HERE.parent / 'round6_2026_12_10'
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / 'AI_edge/vsl'), str(ROOT / 'AI_edge')]
TENSORS = ROOT / 'AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10/tensors'
PEOPLE = tuple(f'S{i:02d}' for i in range(1, 12))
LABELS16 = tuple(f'K{i:02d}' for i in range(1, 18) if i != 8) + ('UNKNOWN',)
WORDS = ('K01', 'K03', 'K07', 'K10', 'K15')
HIDDEN = ('K12',)  # lớp ẩn: model học, bộ giải mã dùng luật ghép, không bao giờ hiện ra
SIGNS = WORDS + HIDDEN
CLASSES = SIGNS + ('UNKNOWN',)
UNKNOWN_MULTIPLIER = len(WORDS)  # như lần 1
SIZE = 317
MAP = np.array([CLASSES.index(l) if l in SIGNS else CLASSES.index('UNKNOWN') for l in LABELS16], np.int64)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_lock():
    lock = json.loads((HERE / 'criteria_lock.json').read_text(encoding='utf-8'))
    assert sha(HERE / 'criteria.md') == lock['criteria_sha256'], 'criteria.md đã bị sửa sau khi khóa'


def load(fold):
    with np.load(TENSORS / (fold + '.npz')) as d:
        valid = d['valid'].copy()
        x, y16 = d['X'][valid].astype(np.float32), d['y'][valid].copy()
    assert x.shape == (len(y16), 30, SIZE) and np.isfinite(x).all()
    return x, MAP[y16], y16


def check():
    out = {}
    for fold in PEOPLE + ('FINAL',):
        with np.load(TENSORS / (fold + '.npz')) as d:
            y16 = d['y'][d['valid']]
        y = MAP[y16]
        n16 = np.bincount(y16, minlength=len(LABELS16))
        n = np.bincount(y, minlength=len(CLASSES))
        for i, c in enumerate(CLASSES):
            want = sum(n16[j] for j, l in enumerate(LABELS16) if (l == c if c in SIGNS else l not in SIGNS))
            assert n[i] == want, (fold, c, n[i], want)
        out[fold] = dict(zip(CLASSES, map(int, n)))
    print(json.dumps(out))


def fit(X, y, seed, epochs=40):
    """k12_v9_group_balanced.fit, chỉ đổi hệ số UNKNOWN 12 -> UNKNOWN_MULTIPLIER (criteria mục 1)."""
    import torch
    import k12_v11_demo as old
    b = old.base
    v, diagnostic = b.v, b.diagnostic
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    m = v.k.new_model(); n = np.bincount(y, minlength=len(v.k.CLASSES))
    weights = len(y) / (len(v.k.CLASSES) * n); weights[v.v2.U] *= UNKNOWN_MULTIPLIER
    loss = torch.nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32))
    opt = torch.optim.AdamW(m.parameters(), lr=.001, weight_decay=.0001)
    xt, yt = torch.from_numpy(X), torch.from_numpy(y.astype(np.int64))
    for ep in range(epochs):
        for group in opt.param_groups:
            group['lr'] = v.stable.learning_rate(ep, epochs)
        m.train()
        for ix in torch.randperm(len(xt)).split(v.k.BATCH):
            if len(ix) < 2:
                continue
            opt.zero_grad(set_to_none=True); loss(m(xt[ix]), yt[ix]).backward(); opt.step()
    m.eval(); raw = copy.deepcopy(m.state_dict())
    before, per_before = diagnostic.accuracy(raw, X, y)
    calibrated = diagnostic.recalibrate(raw, X); after, per_after = diagnostic.accuracy(calibrated, X, y)
    name = '__'.join(map(str, b.CURRENT_JOB))
    (HERE / 'calibration').mkdir(exist_ok=True)
    (HERE / 'calibration' / (name + '.json')).write_text(json.dumps(dict(
        job=b.CURRENT_JOB, seed=seed, train_samples=len(X), raw_train_accuracy=before, calibrated_train_accuracy=after,
        guard_threshold=v.stable.MIN_TRAIN_ACC, guard_passed=after >= v.stable.MIN_TRAIN_ACC,
        per_class_before=per_before, per_class_after=per_after, unknown_multiplier=UNKNOWN_MULTIPLIER,
        class_weights=[float(w) for w in weights]), indent=1, default=str), encoding='utf-8')
    return calibrated, after, weights


def train_one(fold):
    import torch
    import k12_v11_demo as old
    from model import VSLBiLSTM
    check_lock()
    torch.set_num_threads(1)
    x, y, _ = load(fold)
    assert set(np.unique(y)) == set(range(len(CLASSES)))
    name = f'D5H__41__{fold}'
    dest = HERE / 'checkpoints'
    dest.mkdir(exist_ok=True)
    checkpoint = dest / (name + '.pt')
    if checkpoint.exists():
        print(json.dumps({'name': name, 'status': 'EXISTS'}), flush=True)
        return
    k = old.v.k
    saved = (k.new_model, k.CLASSES, k.LABEL, old.v.v2.U)
    k.new_model = lambda: VSLBiLSTM(input_size=SIZE, num_classes=len(CLASSES))
    k.CLASSES, k.LABEL, old.v.v2.U = list(CLASSES), {c: i for i, c in enumerate(CLASSES)}, CLASSES.index('UNKNOWN')
    old.base.CURRENT_JOB = ('D5H', 41, fold)
    try:
        state, accuracy, weights = fit(x, y, 41, epochs=40)
    finally:
        k.new_model, k.CLASSES, k.LABEL, old.v.v2.U = saved
    guard = bool(accuracy >= old.v.stable.MIN_TRAIN_ACC)
    torch.save({'state_dict': state, 'job': ('D5H', 41, fold), 'classes': list(CLASSES), 'input_size': SIZE,
                'train_accuracy': accuracy, 'train_samples': len(x), 'guard_97_percent': guard}, checkpoint)
    result = {'name': name, 'samples': len(y), 'per_class': dict(zip(CLASSES, map(int, np.bincount(y, minlength=len(CLASSES))))),
              'train_accuracy': accuracy, 'guard_97_percent': guard, 'class_weights': [float(w) for w in weights],
              'tensor_sha256': sha(TENSORS / (fold + '.npz')), 'sha256': sha(checkpoint)}
    (HERE / 'training_results').mkdir(exist_ok=True)
    (HERE / 'training_results' / (name + '.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result), flush=True)


def run(fold):
    (HERE / 'train_logs').mkdir(exist_ok=True)
    with (HERE / 'train_logs' / f'D5H__{fold}.log').open('w', encoding='utf-8') as out:
        code = subprocess.run([sys.executable, str(Path(__file__)), fold], stdout=out, stderr=subprocess.STDOUT).returncode
    print(json.dumps({'fold': fold, 'returncode': code}), flush=True)
    return code


if __name__ == '__main__':
    if sys.argv[1] == 'check':
        check()
    elif sys.argv[1] == 'all':
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 8
        with ThreadPoolExecutor(workers) as pool:
            codes = list(pool.map(run, PEOPLE))
        print('DONE', codes, flush=True)
        sys.exit(max(codes))
    else:
        train_one(sys.argv[1])
