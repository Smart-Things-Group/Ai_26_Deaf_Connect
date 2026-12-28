"""Độ tự nhiên của câu: câu ghép thô (nối từ) so với câu của tầng ghép câu, chấm bằng 2 mô hình ngôn ngữ tiếng Việt công khai.

Chốt trước khi chấm: mọi chuỗi hợp lệ của mẫu đã duyệt gồm Tôi + 1–2 triệu chứng khác nhau + 0–1 nhu cầu, và Tôi + 1 nhu cầu.
  A nối thô   : "Tôi đau bụng khó thở cấp cứu."      (cùng viết hoa đầu câu và dấu chấm như B, để không chấm dấu câu)
  B pipeline  : "Tôi bị đau bụng và khó thở, cần được cấp cứu."  (server.language.templates.render)
  C đối chứng : các từ của B xáo ngẫu nhiên (kiểm tra thước đo có phân biệt được câu sai trật tự không)
Chỉ số: perplexity mỗi âm tiết = exp(tổng −log p / số âm tiết) (thấp hơn = giống tiếng Việt tự nhiên hơn), và tỷ lệ câu B thấp hơn A.
Giới hạn: là thước đo tự động, KHÔNG thay người nghe chấm; mô hình học từ báo chí; câu mẫu do dự án soạn.
"""
import itertools, json, math, random, re, sys, statistics as st
from collections import namedtuple
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from server.language import templates as T
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
W = namedtuple('W', 'label text')
MODELS = {'NlpHUST/gpt2-vietnamese': '65818d14816b42be09e2201933bf07106d9a2647', 'imthanhlv/gpt2news': '142f41d2b8c3b9fdfaf3f57eefa0035862edd5c7'}
seqs = [p + n for k in (1, 2) for p in itertools.permutations(T.STATES, k) for n in ((), ('K02',), ('K03',))] + [('K02',), ('K03',)]
rng = random.Random(41); rows = []
for s in seqs:
    words = [W(k, T.MEANINGS[k]) for k in ('K01',) + s]; b = T.render(words); assert b
    a = 'Tôi ' + ' '.join(w.text.lower() for w in words[1:]) + '.'
    toks = re.findall(r'\w+', b.lower()); c = toks[:]
    while c == toks: rng.shuffle(c)
    rows.append(dict(signs=[w.text for w in words], A=a, B=b, C=' '.join(c).capitalize() + '.'))
torch.set_num_threads(2); report = dict(n=len(rows), models={})
for name, rev in MODELS.items():
    tk = AutoTokenizer.from_pretrained(name, revision=rev); m = AutoModelForCausalLM.from_pretrained(name, revision=rev).eval()
    size = m.get_input_embeddings().num_embeddings; bos = tk.bos_token_id   # mã mở đầu ngoài từ vựng của mô hình thì dùng dấu chấm (kết câu trước)
    if bos is None or bos >= size: bos = tk('.', add_special_tokens=False).input_ids[-1]
    print(name, 'vocab', size, 'prefix', repr(tk.decode([bos])), flush=True)
    texts = [r[k] for r in rows for k in 'ABC']; ids = [[bos] + tk(t, add_special_tokens=False).input_ids for t in texts]; vals = [0.0] * len(ids)
    order = sorted(range(len(ids)), key=lambda i: len(ids[i]))
    for j in range(0, len(order), 32):                       # đệm phải, che phần đệm: mô hình nhân quả nên không đổi điểm
        part = order[j:j + 32]; L = max(len(ids[i]) for i in part)
        x = torch.tensor([ids[i] + [0] * (L - len(ids[i])) for i in part])
        with torch.no_grad(): lp = torch.log_softmax(m(x).logits[:, :-1], -1).gather(2, x[:, 1:, None])[..., 0]
        for row, i in enumerate(part): vals[i] = -float(lp[row, :len(ids[i]) - 1].sum())
    for q, r in enumerate(rows): r[name] = {k: [vals[3 * q + c], len(re.findall(r'\w+', r[k]))] for c, k in enumerate('ABC')}
    out = {}
    for k in 'ABC':
        out[k] = dict(ppl_per_syllable=math.exp(sum(r[name][k][0] for r in rows) / sum(r[name][k][1] for r in rows)), median_ppl=st.median(math.exp(r[name][k][0] / r[name][k][1]) for r in rows), mean_total_nll=st.mean(r[name][k][0] for r in rows))
    pp = lambda r, k: r[name][k][0] / r[name][k][1]
    out['B_better_than_A_per_syllable'] = sum(pp(r, 'B') < pp(r, 'A') for r in rows); out['B_better_than_A_total'] = sum(r[name]['B'][0] < r[name]['A'][0] for r in rows)
    out['B_better_than_C_total'] = sum(r[name]['B'][0] < r[name]['C'][0] for r in rows)
    report['models'][name] = dict(revision=rev, **out); print(name, json.dumps(out, indent=1), flush=True)
report['rows'] = rows; (HERE / 'fluency.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8'); print(len(rows), rows[40])
