"""Chọn lại bộ quét V11 trên bản ghi từ record.py. Dùng ĐÚNG _label/decode của server (DecoderConfig).

python select_scanner.py rec_portrait.pkl out.json
Tiêu chí và không gian cấu hình: docs/evidence/scanner_reselect_2026_12_04/criteria.md
"""
import itertools
import json
import pickle
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, "D:/Projects/deaf_connnect_viet_nam/main/DeafConnect/jetson")
from server.recognition.rolling_decoder import LOCKED, DecoderConfig, RollingDecoder  # noqa: E402

LABELS = tuple("K%02d" % i for i in range(1, 13)) + ("UNKNOWN",)
MODES = ("mean", "max", "second")
THRESHOLDS = (.5, .6, .7, .8, .9, .97)
STABLE = (1, 2, 3, 4)
SETTLE = (0, 3, 5)
HANDS = (0.0, .5, .8)
MAXLEN = (2.0, 1.5, 1.1)
RATES = ("mp15", "mp30")
CAP = .05
ROWS = None


def load(path):
    # Pickle an toàn ở đây: file do chính record.py tạo ra trong scratchpad của phiên này, không phải dữ liệu bên ngoài.
    global ROWS
    ROWS = pickle.load(open(path, "rb"))


def labels_for(events, mode, threshold, hands, maxlen):
    """Nhãn ở từng bước (hoặc reset) với cách gộp này; dùng _label của server."""
    d = RollingDecoder(None, LABELS, config=DecoderConfig(mode=mode, threshold=threshold))
    out = []
    for e in events:
        if e[0] == "r":
            out.append(None)
            continue
        _, now, scores = e
        kept = [s for s in scores if s[0] <= maxlen + 1e-6 and s[2] + 1e-6 >= hands]
        out.append((now, d._label(kept)[0]))
    return out


def decode(seq, stable, settle):
    d = RollingDecoder(None, LABELS, config=DecoderConfig(stable=stable, settle=settle))
    shown = []
    for item in seq:
        if item is None:
            d.reset()
            continue
        sign = d.decode(item[1], item[0])
        if sign:
            shown.append(sign.label)
    return shown


def evaluate(key):
    """Kết quả (đúng/không, UNKNOWN thành từ) của mọi video cho mọi (stable, settle) ở cách gộp `key`."""
    mode, threshold, hands, maxlen = key
    res = defaultdict(list)
    for rate, label, _, _, vid, person, events in ROWS:
        seq = labels_for(events, mode, threshold, hands, maxlen)
        for stable, settle in itertools.product(STABLE, SETTLE):
            shown = decode(seq, stable, settle)
            hit = bool(shown) if label == "UNKNOWN" else shown == [label]
            res[(stable, settle)].append((rate, person, label, hit))
    return {(mode, threshold, stable, settle, hands, maxlen): v for (stable, settle), v in res.items()}


def summary(rows, keep=lambda person: True):
    """{rate: (đúng, số ký hiệu, UNKNOWN thành từ, số UNKNOWN)}"""
    out = {}
    for rate in RATES:
        sel = [r for r in rows if r[0] == rate and keep(r[1])]
        signs = [r for r in sel if r[2] != "UNKNOWN"]
        unk = [r for r in sel if r[2] == "UNKNOWN"]
        out[rate] = (sum(r[3] for r in signs), len(signs), sum(r[3] for r in unk), len(unk))
    return out


def locked_key():
    return (LOCKED.mode, LOCKED.threshold, LOCKED.stable, LOCKED.settle, LOCKED.min_hand_fraction, LOCKED.max_length_s)


def distance(key):
    return sum(a != b for a, b in zip(key, locked_key()))


def choose(table, keep):
    """Tiêu chí chốt trước: UNKNOWN <= 5% ở cả hai tốc độ; nhiều đúng nhất; hoà thì ít nhận nhầm, rồi gần V11."""
    best = None
    for key, rows in table.items():
        s = summary(rows, keep)
        if any(s[r][2] > CAP * s[r][3] for r in RATES):
            continue
        rank = (sum(s[r][0] for r in RATES), -sum(s[r][2] for r in RATES), -distance(key))
        if best is None or rank > best[0]:
            best = (rank, key)
    return best[1] if best else None


def best_any(table, keep):
    return max(table, key=lambda k: (sum(summary(table[k], keep)[r][0] for r in RATES), -distance(k)))


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    keys = list(itertools.product(MODES, THRESHOLDS, HANDS, MAXLEN))
    table = {}
    with ProcessPoolExecutor(8, initializer=load, initargs=(src,)) as pool:
        for part in pool.map(evaluate, keys, chunksize=2):
            table.update(part)
    load(src)
    people = sorted({r[5] for r in ROWS})
    lk = locked_key()
    report = {"configs": len(table), "locked": summary(table[lk])}
    print("cấu hình:", len(table), "| V11 khoá:", report["locked"])
    nested = {r: [0, 0, 0, 0] for r in RATES}
    report["folds"] = []
    for person in people:
        key = choose(table, lambda p: p != person)
        s = summary(table[key], lambda p: p == person)
        for r in RATES:
            nested[r] = [a + b for a, b in zip(nested[r], s[r])]
        report["folds"].append({"test": person, "chosen": key, "result": s,
                                "locked": summary(table[lk], lambda p: p == person)})
        print(" người", person, "chọn trên 4 người còn lại:", key, "->", s)
    report["nested"] = nested
    print("LỒNG NHAU (người được chấm không dùng để chọn):", nested)
    final = choose(table, lambda p: True)
    report["final"] = {"key": final, "in_sample": summary(table[final])}
    print("CẤU HÌNH CHỌN TRÊN CẢ 5 NGƯỜI:", final, summary(table[final]))
    over = best_any(table, lambda p: True)
    report["best_ignoring_cap"] = {"key": over, "in_sample": summary(table[over])}
    print("tốt nhất nếu bỏ trần (chỉ báo, không dùng):", over, summary(table[over]))
    json.dump(report, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=list)
