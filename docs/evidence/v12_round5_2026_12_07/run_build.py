"""Tạo tensor A5 cho S01–S05 song song (FINAL chỉ khi ĐẠT)."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "v12_pose_train_2026_12_05"))
import build_tensors_a5 as b

if __name__ == "__main__":
    folds = sys.argv[1:] or ["S01", "S02", "S03", "S04", "S05"]
    with ProcessPoolExecutor(len(folds)) as pool:
        reports = list(pool.map(b.build, folds))
    for r in reports:
        print(json.dumps(r), flush=True)
    (Path(__file__).resolve().parent / "preprocessing_a5.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
