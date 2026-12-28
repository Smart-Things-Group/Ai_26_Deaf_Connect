"""Tạo server/language/vsl_sentences.json (câu mẫu NNKH cho vsl_order.py) từ bản tải tudienngonngukyhieu.com.

Nguồn: inputs/Tư liệu ngôn ngữ ký hiệu/tai_ve_tu_link/tudienngonngukyhieu/cau_nnkh.json (crawl_cau.py, cùng thư mục).
Chỉ giữ câu có cả câu tiếng Việt và phần "Dịch nghĩa theo Ngôn Ngữ Ký Hiệu".

    python -m server.tools.import_vsl_sentences            (chạy trong jetson/)
"""
import json
import sys
import unicodedata
from datetime import date
from pathlib import Path

JETSON = Path(__file__).resolve().parents[2]
SOURCE = JETSON.parent / "inputs" / "Tư liệu ngôn ngữ ký hiệu" / "tai_ve_tu_link" / "tudienngonngukyhieu" / "cau_nnkh.json"
TARGET = JETSON / "server" / "language" / "vsl_sentences.json"


def clean(text):
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def main(source=SOURCE, target=TARGET):
    rows = json.loads(Path(source).read_text(encoding="utf-8"))
    sentences, seen = [], set()
    for row in rows:
        vi, nnkh = clean(row.get("sentence")), clean(row.get("nnkh_gloss"))
        if not vi or not nnkh or "|" not in nnkh or row.get("id") is None or (vi, nnkh) in seen:
            continue
        seen.add((vi, nnkh))
        sentences.append({"id": int(row["id"]), "vi": vi, "nnkh": nnkh, "url": row.get("url", "")})
    sentences.sort(key=lambda s: s["id"])
    out = {"source": "tudienngonngukyhieu.com, mục Câu: \"Dịch nghĩa theo Ngôn Ngữ Ký Hiệu\"",
           "imported": date.today().isoformat(),
           "note": "Câu mẫu do từ điển công bố, chưa được người dịch VSL của dự án duyệt. Dùng làm ví dụ ngữ pháp cho "
                   "Gemini sắp thứ tự ký hiệu (server/language/vsl_order.py).",
           "count": len(sentences), "sentences": sentences}
    Path(target).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(sentences), "sentences ->", target)


if __name__ == "__main__":
    main(*sys.argv[1:])
