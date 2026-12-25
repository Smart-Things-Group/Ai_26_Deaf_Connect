"""Model Demo 5 từ, lần 2 (criteria.md mục 2, 4): chọn ngưỡng lồng nhau, chấm, kiểm tra ĐẠT. Ghi result.json.

K12 là lớp ẩn: bộ giải mã (có luật ghép K12) chạy với 7 lớp, rồi K12 bị bỏ khỏi chuỗi từ hiện ra trước khi đếm.

Bộ giải mã giống vòng 6 (score.py: nhãn mỗi bước từ RollingDecoder._label thật, chuỗi trạng thái từ RollingDecoder.decode
thật). Khác: 6 lớp; clip 11 từ ngoài phạm vi được chấm riêng (hiện ra bất kỳ từ Demo nào là sai).

python score.py check    # bộ giải mã nhanh = RollingDecoder thật
python score.py run
"""
import collections
import importlib.util
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUND6 = HERE.parent / 'round6_2026_12_10'
spec = importlib.util.spec_from_file_location('round6_score', ROUND6 / 'score.py')
r6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r6)
sys.path.insert(0, str(HERE))
from train import CLASSES, HIDDEN, PEOPLE, SIGNS, WORDS  # noqa: E402

np = r6.np
VIEWS, CONDS, VALUES, UNIFORM, PASSES = r6.VIEWS, r6.CONDS, r6.VALUES, r6.UNIFORM, r6.PASSES
SELECT_UNK, SELECT_WRONG_RATE = .035, .05
OLD_PEOPLE = PEOPLE[:5]


def count(t, expected, shown):
    if expected == 'UNKNOWN':
        t['unk_n'] += 1
        t['unk'] += bool(shown)
    elif expected in WORDS:
        t['n'] += 1
        t['correct'] += shown == [expected]
        t['correct_' + expected] += shown == [expected]
        t['n_' + expected] += 1
        bad = sum(x != expected for x in shown)
        t['wrong'] += bad
        t['demo_confusion'] += bad
        for x in shown:
            if x != expected:
                t[f'pair_{expected}>{x}'] += 1
    else:
        t['oos_n'] += 1
        t['oos'] += bool(shown)
        t['wrong'] += len(shown)
        for x in shown:
            t[f'oos_{expected}>{x}'] += 1


def tally(rows, shown_of):
    out = {c: collections.Counter() for c in CONDS}
    for r in rows:
        count(out[(r.view, r.hz)], r.expected, [x for x in shown_of(r) if x not in HIDDEN])
    return out


def rank(t, thresholds):
    if any(t[c]['unk'] > SELECT_UNK * t[c]['unk_n'] or t[c]['wrong'] > SELECT_WRONG_RATE * (t[c]['n'] + t[c]['oos_n'])
           for c in CONDS):
        return None
    return (sum(t[c]['correct'] for c in CONDS), -sum(t[c]['unk'] for c in CONDS), -sum(t[c]['wrong'] for c in CONDS),
            -round(sum(abs(v - .7) for v in thresholds.values()), 6))


def search(rows):
    best, current = None, None
    for u in UNIFORM:
        th = {l: u for l in SIGNS}
        r = rank(tally(rows, lambda x: x.shown(0, th)), th)
        if r is not None and (best is None or r > best):
            best, current = r, th
    if current is None:
        current = {l: .7 for l in SIGNS}
    for _ in range(PASSES):
        changed = False
        for label in SIGNS:
            for value in VALUES:
                trial = dict(current, **{label: value})
                r = rank(tally(rows, lambda x: x.shown(0, trial)), trial)
                if r is not None and (best is None or r > best):
                    best, current, changed = r, trial, True
        if not changed:
            break
    return best, current


BASE = None


def init():
    global BASE
    dec = r6.Decoding(CLASSES)
    names = [('base', view, f, HERE / 'records' / f'base__{view}__{f}.npz') for view in VIEWS for f in PEOPLE]
    BASE = r6.load(None, names, dec, (0,))


def choose_job(held):
    best, th = search([r for r in BASE if r.fold != held])
    return held, best, th


def check():
    init()
    dec = r6.Decoding(CLASSES)
    th = {l: .7 for l in SIGNS}
    sample = BASE[::7]
    same = sum(r.shown(0, th) == dec.real(r.raw, 0, th) for r in sample)
    print(json.dumps(dict(fast_vs_real=f'{same}/{len(sample)}', rows=len(BASE))))


def run():
    init()
    with ProcessPoolExecutor(8, initializer=init) as pool:
        found = {h: (best, th) for h, best, th in pool.map(choose_job, PEOPLE + ('ALL',))}

    def shown(r):
        return r.shown(0, found[r.fold][1])
    t = tally(BASE, shown)
    crit = {}
    for c in CONDS:
        x = t[c]
        per = {w: [x['correct_' + w], x['n_' + w]] for w in WORDS}
        crit[f'{c[0]}|{c[1]}'] = {
            '1_demo_correct_ge_176_of_185': [x['correct'], x['n'], x['correct'] >= 176 and x['n'] == 185],
            '2_each_word_ge_80pct': [per, all(a >= .8 * b for a, b in per.values())],
            '3_unknown_le_10_of_210': [x['unk'], x['unk_n'], x['unk'] <= 10 and x['unk_n'] == 210],
            '4_out_of_scope_le_28_of_572': [x['oos'], x['oos_n'], x['oos'] <= 28 and x['oos_n'] == 572],
            '5_demo_confusion_le_9': [x['demo_confusion'], x['demo_confusion'] <= 9],
        }
    ok = all(v[-1] for cc in crit.values() for v in cc.values())
    allc = found['ALL'][1]
    sample = BASE[::5]
    dec = r6.Decoding(CLASSES)
    report = dict(pass_=ok, criteria=crit, chosen={h: (None if b is None else th) for h, (b, th) in found.items()},
                  no_valid_config=[h for h, (b, _) in found.items() if b is None],
                  tally={f'{v}|{h}': dict(t[(v, h)]) for v, h in CONDS},
                  all_real_label_check=f"{sum(r.shown(0, allc) == dec.real(r.raw, 0, allc) for r in sample)}/{len(sample)}")
    (HERE / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(dict(pass_=ok, chosen_all=allc, no_valid_config=report['no_valid_config']), ensure_ascii=False))
    for k, v in crit.items():
        print(k, json.dumps(v, ensure_ascii=False))


if __name__ == '__main__':
    {'check': check, 'run': run}[sys.argv[1]]()
