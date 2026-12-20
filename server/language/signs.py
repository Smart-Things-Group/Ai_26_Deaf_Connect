"""Câu tiếng Việt -> chuỗi mã ký hiệu cho avatar (chiều nhân viên -> người Điếc). Không cần mạng.

Nguyên tắc: thiếu hoặc lệch một ý (phủ định, câu hỏi, người khác, thời gian, mức độ, từ ngoài danh mục) thì TỪ CHỐI
cả câu và nói rõ từ nào, không chọn câu gần nghĩa nhất. Thứ tự ký hiệu là thứ tự trong câu tiếng Việt; thứ tự VSL
chính thức cần người thạo VSL duyệt. Nguồn: experiments/avatar_spike/gloss.py (bộ 60 câu gloss_testset.json).
"""
import json
import re
import unicodedata
from pathlib import Path

MAX_TEXT = 300
LEXICON = {  # mã -> (nghĩa, các cách nói được nhận)
    "K01": ("Tôi", ["tôi"]),
    "K02": ("Giúp đỡ", ["giúp đỡ", "giúp"]),
    "K03": ("Cấp cứu", ["cấp cứu"]),
    "K04": ("Nguy hiểm", ["nguy hiểm"]),
    "K05": ("Gọi điện", ["gọi điện"]),
    "K06": ("Chảy máu", ["chảy máu"]),
    "K07": ("Bác sĩ", ["bác sĩ", "bác sỹ"]),
    "K09": ("Đau mắt", ["đau mắt"]),
    "K10": ("Đau bụng", ["đau bụng"]),
    "K11": ("Ốm đau", ["ốm đau", "ốm"]),
    "K12": ("Khó thở", ["khó thở"]),
    "K13": ("Nôn ói", ["nôn ói", "nôn mửa", "nôn", "ói"]),
    "K14": ("Ho", ["ho"]),
    "K15": ("Tiêu chảy", ["tiêu chảy"]),
    "K16": ("Sổ mũi", ["sổ mũi", "chảy nước mũi"]),
    "K17": ("Mệt mỏi", ["mệt mỏi", "mệt"]),
}
# Từ chức năng được bỏ qua vì không đổi nghĩa của các ký hiệu đã chọn.
FILLERS = {"bị", "đang", "thấy", "và", "với", "cần", "được", "hãy", "xin", "vui", "lòng", "ạ", "cho",
           "cũng", "là", "người", "có"}
REASONS = (  # (các từ, lý do)
    ({"không", "chưa", "chẳng", "đừng", "chả", "khỏi"}, "câu phủ định"),
    ({"rất", "quá", "hơi", "nhiều", "lắm", "dữ", "dội", "nặng", "nhẹ", "ít", "khá"}, "từ chỉ mức độ"),
    ({"bạn", "anh", "chị", "em", "ông", "bà", "mẹ", "bố", "ba", "con", "cháu", "nó", "họ", "ấy", "cô", "chú", "bé"},
     "từ chỉ người khác"),
    ({"hôm", "qua", "nay", "mai", "ngày", "tuần", "tháng", "giờ", "tiếng", "phút", "sáng", "chiều", "tối", "đêm",
      "rồi", "từ", "khoảng", "đã", "sẽ", "lúc", "khi"}, "từ chỉ thời gian"),
    ({"gì", "sao", "nào", "đâu", "mấy", "bao", "hay", "chứ", "nhỉ", "à"}, "câu hỏi"),
)
EXTRA = json.loads(Path(__file__).with_name("sign_phrases.json").read_text(encoding="utf-8"))["phrases"]


def build_phrases(drafts=False):
    """Cách nói -> các mã, cụm dài xét trước. drafts: dùng cả cách nói chưa duyệt, chỉ để chạy thử."""
    rows = [(p, (code,)) for code, (_, names) in LEXICON.items() for p in names]
    rows += [(item["say"], tuple(item["signs"])) for item in EXTRA if item["approved"] is True or drafts]
    return sorted(((tuple(p.split()), codes) for p, codes in rows), key=lambda item: -len(item[0]))


PHRASES = build_phrases()


def use_drafts():
    global PHRASES
    PHRASES = build_phrases(drafts=True)


def _reject(reason, word=None):
    return {"status": "reject", "signs": [], "reason": reason, "word": word}


def parse(text):
    """{"status": "ok"|"reject", "signs": [{"code", "meaning"}], "reason", "word"}; word là chỗ chưa ký được."""
    text = unicodedata.normalize("NFC", text).strip().lower()
    tokens = re.findall(r"[^\W\d_]+", text)
    if not text:
        return _reject("Chưa có nội dung.")
    if "?" in text:
        return _reject("Chưa ký được câu hỏi.", "?")
    number = re.search(r"\d+", text)
    if number:
        return _reject("Chưa có ký hiệu cho số.", number.group())
    codes, i = [], 0
    while i < len(tokens):
        hit = next(((found, len(p)) for p, found in PHRASES if tuple(tokens[i:i + len(p)]) == p), None)
        if hit:
            codes.extend(hit[0])
            i += hit[1]
            continue
        word = tokens[i]
        for words, reason in REASONS:
            if word in words:
                return _reject("Chưa ký được %s «%s»." % (reason, word), word)
        if word not in FILLERS:
            return _reject("Chưa có ký hiệu cho «%s»." % word, word)
        i += 1
    if not codes:
        return _reject("Câu chưa có từ nào trong danh mục ký hiệu.")
    return {"status": "ok", "signs": [{"code": c, "meaning": LEXICON[c][0]} for c in codes], "reason": "", "word": None}
