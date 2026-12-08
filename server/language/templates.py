"""Mẫu câu K12 đã duyệt: docs/phrase_templates.md. Chạy trên laptop, không cần mạng.

Nguyên tắc: không đổi thứ tự và không bỏ từ khác nhau. Câu triệu chứng/nhu cầu luôn ở ngôi "Tôi", kể cả khi người ký
không ký "Tôi" (quyết định chủ dự án 08-12-2026: người ký đang nói về chính mình; từ "Tôi" còn hay bị nhận sai).
"""

# Nghĩa mà các mẫu dưới đây dựa vào; tests/test_templates.py kiểm tra nghĩa này khớp mọi model K12.
MEANINGS = {
    "K01": "Tôi", "K02": "Giúp đỡ", "K03": "Cấp cứu", "K04": "Nguy hiểm", "K05": "Gọi điện", "K06": "Chảy máu",
    "K07": "Bác sĩ", "K08": "Chữ viết", "K09": "Đau mắt", "K10": "Đau bụng", "K11": "Ốm đau", "K12": "Khó thở",
}
ME = "K01"
# Cách nói: động từ đầu tiên ("bị", "đang") được dùng chung cho các triệu chứng liền nhau có cùng động từ.
STATES = {"K06": "đang chảy máu", "K09": "bị đau mắt", "K10": "bị đau bụng", "K11": "bị ốm", "K12": "bị khó thở"}
NEEDS = {"K02": "cần giúp đỡ", "K03": "cần được cấp cứu"}

# Phần chữ phải có trong câu Gemini cho mỗi từ; các từ khác dùng nguyên chữ của từ.
KEY_PARTS = {"K02": "giúp", "K05": "gọi", "K08": "chữ", "K11": "ốm"}

# Đưa vào prompt Gemini cho các cụm không khớp mẫu.
WORDING = ", ".join('"%s" = "%s"' % (MEANINGS[label], wording)
                    for label, wording in list(STATES.items()) + list(NEEDS.items()))


def implies_me(labels):
    """Có triệu chứng hoặc nhu cầu: người ký nói về chính mình, câu được dùng "tôi" dù không ký "Tôi"."""
    return any(label in STATES or label in NEEDS for label in labels)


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
    """Câu một từ và "triệu chứng + nhu cầu", để tạo sẵn tiếng."""
    singles = [[label] for label in list(STATES) + list(NEEDS)]
    pairs = [[state, need] for state in STATES for need in NEEDS]
    return [_sentence(labels) for labels in singles + pairs]


def _states_text(labels):
    parts, verb = [], None
    for label in labels:
        head, _, rest = STATES[label].partition(" ")
        parts.append(rest if head == verb else STATES[label])
        verb = head
    return (", ".join(parts[:-1]) + " và " if len(parts) > 1 else "") + parts[-1]


def _sentence(labels):
    rest = labels[1:] if labels[:1] == [ME] else labels
    need = NEEDS.get(rest[-1]) if rest else None
    states = rest[:-1] if need else rest
    if not rest or len(set(states)) != len(states) or not all(label in STATES for label in states):
        return None
    parts = ([_states_text(states)] if states else []) + ([need] if need else [])
    return "Tôi " + ", ".join(parts) + "."
