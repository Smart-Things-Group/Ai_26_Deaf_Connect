"""Điểm vào của DeafConnectFull.exe và DeafConnectDemo.exe (quyết định chủ dự án 23-12 và 24-12-2026).

Hỏi cách chạy, rồi chạy server (--edition full|demo) và mở trình duyệt:
  1. Hội thoại trên máy này (webcam máy này).
  2. Phiên khám trên một máy: hai cửa sổ Bác sĩ (/doctor/) và Bệnh nhân (Trang chủ theo lĩnh vực).
  3. Phiên khám với máy tính bảng qua WiFi: máy này là Bác sĩ, máy tính bảng mở https://<IP>:8443/patient/.
Cấu hình, token, chứng chỉ HTTPS và log ghi vào %LOCALAPPDATA%\\DeafConnect<Full|Demo>, tạo trên chính máy này.
Bản Full đọc khóa Gemini/NOVA từ file .env cạnh exe nếu người dùng tự đặt; exe không chứa khóa nào.
Đóng cửa sổ này là tắt chương trình.
"""
import ipaddress
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dc_build import EDITION  # do build_apps.py tạo: "full" hoặc "demo"

NAME = "Deaf Connect" + (" Demo" if EDITION == "demo" else "")
DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / ("DeafConnectDemo" if EDITION == "demo" else "DeafConnectFull")
LOCAL_PORTS, LAN_PORTS = range(8765, 8776), range(8443, 8454)


def free_port(ports, host):
    for port in ports:
        with socket.socket() as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise SystemExit("Không còn cổng trống từ %d tới %d." % (ports[0], ports[-1]))


def lan_addresses():
    """Địa chỉ IPv4 riêng của máy này (WiFi/LAN). Địa chỉ đi ra mạng đứng đầu."""
    found = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # không gửi gói nào, chỉ để hệ điều hành chọn card mạng
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    out = []
    for ip in found:
        address = ipaddress.ip_address(ip)
        if address.is_private and not address.is_loopback and ip not in out:
            out.append(ip)
    return out


def certificate(addresses):
    """Chứng chỉ HTTPS tự ký cho các IP của máy này, tạo tại chỗ (không có khóa nào đi kèm exe)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    folder = DATA / "tls"
    cert, key, names = folder / "server.crt", folder / "server.key", folder / "ips.txt"
    wanted = ",".join(sorted(addresses + ["127.0.0.1"]))
    if cert.is_file() and key.is_file() and names.is_file() and names.read_text() == wanted:
        return cert, key
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    private = ec.generate_private_key(ec.SECP384R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NAME + " (máy này)")])
    built = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(private.public_key())
             .serial_number(x509.random_serial_number())
             .not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=365))
             .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))
                                                         for ip in wanted.split(",")]), critical=False)
             .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
             .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
             .sign(private, hashes.SHA384()))
    key.write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    cert.write_bytes(built.public_bytes(serialization.Encoding.PEM))
    names.write_text(wanted)
    return cert, key


def wait_ready(url, pages, notes):
    for _ in range(600):
        try:
            with urllib.request.urlopen(url + "/v1/health", timeout=2) as r:
                if r.status == 200:
                    print("\n%s đã sẵn sàng." % NAME, flush=True)
                    for line in notes:
                        print(line, flush=True)
                    print("Đóng cửa sổ này để tắt.\n", flush=True)
                    for page in pages:
                        print("  Mở: " + url + page, flush=True)
                        if not os.environ.get("DEAFCONNECT_NO_BROWSER"):  # chỉ để chạy thử tự động
                            webbrowser.open_new(url + page)
                            time.sleep(1)
                    return
        except OSError:
            pass
        time.sleep(.5)


def choose_mode():
    print("Chọn cách chạy:")
    print("  1. Hội thoại trên máy này (mặc định)")
    print("  2. Phiên khám trên một máy: cửa sổ Bác sĩ + cửa sổ Bệnh nhân")
    print("  3. Phiên khám với máy tính bảng qua WiFi (máy này là Bác sĩ)")
    try:
        answer = input("Nhập 1, 2 hoặc 3 rồi Enter: ").strip()
    except EOFError:
        answer = ""
    return answer if answer in ("1", "2", "3") else "1"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    os.environ["DEAFCONNECT_DATA"] = str(DATA)
    if EDITION == "full":
        os.environ["DEAFCONNECT_ENV"] = str(Path(sys.argv[0]).resolve().parent / ".env")
        from server.envcheck import console_line
        print(console_line(os.environ["DEAFCONNECT_ENV"]), flush=True)   # chỉ tên biến, không in khóa
    print("%s. Bản thử nghiệm, chưa thẩm định. Không dùng cho cấp cứu hay khám chữa bệnh.\n" % NAME, flush=True)
    mode = os.environ.get("DEAFCONNECT_MODE") or choose_mode()
    args = ["--edition", EDITION, "--extras", "--multi-session", "--max-sessions", "3"]
    if EDITION == "full":
        args += ["--model", "k16_a6", "--llm", "assist"]
        if os.environ.get("DEAFCONNECT_LOW_LIGHT") != "0":  # chủ dự án duyệt bật 27-12-2026; đặt 0 để so với cách cũ
            args.append("--low-light")
        if os.environ.get("DEAFCONNECT_LIVE_SIGNING") != "0":  # chủ dự án duyệt 27-12-2026: luật hai tay, ký nhanh
            args.append("--live-signing")
    local = free_port(LOCAL_PORTS, "127.0.0.1")
    notes = []
    if mode == "3":
        addresses = lan_addresses()
        if not addresses:
            raise SystemExit("Máy này chưa nối WiFi/LAN nên máy tính bảng không vào được. Chọn cách 2 hoặc nối mạng.")
        cert, key = certificate(addresses)
        port = free_port(LAN_PORTS, "0.0.0.0")
        args += ["--host", "0.0.0.0", "--port", str(port), "--tls-cert", str(cert), "--tls-key", str(key),
                 "--local-port", str(local)]
        pages = ["/doctor/"]
        notes = ["Máy tính bảng (cùng WiFi) mở: " + " hoặc ".join("https://%s:%d/patient/" % (ip, port) for ip in addresses),
                 "Trên máy tính bảng: chọn Y tế -> Khám với bác sĩ, hoặc Trình báo công an -> Trình báo với cán bộ.",
                 "Trình duyệt máy tính bảng báo chứng chỉ chưa tin cậy: chọn Nâng cao -> Tiếp tục.",
                 "Nếu Windows hỏi tường lửa: cho phép mạng Riêng tư (Private)."]
    else:
        args += ["--host", "127.0.0.1", "--port", str(local)]
        pages = ["/doctor/", "/?camera=browser"] if mode == "2" else ["/?camera=browser"]
    print("Đang mở (MediaPipe và model mất khoảng 10-30 giây)...", flush=True)
    sys.argv = [sys.argv[0]] + args
    threading.Thread(target=wait_ready, args=("http://127.0.0.1:%d" % local, pages, notes), daemon=True).start()
    from server.__main__ import main as serve
    serve()


if __name__ == "__main__":
    try:
        main()
    except BaseException as exc:  # cửa sổ không tắt ngay, để người dùng đọc được lỗi
        if isinstance(exc, KeyboardInterrupt):
            raise
        import traceback
        traceback.print_exc()
        print("\nLỗi: %s" % exc)
        try:
            input("Nhấn Enter để đóng...")
        except EOFError:
            pass
