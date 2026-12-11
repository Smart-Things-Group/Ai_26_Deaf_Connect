"""Vòng 6 (criteria.md mục 2): tạo tensor cho fold giấu từng người S01..S11 (và FINAL khi được duyệt).

Một tensor A6 (317 số) mỗi fold; nhánh 1 (A5) dùng đúng 197 số đầu (A6[:, :, :197] == features_a5), nên hai nhánh có
cùng mẫu, cùng augment, cùng nhãn. Sampler, augment, canonical, TRAIN_MIRROR, số bản sao giữ như
v12_pose_train_2026_12_05/build_tensors_a5.py. Chỉ đổi: dữ liệu (source_inventory.csv), 16 từ + UNKNOWN, 11 người.

python build_tensors.py check_meta S01   # meta/x kiểu v8 dựng lại từ nguồn cũ phải trùng dữ liệu A5
python build_tensors.py check_a5 S01     # code tensor chạy trên dữ liệu A5 phải trùng tensors_a5 từng bit
python build_tensors.py build S01 [S02 ...]
"""
import collections
import csv
import hashlib
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
V12 = HERE.parent / 'v12_pose_train_2026_12_05'
sys.path[:0] = [str(HERE), str(V12), str(ROOT / 'AI_edge/vsl')]
import k12_v11_demo as old  # noqa: E402
from pose_features import sample_pose, mirror_pose, geometry_pose, features_a5, IDS_A4, SWAP_A4  # noqa: E402
from features_a6 import features_a6, SIZE  # noqa: E402

v = old.v
BASE = ROOT / 'AI_edge/dataset/VSL_2011_12g_5p'
DATA = BASE / 'outputs/round6_2026_12_10'
OLD_HANDS = BASE / 'outputs/k12_candidate_2026_11_29/landmarks'
OLD_POSE = V12 / 'frames/original'
CLASSES = [f'K{i:02d}' for i in range(1, 18) if i != 8] + ['UNKNOWN']
LABEL = {c: i for i, c in enumerate(CLASSES)}
PEOPLE = tuple(f'S{i:02d}' for i in range(1, 12))
IDENTITY = {**{s: s for s in PEOPLE}, 'U-A': 'U-A', 'U-B': 'U-B', 'U-C': 'S04'}
VAL_UNKNOWN = {'S01': ('U-B',), 'S02': ('U-B',), 'S03': ('U-A',), 'S04': ('U-C',), 'S05': ('U-A',)}
ALL_GROUPS = PEOPLE + ('U-A', 'U-B', 'U-C')
FOLD_ID = {**{s: i for i, s in enumerate(PEOPLE)}, 'FINAL': len(PEOPLE)}
OUT = DATA / 'tensors'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fold_groups(held):
    val = (held,) + VAL_UNKNOWN.get(held, ())
    hidden = {IDENTITY[g] for g in val}
    train = tuple(g for g in ALL_GROUPS if IDENTITY[g] not in hidden)
    assert not {IDENTITY[g] for g in train} & hidden
    return train, val


@lru_cache(maxsize=256)
def dense(id):
    new = DATA / 'landmarks' / (id + '.npz')
    hp, pp = (new, DATA / 'pose' / (id + '.npz')) if new.exists() else (OLD_HANDS / (id + '.npz'), OLD_POSE / (id + '.npz'))
    with np.load(hp) as h, np.load(pp) as z:
        t = h['times'].copy()
        assert np.array_equal(t, z['t'])
        return t, h['points'].copy(), h['seen'].copy(), z['p'].copy(), tuple(int(n) for n in z['shape'])


def round6_rows():
    rows = []
    for r in csv.DictReader((DATA / 'source_inventory.csv').open(encoding='utf-8-sig')):
        if r['role'] == 'sign':
            rows.append(dict(id=r['id'], group=r['signer'], label=r['label'], start_s=float(r['start_s']),
                             end_s=float(r['end_s']), sha256=r['sha256']))
        elif r['role'] == 'unknown_video':
            rows.append(dict(id=r['id'], group=r['signer'], label='UNKNOWN', start_s=None, end_s=None, sha256=r['sha256']))
    return rows


def legacy_rows():
    """Nguồn của dữ liệu A5 (v8 source_manifest), chỉ dùng cho check_meta."""
    rows = []
    for r in csv.DictReader((old.OUT / 'source_manifest.csv').open(encoding='utf-8-sig')):
        s = r['label'] != 'UNKNOWN'
        rows.append(dict(id=r['id'], group=r['group'], label=r['label'], start_s=float(r['start_s']) if s else None,
                         end_s=float(r['end_s']) if s else None, sha256=r['sha256']))
    return rows


def make_meta(rows, train_groups, fold_id):
    """Như k12_v8_all_five.prepare, chỉ các loại dùng để train (sign, whole, train_window)."""
    durations = [r['end_s'] - r['start_s'] for r in rows if r['label'] != 'UNKNOWN' and r['group'] in train_groups]
    meta, xs = [], []

    def add(r, kind, a, b):
        t, p, s, _, _ = dense(r['id'])
        x, _ = v.k.sample(t, p, s, a, b)
        x, mirror = v.v5.canonical(x)
        assert x.shape == (30, 126) and np.isfinite(x).all()
        meta.append(dict(id=r['id'], group=r['group'], label=r['label'], kind=kind, start_s=float(a), end_s=float(b),
                         canonical_mirrored=bool(mirror), source_sha256=r['sha256']))
        xs.append(x)

    for n, r in enumerate(rows):
        t = dense(r['id'])[0]
        if r['label'] != 'UNKNOWN':
            add(r, 'sign', r['start_s'], r['end_s'])
        else:
            add(r, 'whole', float(t[0]), float(t[-1]))
            if r['group'] in train_groups:
                for a, b in v.v2.random_spans(t[0], t[-1], durations, np.random.default_rng([811, n, fold_id])):
                    add(r, 'train_window', float(a), float(b))
    return meta, np.stack(xs)


def mirrored(m):
    c = m['canonical_mirrored']
    return c if isinstance(c, bool) else c == 'True'


def build_arrays(meta, x, groups, fold_id, label, feature, size):
    """Thân của build_tensors_a5.build, tham số hoá nhãn, đặc trưng và fold_id."""
    outputs, records, labels = [], [], []

    def add(hand, m, target, flip, g=None, rng=None):
        t, _, _, p, shape = dense(m['id'])
        pose, seen, ok = sample_pose(t, p, target, IDS_A4)
        if flip:
            pose, seen = mirror_pose(pose, seen, SWAP_A4)
        if g is not None:
            pose = geometry_pose(pose, seen, g, rng, v.v4.ASPECT)
        value = feature(hand, pose, seen, shape, ok)
        outputs.append(np.zeros((30, size), np.float32) if value is None else value)
        labels.append(label[m['label']])
        records.append(dict(id=m['id'], group=m['group'], label=m['label'], start_s=float(target[0]), end_s=float(target[-1]),
                            has_shoulders=value is not None, source_sha256=m['source_sha256']))

    for i, m in enumerate(meta):
        if m['group'] not in groups or m['kind'] not in ('sign', 'whole', 'train_window'):
            continue
        t, p, s, _, _ = dense(m['id'])
        a, b = float(m['start_s']), float(m['end_s'])
        clock = v.times_for(t, a, b)
        base = x[i].copy()
        train_flip = m['kind'] == 'sign' and (m['group'], m['label']) in v.v6.TRAIN_MIRROR
        flip = mirrored(m) ^ train_flip
        if train_flip:
            base = v.v4.mirror(base)
        add(base, m, clock, flip)
        for copy in range(v.UNKNOWN_COPIES if m['label'] == 'UNKNOWN' else v.SIGN_COPIES):
            rng = np.random.default_rng([829, v.ARMS.index('phase_geometry'), i, copy, fold_id])
            factors = np.clip(v.v6.durations(base, 'phases', rng), .75, 1.3)
            c = np.r_[0, np.cumsum(factors)]
            pos = np.interp(np.arange(30), c / c[-1] * 29, np.arange(30))
            target = np.interp(pos, np.arange(30), clock)
            hand = v.sample_at(t, p, s, a, b, target)
            if flip:
                hand = v.v4.mirror(hand)
            hand, g = v.v4.geometry(hand, rng)
            if float(np.sqrt(((hand - base) ** 2).mean())) > v.k.MIN_RMS:
                add(hand, m, target, flip, g, rng)
    for i, m in enumerate(meta):
        if m['kind'] != 'sign' or m['group'] not in groups:
            continue
        t, p, s, _, _ = dense(m['id'])
        train_flip = (m['group'], m['label']) in v.v6.TRAIN_MIRROR
        for copy in range(4):
            rng = np.random.default_rng([1103, i, copy, fold_id])
            pads = (.15, .15) if copy == 0 else tuple(rng.uniform(0, .15, 2))
            a, b = old.loose_bounds(t, float(m['start_s']), float(m['end_s']), *pads)
            hand, mirror = v.v5.canonical(v.k.sample(t, p, s, a, b)[0])
            flip = bool(mirror) ^ train_flip
            if train_flip:
                hand = v.v4.mirror(hand)
            target = v.times_for(t, a, b)
            g = None
            if copy:
                factors = np.clip(v.v6.durations(hand, 'phases', rng), .75, 1.3)
                c = np.r_[0, np.cumsum(factors)]
                pos = np.interp(np.arange(30), c / c[-1] * 29, np.arange(30))
                target = np.interp(pos, np.arange(30), target)
                hand = v.sample_at(t, p, s, a, b, target)
                if flip:
                    hand = v.v4.mirror(hand)
                hand, g = v.v4.geometry(hand, rng)
            add(hand, m, target, flip, g, rng)
    X = np.stack(outputs)
    y = np.array(labels, dtype=np.int64)
    valid = np.array([r['has_shoulders'] for r in records])
    return X, y, valid, records


def check_meta(fold):
    meta_old, x_old = v.dataset(fold)
    keep = [i for i, m in enumerate(meta_old) if m['kind'] in ('sign', 'whole', 'train_window')]
    meta, x = make_meta(legacy_rows(), v.fold_groups(fold)[0], v.PEOPLE.index(fold))
    assert len(meta) == len(keep), (len(meta), len(keep))
    for m, i in zip(meta, keep):
        o = meta_old[i]
        assert (m['id'], m['kind'], m['label'], m['group']) == (o['id'], o['kind'], o['label'], o['group']), (m, o)
        assert (m['start_s'], m['end_s'], m['canonical_mirrored']) == (float(o['start_s']), float(o['end_s']), o['canonical_mirrored'] == 'True'), (m, o)
    assert np.array_equal(x, x_old[keep])
    print(json.dumps(dict(check='meta', fold=fold, rows=len(meta), equal=True)), flush=True)


def check_a5(fold):
    meta, x = v.dataset(fold)
    X, y, valid, _ = build_arrays(meta, x, v.fold_groups(fold)[0], v.PEOPLE.index(fold), v.k.LABEL, features_a5, 197)
    with np.load(V12 / 'tensors_a5' / (fold + '.npz')) as z:
        same = np.array_equal(X, z['A5']) and np.array_equal(y, z['y']) and np.array_equal(valid, z['valid'])
    print(json.dumps(dict(check='a5_tensor', fold=fold, samples=len(y), bit_exact=bool(same))), flush=True)
    assert same


def build(fold):
    lock = json.loads((HERE / 'criteria_lock.json').read_text(encoding='utf-8'))
    assert sha(HERE / 'criteria.md') == lock['criteria_sha256'] and sha(DATA / 'source_inventory.csv') == lock['inventory_sha256']
    rows = round6_rows()
    groups = ALL_GROUPS if fold == 'FINAL' else fold_groups(fold)[0]
    meta, x = make_meta(rows, groups, FOLD_ID[fold])
    X, y, valid, records = build_arrays(meta, x, groups, FOLD_ID[fold], LABEL, features_a6, SIZE)
    assert X.shape[1:] == (30, SIZE) and np.isfinite(X).all()
    assert {r['group'] for r in records} <= set(groups)
    if fold != 'FINAL':
        assert fold not in {r['group'] for r in records} and not set(groups) & set(fold_groups(fold)[1])
        assert not {IDENTITY[r['group']] for r in records} & {IDENTITY[g] for g in fold_groups(fold)[1]}
    for side in range(2):
        flag = X[:, :, 194 + side]
        assert (X[:, :, side * 97:(side + 1) * 97][flag == 0] == 0).all()
    present = {CLASSES[i] for i in y[valid]}
    assert present == set(CLASSES), sorted(set(CLASSES) - present)
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT / (fold + '.npz'), X=X, y=y, valid=valid)
    (OUT / (fold + '.json')).write_text(json.dumps(records, ensure_ascii=False), encoding='utf-8')
    report = dict(fold=fold, train_groups=list(groups), samples=len(y), valid=int(valid.sum()),
                  skipped_no_shoulders=int((~valid).sum()),
                  per_class={c: int(((y == i) & valid).sum()) for i, c in enumerate(CLASSES)},
                  source_videos=len({r['id'] for r in records}), sha256=sha(OUT / (fold + '.npz')))
    (OUT / (fold + '.report.json')).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return report


if __name__ == '__main__':
    cmd, folds = sys.argv[1], sys.argv[2:]
    for f in folds:
        {'check_meta': check_meta, 'check_a5': check_a5, 'build': build}[cmd](f)
