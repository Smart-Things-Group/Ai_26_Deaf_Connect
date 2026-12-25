"""Kiểm định chéo lồng nhau theo người ký, phát lại ở 10 và 12 khung/giây (khớp tốc độ Jetson đo 23-12).

Giữ nguyên: checkpoint outer vòng 6 (A5, A6), ngưỡng lồng nhau đã chọn ở paper_nested_2026_12_12/thresholds,
bộ ghi RollingRecognizer và bộ chấm score.py. Chỉ đổi tốc độ lấy mẫu khung hình khi phát lại.
Nghiên cứu offline trên dữ liệu đã xem trước; không đổi server, model hay gate.

python run_fps.py record [--jobs 8]   ghi records/base__{view}__{fold}__{hz}.npz
python run_fps.py score               ra result.json (kèm kiểm tra: chấm lại bản ghi 15/30 cũ phải ra 2.836 A6)
"""
import argparse
import collections
import inspect
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'round6_2026_12_10'
NESTED = HERE.parent / 'paper_nested_2026_12_12'
sys.path.insert(0, str(PRIOR))
import record as recorder  # noqa: E402
import score as scorer  # noqa: E402

HZS = (10, 12)
PEOPLE = tuple(f'S{i:02d}' for i in range(1, 12))
VIEWS = recorder.VIEWS


def run_rows_at(rows, view, models, hzs):
    src = inspect.getsource(recorder.run_rows)
    assert src.count('for hz in (15, 30):') == 1
    src = src.replace('def run_rows(', 'def _run_rows(').replace('for hz in (15, 30):', 'for hz in HZS_:')
    ns = dict(vars(recorder)); ns['HZS_'] = hzs
    exec(src, ns)
    return ns['_run_rows'](rows, 'base', view, models, recorder.LABELS6)


def job(args):
    view, fold = args
    import torch
    torch.set_num_threads(1)
    models = [(197, recorder.load_model(PRIOR / 'checkpoints' / f'A5__41__{fold}.pt', 197, 17)),
              (317, recorder.load_model(PRIOR / 'checkpoints' / f'A6__41__{fold}.pt', 317, 17))]
    out = run_rows_at(recorder.rows_for(fold, 'base'), view, models, HZS)
    import numpy as np
    dest = HERE / 'records'; dest.mkdir(exist_ok=True)
    name = f'base__{VIEWS[view]}__{fold}'
    meta = [{k: v for k, v in r.items() if k not in ('steps', 'lengths', 'probs', 'hands')} for r in out]
    arrays = {f'{i}_{k}': r[k] for i, r in enumerate(out) for k in ('steps', 'lengths', 'probs', 'hands')}
    tmp = dest / (name + '.tmp.npz')
    np.savez_compressed(tmp, meta=json.dumps(meta, ensure_ascii=False), **arrays)
    tmp.replace(dest / (name + '.npz'))
    return name, len(out)


def score(rec_dir, hzs):
    scorer.CONDS = [(v, r) for v in VIEWS for r in hzs]
    dec = scorer.Decoding(scorer.LABELS6)
    out = {}
    for arm, index in (('A5', 0), ('A6', 1)):
        per = {}
        for fold in PEOPLE:
            th = json.loads((NESTED / 'thresholds' / f'{arm}__{fold}.json').read_text(encoding='utf-8'))['thresholds']
            names = [('base', view, fold, rec_dir / f'base__{view}__{fold}.npz') for view in VIEWS]
            rows = [r for r in scorer.load(None, names, dec, (0, 1)) if r.hz in hzs]
            table = scorer.tally(rows, lambda r: r.shown(index, th))
            per[fold] = {f'{v}|{h}': dict(t) for (v, h), t in table.items()}
        tot = collections.Counter()
        by_hz = {h: collections.Counter() for h in hzs}
        for fold, conds in per.items():
            for key, t in conds.items():
                tot.update({k: v for k, v in t.items() if k in ('n', 'correct', 'wrong', 'unk_n', 'unk')})
                by_hz[int(key.split('|')[1])].update({k: v for k, v in t.items() if k in ('n', 'correct', 'unk_n', 'unk')})
        out[arm] = dict(total=dict(tot), by_hz={h: dict(c) for h, c in by_hz.items()}, per_signer=per)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('command', choices=['record', 'score'])
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--folds')
    a = ap.parse_args()
    if a.command == 'record':
        folds = a.folds.split(',') if a.folds else PEOPLE
        tasks = [(v, f) for f in folds for v in (0, 1)]
        with ProcessPoolExecutor(a.jobs) as ex:
            for name, n in ex.map(job, tasks):
                print(json.dumps(dict(file=name, videos=n)), flush=True)
    else:
        check = score(PRIOR / 'records', (15, 30))
        a6 = check['A6']['total']
        assert a6['correct'] == 2836 and a6['n'] == 3028 and a6['unk'] == 29, a6
        res = score(HERE / 'records', HZS)
        res['check_15_30'] = {arm: check[arm]['total'] for arm in check}
        (HERE / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
        for arm in ('A5', 'A6'):
            t = res[arm]['total']
            print(arm, f"{t['correct']}/{t['n']} = {100*t['correct']/t['n']:.2f}%  unk {t['unk']}/{t['unk_n']}",
                  {h: f"{c['correct']}/{c['n']} unk {c['unk']}/{c['unk_n']}" for h, c in res[arm]['by_hz'].items()})
