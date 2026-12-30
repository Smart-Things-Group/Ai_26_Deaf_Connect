"""Laptop: chấm criteria.md. python score.py <thư mục npz của extract.py> <thư mục zip ảnh> <ra.json>
Tay lấy từ npz (đo trên Jetson); Pose, A6 và --live-signing chạy ở đây, giống nhau cho hai bên.
Kết quả từng clip lưu cạnh npz (.json) nên chạy lại chỉ chấm clip mới."""
import csv, json, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import full

NPZ, PACK = Path(sys.argv[1]), Path(sys.argv[2])
MODEL = None


class OtherPoses(Exception):
    """Bộ quét hỏi Pose ở mốc khác lượt đầu: phải chạy Pose thật."""


def one(name):
    global MODEL
    saved = NPZ / (name + ".json")
    if saved.exists():
        return json.loads(saved.read_text())
    import cv2; cv2.setNumThreads(1)
    from server.recognition.rolling_recognizer import RollingRecognizer
    MODEL = MODEL or full.classifier()
    d, out = np.load(NPZ / (name + ".npz")), {}
    with zipfile.ZipFile(PACK / (name + ".zip")) as z:
        frames = [(int(n[:7]), z.read(n)) for n in sorted(z.namelist())]
    def words_of(hands, step, poses=None):
        """poses None: chạy Pose thật. Trả về từ nhận ra và các lần gọi Pose [(mốc, ảnh Pose)]."""
        t, i, called = full.tracker("mp", None), [0], []

        def stored(image, at):
            i[0] += 1
            return hands[i[0] - 1]

        def detect(image, at, inner=t._detect):
            if poses is None:
                called.append((at, inner(image, at)))
            else:
                if len(called) >= len(poses) or poses[len(called)][0] != at:
                    raise OtherPoses
                called.append(poses[len(called)])
            return called[-1][1]
        t._hands, t._detect = stored, detect
        r, words = RollingRecognizer(t, MODEL), []
        try:
            for at, jpeg in frames[::step]:
                o = r.process(jpeg, at)
                if o: words.append(o.label)
        finally:
            r.close()
        return words, called
    for fps, step in (("30", 1), ("15", 2)):
        out["mp" + fps], poses = words_of(d["mp" + fps], step)
        try:      # cùng ảnh, cùng thứ tự gọi thì Pose cho cùng kết quả: dùng lại cho nhanh
            out["gpu" + fps], _ = words_of(d["gpu" + fps], step, poses)
        except OtherPoses:
            out["gpu" + fps], _ = words_of(d["gpu" + fps], step)
    a, b = (np.concatenate([d[k + f].reshape(-1, 2, 21, 3) for f in ("30", "15")]) for k in ("mp", "gpu"))
    p, q = a.any((2, 3)), b.any((2, 3))
    e = np.linalg.norm((a - b)[p & q][..., :2] * [480, 640], axis=-1).ravel()
    row = name, out, [len(p), int(p.any(1).sum()), int(q.any(1).sum()), int((p != q).sum())], [round(float(x), 4) for x in e]
    saved.write_text(json.dumps(row))
    return row


if __name__ == "__main__":
    labels = {r["id"]: r["label"] for r in csv.DictReader((full.DATA / "outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv").open(encoding="utf-8-sig"))}
    names = sorted(p.stem for p in NPZ.glob("*.npz"))
    with ProcessPoolExecutor(7) as pool: R = list(pool.map(one, names, chunksize=4))
    runs = [(n, f, o["mp" + f], o["gpu" + f]) for n, o, *_ in R for f in ("30", "15")]
    changed = [r for r in runs if r[2] != r[3]]
    n = np.array([r[2] for r in R]).sum(0); e = np.concatenate([r[3] for r in R])
    known = [r for r in runs if labels[r[0]].startswith("K")]
    out = {"clips": len(R), "runs": len(runs), "changed": len(changed), "changed_list": changed,
           "right_mp": sum(r[2] == [labels[r[0]]] for r in known), "right_gpu": sum(r[3] == [labels[r[0]]] for r in known), "known_runs": len(known),
           "other_with_words_mp": sum(bool(r[2]) for r in runs if r not in known), "other_with_words_gpu": sum(bool(r[3]) for r in runs if r not in known),
           "frames": int(n[0]), "hand_seen_pct_mp": round(100 * n[1] / n[0], 3), "hand_seen_pct_gpu": round(100 * n[2] / n[0], 3), "hand_slots_differ_pct": round(50 * n[3] / n[0], 3),
           "px_median": round(float(np.median(e)), 4), "px_p95": round(float(np.percentile(e, 95)), 3), "px_p99": round(float(np.percentile(e, 99)), 2)}
    Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False)[:3000])
