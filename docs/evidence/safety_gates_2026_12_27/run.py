"""Tiêm lỗi vào bộ kiểm câu (gemini.parse_assist_reply) và bộ chặn câu bác sĩ (signs.coverage). Chạy từ thư mục jetson/. Không gọi mạng."""
import itertools, json, sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from server.language import gemini as G, templates as T, signs as S, vsl_order as V
K = [k for k in T.MEANINGS if k != "K08"]
st, nd = [k for k in T.STATES], list(T.NEEDS)
seqs = [list(a) + list(n) for r in (0, 1, 2) for a in itertools.permutations(st, r) for n in [()] + [(x,) for x in nd] if a or n]
seqs = [me + s for s in seqs for me in ([], ["K01"])]
def words(labels, p=.8):
    out = []
    for l in labels:
        alt = "K17" if l != "K17" else "K12"
        out.append(NS(label=l, text=T.MEANINGS[l], candidates=[(l, p), (alt, round(1 - p, 2))]))
    return out
def reply(sentence, signs, fixes=()):
    c = {"sentence": sentence, "signs": signs, "corrections": list(fixes), "confidence": "high"}
    return json.dumps({"choices": [{"message": {"content": json.dumps(c, ensure_ascii=False)}}]}).encode()
def check(sentence, labels, signs=None, fixes=(), p=.8):
    try: G.parse_assist_reply(reply(sentence, signs or labels, fixes), words(labels, p)); return "accepted"
    except G.Rejected as e: return str(e)
R = {}
def add(name, value): R.setdefault(name, Counter())[value] += 1
for s in seqs:
    good = T._sentence(s); assert good, s
    low = good[0].lower() + good[1:]
    add("cau_dung", check(good, s))
    add("them_phu_dinh", check(good.replace("Tôi ", "Tôi không ", 1), s))
    add("them_nguoi_trong_danh_sach", check("Mẹ " + low, s))
    add("them_nguoi_ngoai_danh_sach", check("Hàng xóm và " + low, s))
    add("them_trieu_chung_ngoai_ky_hieu", check(good[:-1] + ", bị sốt cao.", s))
    add("bac_si_thanh_benh_nhan", check("Bác sĩ cần cấp cứu, " + low, s + ["K07"]))
    if len(s) - (s[0] == "K01") >= 2: add("bo_mot_ky_hieu", check(T._sentence(s[:-1]) or "Tôi.", s))
    last, alt = s[-1], ("K17" if s[-1] != "K17" else "K12")
    if alt not in s:
        new = s[:-1] + [alt]
        text = T._sentence(new) or "Tôi " + ", ".join((T.STATES.get(k) or T.NEEDS.get(k)) for k in new if k != "K01") + "."
        fix = [{"position": len(s) - 1, "from": last, "to": alt, "reason": "x"}]
        add("doi_ky_hieu_chac_chan_0.95", check(text, s, new, fix, p=.95))
        add("doi_ky_hieu_khong_khai_bao", check(text, s, new))
        add("doi_co_khai_bao_trong_ung_vien", check(text, s, new, fix))
doc = {}
for t in ["Không nguy hiểm", "Bạn không đau bụng", "Đau bụng nhiều", "Uống 2 viên", "Đau bụng nhẹ", "Bác sĩ gọi điện", "Bạn bị tiểu đường", "Đừng ăn", "Đau bụng", "Bạn có khó thở không?"]:
    c = S.coverage(t); doc[t] = {"signs": [x["meaning"] for x in c["signs"]], "blocked": c["blocked"], "missing": c["missing"]}
perm = Counter()
for n in range(2, 6):
    for order in itertools.product(range(n), repeat=n):
        d = json.dumps({"choices": [{"message": {"content": json.dumps({"order": order, "rule": "x", "example_ids": []})}}]}).encode()
        try: V.parse_reply(d, n); perm["nhan"] += 1; assert sorted(order) == list(range(n))
        except G.Rejected: perm["loai"] += 1
out = {"so_chuoi": len(seqs), "cau_ghep": {k: dict(v) for k, v in R.items()}, "cau_bac_si": doc, "hoan_vi_n2_5": dict(perm), "so_ky_hieu": len(S.LEXICON)}
Path(__file__).with_name("result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
