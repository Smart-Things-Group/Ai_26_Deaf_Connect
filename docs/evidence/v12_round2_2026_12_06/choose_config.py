"""Giải mã lại bản ghi điểm cửa sổ và chọn {tập model} × ngưỡng theo criteria.md (lồng nhau theo người).

python choose_config.py check [--smoke]     kiểm tra cài đặt: A1..A4 riêng lẻ, mọi lớp 0,7 = score_fixed_base.json
python choose_config.py run                 chọn lồng nhau, chấm, ghi result.json
Nhãn mỗi bước lấy từ RollingDecoder._label THẬT (một lần cho mỗi tập model); đổi ngưỡng chỉ là so sánh;
chuỗi trạng thái stable/settle/release dùng RollingDecoder.decode THẬT.
"""
import collections
import os
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / "v12_pose_train_2026_12_05"
sys.path.insert(0, str(HERE.parents[2]))  # jetson/
import numpy as np
from server.recognition.rolling_decoder import LOCKED, DecoderConfig, RollingDecoder

ARMS = tuple(os.environ.get("V12_ARMS", "A1,A2,A3,A4").split(","))  # v12_round5: V12_ARMS=A5
SIGNS = tuple("K%02d" % i for i in range(1, 13))
LABELS = SIGNS + ("UNKNOWN",)
VIEWS = ("portrait_crop", "rotated")
RATES = (15, 30)
CONDS = [(v, r) for v in VIEWS for r in RATES]
FOLDS = ("S01", "S02", "S03", "S04", "S05")
VARIANTS = ("zoom_080", "zoom_120", "shift_left", "shift_right")
SUBSETS = [s for n in range(1, len(ARMS) + 1) for s in itertools.combinations(range(len(ARMS)), n)]
VALUES = (.4, .5, .6, .7, .8, .9, .97)
UNIFORM = (.6, .7, .8, .9, .97)
SELECT_UNK, SELECT_WRONG, PASSES = .035, 12, 3
PASS_UNK, PASS_WRONG = 10, 15
V11_BASE = {("portrait_crop", 15): 204, ("portrait_crop", 30): 196, ("rotated", 15): 208, ("rotated", 30): 200}
SUFFIX = ""


def load(variant):
    rows = []
    for view in VIEWS:
        for fold in FOLDS:
            path = Path(os.environ.get("V12_RECORDS", HERE / "records")) / f"{variant}__{view}__{fold}{SUFFIX}.npz"
            with np.load(path) as z:
                meta = json.loads(str(z["meta"]))
                for i, m in enumerate(meta):
                    rows.append(dict(m, view=view, fold=fold, variant=variant,
                                     steps=z[f"{i}_steps"], lengths=z[f"{i}_lengths"], probs=z[f"{i}_probs"]))
    return rows


LOW = RollingDecoder(None, LABELS, config=DecoderConfig(threshold=0.0))
HIGH = RollingDecoder(None, LABELS, config=DecoderConfig(threshold=1.01))  # chỉ luật ghép vượt được


def steps_of(row, subset):
    """[(now, nhãn cao nhất, điểm, luật ghép) | None khi reset] với xác suất gộp = trung bình các model trong subset."""
    out, k = [], 0
    probs = row["probs"][:, list(subset)].mean(1)
    for now, n in row["steps"]:
        n = int(n)
        if now < 0:
            out.append(None)
            continue
        scores = [(float(row["lengths"][j]), probs[j], 1.0) for j in range(k, k + n)]
        k += n
        label, p = LOW._label(scores)
        out.append((now, label, p, HIGH._label(scores)[0] is not None) if label else (now, None, 0.0, False))
    return out


def shown_for(steps, thresholds):
    d = RollingDecoder(None, LABELS, config=LOCKED)
    shown = []
    for s in steps:
        if s is None:
            d.reset()
            continue
        now, label, p, compound = s
        if label and not compound and p < thresholds[label]:
            label = None
        sign = d.decode(label, now)
        if sign:
            shown.append(sign.label)
    return shown


class Prepared:
    """Một dòng (video × khung × tốc độ) với các bước đã gán nhãn cho mọi tập model; bộ nhớ đệm theo ngưỡng liên quan."""

    def __init__(self, row):
        self.fold, self.view, self.hz, self.expected = row["fold"], row["view"], row["hz"], row["expected"]
        self.id, self.variant, self.shown_a1 = row["id"], row["variant"], row["shown_a1"]
        self.steps = {s: steps_of(row, s) for s in SUBSETS}
        self.used = {s: sorted({x[1] for x in st if x and x[1] and not x[3]}) for s, st in self.steps.items()}
        self.cache = {}
        self.raw = {k: row[k] for k in ("steps", "lengths", "probs")}

    def shown(self, subset, thresholds):
        key = (subset,) + tuple(thresholds[l] for l in self.used[subset])
        if key not in self.cache:
            self.cache[key] = shown_for(self.steps[subset], thresholds)
        return self.cache[key]


def tally(rows, subset, thresholds):
    out = {c: collections.Counter() for c in CONDS}
    for r in rows:
        shown, c = r.shown(subset, thresholds), out[(r.view, r.hz)]
        if r.expected == "UNKNOWN":
            c["unk_n"] += 1
            c["unk"] += bool(shown)
        else:
            c["n"] += 1
            c["correct"] += shown == [r.expected]
            c["wrong"] += sum(x != r.expected for x in shown)
            c["correct_" + r.expected] += shown == [r.expected]
    return out


def rank(t, subset, thresholds):
    if any(t[c]["unk"] > SELECT_UNK * t[c]["unk_n"] or t[c]["wrong"] > SELECT_WRONG for c in CONDS):
        return None
    return (sum(t[c]["correct"] for c in CONDS), -sum(t[c]["unk"] for c in CONDS), -sum(t[c]["wrong"] for c in CONDS),
            -len(subset), -round(sum(abs(v - .7) for v in thresholds.values()), 6))


def search(rows, subset):
    best, current = None, None
    for u in UNIFORM:
        th = {l: u for l in SIGNS}
        r = rank(tally(rows, subset, th), subset, th)
        if r is not None and (best is None or r > best):
            best, current = r, th
    if current is None:
        current = {l: .7 for l in SIGNS}
    for _ in range(PASSES):
        changed = False
        for label in SIGNS:
            for value in VALUES:
                trial = dict(current, **{label: value})
                r = rank(tally(rows, subset, trial), subset, trial)
                if r is not None and (best is None or r > best):
                    best, current, changed = r, trial, True
        if not changed:
            break
    return best, current


BASE = None


def init(suffix):
    global BASE, SUFFIX
    SUFFIX = suffix
    BASE = [Prepared(r) for r in load("base")]


def choose_job(args):
    held_out, subset = args
    rows = [r for r in BASE if r.fold != held_out]
    best, th = search(rows, subset)
    return held_out, subset, best, th


def choose_all(pool):
    """{held_out or 'ALL': (subset, thresholds) | None (V11)}"""
    jobs = [(h, s) for h in FOLDS + ("ALL",) for s in SUBSETS]
    found = collections.defaultdict(list)
    for held_out, subset, best, th in pool.map(choose_job, jobs):
        if best is not None:
            found[held_out].append((best, subset, th))
    return {h: (max(found[h], key=lambda x: x[0])[1:] if found[h] else None) for h in FOLDS + ("ALL",)}


def v11_rows(variant):
    """Kết quả V11 (A0) từng video: score_fixed_base.json (cơ bản) hoặc score_a0_<variant>.json."""
    name = "score_fixed_base.json" if variant == "base" else f"score_a0_{variant}.json"
    data = json.loads((V12 / name).read_text(encoding="utf-8"))["per_video"]
    # Khoá có fold: 82 video UNKNOWN (U-A, U-B) thuộc nhiều fold, mỗi fold chấm bằng model khác.
    return {(r["fold"], r["id"], r["view"], r["hz"]): r["shown"] for r in data if r["arm"] == "A0"}


def real_check(rows, subset, thresholds):
    """Chạy lại qua RollingDecoder thật với DecoderConfig.class_thresholds (không dùng phép tính nhanh)."""
    config = DecoderConfig(class_thresholds=tuple(sorted(thresholds.items())))
    same = 0
    for r in rows:
        d, shown, k = RollingDecoder(None, LABELS, config=config), [], 0
        probs = r.raw["probs"][:, list(subset)].mean(1)
        for now, n in r.raw["steps"]:
            n = int(n)
            if now < 0:
                d.reset()
                continue
            scores = [(float(r.raw["lengths"][j]), probs[j], 1.0) for j in range(k, k + n)]
            k += n
            sign = d.decode(d._label(scores)[0], now)
            if sign:
                shown.append(sign.label)
        same += shown == r.shown(subset, thresholds)
    return {"rows": len(rows), "same_as_fast": same}


def check():
    """A1..A4 riêng lẻ, mọi lớp 0,7 phải khớp từng video với score_fixed_base.json."""
    data = json.loads((V12 / "score_fixed_base.json").read_text(encoding="utf-8"))["per_video"]
    ref = {(r["arm"], r["fold"], r["id"], r["view"], r["hz"]): r["shown"] for r in data}
    th = {l: .7 for l in SIGNS}
    bad = collections.Counter()
    total = 0
    for r in BASE:
        for i, arm in enumerate(ARMS):
            total += 1
            if not os.environ.get("V12_NO_REF"):  # vòng 3: score_fixed_base có chấm hai chiều nên không so được
                bad[arm] += r.shown((i,), th) != ref[(arm, r.fold, r.id, r.view, r.hz)]
        bad["A1_recorder"] += r.shown((0,), th) != r.shown_a1
    return {"checked": total, "mismatch": dict(bad)}


if __name__ == "__main__":
    smoke = "--smoke" in sys.argv
    suffix = "_smoke" if smoke else ""
    init(suffix)
    if sys.argv[1] == "check":
        print(json.dumps(check()))
        sys.exit(0)
    with ProcessPoolExecutor(8, initializer=init, initargs=(suffix,)) as pool:
        chosen = choose_all(pool)
    variants = {v: [Prepared(r) for r in load(v)] for v in VARIANTS}
    report = {"chosen": {h: (None if c is None else {"models": [ARMS[i] for i in c[0]], "thresholds": c[1]})
                         for h, c in chosen.items()}}
    nested = {}
    for variant, rows in [("base", BASE)] + list(variants.items()):
        v11 = v11_rows(variant)
        total = {c: collections.Counter() for c in CONDS}
        v11_total = {c: collections.Counter() for c in CONDS}
        for fold in FOLDS:
            mine = [r for r in rows if r.fold == fold]
            c = chosen[fold]
            for r in mine:
                shown = v11[(r.fold, r.id, r.view, r.hz)] if c is None else r.shown(c[0], c[1])
                for t, s in ((total, shown), (v11_total, v11[(r.fold, r.id, r.view, r.hz)])):
                    k = t[(r.view, r.hz)]
                    if r.expected == "UNKNOWN":
                        k["unk_n"] += 1
                        k["unk"] += bool(s)
                    else:
                        k["n"] += 1
                        k["correct"] += s == [r.expected]
                        k["wrong"] += sum(x != r.expected for x in s)
                        k["correct_" + r.expected] += s == [r.expected]
        nested[variant] = {f"{v}|{h}": {"nested": dict(total[(v, h)]), "v11": dict(v11_total[(v, h)])} for v, h in CONDS}
    report["nested"] = nested
    checks = {}
    for v, h in CONDS:
        b = nested["base"][f"{v}|{h}"]
        checks[f"{v}|{h}"] = {
            "1_correct_gt_v11": b["nested"].get("correct", 0) > b["v11"].get("correct", 0) and b["v11"].get("correct", 0) == V11_BASE[(v, h)],
            "2_unknown_le_10": b["nested"].get("unk", 0) <= PASS_UNK,
            "3_wrong_le_15": b["nested"].get("wrong", 0) <= PASS_WRONG,
            "4_variants_ge_v11": all(nested[x][f"{v}|{h}"]["nested"].get("correct", 0) >= nested[x][f"{v}|{h}"]["v11"].get("correct", 0)
                                     for x in VARIANTS)}
    report["criteria"] = checks
    report["pass"] = all(all(x.values()) for x in checks.values())
    if chosen["ALL"] is not None:
        report["all_in_sample"] = {f"{v}|{h}": dict(t) for (v, h), t in tally(BASE, *chosen["ALL"]).items()}
        report["all_real_label_check"] = real_check(BASE, *chosen["ALL"])
    out = Path(os.environ.get("V12_RESULT", HERE / "result.json"))
    text = json.dumps(report, ensure_ascii=False, indent=1)
    out.write_text(text, encoding="utf-8")
    assert out.read_text(encoding="utf-8") == text
    print(json.dumps({"chosen": report["chosen"], "criteria": checks, "pass": report["pass"]}, ensure_ascii=False))
