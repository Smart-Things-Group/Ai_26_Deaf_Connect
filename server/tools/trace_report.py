"""Đọc logs/trace.jsonl và tóm tắt vì sao ký hiệu ra hoặc không ra từ.

    python -m server.tools.trace_report               # 10 phút gần nhất
    python -m server.tools.trace_report --minutes 30  # 30 phút gần nhất
    python -m server.tools.trace_report --near 0.4    # mức "suýt đạt" (mặc định 0,4; ngưỡng V11 là 0,7)

Báo: tốc độ server xử lý ảnh, ảnh bị bỏ, tỉ lệ thấy tay, các từ đã nhận, và các lần "suýt nhận"
(ký hiệu có điểm cao nhất nhưng dưới ngưỡng, không ra từ). Chỉ đọc file, không đổi gì.
Dòng "suýt nhận" cần trace có trường "best" (server từ 04-12-2026 trở đi).
"""
import argparse
import json
import statistics
import time
from collections import Counter
from pathlib import Path

from ..config import MODELS_PATH, ROOT
from ..recognition.rolling_decoder import LOCKED

GAP_MS = 400  # hai bước cách nhau quá mức này thì tính là hai lần suýt nhận khác nhau


def meanings():
    try:
        data = json.loads((Path(MODELS_PATH) / "k12_v11" / "candidate_metadata.json").read_text(encoding="utf-8"))
        return data.get("meanings", {})
    except (OSError, ValueError):
        return {}


def read(path, since_ms):
    files = sorted(Path(path).parent.glob(Path(path).name + ".*"), reverse=True) + [Path(path)]
    rows = []
    for file in files:
        if not file.is_file():
            continue
        with open(file, encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row.get("wall_ms", 0) >= since_ms:
                    rows.append(row)
    rows.sort(key=lambda r: r.get("mono_ms", 0))
    return rows


def clock(wall_ms):
    return time.strftime("%H:%M:%S", time.localtime(wall_ms / 1000))


def near_misses(steps, accepted, near):
    """Chuỗi bước liên tiếp không ra từ nhưng cùng một ký hiệu đứng đầu với điểm >= near."""
    out, run = [], None
    for step in steps:
        best, p = step.get("best"), step.get("top_probability") or 0.0
        candidate = step.get("label") is None and best and p >= near
        if candidate and run and run["best"] == best and step["mono_ms"] - run["end"] <= GAP_MS:
            run["end"], run["max"], run["steps"] = step["mono_ms"], max(run["max"], p), run["steps"] + 1
            continue
        if run:
            out.append(run)
        run = {"best": best, "start": step["mono_ms"], "end": step["mono_ms"], "max": p, "steps": 1,
               "wall": step["wall_ms"]} if candidate else None
    if run:
        out.append(run)
    # Bỏ những lần ngay trước/sau khi chính ký hiệu đó được nhận (đó là lúc điểm đang lên hoặc xuống).
    return [r for r in out if not any(a["label"] == r["best"] and r["start"] - 1500 <= a["mono_ms"] <= r["end"] + 1500
                                      for a in accepted)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trace", default=str(ROOT / "logs" / "trace.jsonl"))
    parser.add_argument("--minutes", type=float, default=10)
    parser.add_argument("--near", type=float, default=0.4)
    args = parser.parse_args()
    names = meanings()
    name = lambda label: "%s %s" % (label, names.get(label, "")) if label else "?"
    rows = read(args.trace, int(time.time() * 1000 - args.minutes * 60000))
    if not rows:
        print("Không có trace trong %g phút gần nhất (%s)." % (args.minutes, args.trace))
        return
    frames = [r for r in rows if r["event"] == "frame"]
    unused = Counter(r.get("reason") for r in rows if r["event"] == "frame_unused")
    steps = [r for r in rows if r["event"] == "step"]
    accepted = [r for r in rows if r["event"] == "word_accepted"]
    no_word = [r for r in rows if r["event"] == "segment_rejected"]
    print("Trace %s → %s (%d dòng)" % (clock(rows[0]["wall_ms"]), clock(rows[-1]["wall_ms"]), len(rows)))

    print("\n== Tốc độ xử lý trên server")
    if len(frames) > 1:
        span = (frames[-1]["mono_ms"] - frames[0]["mono_ms"]) / 1000
        gaps = [b["mono_ms"] - a["mono_ms"] for a, b in zip(frames, frames[1:]) if b["mono_ms"] - a["mono_ms"] < 1000]
        seen = sum(1 for f in frames if f.get("left") or f.get("right"))
        print("  ảnh xử lý: %d trong %.0f s ≈ %.1f ảnh/giây; khoảng cách trung vị %.0f ms (cần ≤ 66 ms)"
              % (len(frames), span, len(frames) / span if span else 0, statistics.median(gaps) if gaps else 0))
        print("  thấy tay: %d%% số ảnh" % (100 * seen // len(frames)))
    print("  ảnh bị bỏ:", dict(unused) or "không có",
          "(replaced_by_newer: server bận nên ảnh mới thay ảnh cũ; stale: ảnh đến trễ > 500 ms)")

    print("\n== Từ đã nhận (%d)" % len(accepted))
    for a in accepted:
        print("  %s  %s" % (clock(a["wall_ms"]), name(a["label"])))

    misses = near_misses(steps, accepted, args.near)
    if steps and not any("best" in s for s in steps):
        print("\n== Suýt nhận: trace cũ chưa có trường 'best' (cập nhật server rồi ký lại)")
    else:
        print("\n== Suýt nhận: điểm cao nhất ≥ %.2f nhưng < ngưỡng %.2f, không ra từ (%d lần)"
              % (args.near, LOCKED.threshold, len(misses)))
        for m in misses:
            print("  %s  %-16s điểm cao nhất %.2f, kéo dài %.2f s (%d bước)"
                  % (clock(m["wall"]), name(m["best"]), m["max"], (m["end"] - m["start"]) / 1000 + 0.15, m["steps"]))
        by_sign = Counter(m["best"] for m in misses)
        if by_sign:
            print("  theo ký hiệu:", ", ".join("%s: %d" % (name(k), v) for k, v in by_sign.most_common()))
    print("\n== Có cử động ký nhưng không ra từ (bộ tách đoạn báo): %d" % len(no_word))
    for r in no_word[-10:]:
        print("  %s  dài %.1f s, lý do %s" % (clock(r["wall_ms"]), (r["source_end_ms"] - r["source_start_ms"]) / 1000,
                                            r.get("reason")))


if __name__ == "__main__":
    main()
