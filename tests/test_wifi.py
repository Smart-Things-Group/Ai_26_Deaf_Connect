"""Trang Cài đặt WiFi (/cai-dat-wifi) và script dc-wifi, 30-12-2026. Không đổi WiFi thật: nmcli, iw là bản giả."""
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from server.api.http_api import make_server
from server.wifi import LOCK_S, MAX_FAILURES, HELPER, WifiControl, WifiError, WifiLocked, valid_pin

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class FakeRun:
    def __init__(self, status="Nhà Lan\nfull\n", code=0):
        self.calls, self.status, self.code = [], status, code

    def __call__(self, args, stdin):
        self.calls.append((args, stdin))
        if args[-1] == "status":
            return 0, self.status
        return self.code, ""


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class WifiControlTest(unittest.TestCase):
    def control(self, **options):
        self.run, self.clock = FakeRun(**options), Clock()
        return WifiControl("246810", run=self.run, clock=self.clock)

    def test_pin_must_be_4_to_12_digits(self):
        for pin in ("1234", "123456789012"):
            self.assertTrue(valid_pin(pin))
        for pin in ("123", "1234567890123", "12a4", "", None, 1234, "12 34"):
            self.assertFalse(valid_pin(pin), pin)
            with self.assertRaises(ValueError):
                WifiControl(pin)

    def test_wrong_pins_lock_the_page_for_a_while_even_for_the_right_pin(self):
        wifi = self.control()
        self.assertTrue(wifi.check_pin("246810"))
        with self.assertLogs("server.wifi", "WARNING"):
            for _ in range(MAX_FAILURES):
                self.assertFalse(wifi.check_pin("000000"))
        with self.assertRaises(WifiLocked):
            wifi.check_pin("246810")
        self.clock.now += LOCK_S
        self.assertTrue(wifi.check_pin("246810"))
        for given in (None, 246810, "", "2468100"):
            with self.assertLogs("server.wifi", "WARNING"):
                self.assertFalse(wifi.check_pin(given), given)

    def test_password_goes_through_stdin_never_on_the_command_line(self):
        wifi = self.control()
        with self.assertLogs("server.wifi", "INFO"):
            wifi.save("Nhà Lan", "matkhau123")
        self.assertEqual(self.run.calls, [(["sudo", "-n", HELPER, "set", "Nhà Lan"], "matkhau123\n")])
        with self.assertLogs("server.wifi", "INFO"):
            wifi.save("Quan ca phe", "")  # WiFi mở
        self.assertEqual(self.run.calls[-1], (["sudo", "-n", HELPER, "set", "Quan ca phe"], "\n"))

    def test_invalid_names_and_passwords_are_refused_before_calling_sudo(self):
        wifi = self.control()
        for ssid in ("", "   ", "a" * 33, "Nhà " * 9, "Wi\nFi", "a\x00b", None, 5):
            with self.assertRaises(WifiError, msg=repr(ssid)) as caught:
                wifi.save(ssid, "matkhau123")
            self.assertEqual(str(caught.exception), "invalid_ssid")
        for password in ("1234567", "x" * 64, "mật khẩu dài", "abc\ndefgh", None):
            with self.assertRaises(WifiError, msg=repr(password)) as caught:
                wifi.save("Nhà Lan", password)
            self.assertEqual(str(caught.exception), "invalid_password")
        self.assertEqual(self.run.calls, [])

    def test_helper_exit_codes_become_short_errors(self):
        for code, error in ((3, "invalid_ssid"), (4, "invalid_password"), (5, "save_failed"), (1, "command_failed"),
                            (-1, "command_failed")):
            wifi = self.control(code=code)
            with self.assertLogs("server.wifi", "WARNING"), self.assertRaises(WifiError) as caught:
                wifi.save("Nhà Lan", "matkhau123")
            self.assertEqual(str(caught.exception), error)

    def test_status(self):
        self.assertEqual(self.control().status(), {"ssid": "Nhà Lan", "internet": "full"})
        self.assertEqual(self.control(status="\nnone\n").status(), {"ssid": "", "internet": "none"})
        self.assertEqual(self.control(status="X\nweird\n").status(), {"ssid": "X", "internet": "unknown"})
        self.assertEqual(self.control(status="").status(), {"ssid": "", "internet": "unknown"})


class WifiHttpTest(unittest.TestCase):
    def start(self, wifi):
        server = make_server("127.0.0.1", 0, None, lambda name: (False, None), "token", web_root=WEB, wifi_admin=wifi)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def call(self, method, path, body=None, header=True, origin=True):
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if header:
            headers["X-Requested-With"] = "DeafConnect"
        if origin:
            headers["Origin"] = origin if isinstance(origin, str) else "http://127.0.0.1:%d" % self.port
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        try:
            return response.status, json.loads(data)
        except ValueError:
            return response.status, data

    def wifi(self, **options):
        self.run = FakeRun(**options)
        return WifiControl("246810", run=self.run)

    def test_page_and_commands_are_absent_without_a_pin(self):
        self.start(None)
        for method, path in (("GET", "/cai-dat-wifi"), ("POST", "/v1/wifi/status"), ("POST", "/v1/wifi/save")):
            self.assertEqual(self.call(method, path, {"pin": "246810"})[0], 404, path)

    def test_page_is_served_and_not_linked_from_the_main_pages(self):
        self.start(self.wifi())
        self.assertEqual(self.call("GET", "/cai-dat-wifi"), (200, (WEB / "wifi.html").read_bytes()))
        for name in ("index.html", "doctor.html", "app.js", "doctor.js"):
            self.assertNotIn("cai-dat-wifi", (WEB / name).read_text(encoding="utf-8"), name)

    def test_status_and_save_need_the_pin(self):
        self.start(self.wifi())
        self.assertEqual(self.call("POST", "/v1/wifi/status", {"pin": "246810"}),
                         (200, {"ssid": "Nhà Lan", "internet": "full"}))
        with self.assertLogs("server.wifi", "WARNING"):
            self.assertEqual(self.call("POST", "/v1/wifi/save", {"pin": "111111", "ssid": "X", "password": ""}),
                             (403, {"error": "wrong_pin"}))
        self.assertEqual([args[-1] for args, _ in self.run.calls], ["status"])
        with self.assertLogs("server.wifi", "INFO"):
            self.assertEqual(self.call("POST", "/v1/wifi/save", {"pin": "246810", "ssid": "Nhà Lan", "password": "matkhau123"}),
                             (200, {"ssid": "Nhà Lan", "internet": "full"}))
        self.assertEqual(self.run.calls[-2], (["sudo", "-n", HELPER, "set", "Nhà Lan"], "matkhau123\n"))

    def test_bad_input_and_lock(self):
        self.start(self.wifi())
        self.assertEqual(self.call("POST", "/v1/wifi/save", {"pin": "246810", "ssid": "Nhà Lan", "password": "ngan"}),
                         (400, {"error": "invalid_password"}))
        with self.assertLogs("server.wifi", "WARNING"):
            for _ in range(MAX_FAILURES):
                self.call("POST", "/v1/wifi/status", {"pin": "000000"})
        self.assertEqual(self.call("POST", "/v1/wifi/status", {"pin": "246810"}), (429, {"error": "pin_locked"}))

    def test_other_sites_cannot_call_it(self):
        self.start(self.wifi())
        for options in ({"header": False}, {"origin": "http://evil.example"}):
            self.assertEqual(self.call("POST", "/v1/wifi/status", {"pin": "246810"}, **options)[0], 403, options)
        self.assertEqual(self.call("GET", "/v1/wifi/status")[0], 404)
        self.assertEqual(self.call("POST", "/v1/wifi/other", {"pin": "246810"})[0], 404)
        self.assertEqual(self.run.calls, [])


STUB_NMCLI = """#!/bin/sh
echo "$*" >> "$STUB_LOG"
case "$*" in
  "-g 802-11-wireless.ssid connection show DeafConnect-AP") echo EarConnex ;;
  "-t networking connectivity") echo full ;;
  "connection add"*) exit "${STUB_ADD_RC:-0}" ;;
esac
"""
STUB_IW = """#!/bin/sh
printf 'Connected to 00:11:22:33:44:55 (on wlan0)\\n\\tSSID: Nhà Lan\\n\\tfreq: 2437\\n'
"""


def _sh_path(path):
    """Đường dẫn sh hiểu được: trên Windows (Git Bash) C:/x -> /c/x, vì dấu ":" ngăn các thư mục trong PATH."""
    if os.name != "nt":
        return path.as_posix()
    return subprocess.run(["cygpath", "-u", str(path)], capture_output=True, text=True, check=True).stdout.strip()


@unittest.skipUnless(shutil.which("sh") and (os.name != "nt" or shutil.which("cygpath")), "cần sh để chạy network/dc-wifi")
class HelperScriptTest(unittest.TestCase):
    """network/dc-wifi chạy với nmcli, iw, logger giả (đổi dòng PATH của script sang thư mục giả)."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        stubs = self.dir / "bin"
        stubs.mkdir()
        for name, text in (("nmcli", STUB_NMCLI), ("iw", STUB_IW), ("logger", "#!/bin/sh\n")):
            (stubs / name).write_text(text, encoding="utf-8", newline="\n")
            (stubs / name).chmod(0o755)
        script = (ROOT / "network" / "dc-wifi").read_text(encoding="utf-8")
        self.assertIn("\nPATH=/usr/sbin:/usr/bin:/sbin:/bin\n", script)
        script = script.replace("\nPATH=/usr/sbin:/usr/bin:/sbin:/bin\n", '\nPATH="%s:$PATH"\n' % _sh_path(stubs))
        self.script = self.dir / "dc-wifi"
        self.script.write_text(script, encoding="utf-8", newline="\n")
        self.log = self.dir / "nmcli.log"

    def helper(self, *args, stdin="", add_rc=0):
        env = dict(os.environ, STUB_LOG=_sh_path(self.log), STUB_ADD_RC=str(add_rc), LC_ALL="C")
        result = subprocess.run([shutil.which("sh"), self.script.as_posix(), *args], input=stdin.encode("utf-8"),
                                capture_output=True, env=env, timeout=30)
        return result.returncode, result.stdout.decode("utf-8")

    def nmcli(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_status(self):
        self.assertEqual(self.helper("status"), (0, "Nhà Lan\nfull\n"))

    def test_saves_a_wifi_with_the_password_from_stdin(self):
        self.assertEqual(self.helper("set", "Nhà Lan", stdin="matkhau123\n")[0], 0)
        calls = self.nmcli()
        self.assertEqual(calls[1], "connection delete DeafConnect-Nguon")
        self.assertEqual(calls[2], "connection add type wifi ifname wlan0 con-name DeafConnect-Nguon ssid Nhà Lan "
                                   "autoconnect yes connection.autoconnect-priority 10 wifi-sec.key-mgmt wpa-psk "
                                   "wifi-sec.psk matkhau123")

    def test_open_wifi_has_no_password(self):
        self.assertEqual(self.helper("set", "Quan ca phe", stdin="\n")[0], 0)
        self.assertNotIn("wifi-sec", self.nmcli()[-1])
        self.assertEqual(self.helper("set", "Quan ca phe")[0], 0)  # không có dòng nào

    def test_refuses_bad_calls_without_touching_wifi(self):
        for args, stdin, code in ((("set", "a" * 33), "matkhau123\n", 3), (("set", "EarConnex"), "matkhau123\n", 3),
                                  (("set", ""), "matkhau123\n", 3), (("set", "Wi\tFi"), "matkhau123\n", 3),
                                  (("set", "Nhà Lan"), "1234567\n", 4), (("set", "Nhà Lan"), "x" * 64 + "\n", 4),
                                  (("set", "Nhà Lan"), "mật khẩu dài\n", 4), (("set", "A", "B"), "", 2),
                                  (("set",), "", 2), (("status", "x"), "", 2), (("rm", "-rf"), "", 2), ((), "", 2)):
            self.assertEqual(self.helper(*args, stdin=stdin)[0], code, (args, stdin))
        self.assertFalse(any(line.startswith(("connection add", "connection delete")) for line in self.nmcli()))

    def test_failed_save_is_reported(self):
        self.assertEqual(self.helper("set", "Nhà Lan", stdin="matkhau123\n", add_rc=1)[0], 5)


if __name__ == "__main__":
    unittest.main()
