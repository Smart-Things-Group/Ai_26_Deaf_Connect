# -*- coding: utf-8 -*-
"""Đọc config.json. Địa chỉ server chỉ khai báo ở file đó, không nằm trong mã."""
import json
from urllib.parse import urlsplit

DEFAULTS = {
    "server_url": None,
    "token": None,
    "tls_ca_file": None,
    "camera_index": 0,
    "send_fps": 30,
    "jpeg_quality": 80,
    "audio_enabled": True,
    "audio_player": ["mpg123", "-q"],
    "speech_max_age_s": 8,
    # "landscape": camera 640x480 như robot. "portrait": lấy ảnh lớn hơn (mặc định 1280x720), cắt vùng dọc 3:4
    # ở giữa rồi đưa về 480x640, cho giống video điện thoại mà model đã học (phương án B, 04-12-2026).
    # "rotated": webcam dựng DỌC (xoay 90°): xoay ảnh lại thành 720x1280 = 9:16 như video train, gửi 360x640.
    "frame": "landscape",
    "rotate": "cw",  # chiều xoay ảnh lại khi frame = "rotated": "cw" (theo kim đồng hồ) hoặc "ccw"
    # true: webcam lắp ngược (ảnh lộn đầu): quay ảnh gốc 180° trước khi cắt/xoay. Dùng với "portrait"/"landscape".
    "upside_down": False,
    "capture_width": 1280,
    "capture_height": 720,
}


class ConfigError(Exception):
    pass


def _number(config, name, low, high):
    value = config[name]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ConfigError("{} must be a number from {} to {}".format(name, low, high))


def load_config(path):
    try:
        # utf-8-sig: chấp nhận file lưu bằng Notepad trên Windows.
        with open(path, "r", encoding="utf-8-sig") as stream:
            values = json.load(stream)
    except (OSError, ValueError) as exc:
        raise ConfigError("cannot read {}: {}".format(path, exc))
    if not isinstance(values, dict):
        raise ConfigError("config must be a JSON object")
    unknown = sorted(set(values) - set(DEFAULTS))
    if unknown:
        raise ConfigError("unknown setting: " + ", ".join(unknown))
    config = dict(DEFAULTS)
    config.update(values)

    url, token = config["server_url"], config["token"]
    try:
        parsed = urlsplit(url) if isinstance(url, str) else None
        valid_url = (parsed is not None and parsed.scheme in ("http", "https")
                     and parsed.hostname and parsed.port and parsed.path in ("", "/")
                     and not parsed.query and not parsed.fragment)
    except ValueError:
        valid_url = False
    if not valid_url:
        raise ConfigError("server_url must look like http(s)://SERVER_IP:PORT")
    config["server_url"] = url.rstrip("/")
    if config["tls_ca_file"] is not None and (not isinstance(config["tls_ca_file"], str)
                                               or not config["tls_ca_file"].strip()):
        raise ConfigError("tls_ca_file must be a certificate path")
    if not isinstance(token, str) or not token:
        raise ConfigError("token is missing; copy it from the laptop config")
    _number(config, "camera_index", 0, 64)
    _number(config, "send_fps", 1, 30)
    _number(config, "jpeg_quality", 30, 100)
    _number(config, "speech_max_age_s", 1, 60)
    if config["frame"] not in ("landscape", "portrait", "rotated"):
        raise ConfigError('frame must be "landscape", "portrait" or "rotated"')
    if config["rotate"] not in ("cw", "ccw"):
        raise ConfigError('rotate must be "cw" or "ccw"')
    if not isinstance(config["upside_down"], bool):
        raise ConfigError("upside_down must be true or false")
    _number(config, "capture_width", 320, 4096)
    _number(config, "capture_height", 240, 4096)
    if not isinstance(config["audio_enabled"], bool):
        raise ConfigError("audio_enabled must be true or false")
    player = config["audio_player"]
    if not isinstance(player, list) or not player or not all(isinstance(p, str) for p in player):
        raise ConfigError('audio_player must be a list such as ["mpg123", "-q"]')
    return config
