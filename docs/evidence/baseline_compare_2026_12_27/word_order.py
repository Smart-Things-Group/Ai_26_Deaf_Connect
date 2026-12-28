"""Trật tự ký hiệu NNKH so với trật tự từ tiếng Việt trong 130 câu mẫu của từ điển (jetson/server/language/vsl_sentences.json)."""
import json, re, unicodedata, itertools
from pathlib import Path
H = Path(__file__).resolve().parent
S = json.loads((H.parents[2] / 'server/language/vsl_sentences.json').read_text(encoding='utf-8'))['sentences']
n = lambda t: re.findall(r'[^\W_]+', unicodedata.normalize('NFC', t).lower())
def find(w, k, used):
    for i in range(len(w) - len(k) + 1):
        if w[i:i + len(k)] == k and not used & set(range(i, i + len(k))): return i
r = dict(sentences=len(S), order_differs=0, inverted_pairs=0, pairs=0, with_expression=0, matched_glosses=0, glosses=0)
for s in S:
    w = n(s['vi']); g = [x for x in map(n, s['nnkh'].split('|')) if x]; r['with_expression'] += ['biểu', 'cảm'] in g; g = [x for x in g if x != ['biểu', 'cảm']]
    used, pos = set(), []
    for x in g:
        r['glosses'] += 1; i = find(w, x, used)
        if i is not None: used |= set(range(i, i + len(x))); pos.append(i); r['matched_glosses'] += 1
    d = sum(a > b for a, b in itertools.combinations(pos, 2)); r['inverted_pairs'] += d; r['pairs'] += len(pos) * (len(pos) - 1) // 2; r['order_differs'] += d > 0
(H / 'word_order.json').write_text(json.dumps(r, indent=1), encoding='utf-8'); print(r)
