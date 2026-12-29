"""Quy tắc trật tự ký hiệu NNKH Việt Nam, chạy trên máy, không cần mạng.

Nguồn: "Tài liệu bồi dưỡng giáo viên dạy học sinh khiếm thính cấp tiểu học thông qua NNKH" (QIPEDC, Trường ĐH Sư phạm
Hà Nội biên soạn, 2020), trang 25-28. Chưa có người thạo VSL duyệt phần áp dụng vào câu khám.
  - từ để hỏi làm cuối câu:             Bạn + nhà + ở đâu?
  - ý phủ định làm cuối (trước từ hỏi): Tôi + màu đỏ + thích + không
  - tân ngữ trước động từ:              táo + mua;  bác sĩ + bạn + giúp đỡ
  - người sở hữu trước vật sở hữu:      Bạn + nhà + ở đâu? (nhà của bạn ở đâu)
Từ phụ ("là", "bị", ...) đã được signs.coverage() bỏ. Số chỉ có ở dạng "số ba" nên không cần đổi chỗ với danh từ.
Chỗ không chắc thì KHÔNG đổi: nhất là phủ định theo sau bởi nhiều ý, vì dời chữ "không có" có thể làm đảo nghĩa.
"""
import re
import unicodedata

from . import signs

NOT_HAVE, NOT_UNDERSTAND = "khong-co-7494", "khong-hieu-11135"
VERBS = {"K02", "K05", "kham-benh-11037", "xet-nghiem-7754", "chup-anh-11888", "hen-7840", "hieu-10571", NOT_UNDERSTAND}
OBJECTS = {"K01", "K07", signs.YOU, "benh-nhan-10633", "gia-dinh-4341", "vien-thuoc-7284", "chai-nuoc-11662", "mau-7304",
           "phoi-9285", "tim-8759", "hong-10713", "bung-11189", "ruot-gia-9108", "ruot-non-9109"}
PEOPLE = {"K01", "K07", signs.YOU, "benh-nhan-10633"}
# Thời gian: tài liệu không nêu quy tắc, nên bộ này giữ nguyên chỗ; Gemini được dời trong câu theo câu mẫu.
TIME = {"tuan-8525", "tuan-nay-8469", "tuan-truoc-8483", "moi-ngay-7853", "ban-dem-10351", "lien-tuc-11504",
        "thuong-xuyen-7825", "sau-9101"}
WHENEVER = "luc-nao-11549"  # "lúc nào mệt thì nghỉ" không phải câu hỏi: chỉ coi là từ hỏi khi câu có "?"
LINK = {"cho", "với"}       # giữa động từ và tân ngữ: "gọi điện cho bác sĩ"
SOURCE = "tài liệu QIPEDC 2020"
RULE_QUESTION = "từ để hỏi làm cuối câu"
RULE_NEGATION = "phủ định làm sau điều bị phủ định"
RULE_OBJECT = "tân ngữ đứng trước động từ"
RULE_OWNER = "người sở hữu đứng trước"
AMBIGUOUS = "Câu phủ định có nhiều ý nên giữ nguyên thứ tự. Hãy tách thành các câu ngắn, mỗi câu một ý."
FACE_NOTE = ("Câu hỏi này không có ký hiệu hỏi: người Điếc hỏi bằng nét mặt, avatar chưa làm được, "
             "nên bệnh nhân có thể hiểu thành câu kể.")


def _walk(text):
    """Các câu; mỗi câu là danh sách mục ("sign", vị trí, mã) | ("word", chữ) | ("sep",), và câu có dấu hỏi không."""
    tokens = re.findall(r"[^\W\d_]+|[.,;:?!\n]", unicodedata.normalize("NFC", text).lower())
    sentences, items, n, i = [], [], 0, 0
    while i < len(tokens):
        if tokens[i] in ".;?!\n":
            sentences.append((items, tokens[i] == "?"))
            items, i = [], i + 1
            continue
        if tokens[i] in ",:":
            items.append(("sep",))
            i += 1
            continue
        hit = signs.match(tokens, i)
        if hit:
            for code in hit[0]:
                items.append(("sign", n, code))
                n += 1
            i += hit[1]
        else:
            items.append(("word", tokens[i]))
            i += 1
    sentences.append((items, False))
    return [(items, asked) for items, asked in sentences if any(x[0] == "sign" for x in items)]


def _owners_first(items):
    """«gia đình của bạn», «gia đình bạn» -> bạn, gia đình. Trả về (items mới, {(người, vật)})."""
    items, owned, i = list(items), set(), 0
    while i < len(items):
        j = i + 2 if items[i + 1:i + 2] == [("word", "của")] else i + 1
        if (items[i][0] == "sign" and items[i][2] in OBJECTS - PEOPLE and j < len(items)
                and items[j][0] == "sign" and items[j][2] in signs.PERSONS):
            owned.add((items[j][1], items[i][1]))
            items[i:j + 1] = [items[j], items[i]]
            i += 1
        i += 1
    return items, owned


def _objects(items, at, owned=()):
    """Vị trí trong items của các tân ngữ ngay sau động từ items[at]."""
    found, i = [], at + 1
    while i < len(items) and items[i][0] == "word" and items[i][1] in LINK:
        i += 1
    while i < len(items) and items[i][0] == "sign" and items[i][2] in OBJECTS:
        found.append(i)
        i += 1
        if i < len(items) and items[i][0] == "sign" and (items[i - 1][1], items[i][1]) in owned:
            continue
        if i + 1 < len(items) and items[i] in (("sep",), ("word", "và")) and items[i + 1][0] == "sign":
            i += 1
        else:
            break
    # Danh từ đi liền một động từ khác có thể là chủ ngữ của động từ đó ("gọi điện cho bác sĩ khám bệnh"): không dời.
    if found:
        rest = [x for x in items[found[-1] + 1:]]
        until = next((n for n, x in enumerate(rest) if x == ("sep",) or x == ("word", "và")), len(rest))
        if any(x[0] == "sign" and x[2] in VERBS for x in rest[:until]):
            found.pop()
        elif (i + 1 < len(items) and items[i][0] == "word" and items[i][1] in LINK
              and items[i + 1][0] == "sign" and items[i + 1][2] in signs.PERSONS):
            found.insert(0, i + 1)   # «khám bụng cho bạn»: người nhận đứng trước vật
    return found


def _clause_ids(items):
    ids, n = {}, 0
    for item in items:
        if item == ("sep",):
            n += 1
        elif item[0] == "sign":
            ids[item[1]] = n
    return ids


def arrange(text, codes):
    """{"order", "rules", "pairs", "ambiguous"}; None khi không dựng lại được đúng các ký hiệu của câu.

    order: hoán vị vị trí theo quy tắc. pairs: {(a, b)}: a bắt buộc ký trước b; dùng để kiểm thứ tự do Gemini đề xuất.
    """
    sentences = _walk(text)
    if [x[2] for items, _ in sentences for x in items if x[0] == "sign"] != list(codes):
        return None
    order, rules, pairs, before = [], [], set(), []
    for items, asked in sentences:
        items, owned = _owners_first(items)
        here = [x for x in items if x[0] == "sign"]
        line, clause, fixed = [x[1] for x in here], _clause_ids(items), set(owned)
        if owned:
            rules.append(RULE_OWNER)
        for negation in (x for x in here if x[2] == NOT_HAVE):
            after = [x for x in here if x[1] > negation[1] and x[2] not in signs.QUESTION]
            if len(after) > 1:
                return {"order": list(range(len(codes))), "rules": [], "pairs": set(), "ambiguous": True}
            if after and clause[after[0][1]] == clause[negation[1]]:
                line.remove(negation[1])
                line.insert(line.index(after[0][1]) + 1, negation[1])
                fixed.add((after[0][1], negation[1]))
                rules.append(RULE_NEGATION)
        for at, item in enumerate(items):
            if item[0] == "sign" and item[2] in VERBS:
                objects = [items[i][1] for i in _objects(items, at, owned)]
                if objects:
                    subjects = [n for n in line[:line.index(item[1])] if clause[n] == clause[item[1]]
                                and codes[n] not in signs.QUESTION]
                    for n in objects:
                        line.remove(n)
                    where = line.index(item[1])
                    line[where:where] = objects
                    fixed |= {(n, item[1]) for n in objects} | {(s, n) for s in subjects for n in objects}
                    fixed |= set(zip(objects, objects[1:]))
                    rules.append(RULE_OBJECT)
        # Chủ ngữ đứng trước động từ thì giữ trước động từ: Gemini thật (28-12) đã dời "tôi" trong "tôi giúp đỡ bạn" ra sau
        # "giúp đỡ", thành "giúp đỡ tôi", ngược nghĩa. Tân ngữ đã dời lên trước động từ ở trên không bị tính là chủ ngữ.
        moved = {a for a, _ in fixed}
        for item in here:
            if item[2] in VERBS:
                for other in here:
                    if (other[1] < item[1] and other[2] in OBJECTS and other[1] not in moved
                            and clause[other[1]] == clause[item[1]]):
                        fixed.add((other[1], item[1]))
        asks = [x[1] for x in here if x[2] in signs.QUESTION and (x[2] != WHENEVER or asked)]
        for n in asks:
            scope = [m for m in line if m != n and m not in asks and (len(asks) == 1 or clause[m] == clause[n])]
            fixed |= {(m, n) for m in scope}
            if scope and line.index(n) < max(line.index(m) for m in scope):
                line.remove(n)
                line.insert(max(line.index(m) for m in scope) + 1, n)
                rules.append(RULE_QUESTION)
        # Các vế cách nhau bằng dấu phẩy, và các câu, giữ thứ tự (trừ từ hỏi đã xét ở trên và từ chỉ thời gian).
        free = set(asks) | {x[1] for x in here if x[2] in TIME}
        for a in line:
            for b in line:
                if clause[a] < clause[b] and not {a, b} & free and (b, a) not in fixed:
                    fixed.add((a, b))
        pairs |= fixed | {(a, b) for a in before for b in line}
        before += line
        order += line
    return {"order": order, "rules": list(dict.fromkeys(rules)), "pairs": pairs, "ambiguous": False}


def by_rules(text, gloss):
    """Bản sao gloss có ký hiệu xếp theo quy tắc (không gọi Gemini); không chắc thì giữ thứ tự câu tiếng Việt."""
    found = gloss.get("signs") or []
    plan = arrange(text, [s["code"] for s in found]) if len(found) > 1 and not gloss.get("blocked") and not gloss.get("catalog") else None
    return dict(gloss, signs=[found[n] for n in plan["order"]]) if plan else gloss


def allows(plan, order):
    """Thứ tự (của Gemini) có giữ đủ các cặp bắt buộc không."""
    place = {n: i for i, n in enumerate(order)}
    return all(place[a] < place[b] for a, b in plan["pairs"])


def describe(rules):
    return ("%s (%s)." % ("; ".join(rules), SOURCE)).capitalize().replace("qipedc", "QIPEDC") if rules else ""


def question_note(text, gloss):
    """Lời nhắc bác sĩ khi avatar sắp ký một câu hỏi mà không có ký hiệu hỏi; "" nếu không cần."""
    if gloss.get("blocked") or not gloss.get("signs"):
        return ""
    for items, asked in _walk(text):
        ends = [x[1] for x in items if x[0] == "word"][-1:]
        if (asked or ends in (["à"], ["hả"], ["chứ"])) and not any(
                x[0] == "sign" and x[2] in signs.QUESTION for x in items):
            return FACE_NOTE
    return ""
