"""Vòng 6 (criteria.md mục 3, 5, 6): chọn ngưỡng lồng nhau, chấm, kiểm tra ĐẠT, chọn nhánh. Ghi result.json.

Cách giải mã giống v12_round2_2026_12_06/choose_config.py (nhãn mỗi bước từ RollingDecoder._label thật, chuỗi
trạng thái từ RollingDecoder.decode thật), chỉ khác: nhãn 16 từ + UNKNOWN, mỗi nhánh xét riêng (không gộp model),
11 người, điều kiện hợp lệ khi chọn = UNKNOWN <= 3,5% và nhầm <= 5% số clip ký hiệu của người dùng để chọn.

python score.py check    # bộ giải mã nhanh = RollingDecoder thật; A5 vòng 5 chấm lại = result.json vòng 5
python score.py run
"""
import collections
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2])]  # jetson/
import numpy as np  # noqa: E402
from server.recognition.rolling_decoder import LOCKED, DecoderConfig, RollingDecoder  # noqa: E402

ROUND5 = HERE.parent / 'v12_round5_2026_12_07'
V12 = HERE.parent / 'v12_pose_train_2026_12_05'
DATA = HERE.parents[3] / 'AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10'
LABELS6 = tuple(f'K{i:02d}' for i in range(1, 18) if i != 8) + ('UNKNOWN',)
LABELS5 = tuple(f'K{i:02d}' for i in range(1, 13)) + ('UNKNOWN',)
OLD_WORDS = ('K01', 'K02', 'K03', 'K04', 'K05', 'K06', 'K07', 'K09', 'K10', 'K11', 'K12')
NEW_WORDS = ('K13', 'K14', 'K15', 'K16', 'K17')
ARMS = ('A5', 'A6')
VIEWS = ('portrait_crop', 'rotated')
CONDS = [(v, r) for v in VIEWS for r in (15, 30)]
PEOPLE = tuple(f'S{i:02d}' for i in range(1, 12))
OLD_PEOPLE = PEOPLE[:5]
VARIANTS = ('zoom_080', 'zoom_120', 'shift_left', 'shift_right')
VALUES = (.4, .5, .6, .7, .8, .9, .97)
UNIFORM = (.6, .7, .8, .9, .97)
SELECT_UNK, SELECT_WRONG_RATE, PASSES = .035, .05, 3


class Decoding:
    def __init__(self, labels):
        self.labels = labels
        self.signs = labels[:-1]
        self.low = RollingDecoder(None, labels, config=DecoderConfig(threshold=0.0))
        self.high = RollingDecoder(None, labels, config=DecoderConfig(threshold=1.01))

    def steps_of(self, row, arm):
        out, k = [], 0
        probs = row['probs'][:, arm]
        for now, n in row['steps']:
            n = int(n)
            if now < 0:
                out.append(None)
                continue
            scores = [(float(row['lengths'][j]), probs[j], 1.0) for j in range(k, k + n)]
            k += n
            label, p = self.low._label(scores)
            out.append((now, label, p, self.high._label(scores)[0] is not None) if label else (now, None, 0.0, False))
        return out

    def shown_for(self, steps, thresholds):
        d = RollingDecoder(None, self.labels, config=LOCKED)
        shown = []
        for s in steps:
            if s is None:
                d.reset()
                continue
            now, label, p, compound = s
            if label and not compound and p < thresholds[label]:
                label = None
            sign = d.decode(label, now)
            if sign:
                shown.append(sign.label)
        return shown

    def real(self, row, arm, thresholds):
        config = DecoderConfig(class_thresholds=tuple(sorted(thresholds.items())))
        d, shown, k = RollingDecoder(None, self.labels, config=config), [], 0
        probs = row['probs'][:, arm]
        for now, n in row['steps']:
            n = int(n)
            if now < 0:
                d.reset()
                continue
            scores = [(float(row['lengths'][j]), probs[j], 1.0) for j in range(k, k + n)]
            k += n
            sign = d.decode(d._label(scores)[0], now)
            if sign:
                shown.append(sign.label)
        return shown


class Prepared:
    def __init__(self, row, dec, arms):
        self.fold, self.view, self.hz, self.expected, self.id = row['fold'], row['view'], row['hz'], row['expected'], row['id']
        self.dec = dec
        self.steps = {a: dec.steps_of(row, a) for a in arms}
        self.used = {a: sorted({x[1] for x in st if x and x[1] and not x[3]}) for a, st in self.steps.items()}
        self.cache = {}
        self.raw = row

    def shown(self, arm, thresholds):
        key = (arm,) + tuple(thresholds[l] for l in self.used[arm])
        if key not in self.cache:
            self.cache[key] = self.dec.shown_for(self.steps[arm], thresholds)
        return self.cache[key]


def load(pattern_dir, names, dec, arms):
    rows = []
    for variant, view, fold, path in names:
        with np.load(path) as z:
            meta = json.loads(str(z['meta']))
            for i, m in enumerate(meta):
                r = dict(m, view=view, fold=fold, variant=variant, steps=z[f'{i}_steps'], lengths=z[f'{i}_lengths'],
                         probs=z[f'{i}_probs'])
                rows.append(Prepared(r, dec, arms))
    return rows


def count(t, expected, shown):
    if expected == 'UNKNOWN':
        t['unk_n'] += 1
        t['unk'] += bool(shown)
    else:
        t['n'] += 1
        t['correct'] += shown == [expected]
        t['wrong'] += sum(x != expected for x in shown)
        t['correct_' + expected] += shown == [expected]
        for x in shown:
            if x != expected:
                t[f'pair_{expected}>{x}'] += 1


def tally(rows, shown_of):
    out = {c: collections.Counter() for c in CONDS}
    for r in rows:
        count(out[(r.view, r.hz)], r.expected, shown_of(r))
    return out


def rank(t, thresholds):
    if any(t[c]['unk'] > SELECT_UNK * t[c]['unk_n'] or t[c]['wrong'] > SELECT_WRONG_RATE * t[c]['n'] for c in CONDS):
        return None
    return (sum(t[c]['correct'] for c in CONDS), -sum(t[c]['unk'] for c in CONDS), -sum(t[c]['wrong'] for c in CONDS),
            -round(sum(abs(v - .7) for v in thresholds.values()), 6))


def search(rows, arm, signs):
    best, current = None, None
    for u in UNIFORM:
        th = {l: u for l in signs}
        r = rank(tally(rows, lambda x: x.shown(arm, th)), th)
        if r is not None and (best is None or r > best):
            best, current = r, th
    if current is None:
        current = {l: .7 for l in signs}
    for _ in range(PASSES):
        changed = False
        for label in signs:
            for value in VALUES:
                trial = dict(current, **{label: value})
                r = rank(tally(rows, lambda x: x.shown(arm, trial)), trial)
                if r is not None and (best is None or r > best):
                    best, current, changed = r, trial, True
        if not changed:
            break
    return best, current


BASE = None


def init():
    global BASE
    dec = Decoding(LABELS6)
    names = [('base', view, f, HERE / 'records' / f'base__{view}__{f}.npz') for view in VIEWS for f in PEOPLE]
    BASE = load(None, names, dec, (0, 1))


def choose_job(args):
    held, arm = args
    best, th = search([r for r in BASE if r.fold != held], arm, LABELS6[:-1])
    return held, arm, best, th


def inventory_ids():
    inv = list(csv.DictReader((DATA / 'source_inventory.csv').open(encoding='utf-8-sig')))
    return {r['id'] for r in inv if r['role'] == 'sign' and r['signer'] in OLD_PEOPLE}


def a5_reference():
    """A5: lồng nhau vòng 5 trên 259 clip cũ (+210 UNKNOWN, biến thể), bản chính thức 0,7 trên S06–S11."""
    dec = Decoding(LABELS5)
    chosen = json.loads((ROUND5 / 'result.json').read_text(encoding='utf-8'))['chosen']
    keep = inventory_ids()
    out = {}
    for variant in ('base',) + VARIANTS:
        names = [(variant, view, f, ROUND5 / 'records' / f'{variant}__{view}__{f}.npz') for view in VIEWS for f in OLD_PEOPLE]
        rows = [r for r in load(None, names, dec, (0,)) if r.expected == 'UNKNOWN' or r.id in keep]
        out[variant] = tally(rows, lambda r: r.shown(0, chosen[r.fold]['thresholds']))
    names = [('base', view, f, HERE / 'records' / f'a5ref__{view}__{f}.npz') for view in VIEWS for f in PEOPLE[5:]]
    th = {l: .7 for l in LABELS5[:-1]}
    rows = load(None, names, dec, (0,))
    out['new'] = tally([r for r in rows if r.expected in OLD_WORDS], lambda r: r.shown(0, th))
    out['new_words'] = tally([r for r in rows if r.expected in NEW_WORDS], lambda r: r.shown(0, th))
    return out


def v11_reference():
    keep = inventory_ids()
    out = {}
    for variant in ('base',) + VARIANTS:
        name = 'score_fixed_base.json' if variant == 'base' else f'score_a0_{variant}.json'
        data = json.loads((V12 / name).read_text(encoding='utf-8'))['per_video']
        t = {c: collections.Counter() for c in CONDS}
        for r in data:
            if r['arm'] == 'A0' and r['expected'] != 'UNKNOWN' and r['id'] in keep:
                count(t[(r['view'], r['hz'])], r['expected'], r['shown'])
        out[variant] = t
    return out


def check():
    init()
    dec = Decoding(LABELS6)
    th = {l: .7 for l in LABELS6[:-1]}
    sample = BASE[::7]
    same = sum(r.shown(a, th) == dec.real(r.raw, a, th) for r in sample for a in (0, 1))
    ref = a5_reference()
    r5 = json.loads((ROUND5 / 'result.json').read_text(encoding='utf-8'))['nested']['base']
    print(json.dumps(dict(fast_vs_real=f'{same}/{2 * len(sample)}',
                          a5_259={f'{v}|{h}': dict(correct=ref['base'][(v, h)]['correct'], unk=ref['base'][(v, h)]['unk'],
                                                   unk_n=ref['base'][(v, h)]['unk_n'], wrong=ref['base'][(v, h)]['wrong'],
                                                   round5_unk=r5[f'{v}|{h}']['nested']['unk']) for v, h in CONDS})))


def run():
    init()
    with ProcessPoolExecutor(8, initializer=init) as pool:
        found = {(h, a): (best, th) for h, a, best, th in pool.map(choose_job, [(h, a) for h in PEOPLE + ('ALL',) for a in (0, 1)])}
    a5 = a5_reference()
    v11 = v11_reference()
    dec = Decoding(LABELS6)
    variant_rows = {var: load(None, [(var, view, f, HERE / 'records' / f'{var}__{view}__{f}.npz') for view in VIEWS for f in OLD_PEOPLE], dec, (0, 1))
                    for var in VARIANTS}
    report = dict(chosen={}, arms={})
    for arm, name in enumerate(ARMS):
        chosen = {h: found[(h, arm)] for h in PEOPLE + ('ALL',)}
        report['chosen'][name] = {h: (None if c[0] is None else c[1]) for h, c in chosen.items()}

        def shown(r):
            c = chosen[r.fold]
            return r.shown(arm, c[1])  # không có cấu hình hợp lệ: vẫn dùng ngưỡng 0,7 (báo trong chosen = None)
        old = tally([r for r in BASE if r.fold in OLD_PEOPLE], shown)
        new_old = tally([r for r in BASE if r.fold not in OLD_PEOPLE and r.expected in OLD_WORDS], shown)
        new_new = tally([r for r in BASE if r.expected in NEW_WORDS], shown)
        var = {v: tally(variant_rows[v], shown) for v in VARIANTS}
        crit = {}
        for c in CONDS:
            key = f'{c[0]}|{c[1]}'
            o, nn, nw = old[c], new_old[c], new_new[c]
            per_new = {w: nw['correct_' + w] for w in NEW_WORDS}
            n_new = collections.Counter(r.expected for r in BASE if r.expected in NEW_WORDS and (r.view, r.hz) == c)
            crit[key] = {
                '1_old_correct_gt_v11': [o['correct'], v11['base'][c]['correct'], o['correct'] > v11['base'][c]['correct']],
                '2_unknown_le_10_of_210': [o['unk'], o['unk_n'], o['unk'] <= 10],
                '3_wrong_old_le_15_new_le_25': [o['wrong'], nn['wrong'] + nw['wrong'], o['wrong'] <= 15 and nn['wrong'] + nw['wrong'] <= 25],
                '4_variants_ge_v11': {v: [var[v][c]['correct'], v11[v][c]['correct'], var[v][c]['correct'] >= v11[v][c]['correct']] for v in VARIANTS},
                '5_460_correct_gt_a5': [o['correct'] + nn['correct'], a5['base'][c]['correct'] + a5['new'][c]['correct'],
                                         o['correct'] + nn['correct'] > a5['base'][c]['correct'] + a5['new'][c]['correct']],
                '6_k12_ge_a5': [o['correct_K12'] + nn['correct_K12'], a5['base'][c]['correct_K12'] + a5['new'][c]['correct_K12'],
                                o['correct_K12'] + nn['correct_K12'] >= a5['base'][c]['correct_K12'] + a5['new'][c]['correct_K12']],
                '7_new_words': [nw['correct'], nw['n'], per_new, dict(n_new),
                                nw['correct'] >= .8 * nw['n'] and all(per_new[w] >= .6 * n_new[w] for w in NEW_WORDS)],
            }
        ok = all(all((x[-1] if isinstance(x, list) else all(y[-1] for y in x.values())) for x in cc.values()) for cc in crit.values())
        report['arms'][name] = dict(pass_=ok, criteria=crit,
                                    old={f'{v}|{h}': dict(old[(v, h)]) for v, h in CONDS},
                                    new_old_words={f'{v}|{h}': dict(new_old[(v, h)]) for v, h in CONDS},
                                    new_words={f'{v}|{h}': dict(new_new[(v, h)]) for v, h in CONDS},
                                    variants={v: {f'{a}|{b}': dict(var[v][(a, b)]) for a, b in CONDS} for v in VARIANTS},
                                    no_valid_config=[h for h, c in chosen.items() if c[0] is None])
        allc = chosen['ALL'][1]
        sample = [r for r in BASE][::5]
        report['arms'][name]['all_real_label_check'] = f"{sum(r.shown(arm, allc) == dec.real(r.raw, arm, allc) for r in sample)}/{len(sample)}"
    report['a5_reference'] = {k: {f'{v}|{h}': dict(t[(v, h)]) for v, h in CONDS} for k, t in a5.items()}
    report['v11_reference_259'] = {k: {f'{v}|{h}': dict(t[(v, h)]) for v, h in CONDS} for k, t in v11.items()}
    # Chọn nhánh (mục 6)
    a, b = report['arms']['A5'], report['arms']['A6']

    def total(x, key):
        return sum(x[part][c].get(key, 0) for part in ('old', 'new_old_words', 'new_words') for c in x['old'])

    def pairs(x):
        p = collections.Counter()
        for part in ('old', 'new_old_words', 'new_words'):
            for c in x[part].values():
                p.update({k: v for k, v in c.items() if k.startswith('pair_')})
        return p
    pa, pb = pairs(a), pairs(b)
    k12 = lambda x: sum(x[p][c].get('correct_K12', 0) for p in ('old', 'new_old_words') for c in x['old'])  # noqa: E731
    neww = lambda x: sum(x['new_words'][c].get('correct', 0) for c in x['new_words'])  # noqa: E731
    gain = total(b, 'correct') - total(a, 'correct')
    worst_pair = max([pb[k] - pa.get(k, 0) for k in pb] + [0])
    a6_better = gain >= 31 and worst_pair <= 2 and k12(b) >= k12(a) and neww(b) >= neww(a)
    a6_wins = b['pass_'] and (a6_better or not a['pass_'])  # chỉ xét nhánh ĐẠT
    report['selection'] = dict(a5_pass=a['pass_'], a6_pass=b['pass_'], correct_total=dict(A5=total(a, 'correct'), A6=total(b, 'correct')),
                               gain_a6=gain, worst_pair_increase=worst_pair, k12=dict(A5=k12(a), A6=k12(b)),
                               new_words_correct=dict(A5=neww(a), A6=neww(b)),
                               chosen=('A6' if a6_wins else 'A5' if a['pass_'] else None))
    text = json.dumps(report, ensure_ascii=False, indent=1)
    (HERE / 'result.json').write_text(text, encoding='utf-8')
    print(json.dumps(report['selection'], ensure_ascii=False))
    for name in ARMS:
        print(name, json.dumps(report['arms'][name]['criteria'], ensure_ascii=False))


if __name__ == '__main__':
    {'check': check, 'run': run}[sys.argv[1]]()
