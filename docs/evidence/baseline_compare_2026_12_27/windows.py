"""Ghi đặc trưng từng cửa sổ (RAW + A6) của đường server, khung dọc cắt 15 ảnh/s. python windows.py S01 k n"""
import inspect, sys
from common import *
import numpy as np, torch
import record as R
torch.set_num_threads(1)
exec(compile(inspect.getsource(R.run_rows).replace('for hz in (15, 30)', 'for hz in (15,)'), 'rr', 'exec'), R.__dict__)
def main(fold, part, parts):
    dest = WORK / f'win__{fold}__{part}.npz'
    if dest.exists(): return
    rows = R.rows_for(fold, 'base'); keep = []; orig = R.features_a6
    def spy(b, xy, seen, sh, ok):
        f = orig(b, xy, seen, sh, ok)
        if f is not None: keep.append(np.concatenate([b, f], 1).astype(np.float16))
        return f
    R.features_a6 = spy
    class Zero:
        def __call__(self, x): return torch.zeros(1, 17)
    # rng của run_rows theo chỉ số k: giữ nguyên chỉ số gốc bằng cách chạy từng hàng qua enumerate gốc
    src = inspect.getsource(sys.modules['record']).split('def run_rows')[1].split('\ndef save')[0]
    src = ('def run_rows' + src).replace('for hz in (15, 30)', 'for hz in (15,)').replace(
        'for k, m in enumerate(rows):', 'for k, m in enumerate(rows):\n        if k % PARTS != PART: continue')
    R.PARTS, R.PART = parts, part
    exec(compile(src, 'rr', 'exec'), R.__dict__)
    out = R.run_rows(rows, 'base', 0, [(317, Zero())], R.LABELS6)
    n = [len(o['probs']) for o in out]
    assert sum(n) == len(keep)
    tmp = dest.with_suffix('.tmp.npz')
    np.savez(tmp, X=np.stack(keep), n=np.array(n), ids=np.array([o['id'] for o in out]))
    tmp.replace(dest); print(fold, part, len(out), sum(n), flush=True)
main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
