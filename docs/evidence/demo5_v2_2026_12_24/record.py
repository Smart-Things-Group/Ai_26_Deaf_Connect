"""Model Demo 5 từ (criteria.md mục 3): ghi điểm cửa sổ qua RollingRecognizer thật, dùng lại run_rows của vòng 6.

Mỗi fold: mọi clip ký hiệu của người bị giấu (5 từ Demo và 11 từ ngoài phạm vi, giữ nhãn gốc để chấm) và video cử động
thường của nhóm giấu (fold S01-S05), chấm bằng model D5 của fold đó.

python record.py [--jobs 8]
Ra: records/base__{view}__{fold}.npz
"""
import argparse
import importlib.util
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUND6 = HERE.parent / 'round6_2026_12_10'
spec = importlib.util.spec_from_file_location('round6_record', ROUND6 / 'record.py')
r6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r6)
np, torch = r6.np, r6.torch
sys.path.insert(0, str(HERE))  # train.py của Demo, không phải của vòng 6

from train import CLASSES, PEOPLE, SIZE  # noqa: E402

VIEWS = r6.VIEWS


def save(name, out):
    dest = HERE / 'records'
    dest.mkdir(exist_ok=True)
    meta_rows = [{k: v for k, v in r.items() if k not in ('steps', 'lengths', 'probs', 'hands')} for r in out]
    arrays = {f'{i}_{key}': r[key] for i, r in enumerate(out) for key in ('steps', 'lengths', 'probs', 'hands')}
    tmp = dest / (name + '.tmp.npz')
    np.savez_compressed(tmp, meta=json.dumps(meta_rows, ensure_ascii=False), **arrays)
    tmp.replace(dest / (name + '.npz'))


def job(args):
    view, fold = args
    torch.set_num_threads(1)
    models = [(SIZE, r6.load_model(HERE / 'checkpoints' / f'D5H__41__{fold}.pt', SIZE, len(CLASSES)))]
    out = r6.run_rows(r6.rows_for(fold, 'base'), 'base', view, models, CLASSES)
    name = f'base__{VIEWS[view]}__{fold}'
    save(name, out)
    return name, len(out)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--folds')
    args = ap.parse_args()
    jobs = [(view, f) for f in PEOPLE for view in (0, 1)]
    if args.folds:
        jobs = [j for j in jobs if j[1] in args.folds.split(',')]
    jobs = [j for j in jobs if not (HERE / 'records' / f'base__{VIEWS[j[0]]}__{j[1]}.npz').exists()]
    jobs.sort(key=lambda j: j[1] in PEOPLE[5:])
    with ProcessPoolExecutor(args.jobs) as pool:
        for name, n in pool.map(job, jobs):
            print(json.dumps({'file': name, 'videos': n}), flush=True)
