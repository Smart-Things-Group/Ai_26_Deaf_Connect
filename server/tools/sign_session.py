"""Buổi ký thử có nhịp cố định, rồi chấm từng lần ký từ logs/trace.jsonl.

1) Chạy (trên Jetson, trong lúc server và camera đang chạy):
    python -m server.tools.sign_session run                 # K01..K12, mỗi ký hiệu 2 lần, mỗi lần 5 giây
    python -m server.tools.sign_session run --repeat 2 --seconds 5 --signs K01,K02,K07
   Đếm ngược 5 giây, rồi mỗi ô thời gian in ký hiệu cần ký. Ghi kế hoạch kèm mốc giờ vào logs/session_*.json.
   Trong mỗi ô: tay buông, ký TRỌN một lần, rồi buông tay đứng yên tới ô sau.
2) Chấm:
    python -m server.tools.sign_session score               # buổi gần nhất
    python -m server.tools.sign_session score --file logs/session_YYYYmmdd_HHMMSS.json

Một từ thuộc ô k nếu hiện trong [đầu ô + 0,3 s, cuối ô + 1,2 s): từ thường hiện khoảng 0,5-1 s sau khi ký xong.
Nếu rơi vào phần chồng với ô sau, từ được tính cho ô có ký hiệu trùng nhãn. Đây là ký thật nhưng cùng người,
cùng chỗ: không phải đánh giá độc lập.
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

from ..config import ROOT
from .trace_report import meanings, read

LOGS = ROOT / "logs"
LABELS = ["K%02d" % i for i in range(1, 13)]
EARLY_MS, LATE_MS = 300, 1200


def run(args):
    signs = args.signs.split(",") if args.signs else LABELS
    names = meanings()
    plan = [sign for sign in signs for _ in range(args.repeat)]
    print("Buổi ký: %d ký hiệu × %d lần, %g giây mỗi lần (%d giây). Đứng giữa khung, tay ngang ngực."
          % (len(signs), args.repeat, args.seconds, len(plan) * args.seconds))
    for n in range(5, 0, -1):
        print("  bắt đầu sau %d…" % n, flush=True)
        time.sleep(1)
    start = time.time()
    slots = []
    for k, sign in enumerate(plan):
        at = start + k * args.seconds
        delay = at - time.time()
        if delay > 0:
            time.sleep(delay)
        slots.append({"index": k + 1, "label": sign, "start_ms": int(at * 1000), "end_ms": int((at + args.seconds) * 1000)})
        print("\a[%2d/%d] %s  %-12s (lần %d)" % (k + 1, len(plan), sign, names.get(sign, ""), plan[:k + 1].count(sign)),
              flush=True)
    time.sleep(max(0, start + len(plan) * args.seconds - time.time()) + 2)
    path = LOGS / time.strftime("session_%Y%m%d_%H%M%S.json", time.localtime(start))
    LOGS.mkdir(exist_ok=True)
    path.write_text(json.dumps({"seconds": args.seconds, "slots": slots}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Xong. Đã lưu %s. Chấm: python -m server.tools.sign_session score" % path)


def score(args):
    path = Path(args.file) if args.file else max(LOGS.glob("session_*.json"), default=None, key=lambda p: p.stat().st_mtime)
    if not path or not path.is_file():
        sys.exit("Không thấy file buổi ký (logs/session_*.json). Chạy: python -m server.tools.sign_session run")
    slots = json.loads(path.read_text(encoding="utf-8"))["slots"]
    rows = read(str(LOGS / "trace.jsonl"), slots[0]["start_ms"] - 5000)
    words = [r for r in rows if r["event"] == "word_accepted" and r["wall_ms"] < slots[-1]["end_ms"] + LATE_MS]
    steps = [r for r in rows if r["event"] == "step"]
    frames = [r for r in rows if r["event"] == "frame"]
    names = meanings()
    name = lambda label: "%s %s" % (label, names.get(label, "")) if label else "-"

    got = defaultdict(list)
    for w in words:
        hits = [s for s in slots if s["start_ms"] + EARLY_MS <= w["wall_ms"] < s["end_ms"] + LATE_MS]
        if not hits:
            continue
        same = [s for s in hits if s["label"] == w["label"]]
        got[(same or hits)[0]["index"]].append(w["label"])

    def best_score(slot):
        """Điểm cao nhất của chính ký hiệu cần ký trong ô (chỉ có khi trace có trường best)."""
        values = [s.get("top_probability") or 0.0 for s in steps
                  if s.get("best") == slot["label"] and slot["start_ms"] <= s["wall_ms"] < slot["end_ms"] + LATE_MS]
        return max(values) if values else None

    def hands(slot):
        """% ảnh trong ô thấy 2 tay / 1 tay / 0 tay. Ký hiệu hai tay mà chỉ thấy 1 tay: tay ra khỏi khung."""
        fs = [f for f in frames if slot["start_ms"] <= f["wall_ms"] < slot["end_ms"]]
        if not fs:
            return "không có ảnh"
        two = sum(1 for f in fs if f.get("left") and f.get("right"))
        one = sum(1 for f in fs if bool(f.get("left")) != bool(f.get("right")))
        return "%3d%% / %3d%% / %3d%%" % (100 * two // len(fs), 100 * one // len(fs), 100 * (len(fs) - two - one) // len(fs))

    print("Buổi ký %s (%d lần ký)\n" % (path.name, len(slots)))
    print("  #   cần ký           kết quả        từ hiện ra                điểm  tay 2 / 1 / 0")
    per = defaultdict(lambda: [0, 0, 0, 0])  # đúng, bỏ lỡ, nhầm, tổng
    wrong_total = 0
    for s in slots:
        shown = got.get(s["index"], [])
        ok = s["label"] in shown
        wrong = [w for w in shown if w != s["label"]]
        wrong_total += len(wrong)
        result = "ĐÚNG" if ok else ("NHẦM" if wrong else "bỏ lỡ")
        p = best_score(s)
        per[s["label"]][0 if ok else (2 if wrong else 1)] += 1
        per[s["label"]][3] += 1
        print("  %2d  %-16s %-14s %-25s %-5s %s" % (s["index"], name(s["label"]), result,
                                                   ", ".join(name(w) for w in shown) or "-",
                                                   "%.2f" % p if p is not None else "-", hands(s)))
    total = len(slots)
    correct = sum(v[0] for v in per.values())
    print("\nTổng: đúng %d/%d (%d%%), bỏ lỡ %d, nhầm %d; từ thừa/sai hiện ra %d"
          % (correct, total, 100 * correct // total, sum(v[1] for v in per.values()), sum(v[2] for v in per.values()),
             wrong_total))
    print("Theo ký hiệu (đúng/tổng):", ", ".join("%s %d/%d" % (k, v[0], v[3]) for k, v in sorted(per.items())))
    print("Ghi chú: 'điểm' là điểm cao nhất của ký hiệu cần ký; < 0,70 là bộ quét thấy đúng nhưng chưa đủ ngưỡng.")
    print("'tay 2/1/0': % ảnh thấy hai tay / một tay / không tay. Ký hiệu hai tay (Cấp cứu, Bác sĩ...) mà phần lớn")
    print("chỉ thấy 1 tay là tay đã ra khỏi khung dọc: lùi xa camera hoặc đứng giữa khung.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="đếm ngược và nhắc ký hiệu theo nhịp")
    r.add_argument("--signs", help="danh sách nhãn, ví dụ K01,K02 (mặc định K01..K12)")
    r.add_argument("--repeat", type=int, default=2)
    r.add_argument("--seconds", type=float, default=5)
    s = sub.add_parser("score", help="chấm buổi ký gần nhất từ trace")
    s.add_argument("--file")
    args = parser.parse_args()
    (run if args.command == "run" else score)(args)


if __name__ == "__main__":
    main()
