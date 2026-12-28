"""Phép đo 1 rút gọn. python quick.py FOLD ; python quick.py sum"""
import sys, json, time
from common import *
import numpy as np, torch
import shallow as H
from build_tensors import OUT as TENS
CUT = {'RAW': slice(0, 126), 'A5': slice(126, 323), 'A6': slice(126, 443)}
def net(kind, x, y):
    X = x.reshape(len(x), -1); mu, sd = X.mean(0), X.std(0); k = sd > 1e-4; Z = lambda q: ((q.reshape(len(q), -1)[:, k] - mu[k]) / sd[k]).clip(-10, 10).astype(np.float32)
    torch.manual_seed(41); a = torch.from_numpy(Z(x)); b = torch.from_numpy(y); d = a.shape[1]; T = torch.nn
    m = T.Linear(d, 17) if kind == 'Softmax' else T.Sequential(T.Linear(d, 256), T.ReLU(), T.Dropout(.4), T.Linear(256, 17))
    o = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-2 if kind == 'Softmax' else 1e-4); L = T.CrossEntropyLoss(weight=torch.tensor(H.w_of(y), dtype=torch.float32))
    for e in range(20):
        for i in torch.randperm(len(a)).split(128): o.zero_grad(); L(m(a[i]), b[i]).backward(); o.step()
    m.eval(); return lambda q: m(torch.from_numpy(Z(q))).detach().numpy()
def fold(f):
    import record as R
    from sklearn.ensemble import RandomForestClassifier
    t = np.load(WORK / 'test.npz'); M = t['who'] == f; Q = t['X'][M]; out = {}
    rec = json.loads((TENS / (f + '.json')).read_text(encoding='utf-8'))
    with np.load(TENS / (f + '.npz')) as d: ok = d['valid']; y = d['y'][ok].astype(np.int64); XA = d['X'][ok]
    rec = [r for r, o in zip(rec, ok) if o]; assert f not in {r['group'] for r in rec}
    seen, b = set(), np.zeros(len(y), bool)
    for i, r in enumerate(rec):
        k = r['id'] if r['label'] != 'UNKNOWN' else (r['id'], r['start_s'], r['end_s'])
        if k not in seen: seen.add(k); b[i] = True
    for inp in ('RAW', 'A6'):
        x = np.ascontiguousarray(np.load(WORK / f'raw__{f}.npy')[ok] if inp == 'RAW' else XA, np.float32); q = np.ascontiguousarray(Q[:, :, CUT[inp]], np.float32)
        for kind in ('DTW', 'Softmax', 'MLP', 'RF'):
            if kind == 'DTW': p = H.dtw_scores(q[:, ::2].copy(), x[b][:, ::2].copy(), y[b]).argmax(1)
            elif kind == 'RF': p = RandomForestClassifier(100, class_weight=dict(enumerate(H.w_of(y))), random_state=41, n_jobs=1).fit(x.reshape(len(x), -1), y).predict(q.reshape(len(q), -1))
            else: p = net(kind, x, y)(q).argmax(1)
            out[f'{kind}|{inp}'] = p.tolist()
    for a, n in (('A5', 197), ('A6', 317)):
        m = R.load_model(R6 / 'checkpoints' / f'{a}__41__{f}.pt', n, 17); out[f'BiLSTM|{a}'] = m(torch.from_numpy(np.ascontiguousarray(Q[:, :, CUT[a]]))).argmax(1).tolist()
    y0 = t['y'][M].tolist(); (WORK / f'quick__{f}.json').write_text(json.dumps(dict(y=y0, pred=out))); print(f, {k: sum(a == b for a, b in zip(v, y0)) for k, v in out.items()}, len(y0), flush=True)
def total():
    from sklearn.metrics import f1_score
    D = {f: json.loads((WORK / f'quick__{f}.json').read_text()) for f in PEOPLE}; Y = np.concatenate([D[f]['y'] for f in PEOPLE]); who = np.concatenate([[f] * len(D[f]['y']) for f in PEOPLE]); res = {}
    dr = np.random.default_rng(20261227).integers(0, 11, (10000, 11)); n = np.array([(who == f).sum() for f in PEOPLE]); P = {k: np.concatenate([D[f]['pred'][k] for f in PEOPLE]) for k in D['S01']['pred']}
    for k, p in P.items():
        by = lambda v: np.array([v[who == f].sum() for f in PEOPLE]); g = by((P['BiLSTM|A6'] == Y).astype(int) - (p == Y)); bs = g[dr].sum(1) / n[dr].sum(1) * 100
        res[k] = dict(correct=int((p == Y).sum()), n=len(Y), acc=float((p == Y).mean() * 100), macro_f1=float(f1_score(Y, p, labels=list(range(16)), average='macro')), a6_minus_this_ci95=[float(v) for v in np.percentile(bs, [2.5, 97.5])], by_signer=dict(zip(PEOPLE, map(int, by(p == Y)))), worst_signer=float((by(p == Y) / n).min() * 100))
        print(k, {a: b for a, b in res[k].items() if a != 'by_signer'})
    (HERE / 'result.json').write_text(json.dumps(dict(protocol_sha256=(HERE / 'protocol.sha256').read_text().split()[0], measure='vung ky roi, giau tung nguoi, 757 clip', methods=res), indent=1), encoding='utf-8')
torch.set_num_threads(1); total() if sys.argv[1] == 'sum' else fold(sys.argv[1])
