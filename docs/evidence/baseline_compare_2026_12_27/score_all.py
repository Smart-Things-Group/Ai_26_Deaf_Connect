"""Chấm mọi phương pháp theo protocol.md. Ra result.json. python score_all.py"""
import json, collections
from concurrent.futures import ProcessPoolExecutor
from common import *
import numpy as np
import score as S, record as R
from sklearn.metrics import f1_score
L = S.LABELS6; S.VALUES = (.1, .2, .3) + S.VALUES; S.UNIFORM = (.1, .2, .3, .4, .5) + S.UNIFORM
S.CONDS = [('portrait_crop', 15)]; COND = S.CONDS[0]
METHODS = [('DTW', 'RAW'), ('DTW', 'A6'), ('Softmax', 'RAW'), ('Softmax', 'A6'), ('SVM', 'RAW'), ('SVM', 'A6'), ('RF', 'RAW'), ('RF', 'A6'),
           ('MLP', 'RAW'), ('MLP', 'A6'), ('LSTM', 'A6'), ('BiLSTM', 'RAW'), ('BiLSTM', 'A5'), ('BiLSTM', 'A6')]
CUT = {'RAW': slice(0, 126), 'A5': slice(126, 323), 'A6': slice(126, 443)}
def deep_fn(kind, inp, fold):
    import torch, deep
    torch.set_num_threads(1)
    if inp == 'RAW' or kind == 'LSTM':
        m = deep.make(kind, inp); m.load_state_dict(torch.load(WORK / f'deep__{kind}__{inp}__{fold}.pt', weights_only=True)['state'])
        m.eval()
    else: m = R.load_model(R6 / 'checkpoints' / f'{inp}__41__{fold}.pt', {'A5': 197, 'A6': 317}[inp], 17)
    def f(x):
        with torch.no_grad(): return np.concatenate([torch.softmax(m(torch.from_numpy(np.ascontiguousarray(c, np.float32))), 1).numpy() for c in np.array_split(x, max(1, len(x) // 1024))])
    return f
def probs(kind, inp, fold):
    """(vùng ký, [4 phần cửa sổ])"""
    if kind in ('LSTM', 'BiLSTM'):
        f = deep_fn(kind, inp, fold); t = np.load(WORK / 'test.npz'); m = t['who'] == fold
        return f(t['X'][m][:, :, CUT[inp]]), [f(np.load(WORK / f'win__{fold}__{p}.npz')['X'][:, :, CUT[inp]]) for p in range(4)]
    z = np.load(WORK / f'pred__{kind}__{inp}__{fold}.npz'); return z['seg'], [z[f'win{p}'] for p in range(4)]
def select(rows, arm):
    cap = 1
    while True:
        S.SELECT_UNK, S.SELECT_WRONG_RATE = .035 * cap, .05 * cap
        best, th = S.search(rows, arm, L[:-1])
        if best is not None: return cap, th
        cap *= 2
def job(method):
    kind, inp = method; t = np.load(WORK / 'test.npz'); dec = S.Decoding(L); rows, pred, parity = [], np.zeros(len(t['y']), int), 0.
    for fold in PEOPLE:
        seg, wins = probs(kind, inp, fold); pred[t['who'] == fold] = seg.argmax(1)
        with np.load(R6 / 'records' / f'base__portrait_crop__{fold}.npz') as z:   # mốc bước và độ dài cửa sổ đã ghi ở vòng 6
            meta = [(i, m) for i, m in enumerate(json.loads(str(z['meta']))) if m['hz'] == 15]
            for p in range(4):
                w = np.load(WORK / f'win__{fold}__{p}.npz'); mine = meta[p::4]; a = 0
                assert [m['id'] for _, m in mine] == list(w['ids'])
                for (i, m), n in zip(mine, w['n']):
                    q = wins[p][a:a + n]; a += n; assert len(z[f'{i}_lengths']) == n, (fold, m['id'])
                    if kind == 'BiLSTM' and inp in ('A5', 'A6'): parity = max(parity, float(np.abs(q - z[f'{i}_probs'][:, ('A5', 'A6').index(inp)]).max(initial=0)))
                    rows.append(S.Prepared(dict(m, view='portrait_crop', fold=fold, steps=z[f'{i}_steps'], lengths=z[f'{i}_lengths'], probs=q[:, None]), dec, (0,)))
    total, ok, caps, chosen = collections.Counter(), {}, {}, {}
    for fold in PEOPLE:
        caps[fold], th = select([r for r in rows if r.fold != fold], 0); chosen[fold] = th
        for r in rows:
            if r.fold == fold:
                s = r.shown(0, th); S.count(total, r.expected, s)
                if r.expected != 'UNKNOWN': ok[r.id] = int(s == [r.expected])
    y = t['y']; out = dict(kind=kind, input=inp, seg_correct=int((pred == y).sum()), n=len(y), macro_f1=float(f1_score(y, pred, labels=list(range(16)), average='macro')),
        stream=dict(total), caps=caps, chosen=chosen, parity_vs_round6=parity if kind == 'BiLSTM' and inp != 'RAW' else None,
        seg_ok={i: int(a == b) for i, a, b in zip(t['ids'].tolist(), pred, y)}, stream_ok=ok, confusion=[[int(((y == a) & (pred == b)).sum()) for b in range(17)] for a in range(16)],
        seg_by_signer={p: [int((pred == y)[t['who'] == p].sum()), int((t['who'] == p).sum())] for p in PEOPLE})
    (WORK / f'score__{kind}__{inp}.json').write_text(json.dumps(out)); return out
if __name__ == '__main__':
    with ProcessPoolExecutor(4) as pool: res = list(pool.map(job, METHODS))
    ids = sorted(res[-1]['seg_ok']); who = np.array([i[:3] for i in ids]); ref = res[-1]; rng = np.random.default_rng(20261227)
    t = np.load(WORK / 'test.npz'); w = dict(zip(t['ids'].tolist(), t['who'].tolist())); who = np.array([w[i] for i in ids]); draw = rng.integers(0, 11, (10000, 11)); size = np.array([(who == p).sum() for p in PEOPLE])
    for r in res:
        for key in ('seg_ok', 'stream_ok'):
            d = np.array([ref[key][i] - r[key][i] for i in ids]); by = np.array([d[who == p].sum() for p in PEOPLE]); b = by[draw].sum(1) / size[draw].sum(1) * 100
            r[key.replace('ok', 'gain_a6')] = [float(d.mean() * 100), *map(float, np.percentile(b, [2.5, 97.5]))]
    (HERE / 'result.json').write_text(json.dumps(dict(protocol_sha256=(HERE / 'protocol.sha256').read_text().split()[0], condition='portrait_crop|15', methods=res), indent=1), encoding='utf-8')
    for r in res:
        s = r['stream']; print(f"{r['kind']:8}{r['input']:4} seg {r['seg_correct']}/757 {r['seg_correct']/7.57:.2f}% F1 {r['macro_f1']:.3f} | stream {s['correct']}/{s['n']} {s['correct']/s['n']*100:.2f}% wrong {s['wrong']} unk {s['unk']}/{s['unk_n']} cap {max(r['caps'].values())} | gain seg {[round(x,1) for x in r['seg_gain_a6']]} stream {[round(x,1) for x in r['stream_gain_a6']]} parity {r['parity_vs_round6']}")
