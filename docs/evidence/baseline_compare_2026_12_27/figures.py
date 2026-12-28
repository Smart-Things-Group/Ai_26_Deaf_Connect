"""Dữ liệu hình cho thuat-toan-va-toi-uu.html: t-SNE + silhouette (RAW, A6), quỹ đạo hậu nghiệm một clip thật, ma trận nhầm lẫn."""
import json
from common import *
import numpy as np
import score as S
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE
from sklearn.metrics import silhouette_score
from sklearn.neighbors import NearestNeighbors
t = np.load(WORK / 'test.npz'); y, who = t['y'], t['who']; out = {}
for name, cut in (('RAW', slice(0, 126)), ('A6', slice(126, 443))):
    X = t['X'][:, :, cut].reshape(len(y), -1); sd = X.std(0); X = ((X - X.mean(0))[:, sd > 1e-4] / sd[sd > 1e-4]).clip(-10, 10)
    P = PCA(50, random_state=41).fit_transform(X); hit = 0
    for p in PEOPLE:
        a = who != p; i = NearestNeighbors(n_neighbors=1).fit(P[a]).kneighbors(P[~a])[1][:, 0]; hit += int((y[a][i] == y[~a]).sum())
    out[name] = dict(xy=np.round(TSNE(2, perplexity=30, init='pca', random_state=41).fit_transform(P), 2).tolist(), silhouette_word=float(silhouette_score(P, y)), silhouette_signer=float(silhouette_score(P, who)), nn1_other_signer=hit)
    print(name, {k: v for k, v in out[name].items() if k != 'xy'})
out['y'] = y.tolist()
D = [json.loads((WORK / f'quick__{f}.json').read_text()) for f in PEOPLE]; C = np.zeros((16, 17), int)
for d in D:
    for a, b in zip(d['y'], d['pred']['BiLSTM|A6']): C[a, b] += 1
out['confusion'] = C.tolist()
# clip minh hoạ: clip ĐÚNG đầu tiên của K09 trong fold S06 (15 ảnh/s, khung dọc), model không học S06; ngưỡng server
dec = S.Decoding(S.LABELS6); th = {k: .8 if k == 'K04' else .7 for k in S.LABELS6[:-1]}
with np.load(R6 / 'records/base__portrait_crop__S06.npz') as z:
    for i, m in enumerate(json.loads(str(z['meta']))):
        r = dict(m, steps=z[f'{i}_steps'], lengths=z[f'{i}_lengths'], probs=z[f'{i}_probs'])
        if m['hz'] == 15 and m['expected'] == 'K09' and dec.real(r, 1, th) == ['K09']: break
    else: raise SystemExit('không có')
k = 0; rows = []; d = S.RollingDecoder(None, S.LABELS6, config=S.DecoderConfig(class_thresholds=tuple(sorted(th.items())))); t0 = r['steps'][r['steps'][:, 0] >= 0][0, 0]; shown = None
for now, n in r['steps']:
    n = int(n)
    if now < 0: d.reset(); continue
    w = [(round(float(r['lengths'][j]), 1), [round(float(v), 4) for v in r['probs'][j, 1]]) for j in range(k, k + n)]
    s = d.decode(d._label([(a, r['probs'][j, 1], 1.) for (a, _), j in zip(w, range(k, k + n))])[0], now); k += n
    if s: shown = round(now - t0, 2)
    rows.append(dict(t=round(now - t0, 2), w=w))
out['trace'] = dict(id=m['id'], shown=shown, rows=rows); print(m['id'], shown, len(rows), [(q['t'], len(q['w']), round(np.mean([v[7] for _, v in q['w']]), 2) if q['w'] else None) for q in rows])
(HERE / 'figures.json').write_text(json.dumps(out), encoding='utf-8')
