# -*- coding: utf-8 -*-
"""Kiểm tra robot trước khi chạy: python3 -m yanshee_client.check_env [--camera] [--server]

Chỉ đọc thông tin: không cài gói, không đổi cấu hình, không đặt DISPLAY.
"""
import argparse
import os
import platform
import shutil
import sys

from .config import ConfigError, load_config
from .log import log

HERE = os.path.dirname(os.path.abspath(__file__))
VIETNAMESE = "Xin chào. Bạn tên gì? ĂÂĐÊÔƠƯ ạảấầẩẫậắằẳẵặ"


def check_python():
    if sys.version_info < (3, 5):
        raise RuntimeError("Python 3.5 or newer is required")
    return "{} on {}".format(platform.python_version(), platform.machine())


def check_memory():
    with open("/proc/meminfo") as stream:
        for line in stream:
            if line.startswith("MemAvailable"):
                return "{} MiB available".format(int(line.split()[1]) // 1024)
    raise RuntimeError("MemAvailable not found")


def check_opencv():
    import cv2
    return "OpenCV " + cv2.__version__


def check_display():
    import tkinter
    from tkinter import font
    from .ui import FONTS
    root = tkinter.Tk()  # lỗi ở đây nghĩa là thiếu desktop hoặc DISPLAY
    try:
        families = set(font.families(root))
        found = [name for name in FONTS if name in families]
        label = tkinter.Label(root, text=VIETNAMESE)
        label.pack()
        root.update()
        if not found:
            raise RuntimeError("no known Vietnamese font; look at the text on screen")
        return "{}x{}, DISPLAY={}, font {} (still look at the accents on the HDMI screen)".format(
            root.winfo_screenwidth(), root.winfo_screenheight(), os.environ.get("DISPLAY"), found[0])
    finally:
        root.destroy()


def check_camera(config):
    from .camera import open_camera
    capture = open_camera(config["camera_index"])
    try:
        ok, image = capture.read()
        if not ok or image.shape[:2] != (480, 640):
            raise RuntimeError("no 640x480 frame; close any notebook that uses the camera")
        return "640x480 frame"
    finally:
        capture.release()


def check_player(config):
    path = shutil.which(config["audio_player"][0])
    if path is None:
        raise RuntimeError("not found: " + config["audio_player"][0])
    return path


def check_server(config):
    from .net import ApiClient
    client = ApiClient(config)
    try:
        return str(client.request("GET", "/v1/health"))
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=os.path.join(HERE, "config.json"))
    parser.add_argument("--camera", action="store_true", help="open the camera and read one frame")
    parser.add_argument("--server", action="store_true", help="contact the laptop server")
    args = parser.parse_args()
    failed = []

    def run(name, function, *values):
        try:
            log("PASS {}: {}".format(name, function(*values)))
        except Exception as exc:
            failed.append(name)
            log("FAIL {}: {}: {}".format(name, type(exc).__name__, exc))

    run("python", check_python)
    run("memory", check_memory)
    run("opencv", check_opencv)
    run("display", check_display)
    config = None
    try:
        config = load_config(args.config)
        log("PASS config")
    except ConfigError as exc:
        failed.append("config")
        log("FAIL config: {}".format(exc))
    for name, function, wanted in (("audio_player", check_player, True),
                                   ("camera", check_camera, args.camera),
                                   ("server", check_server, args.server)):
        if config is None or not wanted:
            log("NOT_RUN {}".format(name))
        else:
            run(name, function, config)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
