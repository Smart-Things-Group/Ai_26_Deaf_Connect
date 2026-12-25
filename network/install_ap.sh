#!/usr/bin/env bash
# Cài WiFi "EarConnex" tự theo kênh của wlan0 trên Jetson.
#   sudo ./install_ap.sh            cài (hỏi mật khẩu WiFi nếu chưa có cấu hình DeafConnect-AP)
#   sudo ./install_ap.sh --remove   gỡ script tự động (giữ cấu hình DeafConnect-AP)
# Biến tuỳ chọn: SSID (mặc định EarConnex; chạy lại script để đổi tên WiFi đã cài), AP_ADDRESS (mặc định 192.168.50.1/24).
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Hãy chạy bằng sudo: sudo $0 $*"; exit 1; }

CON=DeafConnect-AP
HOOK=/etc/NetworkManager/dispatcher.d/90-deafconnect-ap
UNIT=/etc/systemd/system/deafconnect-ap-boot.service
WATCH=/etc/systemd/system/deafconnect-ap-watch

if [ "${1:-}" = "--remove" ]; then
    systemctl disable --now deafconnect-ap-boot.service deafconnect-ap-watch.timer 2>/dev/null || true
    rm -f "$HOOK" "$UNIT" "$WATCH.service" "$WATCH.timer"
    systemctl daemon-reload
    echo "Đã gỡ script tự động. Cấu hình $CON vẫn còn (xoá: sudo nmcli connection delete $CON)."
    exit 0
fi

command -v iw > /dev/null || { echo "Cài iw..."; apt-get install -y iw; }

if ! nmcli -g NAME connection show | grep -qx "$CON"; then
    read -rsp "Mật khẩu cho WiFi ${SSID:-EarConnex} (ít nhất 8 ký tự): " PSK; echo
    [ "${#PSK}" -ge 8 ] || { echo "Mật khẩu quá ngắn"; exit 1; }
    iw dev ap0 info > /dev/null 2>&1 || iw dev wlan0 interface add ap0 type __ap
    nmcli connection add type wifi ifname ap0 con-name "$CON" autoconnect no ssid "${SSID:-EarConnex}" \
        802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 \
        ipv4.method shared ipv4.addresses "${AP_ADDRESS:-192.168.50.1/24}" \
        wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$PSK"
fi
# Đặt tên WiFi theo SSID (cấu hình cũ tên DeafConnect cũng được đổi khi chạy lại script).
nmcli connection modify "$CON" 802-11-wireless.ssid "${SSID:-EarConnex}"
# Chỉ script bật DeafConnect, sau khi đã biết kênh của wlan0; NetworkManager không tự bật trên kênh cũ.
nmcli connection modify "$CON" connection.autoconnect no

install -m 755 90-deafconnect-ap "$HOOK"
cat > "$UNIT" <<'EOF'
[Unit]
Description=DeafConnect WiFi: bật ở kênh dự phòng nếu khởi động xong mà wlan0 chưa có WiFi nguồn
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 45
ExecStart=/etc/NetworkManager/dispatcher.d/90-deafconnect-ap deafconnect boot

[Install]
WantedBy=multi-user.target
EOF
# Canh chừng mỗi 30 giây: sửa kênh nếu lệch, chuyển sang WiFi đã lưu ở kênh khác khi mất WiFi nguồn.
cat > "$WATCH.service" <<'EOF'
[Unit]
Description=DeafConnect WiFi: kiểm tra kênh và WiFi nguồn
After=NetworkManager.service

[Service]
Type=oneshot
ExecStart=/etc/NetworkManager/dispatcher.d/90-deafconnect-ap deafconnect watch
EOF
cat > "$WATCH.timer" <<'EOF'
[Unit]
Description=DeafConnect WiFi: kiểm tra mỗi 30 giây

[Timer]
OnBootSec=90
OnUnitActiveSec=30

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable deafconnect-ap-boot.service
systemctl enable --now deafconnect-ap-watch.timer
systemctl enable --now NetworkManager-dispatcher.service 2>/dev/null || true

echo "Bật DeafConnect theo kênh hiện tại của wlan0..."
DEAFCONNECT_FOREGROUND=1 "$HOOK" wlan0 up || DEAFCONNECT_FOREGROUND=1 "$HOOK" deafconnect boot || true
sleep 2
journalctl -t deafconnect-ap -n 5 --no-pager || true
nmcli -f GENERAL.STATE,GENERAL.CONNECTION device show ap0 || true
nmcli -f IN-USE,SSID,CHAN device wifi list ifname wlan0 2>/dev/null | grep '^\*' || true
