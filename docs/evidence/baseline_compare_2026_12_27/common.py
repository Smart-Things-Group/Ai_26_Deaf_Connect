import sys, json, os
from pathlib import Path
HERE = Path(__file__).resolve().parent
R6 = HERE.parent / 'round6_2026_12_10'
sys.path[:0] = [str(R6)]
WORK = Path(os.environ.get('BASELINE_WORK', HERE / 'work'))   # tệp trung gian lớn, dựng lại được
WORK.mkdir(parents=True, exist_ok=True)
PEOPLE = tuple(f'S{i:02d}' for i in range(1, 12))
