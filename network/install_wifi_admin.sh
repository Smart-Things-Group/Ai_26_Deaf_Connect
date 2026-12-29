#!/usr/bin/env bash
# Cài trang "Cài đặt WiFi" (/cai-dat-wifi) trên Jetson: người dùng đổi WiFi nguồn mà không cần mật khẩu sudo.
#   sudo ./install_wifi_admin.sh            cài script dc-wifi, quyền sudo không mật khẩu cho riêng script, hỏi mã PIN
#   sudo ./install_wifi_admin.sh --pin      chỉ đổi mã PIN
#   sudo ./install_wifi_admin.sh --remove   gỡ (trang tắt)
# Sau mỗi lần chạy, dịch vụ deafconnect-https được khởi động lại.
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Hãy chạy bằng sudo: sudo $0 $*"; exit 1; }

USER_NAME=${DEAFCONNECT_USER:-proe}
HELPER=/usr/local/bin/dc-wifi
RULE=/etc/sudoers.d/deafconnect-wifi
CONFIG=$(cd .. && pwd)/server/config.local.json
SERVICE=deafconnect-https

set_pin() {   # $1: PIN hoặc rỗng (xoá)
    PIN="$1" python3 - "$CONFIG" <<'EOF'
import json, os, sys
path = sys.argv[1]
config = json.load(open(path, encoding="utf-8-sig"))
if os.environ["PIN"]:
    config["wifi_admin_pin"] = os.environ["PIN"]
else:
    config.pop("wifi_admin_pin", None)
with open(path, "w", encoding="utf-8") as f:   # ghi đè tại chỗ: giữ chủ sở hữu proe
    f.write(json.dumps(config, indent=2) + "\n")
EOF
}

ask_pin() {
    while true; do
        read -rsp "Mã PIN cho trang Cài đặt WiFi (4-12 chữ số, nên dùng 6): " A; echo
        read -rsp "Nhập lại mã PIN: " B; echo
        if [ "$A" != "$B" ]; then echo "Hai lần nhập không giống nhau."; continue; fi
        if ! [[ "$A" =~ ^[0-9]{4,12}$ ]]; then echo "Mã PIN phải gồm 4-12 chữ số."; continue; fi
        set_pin "$A"; break
    done
}

case "${1:-}" in
--remove)
    rm -f "$RULE" "$HELPER"
    set_pin ""
    systemctl restart "$SERVICE"
    echo "Đã gỡ. Trang Cài đặt WiFi đã tắt."
    exit 0
    ;;
--pin)
    [ -x "$HELPER" ] || { echo "Chưa cài. Chạy: sudo $0"; exit 1; }
    ask_pin
    ;;
"")
    install -o root -g root -m 0755 dc-wifi "$HELPER"
    TMP=$(mktemp)
    printf '%s ALL=(root) NOPASSWD: %s\n' "$USER_NAME" "$HELPER" > "$TMP"
    if ! visudo -cf "$TMP" > /dev/null; then rm -f "$TMP"; echo "Lỗi cú pháp quyền sudo, chưa đổi gì."; exit 1; fi
    install -o root -g root -m 0440 "$TMP" "$RULE"
    rm -f "$TMP"
    ask_pin
    ;;
*)
    echo "Cách dùng: sudo $0 [--pin|--remove]"; exit 2
    ;;
esac

systemctl restart "$SERVICE"
echo "Xong. Mở https://192.168.50.1:8443/cai-dat-wifi từ máy đang nối WiFi EarConnex."
