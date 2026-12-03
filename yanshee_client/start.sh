#!/bin/sh
# Chạy trên robot. Không tự đặt DISPLAY: nếu thiếu màn hình, chương trình sẽ báo rõ lỗi.
cd "$(dirname "$0")/.." || exit 1
exec /usr/bin/python3 -m yanshee_client "$@"
