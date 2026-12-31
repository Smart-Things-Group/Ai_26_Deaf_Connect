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
    "K17": ("Mệt mỏi", ["mệt mỏi"]),   # «mệt» là từ điển met-khong-8415 (chủ dự án duyệt 22-12-2026)
}
# Từ điển tudienngonngukyhieu.com (dict_signs.json, export_jetson.py): chỉ từ chủ dự án đã duyệt chuyển động;
# từ «bỏ», «cần quay lại», trùng, loại không có trong tệp. Cách nói lấy từ nghĩa: bỏ «?», tách «/», số viết bằng chữ.
NUMBER_WORDS = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười")


def _plain_words(text):
    return re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text).lower())


def _dict_names(meaning):
    meaning = re.sub(r"\([^)]*\)", " ", meaning)
    number = re.fullmatch(r"\s*số (\d+)\s*", meaning)
    if number:
        return ["số " + NUMBER_WORDS[int(number.group(1))]]
    return [" ".join(part.replace("?", " ").split()) for part in meaning.split("/") if part.strip(" ?")]


def _tone_variants(name):
    """Hai cách đặt dấu thanh: «hoá»/«hóa», «khoẻ»/«khỏe», «thuý»/«thúy»."""
    old, new = [], []
    for word in name.split():
        d = unicodedata.normalize("NFD", word)
        m = re.fullmatch(r"(.*?)([ou])([\u0301\u0300\u0309\u0303\u0323]?)([aey])([\u0301\u0300\u0309\u0303\u0323]?)", d)
        if m and (m.group(3) or m.group(5)) and not (m.group(1).endswith("q") or m.group(1).endswith("g")):
            tone = m.group(3) or m.group(5)
            old.append(unicodedata.normalize("NFC", m.group(1) + m.group(2) + m.group(4) + tone))
            new.append(unicodedata.normalize("NFC", m.group(1) + m.group(2) + tone + m.group(4)))
        else:
            old.append(word)
            new.append(word)
    return list(dict.fromkeys([name, " ".join(old), " ".join(new)]))


for _code, _meaning in json.loads(Path(__file__).with_name("dict_signs.json").read_text(encoding="utf-8"))["signs"].items():
    LEXICON[_code] = (_meaning, [v for name in _dict_names(_meaning) for v in _tone_variants(name)])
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
_OTHERS = next(words for words, reason in REASONS if reason == "từ chỉ người khác")
# Ký hiệu hỏi (nghĩa có «?» hoặc từ hỏi): câu có «?» chỉ được ký khi có ký hiệu hỏi
QUESTION = {code for code, (meaning, _) in LEXICON.items()
            if "?" in meaning or set(_plain_words(meaning)) & next(w for w, r in REASONS if r == "câu hỏi")}
EXTRA = json.loads(Path(__file__).with_name("sign_phrases.json").read_text(encoding="utf-8"))["phrases"]
# Danh mục câu khám Nội (21-12-2026). Chưa có dữ liệu ký hiệu cho phần lớn từ nên khớp danh mục thì vẫn từ chối, kèm mã câu.
CLINIC = json.loads(Path(__file__).with_name("clinic_phrases.json").read_text(encoding="utf-8"))["phrases"]
# Câu hỏi nhanh của cán bộ ở phiên trình báo (DCV-107). Chỉ là chữ có sẵn: ký hiệu vẫn khớp theo từ như câu gõ tay.
POLICE = json.loads(Path(__file__).with_name("police_phrases.json").read_text(encoding="utf-8"))["phrases"]
_SLOT = r"\S+(?: \S+){0,3}"  # [tên], [số]: 1-4 từ


def build_phrases(drafts=False):
    """Cách nói -> các mã, cụm dài xét trước. drafts: dùng cả cách nói chưa duyệt, chỉ để chạy thử."""
    rows = [(p, (code,)) for code, (_, names) in LEXICON.items() for p in names]
    rows += [(item["say"], tuple(item["signs"])) for item in EXTRA if item["approved"] is True or drafts]
    return sorted(((tuple(p.split()), codes) for p, codes in rows), key=lambda item: -len(item[0]))


PHRASES = build_phrases()


def restrict(codes, clinic=lambda item: False):
    """Bản Demo: avatar chỉ ký các mã này (cách nói và câu đã duyệt chỉ gồm các mã này);
    danh mục câu khám Nội chỉ giữ câu có clinic(câu) đúng."""
    global PHRASES, CLINIC, CLINIC_PATTERNS, QUESTION
    keep = set(codes)
    PHRASES = [(p, found) for p, found in PHRASES if set(found) <= keep]
    CLINIC = [item for item in CLINIC if clinic(item)]
    CLINIC_PATTERNS = [(pattern, item) for pattern, item in CLINIC_PATTERNS if clinic(item)]
    QUESTION = QUESTION & keep


def use_drafts():
    global PHRASES
    PHRASES = build_phrases(drafts=True)


def _plain(text):
    """Chữ thường, bỏ chú thích trong ngoặc tròn và dấu câu, giữ [chỗ điền]."""
    text = re.sub(r"\([^)]*\)", " ", unicodedata.normalize("NFC", text).lower())
    text = re.sub(r"\bbác\s+sỹ\b", "bác sĩ", text)   # hai cách viết là một (chủ dự án 31-12-2026)
    return " ".join(re.sub(r"[^\w\[\]]+|_", " ", text).split())


def _clinic_patterns():
    rows = []
    for item in CLINIC:
        if item.get("by_words"):   # chủ dự án cho ký theo từng từ, không chờ duyệt nguyên câu
            continue
        for sentence in (item["say"], item.get("was")):
            if sentence:
                parts = re.split(r"\[[^\]]*\]", _plain(sentence))
                rows.append((re.compile("^" + _SLOT.join(re.escape(part) for part in parts) + "$"), item))
    return rows


CLINIC_PATTERNS = _clinic_patterns()


def _clinic_result(item):
    """Câu thuộc danh mục khám Nội: chỉ ký khi đã duyệt và có mã ký hiệu; nếu không thì từ chối và nói rõ lý do."""
    if item["approved"] is True and item["signs"]:
        signs = [{"code": c, "meaning": LEXICON[c][0]} for c in item["signs"]]
        return {"status": "ok", "signs": signs, "reason": "", "word": None, "catalog": item["code"]}
    known = {name for _, names in LEXICON.values() for name in names}
    missing = [w.strip() for w in item["words"].split(",") if w.strip() and w.strip().lower() not in known]
    need = ("còn thiếu ký hiệu %s; " % ", ".join(missing)) if missing else "đã có đủ ký hiệu nhưng "
    reason = ("Câu khám Nội %s đã có trong danh mục nhưng chưa ký được: %schưa được bác sĩ và người dịch VSL duyệt."
              % (item["code"], need))
    return {"status": "reject", "signs": [], "reason": reason, "word": None, "catalog": item["code"]}


def _reject(reason, word=None):
    return {"status": "reject", "signs": [], "reason": reason, "word": word}


YOU = "ban-11268"                       # «bạn» (người đang nói chuyện): chỉ tay về phía người xem
FRIEND = {"bè", "gái", "trai", "học", "thân"}   # «bạn bè», «bạn học»: danh từ, không phải ngôi thứ hai
PERSONS = {"K01", YOU}
DIRECTED = {"K02", "K05"}               # giúp đỡ, gọi điện: thiếu người làm hoặc người nhận thì câu ký bị hiểu ngược


def match(tokens, i):
    """(các mã, số từ) của cụm dài nhất bắt đầu ở tokens[i], hoặc None."""
    hit = next(((codes, len(p)) for p, codes in PHRASES if tuple(tokens[i:i + len(p)]) == p), None)
    if hit and hit[0] == (YOU,) and (set(tokens[i + 1:i + 2]) & FRIEND or tokens[max(0, i - 1):i] in (["kết"], ["làm"])):
        return None
    return hit


# Phiên khám (22-12-2026): các nhóm từ làm avatar ký một phần thành sai nghĩa ("Không nguy hiểm" -> ký "nguy hiểm").
BLOCKING = ("câu phủ định", "từ chỉ mức độ")


def coverage(text):
    """Câu của bác sĩ -> phần avatar ký được, không từ chối cả câu.

    {"signs", "missing", "total", "covered", "blocked", "catalog"}: total đếm cụm có ký hiệu và từ thiếu
    (bỏ từ chức năng); blocked là lý do không cho avatar ký (phủ định, mức độ, số), khi đó signs rỗng.
    """
    text = unicodedata.normalize("NFC", text).strip().lower()
    result = {"signs": [], "missing": [], "total": 0, "covered": 0, "blocked": None, "catalog": None}
    if not text:
        return result
    plain = _plain(text)
    for pattern, item in CLINIC_PATTERNS:
        if pattern.match(plain):
            found = _clinic_result(item)
            result.update(signs=found["signs"], catalog=item["code"], total=max(1, len(found["signs"])),
                          covered=len(found["signs"]))
            return result
    if re.search(r"\d", text):
        result["blocked"] = "Câu có số: chỉ gửi chữ."
    tokens = re.findall(r"[^\W\d_]+", text)
    i = 0
    while i < len(tokens):
        hit = match(tokens, i)
        if hit:
            result["signs"].extend({"code": c, "meaning": LEXICON[c][0]} for c in hit[0])
            result["covered"] += 1
            result["total"] += 1
            i += hit[1]
            continue
        word = tokens[i]
        i += 1
        if word in FILLERS:
            continue
        reason = next((reason for words, reason in REASONS if word in words), None)
        if reason in BLOCKING and not result["blocked"]:
            result["blocked"] = "Câu có %s «%s»: chỉ gửi chữ." % (reason, word)
        result["missing"].append(word)
        result["total"] += 1
    codes = {s["code"] for s in result["signs"]}
    others = [w for w in result["missing"] if w in _OTHERS]
    # «Anh giúp tôi» thiếu «anh» thì avatar ký «tôi, giúp đỡ» = tôi giúp: ngược nghĩa. Chỉ gửi chữ (29-12-2026).
    if others and codes & DIRECTED and not result["blocked"]:
        result["blocked"] = "Chưa có ký hiệu cho «%s» nên câu ký sẽ bị hiểu ngược: chỉ gửi chữ." % others[0]
    if result["blocked"] or (result["missing"] and codes <= PERSONS):   # chỉ còn «bạn» hay «tôi» thì không thành câu
        result["signs"] = []
    return result


def from_words(words):
    """Các từ máy đã nhận từ người ký -> ký hiệu để avatar phát lại (Xem lại, DCV-109).

    Giữ đúng thứ tự đã ký, không sắp lại và không gọi Gemini; từ không có trong danh mục nằm ở "missing".
    """
    found, missing = [], []
    for word in words:
        name = tuple(_plain_words(word))
        codes = next((codes for phrase, codes in PHRASES if phrase == name), None)
        if codes:
            found.extend({"code": c, "meaning": LEXICON[c][0]} for c in codes)
        else:
            missing.append(word)
    return {"signs": found, "missing": missing}


def _has_question_sign(tokens):
    names = [tuple(n.split()) for code in QUESTION for n in LEXICON[code][1]]
    return any(tuple(tokens[i:i + len(n)]) == n for n in names for i in range(len(tokens)))


def parse(text):
    """{"status": "ok"|"reject", "signs": [{"code", "meaning"}], "reason", "word"}; word là chỗ chưa ký được."""
    text = unicodedata.normalize("NFC", text).strip().lower()
    tokens = re.findall(r"[^\W\d_]+", text)
    if not text:
        return _reject("Chưa có nội dung.")
    plain = _plain(text)
    for pattern, item in CLINIC_PATTERNS:
        if pattern.match(plain):
            return _clinic_result(item)
    if "?" in text and not _has_question_sign(tokens):   # câu hỏi chỉ ký khi có ký hiệu hỏi (bao nhiêu, thế nào, ...)
        return _reject("Chưa ký được câu hỏi.", "?")
    number = re.search(r"\d+", text)
    if number:
        return _reject("Chưa có ký hiệu cho số.", number.group())
    codes, i = [], 0
    while i < len(tokens):
        hit = match(tokens, i)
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
