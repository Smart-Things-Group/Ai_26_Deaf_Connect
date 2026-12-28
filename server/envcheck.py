"""Báo cáo tệp .env (khóa Gemini/NOVA) cho log và cửa sổ của exe. Chỉ ghi TÊN các biến đã biết, KHÔNG bao giờ ghi giá trị.

Giám sát đề xuất 28-12-2026: log phải cho biết đã tìm thấy .env hay chưa và vì sao Gemini/NOVA bật hay tắt.
Cách đọc giống gemini.load_settings và nova.load_settings; hai hàm đó vẫn quyết định bật hay tắt.
"""
from pathlib import Path

GEMINI = ("GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_DATA_PROCESSING_APPROVED")
NOVA = ("OPENAI_API_KEY", "NOVA_TTS_DATA_PROCESSING_APPROVED")
APPROVALS = ("GEMINI_DATA_PROCESSING_APPROVED", "NOVA_TTS_DATA_PROCESSING_APPROVED")
KNOWN = GEMINI + NOVA


def _read(path):
    values = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.strip().startswith("#"):
            values[name.strip()] = value.strip().strip("\"'")
    return values


def _problems(values, names):
    out = []
    for name in names:
        value = values.get(name, "")
        if name in APPROVALS:
            if value.lower() != "true":
                out.append("%s is not true" % name)
        elif not value:
            out.append("%s missing or empty" % name)
    return out


def report(path):
    """{"path", "found", "readable", "set", "empty", "other", "gemini", "nova", "hint"}.

    set/empty: biến đã biết có/không có giá trị. other: số biến khác (không nêu tên). gemini/nova: danh sách vấn đề
    (rỗng nghĩa là đủ điều kiện bật).
    """
    path = Path(path)
    out = {"path": str(path), "found": path.is_file(), "readable": False, "set": [], "empty": [], "other": 0,
           "gemini": ["no .env file"], "nova": ["no .env file"], "hint": ""}
    if not out["found"]:
        # Windows hay ẩn đuôi: Notepad lưu ".env" thành ".env.txt".
        if path.with_name(path.name + ".txt").is_file():
            out["hint"] = "found '%s.txt': rename it to '%s' (Windows hides the .txt extension)" % (path.name, path.name)
        return out
    try:
        values = _read(path)
    except (OSError, UnicodeError) as exc:
        out["gemini"] = out["nova"] = ["cannot read the file (%s)" % type(exc).__name__]
        return out
    out.update(readable=True, set=[n for n in KNOWN if values.get(n)], empty=[n for n in KNOWN if n in values and not values[n]],
               other=len([n for n in values if n not in KNOWN]), gemini=_problems(values, GEMINI), nova=_problems(values, NOVA))
    return out


def log_report(log, path):
    r = report(path)
    if not r["found"]:
        log.warning(".env: NOT FOUND at %s%s. Gemini and NOVA are OFF; signing, avatar, symptoms and offline voice still work.",
                    r["path"], (" (" + r["hint"] + ")") if r["hint"] else "")
        return r
    if not r["readable"]:
        log.warning(".env: FOUND at %s but %s. Gemini and NOVA are OFF.", r["path"], r["gemini"][0])
        return r
    log.info(".env: FOUND at %s. Known variables with a value: %s; empty: %s; other variables: %d (names and values not logged)",
             r["path"], ", ".join(r["set"]) or "none", ", ".join(r["empty"]) or "none", r["other"])
    for label, problems in (("Gemini", r["gemini"]), ("NOVA voice", r["nova"])):
        if problems:
            log.warning("%s config: INCOMPLETE, feature OFF (%s)", label, "; ".join(problems))
        else:
            log.info("%s config: complete (key present, approval true)", label)
    return r


def console_line(path):
    """Một dòng tiếng Việt cho cửa sổ của exe."""
    r = report(path)
    if not r["found"]:
        extra = (" Thấy tệp '%s.txt': hãy đổi tên thành '%s' (Windows ẩn đuôi .txt)." % (Path(path).name, Path(path).name)) if r["hint"] else ""
        return "Tệp .env: KHÔNG thấy tại %s. Gemini và giọng NOVA tắt; ký hiệu, avatar, giọng đọc offline vẫn chạy.%s" % (r["path"], extra)
    if not r["readable"]:
        return "Tệp .env: thấy tại %s nhưng không đọc được. Gemini và giọng NOVA tắt." % r["path"]
    state = lambda problems: "đủ" if not problems else "thiếu (%s)" % "; ".join(problems)
    return "Tệp .env: TÌM THẤY tại %s. Gemini: %s. Giọng NOVA: %s." % (r["path"], state(r["gemini"]), state(r["nova"]))
