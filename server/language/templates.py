"""Câu mẫu dựng theo quy tắc: docs/phrase_templates.md. Chạy trên máy, không cần mạng.

Đọc chuỗi ký hiệu theo trật tự NNKH (tài liệu QIPEDC 2020, trang 25-28; 130 câu mẫu của từ điển) rồi nói lại bằng
trật tự tiếng Việt: tân ngữ đứng trước động từ ("bác sĩ + gọi điện" = gọi điện cho bác sĩ), người làm + người nhận +
động từ ("bác sĩ + tôi + giúp đỡ" = bác sĩ giúp đỡ tôi).
Nguyên tắc: không bỏ từ đã ký, không thêm phủ định hay người khác, bác sĩ không bao giờ là người bệnh. Câu luôn ở ngôi
"Tôi" kể cả khi không ký "Tôi" (chủ dự án 08-12-2026: người ký nói về chính mình; từ "Tôi" còn hay bị nhận sai).
render(): cụm chỉ có một cách hiểu. fallback(): mọi cụm còn lại, dùng khi Gemini không trả lời được.
"""

# Nghĩa mà các mẫu dưới đây dựa vào; tests/test_templates.py kiểm tra nghĩa của mọi model ghép câu đều nằm trong đây.
# K13–K17 chỉ có ở model k16_a6 (vòng 6); k16_a6 không có K08. Mẫu chỉ dùng từ mà model đang chạy nhận được.
MEANINGS = {
    "K01": "Tôi", "K02": "Giúp đỡ", "K03": "Cấp cứu", "K04": "Nguy hiểm", "K05": "Gọi điện", "K06": "Chảy máu",
    "K07": "Bác sĩ", "K08": "Chữ viết", "K09": "Đau mắt", "K10": "Đau bụng", "K11": "Ốm đau", "K12": "Khó thở",
    "K13": "Nôn ói", "K14": "Ho", "K15": "Tiêu chảy", "K16": "Sổ mũi", "K17": "Mệt mỏi",
}
ME, HELP, EMERGENCY, DANGER, CALL, DOCTOR, WRITING = "K01", "K02", "K03", "K04", "K05", "K07", "K08"
# Cách nói: động từ đầu tiên ("bị", "đang") được dùng chung cho các triệu chứng liền nhau có cùng động từ.
# K13–K17: chủ dự án duyệt 11-12-2026 (Mệt mỏi nói là "thấy mệt").
STATES = {"K06": "đang chảy máu", "K09": "bị đau mắt", "K10": "bị đau bụng", "K11": "bị ốm", "K12": "bị khó thở",
          "K13": "bị nôn ói", "K14": "bị ho", "K15": "bị tiêu chảy", "K16": "bị sổ mũi", "K17": "thấy mệt"}
NEEDS = {"K02": "cần giúp đỡ", "K03": "cần được cấp cứu"}

# Phần chữ phải có trong câu Gemini cho mỗi từ; các từ khác dùng nguyên chữ của từ.
KEY_PARTS = {"K02": "giúp", "K05": "gọi", "K08": "chữ", "K11": "ốm", "K13": "nôn", "K17": "mệt"}

def wording(labels=None):
    """Cách nói đã duyệt, đưa vào prompt Gemini; labels: chỉ các từ model đang chạy nhận được."""
    return ", ".join('"%s" = "%s"' % (MEANINGS[label], text) for label, text in list(STATES.items()) + list(NEEDS.items())
                     if labels is None or label in labels)


# Đưa vào prompt Gemini (chế độ strict) cho các cụm không khớp mẫu.
WORDING = wording()


def implies_me(labels):
    """Có triệu chứng hoặc nhu cầu: người ký nói về chính mình, câu được dùng "tôi" dù không ký "Tôi"."""
    return any(label in STATES or label in NEEDS for label in labels)


def collapse(words):
    """Gộp các lần lặp liền nhau của cùng một từ. Danh sách gốc không đổi."""
    return [word for n, word in enumerate(words)
            if n == 0 or (word.label, word.text) != (words[n - 1].label, words[n - 1].text)]


def render(words):
    """Câu theo mẫu; None nếu cụm có nhiều cách hiểu (để Gemini viết) hoặc không có mẫu."""
    spoken = collapse(words)
    labels = [word.label for word in spoken]
    sentence = None if _ambiguous(labels) else _sentence(labels)
    if sentence is None and len(spoken) == 1 and len(words) > 1:
        return spoken[0].text + "."
    return sentence


def fallback(words):
    """Câu theo quy tắc cho cụm Gemini không viết được; None nếu không có mẫu (chỉ "Tôi", hoặc có "Chữ viết")."""
    return _sentence([word.label for word in collapse(words)])


def common_sentences(labels=None):
    """Các câu ngắn hay gặp, để tạo sẵn tiếng; labels: chỉ các từ model đang chạy nhận được."""
    groups = [[label] for label in (*STATES, *NEEDS, DOCTOR, CALL, DANGER)]
    groups += [[state, need] for state in STATES for need in (*NEEDS, DOCTOR)]
    groups += [[ME, DANGER], [DANGER, HELP], [DANGER, EMERGENCY], [DOCTOR, HELP], [DOCTOR, EMERGENCY],
               [DOCTOR, CALL], [EMERGENCY, CALL]]
    return [_sentence(group) for group in groups if labels is None or set(group) <= set(labels)]


def _states_text(labels):
    parts, verb = [], None
    for label in labels:
        head, _, rest = STATES[label].partition(" ")
        parts.append(rest if head == verb else STATES[label])
        verb = head
    return (", ".join(parts[:-1]) + " và " if len(parts) > 1 else "") + parts[-1]


def _doctor_calls_me(labels):
    """"Bác sĩ + tôi + gọi điện": người làm, người nhận, động từ (như "bác sĩ + bạn + giúp đỡ" trong tài liệu)."""
    return any(labels[n:n + 3] == [DOCTOR, ME, CALL] for n in range(len(labels)))


def _ambiguous(labels):
    """Hai cách hiểu: ai gọi cho ai; "cần giúp gọi điện" hay "gọi điện để nhờ giúp"."""
    return _doctor_calls_me(labels) or {CALL, HELP} <= set(labels)


def _needs(labels):
    """Các việc cần, mỗi việc bắt đầu bằng "cần"."""
    signed, needs = set(labels), []
    doctor = DOCTOR in signed
    if CALL in signed:
        if _doctor_calls_me(labels):
            needs.append("cần bác sĩ gọi điện cho tôi")
        elif doctor:
            needs.append("cần gọi điện cho bác sĩ")
        elif EMERGENCY in signed:
            needs.append("cần gọi điện cấp cứu")
            signed.discard(EMERGENCY)
        else:
            needs.append("cần gọi điện")
        doctor = False
    actions = [label for label in dict.fromkeys(labels) if label in NEEDS and label in signed]
    for label in actions:
        if doctor:  # bác sĩ là người làm, người ký là người nhận
            needs.append("cần bác sĩ " + MEANINGS[label].lower())
            doctor = False
        else:
            needs.append(NEEDS[label])
    if doctor:
        needs.append("cần bác sĩ")
    return needs


def _sentence(labels):
    """Triệu chứng (theo thứ tự ký), nguy hiểm, rồi việc cần. Lặp lại một từ chỉ để nhấn mạnh: nói một lần."""
    signed = set(labels)
    if WRITING in signed or not signed - {ME}:
        return None
    if signed == {DANGER}:
        return "Nguy hiểm."
    states = [label for label in dict.fromkeys(labels) if label in STATES]
    needs, start = _needs(labels), "Tôi "
    if labels[0] == DOCTOR and states and needs == ["cần bác sĩ"]:
        needs, start = [], "Bác sĩ ơi, tôi "  # gọi bác sĩ rồi kể bệnh
    parts = [_states_text(states)] if states else []
    if DANGER in signed:
        at = labels.index(DANGER)
        about_me = signed == {ME, DANGER} or labels[at - 1:at] == [ME] or any(label in STATES for label in labels[:at])
        if about_me:
            parts.append("đang gặp nguy hiểm")
        else:  # lời báo động đứng trước
            start = "Nguy hiểm, " + start[0].lower() + start[1:]
    if needs:
        parts.append((", ".join(needs[:-1]) + " và " if len(needs) > 1 else "") + needs[-1])
    return start + ", ".join(parts) + "."
