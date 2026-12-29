"""Trang "Cài đặt WiFi" (/cai-dat-wifi): đổi WiFi nguồn của Jetson mà người dùng không cần mật khẩu sudo.

Server chạy bằng tài khoản proe và gọi `sudo -n /usr/local/bin/dc-wifi`. Script đó thuộc root, chỉ lưu WiFi nguồn và
cho biết đang nối WiFi nào; sudo không mật khẩu chỉ cấp cho đúng file này (network/install_wifi_admin.sh).
Mật khẩu WiFi đi qua stdin, không nằm trên dòng lệnh (sudo ghi dòng lệnh vào nhật ký hệ thống). Không ghi log mật khẩu.
Trang khóa bằng mã PIN chủ dự án đặt (wifi_admin_pin trong config.local.json); không có PIN thì trang tắt.
"""
import hmac
import logging
import re
import subprocess
import threading
import time
from collections import deque

log = logging.getLogger(__name__)
HELPER = "/usr/local/bin/dc-wifi"
PIN = re.compile(r"\A[0-9]{6,12}\Z")
MAX_FAILURES = 5          # một máy sai PIN chừng này lần trong LOCK_S giây thì máy đó bị khóa
LOCK_S = 300.0
MAX_TOTAL_FAILURES = 20   # mọi máy cộng lại sai chừng này lần trong TOTAL_S giây thì khóa tất cả (máy có thể đổi IP)
TOTAL_S = 3600.0
TIMEOUT_S = 30.0
CONNECTIVITY = ("full", "limited", "portal", "none", "unknown")
# Mã thoát của dc-wifi -> lỗi trả về trang.
EXIT_CODES = {3: "invalid_ssid", 4: "invalid_password", 5: "save_failed"}


class WifiError(Exception):
    """Mã lỗi ngắn, an toàn để trả về trang (không chứa tên hay mật khẩu WiFi)."""


class WifiLocked(Exception):
    pass


def valid_pin(pin):
    return isinstance(pin, str) and bool(PIN.match(pin))


def check_ssid(ssid):
    """Tên WiFi tối đa 32 byte (chữ có dấu tốn 2-3 byte), không có ký tự điều khiển."""
    if not isinstance(ssid, str) or not ssid.strip() or len(ssid.encode("utf-8")) > 32:
        raise WifiError("invalid_ssid")
    if any(ord(c) < 32 or ord(c) == 127 for c in ssid):
        raise WifiError("invalid_ssid")


def check_password(password):
    """WPA: 8-63 ký tự ASCII in được (không dấu). Rỗng = WiFi mở."""
    if password == "":
        return
    if not isinstance(password, str) or not 8 <= len(password) <= 63 or not all(32 <= ord(c) <= 126 for c in password):
        raise WifiError("invalid_password")


class WifiControl:
    def __init__(self, pin, command=("sudo", "-n", HELPER), run=None, clock=time.monotonic):
        if not valid_pin(pin):
            raise ValueError("wifi_admin_pin must be 6-12 digits")
        self._pin = pin.encode("ascii")
        self._command = list(command)
        self._run = run or _run
        self._clock = clock
        self._failures = {}   # địa chỉ máy -> các lần sai gần đây
        self._total = deque()
        self._lock = threading.Lock()

    def check_pin(self, given, client=""):
        """True nếu đúng PIN. Máy (client) sai nhiều lần, hoặc cả mạng sai quá nhiều: WifiLocked, kể cả khi đúng."""
        with self._lock:
            now = self._clock()
            _expire(self._total, now - TOTAL_S)
            for address in list(self._failures):
                if not _expire(self._failures[address], now - LOCK_S):
                    del self._failures[address]
            mine = self._failures.get(client, ())
            if len(mine) >= MAX_FAILURES or len(self._total) >= MAX_TOTAL_FAILURES:
                raise WifiLocked()
            ok = isinstance(given, str) and hmac.compare_digest(given.encode("utf-8", "replace"), self._pin)
            if not ok:
                self._failures.setdefault(client, deque()).append(now)
                self._total.append(now)
                log.warning("wifi_admin_bad_pin client_failures=%d total=%d", len(self._failures[client]),
                            len(self._total))
            return ok

    def status(self):
        """{"ssid": WiFi nguồn đang nối hoặc "", "internet": full|limited|portal|none|unknown}."""
        code, out = self._run(self._command + ["status"], "")
        lines = (out if code == 0 else "").splitlines() + ["", ""]
        connectivity = lines[1].strip()
        return {"ssid": lines[0].strip(), "internet": connectivity if connectivity in CONNECTIVITY else "unknown"}

    def save(self, ssid, password):
        check_ssid(ssid)
        check_password(password)
        code, _ = self._run(self._command + ["set", ssid], password + "\n")
        if code != 0:
            log.warning("wifi_admin_save_failed code=%s", code)
            raise WifiError(EXIT_CODES.get(code, "command_failed"))
        log.info("wifi_admin_saved")


def _expire(times, before):
    while times and times[0] <= before:
        times.popleft()
    return times


def _run(args, stdin):
    try:
        result = subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("wifi_admin_command_failed type=%s", type(exc).__name__)
        return -1, ""
    return result.returncode, result.stdout
