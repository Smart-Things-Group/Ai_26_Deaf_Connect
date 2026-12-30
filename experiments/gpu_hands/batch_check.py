"""Laptop: trên video thật, so chấm gộp với chấm từng cửa sổ ở mọi bước quét. python batch_check.py <mỗi n clip lấy 1>"""
import csv, sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import full

MODEL = None


def one(row):
    global MODEL
    import cv2; cv2.setNumThreads(1)
    MODEL = MODEL or full.classifier()
    src = next((p for p in (full.MAIN / row["path"], full.DATA / row["path"]) if p.exists()), None)
    if src is None: return None
    many, seen = type(MODEL).probabilities_many, []

    def both(items):
        got = many(MODEL, items)
        for item, p in zip(items, got):
            q = MODEL.probabilities(*item)
            assert (p is None) == (q is None)
            if p is not None: seen.append((float(np.abs(p - q).max()), int(p.argmax() != q.argmax())))
        return got
    MODEL.probabilities_many = both
    frames = full.clip(src)
    new = full.words("mp", None, MODEL, frames)
    type(MODEL).scores_many = False
    old = full.words("mp", None, MODEL, frames)
    type(MODEL).scores_many = True
    return row["id"], new, old, len(seen), max((d for d, _ in seen), default=0), sum(c for _, c in seen)


if __name__ == "__main__":
    rows = list(csv.DictReader((full.DATA / "outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv").open(encoding="utf-8-sig")))[::int(sys.argv[1])]
    with ProcessPoolExecutor(6) as pool: R = [r for r in pool.map(one, rows) if r]
    print("clip", len(R), "ra từ", sum(bool(r[1]) for r in R), "| khác từ", [r[:3] for r in R if r[1] != r[2]], "| cửa sổ", sum(r[3] for r in R),
          "lệch xác suất lớn nhất", max(r[4] for r in R), "đổi nhãn cao nhất", sum(r[5] for r in R))
