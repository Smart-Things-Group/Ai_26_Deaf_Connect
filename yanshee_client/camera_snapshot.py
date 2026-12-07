# -*- coding: utf-8 -*-
"""Chụp một ảnh webcam và ghép 4 cách xoay vào một ảnh để chọn đúng hướng camera.

Chạy trên Jetson (camera phải rảnh: dừng dịch vụ camera trước):
    sudo systemctl stop deafconnect-camera
    python3 -m yanshee_client.camera_snapshot            # ghi logs/camera_options.jpg
    sudo systemctl start deafconnect-camera
Mở ảnh, chọn ô có người đứng thẳng và KHÔNG bị soi gương, rồi chạy lệnh in ra cho ô đó.
"""
import argparse
import sys

from .camera import PROP_HEIGHT, PROP_WIDTH, crop_portrait, open_camera, rotate_upright, turn_180

# (chữ cái, mô tả, tham số create_client_config, hàm đổi ảnh)
OPTIONS = (
    ("A", "khong xoay", "--frame portrait", crop_portrait),
    ("B", "quay 180", "--frame portrait --upside-down", lambda image: crop_portrait(turn_180(image))),
    ("C", "xoay cw", "--frame rotated --rotate cw", lambda image: rotate_upright(image, "cw")),
    ("D", "xoay ccw", "--frame rotated --rotate ccw", lambda image: rotate_upright(image, "ccw")),
)
TILE = (360, 480)  # (rộng, cao) mỗi ô


def read_frame(index, width, height):
    capture = open_camera(index)
    try:
        if not capture.isOpened():
            raise RuntimeError("cannot open camera %d (busy? stop deafconnect-camera first)" % index)
        capture.set(PROP_WIDTH, width)
        capture.set(PROP_HEIGHT, height)
        image = None
        for _ in range(10):  # vài ảnh đầu có thể rỗng hoặc tối khi camera vừa mở
            ok, frame = capture.read()
            if ok and frame is not None:
                image = frame
        if image is None:
            raise RuntimeError("camera opened but returned no image")
        return image
    finally:
        capture.release()


def contact_sheet(image):
    import cv2
    import numpy as np
    tiles = []
    for letter, label, _, turn in OPTIONS:
        tile = cv2.resize(turn(image), TILE, interpolation=cv2.INTER_AREA)
        cv2.rectangle(tile, (0, 0), (TILE[0], 44), (0, 0, 0), -1)
        cv2.putText(tile, "%s  %s" % (letter, label), (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        tiles.append(tile)
    return np.hstack(tiles)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Save the 4 possible webcam orientations in one image")
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--out", default="logs/camera_options.jpg")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args(argv)
    import cv2
    image = read_frame(args.camera_index, 1280, 720)
    if not cv2.imwrite(args.out, contact_sheet(image)):
        raise RuntimeError("cannot write " + args.out)
    print("camera gives %dx%d; saved %s" % (image.shape[1], image.shape[0], args.out))
    print("Pick the tile where the person stands upright, then run:")
    for letter, label, flags, _ in OPTIONS:
        print("  %s (%s): .venv/bin/python -m server.tools.create_client_config --server-ip 127.0.0.1 --web --port %d %s"
              " --camera-index %d" % (letter, label, args.port, flags, args.camera_index))
    print("then: sudo systemctl restart deafconnect-camera")
    return 0


if __name__ == "__main__":
    sys.exit(main())
