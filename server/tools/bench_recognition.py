"""Đo tốc độ nhận diện trên máy chạy (Jetson/laptop): cùng ảnh, chạy qua đúng RollingRecognizer của từng model.

python -m server.tools.bench_recognition                 # webcam 0, 300 ảnh, so k12_v11 và k12_a5
python -m server.tools.bench_recognition --video a.mp4 --models k12_a5 --frames 600

Ảnh được cắt dọc 480x640 như client rồi nén JPEG, giữ sẵn trong bộ nhớ trước khi đo, nên chỉ đo phần server:
giải mã, MediaPipe Hands (mọi ảnh), Pose (A5, mỗi lần lấy mẫu), đặc trưng, ONNX và bộ quét.
Không cần dừng server đang chạy nếu dùng --video; webcam thì phải dừng client đang giữ camera.
Ra JSON: ms mỗi ảnh (p50, p95, max) và số ảnh/giây xử lý được. Tiêu chí V12: >= 12 ảnh/s.
"parts": ms trung bình mỗi lần gọi và số lần gọi của từng bước (tay, Pose, chấm cửa sổ), để biết chậm ở đâu.
"""
import argparse
import json
import platform
import time

import numpy as np

from ..config import MODELS_PATH
from ..recognition.classifier import pose_task_path, preflight, task_path
from ..recognition.landmarks import HandPoseTracker, HandTracker
from ..recognition.rolling_recognizer import RollingRecognizer


def landscape(image):
    """Đặt ảnh (vd. video dọc) vào khung ngang 1280x720 như webcam, nền đen, không méo (như lúc đánh giá)."""
    import cv2

    scale = min(1280 / image.shape[1], 720 / image.shape[0])
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    out = np.zeros((720, 1280, 3), np.uint8)
    y, x = (720 - small.shape[0]) // 2, (1280 - small.shape[1]) // 2
    out[y:y + small.shape[0], x:x + small.shape[1]] = small
    return out


def grab(source, count):
    import cv2

    from yanshee_client.camera import crop_portrait

    cap = cv2.VideoCapture(source)
    frames, empty = [], 0
    try:
        while len(frames) < count and empty < 2:
            ok, image = cap.read()
            if not ok:  # video ngắn: phát lại từ đầu
                empty += 1
                cap.release()
                cap = cv2.VideoCapture(source)
                continue
            empty = 0
            if image.shape[:2] != (720, 1280):
                image = landscape(image)
            frames.append(cv2.imencode(".jpg", crop_portrait(image), [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes())
    finally:
        cap.release()
    if len(frames) < 30:
        raise SystemExit("only %d frames from %r" % (len(frames), source))
    return frames


def timed(obj, name, spent):
    """Bọc obj.name để cộng thời gian mỗi lần gọi vào spent[name] (giữ nguyên kết quả)."""
    inner = getattr(obj, name)

    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        try:
            return inner(*args, **kwargs)
        finally:
            spent.setdefault(name, []).append((time.perf_counter() - start) * 1000)

    setattr(obj, name, wrapper)


def run(name, frames, fps, live=False, gpu=None):
    classifier, _ = preflight(MODELS_PATH, name)
    if live:  # như server/__main__.py --live-signing
        from ..recognition.classifier import LIVE_CHOOSER, LIVE_FOLDER, LIVE_MODELS
        from ..recognition.rolling_decoder import live_signing
        classifier.decoder_config = live_signing(classifier.decoder_config)
        classifier.single_hand = True
        classifier.add_voters(MODELS_PATH / LIVE_FOLDER, LIVE_MODELS, LIVE_CHOOSER)
    tracker = (HandPoseTracker(task_path(MODELS_PATH), pose_task_path(MODELS_PATH)) if classifier.uses_pose
               else HandTracker(task_path(MODELS_PATH)))
    if gpu:
        from ..recognition.gpu_hands import Hands
        tracker.gpu = Hands(*gpu)
    spent = {}
    timed(tracker, "track", spent)
    if classifier.uses_pose:
        timed(tracker, "pose", spent)
    timed(classifier, "probabilities", spent)
    recognizer = RollingRecognizer(tracker, classifier)
    times, words = [], []
    try:
        for i, jpeg in enumerate(frames):
            start = time.perf_counter()
            outcome = recognizer.process(jpeg, 1000 + round(i * 1000 / fps))
            times.append((time.perf_counter() - start) * 1000)
            if outcome:
                words.append(outcome.label)
    finally:
        recognizer.close()
    ms = np.array(times[30:])  # bỏ 30 ảnh khởi động
    return {"model": name, "live_signing": live, "gpu_hands": tracker.gpu is not None, "frames": len(ms), "ms_p50": round(float(np.percentile(ms, 50)), 1),
            "ms_p95": round(float(np.percentile(ms, 95)), 1), "ms_max": round(float(ms.max()), 1),
            "frames_per_s": round(1000 / float(ms.mean()), 1), "words": words,
            "parts": {k: {"calls": len(v), "ms_mean": round(float(np.mean(v)), 1)} for k, v in spent.items()}}


def main():
    parser = argparse.ArgumentParser(prog="python -m server.tools.bench_recognition")
    parser.add_argument("--video", help="video file; default: webcam 0")
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--fps", type=int, default=30, help="camera clock used for timestamps")
    parser.add_argument("--models", default="k12_v11,k12_a5")
    parser.add_argument("--live-signing", action="store_true", help="measure with --live-signing (k16_a6 only)")
    parser.add_argument("--gpu-hands", action="store_true", help="measure with --gpu-hands (Jetson)")
    args = parser.parse_args()
    gpu = None
    if args.gpu_hands:
        from ..recognition.gpu_hands import load
        gpu = load(MODELS_PATH)[0]
    frames = grab(args.video if args.video else 0, args.frames)
    report = {"machine": platform.node(), "platform": platform.platform(), "source": args.video or "webcam 0",
              "results": [run(name, frames, args.fps, args.live_signing, gpu) for name in args.models.split(",")]}
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
