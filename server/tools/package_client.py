"""Đóng gói riêng phần chạy trên robot: python -m server.tools.package_client

Chỉ lấy các loại file cho phép; config.json (có token), log, model và .venv không bao giờ vào gói.
"""
import zipfile
from pathlib import Path

from ..config import ROOT


def build(client=ROOT / "yanshee_client", output=ROOT / "dist" / "yanshee_client.zip"):
    client, output = Path(client), Path(output)
    files = sorted(client.glob("*.py")) + [client / "start.sh", client / "config.example.json"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            info = zipfile.ZipInfo("yanshee_client/" + path.name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3  # Unix, để giữ quyền chạy của start.sh
            info.external_attr = (0o100755 if path.suffix == ".sh" else 0o100644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes().replace(b"\r\n", b"\n"))
    return output


def main():
    output = build()
    with zipfile.ZipFile(output) as archive:
        for name in archive.namelist():
            print("  " + name)
    print("Created %s (%d bytes, no config.json, model or .venv)" % (output, output.stat().st_size))


if __name__ == "__main__":
    main()
