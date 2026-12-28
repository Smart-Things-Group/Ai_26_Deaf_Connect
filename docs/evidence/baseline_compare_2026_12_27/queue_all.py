"""Hàng đợi 4 tiến trình, ưu tiên thấp. Chạy lại được: việc xong thì bỏ qua."""
import subprocess, sys, os, time
from concurrent.futures import ThreadPoolExecutor
from common import *
env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', PYTHONUTF8='1')
def run(cmd):
    t = time.time(); r = subprocess.run([sys.executable, *cmd], cwd=HERE, env=env, capture_output=True, text=True, encoding='utf-8', creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    print(('OK  ' if r.returncode == 0 else 'FAIL'), ' '.join(cmd), round(time.time() - t), 's', '' if r.returncode == 0 else r.stderr[-600:], flush=True); return r.returncode
stages = [[['raw_tensors.py', f] for f in PEOPLE] + [['windows.py', f, str(p), '4'] for f in PEOPLE for p in range(4)],
          [['shallow.py', f, i, k] for k in ('DTW', 'Softmax', 'SVM', 'RF', 'MLP') for i in ('RAW', 'A6') for f in PEOPLE],
          [['deep.py', 'LSTM', 'A6', f] for f in PEOPLE] + [['deep.py', 'BiLSTM', 'RAW', f] for f in PEOPLE]]
with ThreadPoolExecutor(4) as pool:
    for s in stages:
        if max(pool.map(run, s)): sys.exit('STOP: có việc lỗi')
print('ALL DONE')
