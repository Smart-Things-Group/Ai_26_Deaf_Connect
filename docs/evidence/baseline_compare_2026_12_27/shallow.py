"""Học và chấm DTW/Softmax/SVM/RF/MLP cho một fold và một đầu vào. Ra pred__{fold}__{inp}.npz (xác suất cửa sổ + vùng ký)."""
import sys, json, time
from common import *
import numpy as np, torch, numba as nb
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold
from scipy.optimize import minimize_scalar
from build_tensors import OUT as TENS
torch.set_num_threads(1)
SM = lambda z: np.exp(z - z.max(1, keepdims=True)) / np.exp(z - z.max(1, keepdims=True)).sum(1, keepdims=True)
@nb.njit(fastmath=True)
def dtw_scores(Q, T, ty):
    out = np.full((len(Q), 17), 1e9, np.float32); n = Q.shape[1]; w = 3
    for a in range(len(Q)):
        for b in range(len(T)):
            best = out[a, ty[b]]; D = np.full((n + 1, n + 1), np.inf, np.float32); D[0, 0] = 0
            for i in range(1, n + 1):
                m = np.inf
                for j in range(max(1, i - w), min(n, i + w) + 1):
                    s = np.float32(0)
                    for k in range(Q.shape[2]): z = Q[a, i-1, k] - T[b, j-1, k]; s += z * z
                    D[i, j] = np.sqrt(s) + min(D[i-1, j], D[i, j-1], D[i-1, j-1]); m = min(m, D[i, j])
                if m >= best: break
            else:
                if D[n, n] < best: out[a, ty[b]] = D[n, n]
    return -np.minimum(out, 1e4)
def rbf(A, B, g):
    K = (A * A).sum(1)[:, None] + (B * B).sum(1)[None] - 2 * A @ B.T; return np.exp(-g * np.maximum(K, 0))
def w_of(y):
    n = np.maximum(np.bincount(y, minlength=17), 1); w = len(y) / (17 * n); w[16] *= 12; return w
def full(z, classes):
    o = np.full((len(z), 17), z.min() - 5, np.float32); o[:, classes] = z; return o
def fit(kind, x, y, base):
    if kind == 'DTW':
        T, ty = x[base][:, ::2].copy(), y[base]; return lambda q: dtw_scores(q[:, ::2].copy(), T, ty)
    X = x.reshape(len(x), -1)
    if kind == 'RF':
        m = RandomForestClassifier(300, class_weight=dict(enumerate(w_of(y))), n_jobs=1, random_state=41).fit(X, y)
        return lambda q: full(np.log(m.predict_proba(q.reshape(len(q), -1)) + 1e-3), m.classes_)
    mu, sd = X.mean(0), X.std(0); keep = sd > 1e-4; mu, sd = mu[keep], sd[keep]
    Z = lambda q: ((q.reshape(len(q), -1)[:, keep] - mu) / sd).clip(-10, 10).astype(np.float32); Xn = Z(x)
    if kind == 'SVM':
        g = 1 / Xn.shape[1]; m = SVC(C=10, kernel='precomputed', class_weight=dict(enumerate(w_of(y))), cache_size=1000, decision_function_shape='ovr').fit(rbf(Xn, Xn, g), y)
        s = m.support_; Xs = Xn[s]
        def f(q):
            K = np.zeros((len(q), len(Xn)), np.float32); K[:, s] = rbf(Z(q), Xs, g); return full(m.decision_function(K), m.classes_)
        return f
    torch.manual_seed(41); d = Xn.shape[1]
    net = torch.nn.Linear(d, 17) if kind == 'Softmax' else torch.nn.Sequential(torch.nn.Linear(d, 256), torch.nn.ReLU(), torch.nn.Dropout(.4), torch.nn.Linear(256, 17))
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-2 if kind == 'Softmax' else 1e-4)
    L = torch.nn.CrossEntropyLoss(weight=torch.tensor(w_of(y), dtype=torch.float32)); xt, yt = torch.from_numpy(Xn), torch.from_numpy(y.astype(np.int64))
    for ep in range(40):
        for ix in torch.randperm(len(xt)).split(64): opt.zero_grad(); L(net(xt[ix]), yt[ix]).backward(); opt.step()
    net.eval()
    def f(q):
        with torch.no_grad(): return net(torch.from_numpy(Z(q))).numpy()
    return f
def main(fold, inp, kind):
    dest = WORK / f'pred__{kind}__{inp}__{fold}.npz'
    if dest.exists(): return
    t0 = time.time(); rec = json.loads((TENS / (fold + '.json')).read_text(encoding='utf-8'))
    with np.load(TENS / (fold + '.npz')) as d:
        ok = d['valid']; y = d['y'][ok].astype(np.int64); x = np.load(WORK / f'raw__{fold}.npy')[ok] if inp == 'RAW' else d['X'][ok]
    x = np.ascontiguousarray(x, np.float32); rec = [r for r, o in zip(rec, ok) if o]; g = np.array([r['group'] for r in rec])
    seen, base = set(), []                                   # bản gốc = mẫu đầu tiên của mỗi (id, vùng)
    for i, r in enumerate(rec):
        key = r['id'] if r['label'] != 'UNKNOWN' else (r['id'], r['start_s'], r['end_s'])
        if key not in seen: seen.add(key); base.append(i)
    b = np.zeros(len(y), bool); b[base] = True
    z, yy = [], []
    for tr, te in list(GroupKFold(3).split(x, y, g))[:1]:
        te = te[b[te]]; f = fit(kind, x[tr], y[tr], b[tr]); z.append(f(x[te])); yy.append(y[te])
    z, yy = np.concatenate(z), np.concatenate(yy)
    nll = lambda lt: -np.log(SM(z * np.exp(lt))[np.arange(len(yy)), yy] + 1e-12).mean()
    scale = float(np.exp(minimize_scalar(nll, bounds=(-6, 4), method='bounded').x))
    f = fit(kind, x, y, b); cut = slice(0, 126) if inp == 'RAW' else slice(126, 443)
    te = np.load(WORK / 'test.npz'); m = te['who'] == fold; out = dict(seg=SM(f(te['X'][m][:, :, cut]) * scale), scale=scale)
    for p in range(4):
        q = np.load(WORK / f'win__{fold}__{p}.npz')['X'][:, :, cut].astype(np.float32); out[f'win{p}'] = np.concatenate([SM(f(c) * scale) for c in np.array_split(q, max(1, len(q) // 2000))]).astype(np.float32)
    tmp = dest.with_suffix('.tmp.npz'); np.savez(tmp, **out); tmp.replace(dest)
    print(kind, inp, fold, 'seg_n', len(out['seg']), 'sec', round(time.time() - t0), flush=True)
if __name__ == '__main__': main(*sys.argv[1:])
