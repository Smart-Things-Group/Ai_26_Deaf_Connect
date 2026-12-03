"""Phát video qua đúng đường chạy thật trên localhost: client -> HTTP -> MediaPipe -> ONNX -> client.

    python -m tests.replay_clips --mode stretch clip1.mp4 clip2.mp4

Video thay cho camera; không có robot, HDMI, loa hay Wi-Fi. Nếu dùng clip huấn luyện thì
kết quả CHỈ là kiểm tra tích hợp, không phải độ chính xác.
  stretch: kéo ảnh về 640x480, giữ tọa độ chuẩn hóa của video gốc.
  pad:     giữ tỉ lệ người, thêm viền đen (gần với hình học của camera ngang).
"""
import argparse
import secrets
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from server.language.composer import PhraseComposer
from server.recognition.classifier import MODELS, preflight, task_path
from server.config import MODELS_PATH
from server.api.http_api import make_server
from server.recognition.hub import Hub
from server.recognition.landmarks import HandTracker
from yanshee_client.camera import CameraWorker, FrameSlot
from yanshee_client.net import NetworkWorker
from yanshee_client.state import AppState

BLACK = np.zeros((480, 640, 3), np.uint8)


def fit(image, mode):
    if mode == "stretch":
        return cv2.resize(image, (640, 480), interpolation=cv2.INTER_AREA)
    scale = min(640 / image.shape[1], 480 / image.shape[0])
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    out = BLACK.copy()
    y, x = (480 - small.shape[0]) // 2, (640 - small.shape[1]) // 2
    out[y:y + small.shape[0], x:x + small.shape[1]] = small
    return out


class ClipCamera:
    """Giống cv2.VideoCapture nhưng phát đúng tốc độ thật; hết clip thì trả ảnh đen."""

    def __init__(self, mode):
        self.mode = mode
        self.lock = threading.Lock()
        self.clip = None
        self.done = threading.Event()

    def play(self, path):
        video = cv2.VideoCapture(str(path))
        video.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
        if not video.isOpened():
            raise SystemExit("cannot open %s" % path)
        self.done.clear()
        with self.lock:
            self.clip = [video, video.get(cv2.CAP_PROP_FPS), time.monotonic(), 0]

    def isOpened(self):
        return True

    def set(self, *args):
        return True

    def release(self):
        pass

    def read(self):
        with self.lock:
            if self.clip is None:
                time.sleep(1 / 30)
                return True, BLACK
            video, fps, started, index = self.clip
            time.sleep(max(0, started + index / fps - time.monotonic()))
            ok, image = video.read()
            self.clip[3] += 1
            if not ok:
                video.release()
                self.clip = None
                self.done.set()
                return True, BLACK
        return True, fit(image, self.mode)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument("--mode", choices=("stretch", "pad"), default="stretch")
    parser.add_argument("--model", default="k12_v9b", choices=sorted(MODELS))
    parser.add_argument("--send-fps", type=float, default=30)
    args = parser.parse_args()

    # Server chạy trong tiến trình này, cổng trống ngẫu nhiên và token tạm thời.
    classifier, _ = preflight(MODELS_PATH, args.model)
    # Không gọi Gemini hay TTS: cụm nhiều từ được ghi nguyên các từ.
    hub = Hub(classifier, lambda: HandTracker(task_path(MODELS_PATH)),
              composer_factory=(lambda: PhraseComposer(None)) if classifier.composes else None)
    token = secrets.token_urlsafe(32)
    server = make_server("127.0.0.1", 0, hub, lambda name: (False, None), token)
    hub.start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    config = {"server_url": "http://127.0.0.1:%d" % server.server_address[1], "token": token,
              "camera_index": 0, "send_fps": args.send_fps, "jpeg_quality": 80}
    stop, state, slot, camera = threading.Event(), AppState(), FrameSlot(), ClipCamera(args.mode)
    workers = []
    try:
        workers = [CameraWorker(config, slot, state, stop, opener=lambda index: camera)]
        workers[0].start()
        for clip in args.clips:
            # Phiên mới cho từng clip, để trạng thái của clip trước không ảnh hưởng clip sau.
            session_stop = threading.Event()
            network = NetworkWorker(config, slot, state, session_stop,
                                    on_event=lambda item, age_s: state.record_latency("received", item))
            network.metrics_s = 2.0
            workers.append(network)
            network.start()
            time.sleep(2)
            state.clear_history()
            phases = []
            camera.play(clip)
            while not camera.done.wait(0.03):
                phase = state.snapshot()["phase"]
                if not phases or phases[-1] != phase:
                    phases.append(phase)
            time.sleep(3.5)  # đủ để chốt cụm từ. Hết clip: ảnh đen, vùng dở dang phải bị hủy chứ không được hoàn tất
            final = state.snapshot()
            rows = state.take_latency()
            print("%-7s %-26s events=%s boundary_to_received_ms=%s fps/rtt=%s final=%s" % (
                args.mode, clip.name, [i["text"] for i in final["history"]], [r[2] for r in rows],
                "%.1f/%.0fms" % (network.last_metrics or (0, 0)), final["phase"]))
            print("        phases: " + " > ".join(phases))
            session_stop.set()
            network.join(4)
    finally:
        stop.set()
        for worker in workers:
            worker.join(4)
        server.shutdown()
        server.server_close()
        hub.stop()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
