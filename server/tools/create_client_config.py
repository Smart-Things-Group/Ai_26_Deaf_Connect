"""Tạo config.json riêng cho robot (có token): python -m server.tools.create_client_config --server-ip <IP_LAPTOP>

Demo giao diện web trên cùng máy (Jetson hoặc laptop):
    python -m server.tools.create_client_config --server-ip 127.0.0.1 --web
tạo dist/private/config.web.json: client chỉ đọc camera và gửi ảnh, không phát tiếng (trình duyệt phát).
"""
import argparse
import ipaddress
import json
from pathlib import Path

from ..config import ROOT, load_or_create

CLIENT_CONFIG_PATH = ROOT / "dist" / "private" / "config.json"
WEB_CLIENT_CONFIG_PATH = ROOT / "dist" / "private" / "config.web.json"


def write_client_config(config, server_ip, path=CLIENT_CONFIG_PATH, web=False, camera_index=0, port=None,
                        frame="landscape", rotate="cw", https=False, tls_ca_file=None,
                        upside_down=False):
    path = Path(path)
    client = json.loads((ROOT / "yanshee_client" / "config.example.json").read_text(encoding="utf-8"))
    client["server_url"] = "%s://%s:%d" % ("https" if https else "http",
                                              ipaddress.IPv4Address(server_ip), port or config["port"])
    if tls_ca_file:
        client["tls_ca_file"] = str(tls_ca_file)
    client["token"] = config["token"]
    client["camera_index"] = camera_index
    client["frame"] = frame
    client["rotate"] = rotate
    client["upside_down"] = bool(upside_down)
    if web:
        client["audio_enabled"] = False  # trình duyệt phát tiếng
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(client, indent=2) + "\n", encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="Create the robot's private config.json")
    parser.add_argument("--server-ip", required=True, help="current Wi-Fi IPv4 address of this laptop")
    parser.add_argument("--web", action="store_true", help="web-UI demo on this machine: no client audio")
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--port", type=int, help="server port if started with python -m server --port")
    parser.add_argument("--https", action="store_true", help="use HTTPS and verify the server certificate")
    parser.add_argument("--tls-ca-file", help="trusted CA certificate PEM on the camera client machine")
    # --web mặc định "rotated" (quyết định 04-12: webcam Jetson dựng dọc). Trước đây mặc định "landscape" nên tạo
    # config bằng tay mà quên --frame thì ảnh không được xoay và hiện nằm nghiêng (chủ dự án báo 07-12).
    parser.add_argument("--frame", choices=("landscape", "portrait", "rotated"), default=None,
                        help="default: rotated with --web, landscape otherwise. portrait: crop a centred 3:4 portrait from a 1280x720 webcam (plan B); "
                             "rotated: webcam mounted upright, image turned back to 9:16 like the training videos")
    parser.add_argument("--rotate", choices=("cw", "ccw"), default="cw", help="turn direction for --frame rotated")
    parser.add_argument("--upside-down", action="store_true",
                        help="webcam mounted upside down: turn the raw image 180 degrees first (use with portrait)")
    args = parser.parse_args()
    if args.frame is None:
        args.frame = "rotated" if args.web else "landscape"
    path = write_client_config(load_or_create(), args.server_ip,
                               WEB_CLIENT_CONFIG_PATH if args.web else CLIENT_CONFIG_PATH,
                               web=args.web, camera_index=args.camera_index, port=args.port,
                               frame=args.frame, rotate=args.rotate, upside_down=args.upside_down,
                               https=args.https, tls_ca_file=args.tls_ca_file)
    print("Created %s (contains the token; do not share it); frame=%s%s" % (
        path, args.frame, (", rotate=%s" % args.rotate if args.frame == "rotated" else "")
        + (", upside_down" if args.upside_down else "")))


if __name__ == "__main__":
    main()
