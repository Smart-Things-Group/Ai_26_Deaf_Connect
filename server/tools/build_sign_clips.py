"""Hình động ký hiệu cho màn lĩnh vực, trình báo (DCV-107) và triệu chứng vùng bụng (DCV-104): video từ điển -> jetson/web/clip_<mã>.webp, 10 khung/giây.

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
SYMPTOM = DATA / "dictionary_trieu_chung"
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
CUT = {"an": (0, 4.4), "khong_co": (0, 2.6)}   # video có hai góc quay hoặc hai cách ký: chỉ lấy phần đầu
SOURCES["cap_cuu"] = (K16 / "cap-cuu-11406.mp4", None)
# Triệu chứng vùng bụng (DCV-104): khung dọc 3:5 như hình chủ dự án duyệt 28-12.
TALL = {"bung_dau": (POLICE / "D0356.mp4", None), "bung_buon_non": (CLINIC / "buon-non-11238.mp4", None),
        "bung_non_oi": (K16 / "non-oi-7288.mp4", 668), "bung_tieu_chay": (K16 / "tieu-chay-7286.mp4", None),
        "bung_tao_bon": (CLINIC / "tao-bon-7693.mp4", None),
        # Hỏi thêm (29-12): ký hiệu cho từng ý, symptom.js ghép theo thứ tự NNKH.
        "dau_tung_con": (CLINIC / "dau-tung-con-7567.mp4", None), "dau_nong_rat": (SYMPTOM / "dau-nong-rat-7566.mp4", None),
        "dau_nhoi": (SYMPTOM / "dau-xuyen-thau-7568.mp4", None), "dau_dot_ngot": (SYMPTOM / "dau-dot-ngot-7562.mp4", None),
        "an": (CLINIC / "an-uong-9806.mp4", None), "doi": (SYMPTOM / "D0371.mp4", None), "an_vao": (SYMPTOM / "W00059.mp4", None),
        "nhieu_hon": (SYMPTOM / "W02498.mp4", None), "do_an": (SYMPTOM / "D0444.mp4", None), "mau": (CLINIC / "mau-7304.mp4", None),
        "mau_den": (SYMPTOM / "W02133B.mp4", None), "nhay": (SYMPTOM / "dich-nhay-1-7575.mp4", None),
        "di_ve_sinh": (SYMPTOM / "D0486.mp4", None), "kho_khan": (SYMPTOM / "W01803B.mp4", None),
        "khat": (CLINIC / "khat-nuoc-11064.mp4", None), "met": (CLINIC / "met-khong-8415.mp4", None),
        "mang_thai": (CLINIC / "mang-thai-4385.mp4", None), "khong_co": (CLINIC / "khong-co-7494.mp4", None),
        "dau": (CLINIC / "dau-7307.mp4", None), "ca_ngay": (CLINIC / "ca-ngay-8417.mp4", None),
        "lien_tuc": (CLINIC / "lien-tuc-11504.mp4", None)}
SOURCES.update(TALL)
SHIFT = {"bung_tao_bon": .17, "dau_nhoi": -.1, "mau": -.17}   # tay ký lệch về bên trái khung: dời khung cắt sang trái (tỉ lệ bề rộng)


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
    if name in CUT:
        frames = frames[int(CUT[name][0] * fps):int(CUT[name][1] * fps)]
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
    far = np.linalg.norm(wrists - wrists[0], axis=2).max(1)
    moving = np.flatnonzero(far > min(.35 * shoulder, .4 * far.max()))   # tay ký ngay cạnh chỗ nghỉ thì ngưỡng nhỏ hơn
    a, b = (0, len(points)) if name in TRIM else (max(0, moving[0] - 2), min(len(points), moving[-1] + 3))
    top = 0 if high in (1080, 240) else round(high / 12)
    side = high - top
    across = round(side * .6) if name in TALL else side
    size = (300, 500) if name in TALL else (SIZE, SIZE)
    centre = np.median([p[[11, 12], 0].mean() for p in points[a:b]]) - SHIFT.get(name, 0) * across
    x = left if left is not None else int(np.clip(centre - across / 2, 0, wide - across))
    images = [Image.fromarray(cv2.cvtColor(cv2.resize(f[top:, x:x + across], size, interpolation=cv2.INTER_AREA),
                                           cv2.COLOR_BGR2RGB)) for f in frames[a:b]]
    out = ROOT / "jetson/web" / ("clip_%s.webp" % name)
    images[0].save(out, save_all=True, append_images=images[1:], duration=100, loop=0, quality=72, method=4)
    return "%s: %d khung, %d KB, thiếu pose %d" % (name, len(images), out.stat().st_size // 1024, len(points) - len(good))


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        for line in pool.map(build, sys.argv[1:] or list(SOURCES)):
            print(line, flush=True)
