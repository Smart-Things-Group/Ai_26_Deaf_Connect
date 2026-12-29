"""Địa chỉ của máy này trong WiFi/LAN: dùng cho launcher (exe) và cho mã QR khi trang mở bằng 127.0.0.1."""
import ipaddress
import socket


def lan_addresses():
    """Địa chỉ IPv4 riêng của máy này. Địa chỉ đi ra mạng đứng đầu."""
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
