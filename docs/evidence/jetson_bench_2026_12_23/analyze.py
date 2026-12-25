"""Tổng hợp số đo Jetson 23-12-2026 từ raw/: bảng số (summary.json) và biểu đồ PNG.

    python analyze.py          # chạy trong thư mục này; cần numpy, matplotlib

Chỉ đọc raw/, không sửa file gốc.
"""
import datetime as dt
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
RAW = HERE / "raw"
BLUE, GRAY, TEXT, TEXT2 = "#257de0", "#9c9c9c", "#191919", "#666666"


def pct(values, q):
    return round(float(np.percentile(values, q)), 1) if len(values) else None


def tegrastats():
    rows = []
    pattern = re.compile(r"(\S+ \S+) RAM (\d+)/(\d+)MB.*?CPU \[([^\]]+)\].*?GR3D_FREQ (\d+)%.*?CPU@([\d.]+)C.*?GPU@([\d.]+)C.*?tj@([\d.]+)C")
    for line in (RAW / "tegrastats.log").read_text(encoding="utf-8", errors="replace").splitlines():
        m = pattern.match(line)
        if not m:
            continue
        cpus = [c.split("%@") for c in m.group(4).split(",")]
        rows.append({"t": dt.datetime.strptime(m.group(1), "%m-%d-%Y %H:%M:%S"), "ram": int(m.group(2)), "ram_total": int(m.group(3)),
                     "cpu": sum(int(c[0]) for c in cpus) / len(cpus), "freq_max": max(int(c[1]) for c in cpus),
                     "gpu": int(m.group(5)), "t_cpu": float(m.group(6)), "t_gpu": float(m.group(7)), "tj": float(m.group(8)),
                     "power": "VDD_IN" in line})
    return rows


def window(rows, a, b):
    return [r for r in rows if a <= r["t"] <= b]


def describe(rows):
    return {"samples": len(rows), "ram_mb_min": min(r["ram"] for r in rows), "ram_mb_max": max(r["ram"] for r in rows),
            "cpu_pct_mean": round(float(np.mean([r["cpu"] for r in rows])), 1), "cpu_pct_max": round(max(r["cpu"] for r in rows), 1),
            "gpu_pct_max": max(r["gpu"] for r in rows), "cpu_temp_c_first": rows[0]["t_cpu"],
            "cpu_temp_c_max": max(r["t_cpu"] for r in rows), "cpu_temp_c_last": rows[-1]["t_cpu"], "tj_c_max": max(r["tj"] for r in rows),
            "busy_samples_below_max_freq": sum(1 for r in rows if r["cpu"] > 30 and r["freq_max"] < 1510),
            "power_rail_present": any(r["power"] for r in rows)}


def iphone():
    events = [json.loads(line) for line in (RAW / "05_iphone_trace_1518_1525.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    sessions = Counter(e.get("session") for e in events if e["event"] == "frame")
    main = sessions.most_common(1)[0][0]
    ev = [e for e in events if e.get("session") == main or (e["event"] == "gemini_finished")]
    frames = [e for e in ev if e["event"] == "frame"]
    unused = [e for e in ev if e["event"] == "frame_unused"]
    span_s = (frames[-1]["mono_ms"] - frames[0]["mono_ms"]) / 1000
    sources = np.array([f["source_ms"] for f in frames])
    boundary_to_word, boundary_gap, word_to_sentence = [], [], []
    words = {}
    for e in ev:
        if e["event"] == "word_accepted":
            # khung đầu tiên chụp tại/sau mốc kết thúc động tác (mốc do bộ phân đoạn đặt, theo đồng hồ của máy chụp)
            k = int(np.searchsorted(sources, e["source_boundary_ms"]))
            if k < len(frames):
                f = frames[k]
                boundary_gap.append(f["source_ms"] - e["source_boundary_ms"])
                boundary_to_word.append(e["mono_ms"] - f["received_ms"])
            words.setdefault(e["phrase"], e["mono_ms"])
        if e["event"] == "sentence" and e["phrase"] in words:
            word_to_sentence.append(e["mono_ms"] - words[e["phrase"]])
    gemini = [e["duration_ms"] for e in ev if e["event"] == "gemini_finished" and e.get("ok")]
    return {"session": main[:8], "span_s": round(span_s, 1), "frames_received": len(frames) + len(unused),
            "frames_processed": len(frames), "frames_unused": len(unused), "unused_reasons": dict(Counter(u["reason"] for u in unused)),
            "received_per_s": round((len(frames) + len(unused)) / span_s, 1), "processed_per_s": round(len(frames) / span_s, 1),
            "queue_ms_p50": pct([f["started_ms"] - f["received_ms"] for f in frames], 50),
            "queue_ms_p95": pct([f["started_ms"] - f["received_ms"] for f in frames], 95),
            "frame_ms_p50": pct([f["mono_ms"] - f["started_ms"] for f in frames], 50),
            "frame_ms_p95": pct([f["mono_ms"] - f["started_ms"] for f in frames], 95),
            "boundary_to_word_n": len(boundary_to_word), "boundary_to_word_ms_p50": pct(boundary_to_word, 50),
            "boundary_to_word_ms_p95": pct(boundary_to_word, 95), "boundary_frame_gap_ms_max": pct(boundary_gap, 100),
            "word_to_sentence_n": len(word_to_sentence), "word_to_sentence_ms_p50": pct(word_to_sentence, 50),
            "word_to_sentence_ms_p95": pct(word_to_sentence, 95),
            "gemini_n": len(gemini), "gemini_ms_p50": pct(gemini, 50), "gemini_ms_p95": pct(gemini, 95), "gemini_ms_max": pct(gemini, 100),
            "words": [e["label"] for e in ev if e["event"] == "word_accepted"]}


def load_runs():
    runs = []
    for i in range(1, 31):
        r = json.loads((RAW / ("06_load_%d.json" % i)).read_text(encoding="utf-8"))["results"][0]
        runs.append({"run": i, "fps": r["frames_per_s"], "p50": r["ms_p50"], "p95": r["ms_p95"], "max": r["ms_max"],
                     "mtime": (RAW / ("06_load_%d.json" % i)).stat().st_mtime})
    return runs


def style(ax, ylabel):
    ax.set_ylabel(ylabel, color=TEXT2)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#cccccc")
    ax.tick_params(colors=TEXT2)


def charts(rows, runs, start, end):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=150)
    ax.plot([r["run"] for r in runs], [r["fps"] for r in runs], color=BLUE, linewidth=2, marker="o", markersize=4)
    ax.axhline(12, color=GRAY, linewidth=1, linestyle="--")
    ax.text(30.4, 12, "tiêu chí ≥ 12 ảnh/s\n(khi có người ký)", color=TEXT2, va="center", fontsize=8)
    ax.set_ylim(0, 20)
    ax.set_xlabel("Lượt chạy (1200 ảnh/lượt, 15:28–16:25)", color=TEXT2)
    style(ax, "Ảnh xử lý/giây")
    ax.set_title("Tải liên tục 56,6 phút, A6, camera USB, không có người ký", color=TEXT, fontsize=10, loc="left")
    fig.tight_layout()
    fig.savefig(HERE / "load_fps.png")
    plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(8, 7), dpi=150, sharex=True)
    t = [r["t"] for r in rows]
    for ax, key, label in zip(axes, ("t_cpu", "ram", "cpu"), ("Nhiệt độ CPU (°C)", "RAM toàn máy (MB)", "CPU trung bình 6 nhân (%)")):
        ax.plot(t, [r[key] for r in rows], color=BLUE, linewidth=1)
        ax.axvspan(start, end, color="#eef4fc", zorder=0)
        style(ax, label)
    axes[0].set_ylim(40, 70)
    axes[1].set_ylim(0, 7451)
    axes[2].set_ylim(0, 100)
    axes[0].text(start, 68, " tải liên tục", color=TEXT2, fontsize=8, va="top")
    axes[0].set_title("Jetson Orin 23-12-2026, ghi mỗi giây (tegrastats)", color=TEXT, fontsize=10, loc="left")
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    axes[2].set_xlabel("Giờ", color=TEXT2)
    fig.tight_layout()
    fig.savefig(HERE / "timeline.png")
    plt.close(fig)


def main():
    rows = tegrastats()
    start = dt.datetime.fromisoformat((RAW / "06_load_start.txt").read_text().strip()).replace(tzinfo=None)
    end = dt.datetime.fromisoformat((RAW / "06_load_end.txt").read_text().strip()).replace(tzinfo=None)
    runs = load_runs()
    fps = [r["fps"] for r in runs]
    summary = {
        "tegrastats_all": describe(rows) | {"first": str(rows[0]["t"]), "last": str(rows[-1]["t"])},
        "load": describe(window(rows, start, end)) | {
            "start": str(start), "end": str(end), "minutes": round((end - start).total_seconds() / 60, 1), "runs_ok": len(runs),
            "fps_min": min(fps), "fps_mean": round(float(np.mean(fps)), 1), "fps_max": max(fps),
            "ms_p50_range": [min(r["p50"] for r in runs), max(r["p50"] for r in runs)],
            "ms_p95_range": [min(r["p95"] for r in runs), max(r["p95"] for r in runs)]},
        "iphone_session": iphone(),
    }
    (HERE / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    charts(rows, runs, start, end)
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
