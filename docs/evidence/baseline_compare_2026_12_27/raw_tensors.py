"""Tensor RAW 126 cùng mẫu với tensor vòng 6, và vùng ký rời (không augment, không lật theo nhãn). python raw_tensors.py S01.. | TEST"""
import sys
from common import *
import numpy as np
import build_tensors as B
v = B.v
def fold(f):
    dest = WORK / f'raw__{f}.npy'
    if dest.exists(): return
    rows = B.round6_rows(); g = B.fold_groups(f)[0]
    meta, x = B.make_meta(rows, g, B.FOLD_ID[f])
    X, y, valid, rec = B.build_arrays(meta, x, g, B.FOLD_ID[f], B.LABEL, lambda h, p, s, sh, ok: h.astype(np.float32), 126)
    with np.load(B.OUT / (f + '.npz')) as d:
        assert np.array_equal(y, d['y']); 
    np.save(dest, X); print(f, X.shape, flush=True)
def test():
    out, ids, lab, who = [], [], [], []
    for r in B.round6_rows():
        if r['label'] == 'UNKNOWN': continue
        t, p, s, pose, shape = B.dense(r['id'])
        x, mir = v.v5.canonical(v.k.sample(t, p, s, r['start_s'], r['end_s'])[0])
        xy, seen, ok = B.sample_pose(t, pose, v.times_for(t, r['start_s'], r['end_s']), B.IDS_A4)
        if mir: xy, seen = B.mirror_pose(xy, seen, B.SWAP_A4)
        f = B.features_a6(x, xy, seen, shape, ok); assert f is not None
        out.append(np.concatenate([x, f], 1)); ids.append(r['id']); lab.append(B.LABEL[r['label']]); who.append(r['group'])
    np.savez(WORK / 'test.npz', X=np.stack(out).astype(np.float32), ids=np.array(ids), y=np.array(lab), who=np.array(who)); print('TEST', len(out))
for a in sys.argv[1:]: test() if a == 'TEST' else fold(a)
