"""Chấm lại A6 trên bản ghi vòng 6 với ngưỡng chủ dự án chọn 11-12-2026: K04 = 0,8, 15 từ còn lại = 0,7.

So với ngưỡng riêng đang dùng (result.json chosen.A6.ALL). Không train lại, không đổi bản ghi.
Mỗi bản ghi đến từ model fold KHÔNG thấy người đó (bỏ một người), nên đây vẫn là kết quả trên người chưa thấy.
Ngưỡng cố định cho mọi fold (không chọn lồng nhau), nên kiểm tra theo đúng 7 tiêu chí như score.py nhưng ngưỡng giữ nguyên.

python replay_owner_thresholds.py  ->  replay_owner_thresholds.json
"""
import collections
import json

import score as s

OWNER = {label: (.8 if label == 'K04' else .7) for label in s.LABELS6[:-1]}


def evaluate(th, rows, variant_rows, a5, v11):
    old = s.tally([r for r in rows if r.fold in s.OLD_PEOPLE], lambda r: r.shown(1, th))
    new_old = s.tally([r for r in rows if r.fold not in s.OLD_PEOPLE and r.expected in s.OLD_WORDS], lambda r: r.shown(1, th))
    new_new = s.tally([r for r in rows if r.expected in s.NEW_WORDS], lambda r: r.shown(1, th))
    var = {v: s.tally(variant_rows[v], lambda r: r.shown(1, th)) for v in s.VARIANTS}
    out = {}
    for c in s.CONDS:
        o, nn, nw = old[c], new_old[c], new_new[c]
        n_new = collections.Counter(r.expected for r in rows if r.expected in s.NEW_WORDS and (r.view, r.hz) == c)
        per_new = {w: [nw['correct_' + w], n_new[w]] for w in s.NEW_WORDS}
        crit = {
            '1_old_correct_gt_v11': [o['correct'], v11['base'][c]['correct'], o['correct'] > v11['base'][c]['correct']],
            '2_unknown_le_10_of_210': [o['unk'], o['unk_n'], o['unk'] <= 10],
            '3_wrong_old_le_15_new_le_25': [o['wrong'], nn['wrong'] + nw['wrong'], o['wrong'] <= 15 and nn['wrong'] + nw['wrong'] <= 25],
            '4_variants_ge_v11': all(var[v][c]['correct'] >= v11[v][c]['correct'] for v in s.VARIANTS),
            '5_460_correct_gt_a5': [o['correct'] + nn['correct'], a5['base'][c]['correct'] + a5['new'][c]['correct'],
                                     o['correct'] + nn['correct'] > a5['base'][c]['correct'] + a5['new'][c]['correct']],
            '6_k12_ge_a5': [o['correct_K12'] + nn['correct_K12'], a5['base'][c]['correct_K12'] + a5['new'][c]['correct_K12'],
                            o['correct_K12'] + nn['correct_K12'] >= a5['base'][c]['correct_K12'] + a5['new'][c]['correct_K12']],
            '7_new_words': [nw['correct'], nw['n'], per_new,
                            nw['correct'] >= .8 * nw['n'] and all(a >= .6 * b for a, b in per_new.values())],
        }
        crit['pass'] = all(x if isinstance(x, bool) else x[-1] for x in crit.values())
        per_word = {l: [o['correct_' + l] + nn['correct_' + l] + nw['correct_' + l]] for l in s.LABELS6[:-1]}
        out[f'{c[0]}|{c[1]}'] = dict(criteria=crit, old_259=o['correct'], new_signers_old_words_201=nn['correct'],
                                     new_words_297=nw['correct'], unknown_210=o['unk'],
                                     wrong=o['wrong'] + nn['wrong'] + nw['wrong'], per_word_correct=per_word)
    pairs = collections.Counter()
    for part in (old, new_old, new_new):
        for c in part.values():
            pairs.update({k: v for k, v in c.items() if k.startswith('pair_')})
    return dict(conditions=out, all_pass=all(v['criteria']['pass'] for v in out.values()), top_pairs=pairs.most_common(6))


def main():
    s.init()
    current = json.loads((s.HERE / 'result.json').read_text(encoding='utf-8'))['chosen']['A6']['ALL']
    a5, v11 = s.a5_reference(), s.v11_reference()
    dec = s.Decoding(s.LABELS6)
    variant_rows = {v: s.load(None, [(v, view, f, s.HERE / 'records' / f'{v}__{view}__{f}.npz')
                                     for view in s.VIEWS for f in s.OLD_PEOPLE], dec, (0, 1)) for v in s.VARIANTS}
    report = dict(owner_thresholds=OWNER, current_thresholds=current,
                  owner=evaluate(OWNER, s.BASE, variant_rows, a5, v11),
                  current=evaluate(current, s.BASE, variant_rows, a5, v11))
    sample = s.BASE[::5]
    report['fast_vs_real_owner'] = f"{sum(r.shown(1, OWNER) == dec.real(r.raw, 1, OWNER) for r in sample)}/{len(sample)}"
    (s.HERE / 'replay_owner_thresholds.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    for name in ('current', 'owner'):
        print(name, 'all_pass', report[name]['all_pass'], report[name]['top_pairs'])
        for c, v in report[name]['conditions'].items():
            print(' ', c, {k: v[k] for k in ('old_259', 'new_signers_old_words_201', 'new_words_297', 'unknown_210', 'wrong')},
                  'pass', v['criteria']['pass'], [k for k, x in v['criteria'].items() if k != 'pass' and not (x if isinstance(x, bool) else x[-1])])
    print('fast_vs_real_owner', report['fast_vs_real_owner'])


if __name__ == '__main__':
    main()
