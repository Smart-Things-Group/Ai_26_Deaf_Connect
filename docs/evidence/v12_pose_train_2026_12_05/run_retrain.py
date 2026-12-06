"""Train lại A2, A3 (6 fold mỗi nhánh) sau khi sửa lỗi vai, chạy song song bằng train.py (không đổi công thức)."""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOBS = [(arm, fold) for arm in ("A2", "A3", "A4") for fold in ("S01", "S02", "S03", "S04", "S05", "FINAL")]


def run(job):
    arm, fold = job
    log = HERE / "retrain_logs" / f"{arm}__{fold}.log"
    with log.open("w", encoding="utf-8") as out:
        code = subprocess.run([sys.executable, str(HERE / "train.py"), arm, fold], stdout=out, stderr=subprocess.STDOUT).returncode
    print(json.dumps({"arm": arm, "fold": fold, "returncode": code}), flush=True)
    return code


if __name__ == "__main__":
    (HERE / "retrain_logs").mkdir(exist_ok=True)
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    with ThreadPoolExecutor(workers) as pool:
        codes = list(pool.map(run, JOBS))
    print("DONE", codes)
    sys.exit(max(codes))
