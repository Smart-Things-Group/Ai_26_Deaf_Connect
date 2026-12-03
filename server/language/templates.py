"""Mẫu câu K12 đã duyệt: docs/phrase_templates.md. Chạy trên laptop, không cần mạng.

Nguyên tắc: không thêm người ("Tôi") nếu người ký không ký, không đổi thứ tự và không bỏ từ khác nhau.
"""

# Nghĩa mà các mẫu dưới đây dựa vào; tests/test_templates.py kiểm tra nghĩa này khớp mọi model K12.
MEANINGS = {
    "K01": "Tôi", "K02": "Giúp đỡ", "K03": "Cấp cứu", "K04": "Nguy hiểm", "K05": "Gọi điện", "K06": "Chảy máu",
    "K07": "Bác sĩ", "K08": "Chữ viết", "K09": "Đau mắt", "K10": "Đau bụng", "K11": "Ốm đau", "K12": "Khó thở",
}
ME = "K01"
STATES = {"K06": "chảy máu", "K09": "đau mắt", "K10": "đau bụng", "K11": "ốm", "K12": "khó thở"}
NEEDS = {"K02": "cần giúp đỡ", "K03": "cần cấp cứu"}

# Phần chữ phải có trong câu Gemini cho mỗi từ; các từ khác dùng nguyên chữ của từ.
KEY_PARTS = {"K02": "giúp", "K05": "gọi", "K08": "chữ", "K11": "ốm"}

# Đưa vào prompt Gemini cho các cụm không khớp mẫu.
WORDING = ", ".join('"%s" = "%s"' % (MEANINGS[label], wording) for label, wording in
                    [(label, "bị " + state) for label, state in STATES.items()] + list(NEEDS.items()))


def collapse(words):
    """Gộp các lần lặp liền nhau của cùng một từ. Danh sách gốc không đổi."""
    return [word for n, word in enumerate(words)
            if n == 0 or (word.label, word.text) != (words[n - 1].label, words[n - 1].text)]


def render(words):
    """Câu theo mẫu, hoặc None nếu cả chuỗi không khớp chính xác."""
    spoken = collapse(words)
    sentence = _sentence([word.label for word in spoken])
    if sentence is None and len(spoken) == 1 and len(words) > 1:
        return spoken[0].text + "."
    return sentence


def common_sentences():
    """Câu cho một từ và "Tôi + một từ", để tạo sẵn tiếng."""
    return [_sentence(start + [label]) for start in ([], [ME]) for label in list(STATES) + list(NEEDS)]


def _sentence(labels):
    me = labels[:1] == [ME]
    rest = labels[1:] if me else labels
    need = NEEDS.get(rest[-1]) if rest else None
    states = rest[:-1] if need else rest
    if not rest or len(set(states)) != len(states) or not all(label in STATES for label in states):
        return None
    parts = []
    if states:
        names = [STATES[label] for label in states]
        parts.append("bị " + (", ".join(names[:-1]) + " và " if len(names) > 1 else "") + names[-1])
    if need:
        parts.append(need)
    text = ("tôi " if me else "") + ", ".join(parts) + "."
    return text[0].upper() + text[1:]
