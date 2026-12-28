"""Cấu hình riêng của laptop (server/config.local.json). Token tạo ngẫu nhiên, không in ra log."""
import json
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Nơi ghi (cấu hình, token, log, bộ đệm giọng). Mặc định là ROOT; bản Demo đóng gói đặt DEAFCONNECT_DATA (%LOCALAPPDATA%).
DATA_ROOT = Path(os.environ["DEAFCONNECT_DATA"]) if os.environ.get("DEAFCONNECT_DATA") else ROOT
CONFIG_PATH = DATA_ROOT / "server" / "config.local.json"
MODELS_PATH = ROOT / "server" / "models"
# Khóa Gemini/NOVA: exe đóng gói đặt DEAFCONNECT_ENV = .env cạnh exe (người dùng tự tạo; exe không chứa khóa).
ENV_PATH = Path(os.environ["DEAFCONNECT_ENV"]) if os.environ.get("DEAFCONNECT_ENV") else ROOT / "server" / ".env"
DEFAULTS = {"host": "0.0.0.0", "port": 8000, "sample_interval_ms": 25, "model": "k12_a5", "phrase_pause_s": 2.0}


def load_or_create(path=CONFIG_PATH):
    path = Path(path)
    if path.is_file():
        config = dict(DEFAULTS, **json.loads(path.read_text(encoding="utf-8-sig")))
    else:
        config = dict(DEFAULTS, token=secrets.token_urlsafe(32))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    if not isinstance(config.get("token"), str) or len(config["token"]) < 32:
        raise ValueError("token in %s is missing or too short" % path)
    if not isinstance(config.get("sample_interval_ms"), int) or not 25 <= config["sample_interval_ms"] <= 250:
        raise ValueError("sample_interval_ms must be an integer from 25 to 250")
    # live_pause_s (tùy chọn): thời gian chờ hết câu riêng cho --live-signing; không có thì dùng LIVE_PAUSE_S.
    for key in ("phrase_pause_s", "live_pause_s"):
        pause = config.get(key, 2.0)
        if isinstance(pause, bool) or not isinstance(pause, (int, float)) or not 0.5 <= pause <= 10:
            raise ValueError("%s must be a number from 0.5 to 10" % key)
    return config
