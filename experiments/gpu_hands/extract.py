"""Jetson: lưu 126 số tay của 427 video, bằng MediaPipe và bằng GPU, ở 30 và 15 ảnh/s.
python -m experiments.gpu_hands.extract <thư mục zip ảnh> <thư mục ra> <số luồng>
Một tiến trình nhiều luồng, chung engine GPU: mỗi tiến trình riêng tốn khoảng 2 GB, Jetson còn phải chạy máy chủ thật."""
import sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from server.config import MODELS_PATH
from server.recognition import gpu_hands
from server.recognition.classifier import task_path
from server.recognition.landmarks import HandTracker

source, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(exist_ok=True)
nets, _ = gpu_hands.load(MODELS_PATH)


def extract(path):
    dest = out / (path.stem + ".npz")
    if dest.exists():
        return
    with zipfile.ZipFile(path) as z:
        frames = [(int(n[:7]), z.read(n)) for n in sorted(z.namelist())]
    data = {}
    for step in (1, 2):
        for kind in ("mp", "gpu"):
            t = HandTracker(task_path(MODELS_PATH))
            t.gpu = gpu_hands.Hands(*nets) if kind == "gpu" else None
            data["%s%d" % (kind, 30 // step)] = np.array([t.track(j, at) for at, j in frames[::step]])
            assert kind == "mp" or t.gpu is not None   # không được âm thầm lùi về MediaPipe
            t.close()
    part = out / (path.stem + ".part")
    with open(part, "wb") as f:
        np.savez_compressed(f, t=[at for at, _ in frames], **data)
    part.rename(dest)


begin, clips = time.time(), sorted(source.glob("*.zip"))
with ThreadPoolExecutor(int(sys.argv[3])) as pool:
    for i, _ in enumerate(pool.map(extract, clips), 1):
        if i % 10 == 0:
            print(i, "/", len(clips), round(time.time() - begin), "giây", flush=True)
print("XONG", len(clips), flush=True)
