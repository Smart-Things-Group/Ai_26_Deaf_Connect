"""Hình động ký hiệu cho màn lĩnh vực và trình báo (DCV-107): video từ điển -> jetson/web/clip_<mã>.webp, 10 khung/giây.

Chạy ở máy phát triển (cần opencv, mediapipe, Pillow và video trong AI_edge/dataset, không có trên Jetson):
    python jetson/server/tools/build_sign_clips.py [mã ...]
Cắt theo vai người ký, bỏ đoạn tay buông đầu/cuối, tránh logo và chữ của từ điển. Nguồn từng video: nguon.csv cạnh video.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "AI_edge/dataset/DATA_patten_amination"
POLICE, CLINIC = DATA / "dictionary_trinh_bao", DATA / "dictionary_noi_khoa"
K16 = CLINIC / "_da_co_trong_16_ky_hieu"
SIZE = 400
# mã: (video, cạnh trái cố định khi cần tránh chữ/logo, None = canh giữa vai)
SOURCES = {name: (POLICE / (video + ".mp4"), None) for name, video in {
    "roi": "W02874", "quen": "W02798", "trom_cap": "W03618", "cuop_giat": "W00946",
    "dien_thoai": "W01208", "tien": "W03512", "giay_to": "W01474", "xe_may": "W03961", "xe_dap": "W03959",
    "cap_sach": "W00428", "chia_khoa": "W00583", "vi": "bop-vi-1110", "day_chuyen": "day-chuyen-1276",
    "con_duong": "W00757", "ben_xe": "W00245", "cua_hang": "W00935N", "sieu_thi": "W02951", "nha_cua": "W02443",
    "nha_hang": "nha-hang-3638", "vet_thuong": "W03821", "nguoi_xau": "W02437N", "theo_doi": "W03228",
    "cong_an": "W01261", "kham_benh": "W01767", "dau_bung": "D0356"}.items()}
SOURCES["may_tinh"] = (POLICE / "W02151.mp4", 280)
# Ba video của tudienngonngukyhieu.com ký chậm và đứng yên lâu: (giây đầu, giây cuối), phát nhanh 1,6 lần.
TRIM = {"vi": (.7, 6.2), "day_chuyen": (3.8, 10.6), "nha_hang": (1.0, 7.0)}
SOURCES["cap_cuu"] = (K16 / "cap-cuu-11406.mp4", None)


def build(name):
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    from PIL import Image
    path, left = SOURCES[name]
    cap, frames = cv2.VideoCapture(str(path)), []
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    step = max(1, round(fps / 10 * (1.6 if name in TRIM else 1)))
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    if name in TRIM:
        frames = frames[int(TRIM[name][0] * fps):int(TRIM[name][1] * fps)]
    frames = frames[::step]
    model = (ROOT / "jetson/server/models/mediapipe/pose_landmarker_lite.task").read_bytes()
    pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        running_mode=vision.RunningMode.VIDEO, base_options=BaseOptions(model_asset_buffer=model)))
    high, wide = frames[0].shape[:2]
    points = []
    for i, frame in enumerate(frames):
        found = pose.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), i * 100)
        points.append(np.array([[p.x * wide, p.y * high] for p in found.pose_landmarks[0]]) if found.pose_landmarks else None)
    pose.close()
    good = [i for i, p in enumerate(points) if p is not None]
    points = [points[min(good, key=lambda g: abs(g - i))] for i in range(len(points))]
    shoulder = np.median([np.linalg.norm(p[11] - p[12]) for p in points])
    wrists = np.array([[p[15], p[16]] for p in points])
    moving = np.flatnonzero(np.linalg.norm(wrists - wrists[0], axis=2).max(1) > .35 * shoulder)
    a, b = (0, len(points)) if name in TRIM else (max(0, moving[0] - 2), min(len(points), moving[-1] + 3))
    top = 0 if high in (1080, 240) else round(high / 12)
    side = high - top
    centre = np.median([p[[11, 12], 0].mean() for p in points[a:b]])
    x = left if left is not None else int(np.clip(centre - side / 2, 0, wide - side))
    images = [Image.fromarray(cv2.cvtColor(cv2.resize(f[top:, x:x + side], (SIZE, SIZE), interpolation=cv2.INTER_AREA),
                                           cv2.COLOR_BGR2RGB)) for f in frames[a:b]]
    out = ROOT / "jetson/web" / ("clip_%s.webp" % name)
    images[0].save(out, save_all=True, append_images=images[1:], duration=100, loop=0, quality=72, method=4)
    return "%s: %d khung, %d KB, thiếu pose %d" % (name, len(images), out.stat().st_size // 1024, len(points) - len(good))


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        for line in pool.map(build, sys.argv[1:] or list(SOURCES)):
            print(line, flush=True)
