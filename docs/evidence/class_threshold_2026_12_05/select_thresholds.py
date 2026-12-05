"""Chọn ngưỡng riêng cho từng lớp trên bản ghi điểm cửa sổ của phương án A (record.py). Tiêu chí: criteria.md.

python select_thresholds.py rec_portrait.pkl out.json
Tính nhanh: mỗi bước lấy (ký hiệu điểm cao nhất, điểm, có phải luật ghép) từ _label THẬT của server một lần; sau đó
đổi ngưỡng chỉ là so sánh. Cuối cùng chạy lại ngưỡng đã chọn qua _label thật để kiểm tra phép tính nhanh.
"""
import json
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, "D:/Projects/deaf_connnect_viet_nam/main/DeafConnect/jetson")
from server.recognition.rolling_decoder import LOCKED, DecoderConfig, RollingDecoder  # noqa: E402

SIGNS = tuple("K%02d" % i for i in range(1, 13))
LABELS = SIGNS + ("UNKNOWN",)
VALUES = (.4, .5, .6, .7, .8, .9)
RATES = ("mp15", "mp30")
SELECT_CAP, PASS_UNK, PASS_WRONG = .035, 10, 15
PASSES = 3


def steps_of(events):
    """[(now, nhãn cao nhất, điểm, luật ghép) | None khi reset] theo _label của server."""
    low = RollingDecoder(None, LABELS, config=DecoderConfig(threshold=0.0))
    high = RollingDecoder(None, LABELS, config=DecoderConfig(threshold=1.01))  # chỉ luật ghép mới vượt được
    out = []
    for e in events:
        if e[0] == "r":
            out.append(None)
            continue
        _, now, scores = e
        label, p = low._label(scores)
        out.append((now, label, p, high._label(scores)[0] is not None) if label else (now, None, 0.0, False))
    return out


def prepare(row):
    rate, label, _, _, vid, person, events = row
    return rate, person, label, vid, steps_of(events)


def shown_for(steps, thresholds):
    d = RollingDecoder(None, LABELS, config=LOCKED)
    shown = []
    for s in steps:
        if s is None:
            d.reset()
            continue
        now, label, p, compound = s
        if label and not compound and p < thresholds.get(label, .7):
            label = None
        sign = d.decode(label, now)
        if sign:
            shown.append(sign.label)
    return shown


ROWS = None


def score(thresholds, keep=lambda person: True):
    """{rate: [đúng, số ký hiệu, nhận nhầm, UNKNOWN thành từ, số UNKNOWN]}"""
    out = {r: [0, 0, 0, 0, 0] for r in RATES}
    for rate, person, label, _, steps in ROWS:
        if not keep(person):
            continue
        shown, c = shown_for(steps, thresholds), out[rate]
        if label == "UNKNOWN":
            c[3] += bool(shown)
            c[4] += 1
        else:
            c[0] += shown == [label]
            c[1] += 1
            c[2] += sum(x != label for x in shown)
    return out


def rank(s, thresholds):
    if any(s[r][3] > SELECT_CAP * s[r][4] for r in RATES):
        return None
    return (sum(s[r][0] for r in RATES), -sum(s[r][3] for r in RATES), -sum(s[r][2] for r in RATES),
            -sum(abs(v - .7) for v in thresholds.values()))


def choose(keep):
    """Dò từng lớp (tối đa 3 vòng), theo đúng criteria.md."""
    current = {label: .7 for label in SIGNS}
    best = rank(score(current, keep), current)
    for _ in range(PASSES):
        changed = False
        for label in SIGNS:
            for value in VALUES:
                trial = dict(current, **{label: value})
                r = rank(score(trial, keep), trial)
                if r is not None and (best is None or r > best):
                    best, current, changed = r, trial, True
        if not changed:
            break
    return current


def fold(person):
    return person, choose(lambda p: p != person)


def init(path):
    global ROWS
    # Pickle an toàn: file do chính record.py tạo trong scratchpad của phiên này.
    rows = pickle.load(open(path, "rb"))
    ROWS = [prepare(r) for r in rows]


def check_real(thresholds):
    """Chạy ngưỡng qua _label thật của server (không dùng phép tính nhanh)."""
    config = DecoderConfig(class_thresholds=tuple(sorted(thresholds.items())))
    rows = pickle.load(open(SRC, "rb"))
    out = {r: [0, 0] for r in RATES}
    for rate, label, _, _, vid, person, events in rows:
        d = RollingDecoder(None, LABELS, config=config)
        shown = []
        for e in events:
            if e[0] == "r":
                d.reset()
                continue
            sign = d.decode(d._label(e[2])[0], e[1])
            if sign:
                shown.append(sign.label)
        if label != "UNKNOWN":
            out[rate][0] += shown == [label]
        else:
            out[rate][1] += bool(shown)
    return out


if __name__ == "__main__":
    SRC, dst = sys.argv[1], sys.argv[2]
    init(SRC)
    people = sorted({r[1] for r in ROWS})
    base = {label: .7 for label in SIGNS}
    report = {"v11": score(base)}
    print("V11 (mọi lớp 0,7):", report["v11"])
    with ProcessPoolExecutor(5, initializer=init, initargs=(SRC,)) as pool:
        chosen = dict(pool.map(fold, people))
    nested = {r: [0] * 5 for r in RATES}
    report["folds"] = []
    for person in people:
        s = score(chosen[person], lambda p: p == person)
        for r in RATES:
            nested[r] = [a + b for a, b in zip(nested[r], s[r])]
        report["folds"].append({"test": person, "chosen": chosen[person], "result": s,
                                "v11": score(base, lambda p: p == person)})
        print(" chấm", person, "| ngưỡng chọn trên 4 người:",
              {k: v for k, v in chosen[person].items() if v != .7}, "->", s)
    report["nested"] = nested
    print("LỒNG NHAU [đúng, ký hiệu, nhầm, UNK ra từ, UNK]:", nested)
    ok = all(nested[r][0] > report["v11"][r][0] and nested[r][3] <= PASS_UNK and nested[r][2] <= PASS_WRONG
             for r in RATES)
    report["pass"] = ok
    print("KẾT QUẢ:", "ĐẠT" if ok else "KHÔNG ĐẠT")
    final = choose(lambda p: True)
    report["final"] = {"thresholds": final, "in_sample": score(final), "real_label_check": check_real(final),
                       "v11_real_label_check": check_real(base)}
    print("NGƯỠNG CHỌN TRÊN CẢ 5 NGƯỜI:", {k: v for k, v in final.items() if v != .7}, score(final))
    print("kiểm tra bằng _label thật:", report["final"]["real_label_check"], "| V11:", report["final"]["v11_real_label_check"])
    json.dump(report, open(dst, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
