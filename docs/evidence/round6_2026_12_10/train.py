"""Vòng 6 (criteria.md mục 2): train một model fold, công thức A5 giữ nguyên, 17 lớp (16 từ + UNKNOWN).

python train.py ARM FOLD      ARM = A5 (197 số đầu) | A6 (317); FOLD = S01..S11 | FINAL
python train.py all [N]       22 model fold, N tiến trình song song (mặc định 8)
Ra: checkpoints/{ARM}__41__{FOLD}.pt, training_results/{ARM}__41__{FOLD}.json, calibration/, train_logs/.
"""
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE), str(ROOT / 'AI_edge/vsl'), str(ROOT / 'AI_edge')]
SIZES = {'A5': 197, 'A6': 317}
TENSORS = ROOT / 'AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10/tensors'
PEOPLE = tuple(f'S{i:02d}' for i in range(1, 12))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def train_one(arm, fold):
    import torch
    import k12_v11_demo as old
    from model import VSLBiLSTM
    from build_tensors import CLASSES, LABEL
    torch.set_num_threads(1)
    source = TENSORS / (fold + '.npz')
    with np.load(source) as d:
        valid = d['valid'].copy()
        x, y = d['X'][valid][:, :, :SIZES[arm]].astype(np.float32), d['y'][valid].copy()
    assert x.shape == (len(y), 30, SIZES[arm]) and np.isfinite(x).all()
    assert set(np.unique(y)) == set(range(len(CLASSES)))
    name = f'{arm}__41__{fold}'
    dest = HERE / 'checkpoints'
    dest.mkdir(exist_ok=True)
    checkpoint = dest / (name + '.pt')
    if checkpoint.exists():
        print(json.dumps({'name': name, 'status': 'EXISTS'}), flush=True)
        return
    k = old.v.k
    saved = (k.new_model, k.CLASSES, k.LABEL, old.v.v2.U)
    k.new_model = lambda: VSLBiLSTM(input_size=SIZES[arm], num_classes=len(CLASSES))
    k.CLASSES, k.LABEL, old.v.v2.U = list(CLASSES), dict(LABEL), LABEL['UNKNOWN']
    old.v.OUT = old.base.OUT = HERE
    old.base.CURRENT_JOB = (arm, 41, fold)
    try:
        state, accuracy = old.base.fit(x, y, 41, epochs=40)
    finally:
        k.new_model, k.CLASSES, k.LABEL, old.v.v2.U = saved
    torch.save({'state_dict': state, 'job': (arm, 41, fold), 'classes': list(CLASSES), 'input_size': SIZES[arm],
                'train_accuracy': accuracy, 'train_samples': len(x)}, checkpoint)
    result = {'name': name, 'samples': len(y), 'train_accuracy': accuracy,
              'guard_97_percent': bool(accuracy >= old.v.stable.MIN_TRAIN_ACC),
              'tensor_sha256': sha(source), 'sha256': sha(checkpoint)}
    (HERE / 'training_results').mkdir(exist_ok=True)
    (HERE / 'training_results' / (name + '.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result), flush=True)


def run(job):
    arm, fold = job
    (HERE / 'train_logs').mkdir(exist_ok=True)
    with (HERE / 'train_logs' / f'{arm}__{fold}.log').open('w', encoding='utf-8') as out:
        code = subprocess.run([sys.executable, str(Path(__file__)), arm, fold], stdout=out, stderr=subprocess.STDOUT).returncode
    print(json.dumps({'arm': arm, 'fold': fold, 'returncode': code}), flush=True)
    return code


if __name__ == '__main__':
    if sys.argv[1] == 'all':
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 8
        jobs = [(arm, fold) for fold in PEOPLE for arm in ('A5', 'A6')]
        with ThreadPoolExecutor(workers) as pool:
            codes = list(pool.map(run, jobs))
        print('DONE', codes, flush=True)
        sys.exit(max(codes))
    train_one(sys.argv[1], sys.argv[2])
