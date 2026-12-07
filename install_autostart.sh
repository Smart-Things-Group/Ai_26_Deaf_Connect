#!/usr/bin/env bash
# Cài MỘT LẦN để Jetson tự chạy demo mỗi khi bật máy, không cần chạy lại script nào:
#   - WiFi "DeafConnect" tự theo kênh của WiFi nguồn (network/install_ap.sh + canh chừng 30 giây)
#   - server (cổng 8090) và camera là dịch vụ systemd, tự chạy lại khi lỗi
#   - màn hình Jetson mở Firefox toàn màn hình khi đăng nhập desktop
# Đổi WiFi nguồn (LHU AI LAB, hotspot điện thoại...) chỉ cần nối WiFi như bình thường; server không cần khởi động lại.
#
#   sudo ./install_autostart.sh            cài (chạy ./setup_jetson.sh trước)
#   sudo ./install_autostart.sh --remove   gỡ tự chạy (giữ cấu hình WiFi DeafConnect và code)
# Tuỳ chọn: SCANNER=v11|v11_hands80|v11_class, FRAME=rotated|portrait|landscape, ROTATE=cw|ccw, CAMERA_INDEX=0, PORT=8090
#   FRAME=rotated (mặc định, quyết định 04-12): webcam DỰNG DỌC, ảnh xoay lại thành 9:16 như video train.
#   Ảnh trên màn hình bị ngược đầu thì cài lại với ROTATE=ccw. Webcam chưa dựng dọc thì dùng FRAME=portrait.
#   Không chắc hướng nào: dừng camera rồi chạy python3 -m yanshee_client.camera_snapshot (ảnh 4 lựa chọn A-D).
#   UPSIDE_DOWN=1: webcam lắp ngược, quay ảnh 180° (dùng với FRAME=portrait).
set -euo pipefail
cd "$(dirname "$0")"
DIR="$PWD"
[ "$(id -u)" = 0 ] || { echo "Hãy chạy bằng sudo: sudo $0 $*"; exit 1; }
RUN_USER="${SUDO_USER:-$(logname 2>/dev/null || echo "")}"
[ -n "$RUN_USER" ] && [ "$RUN_USER" != root ] || { echo "Chạy bằng sudo từ tài khoản sẽ dùng demo (không phải root)"; exit 1; }
RUN_HOME="$(getent passwd "$RUN_USER" | cut -d: -f6)"
UNITS=/etc/systemd/system
AUTOSTART="$RUN_HOME/.config/autostart/deafconnect-kiosk.desktop"

if [ "${1:-}" = "--remove" ]; then
    systemctl disable --now deafconnect-camera.service deafconnect-server.service 2>/dev/null || true
    rm -f "$UNITS/deafconnect-camera.service" "$UNITS/deafconnect-server.service" "$AUTOSTART"
    systemctl daemon-reload
    bash network/install_ap.sh --remove
    echo "Đã gỡ tự chạy. Chạy tay: ./start_demo.sh"
    exit 0
fi

# OPEN_ACCESS=1 (mặc định, theo yêu cầu chủ dự án 04-12): máy trong MẠNG NỘI BỘ (192.168.x, 10.x, 172.16-31.x)
# cũng nhận token, tức là cũng gửi được ảnh camera (cần cho camera điện thoại). Máy từ Internet không được.
# Đặt OPEN_ACCESS=0 để chỉ Jetson gửi ảnh.
OPEN_ACCESS="${OPEN_ACCESS:-1}"
ACCESS_FLAGS=""
[ "$OPEN_ACCESS" = "1" ] && ACCESS_FLAGS=" --trust-web-network 192.168.0.0/16 --trust-web-network 10.0.0.0/8 --trust-web-network 172.16.0.0/12"
LLM="${LLM:-assist}"   # assist: AI phiên dịch được sửa ký hiệu trong ứng viên (04-12); strict: chỉ diễn đạt lại
SCANNER="${SCANNER:-v11}"; FRAME="${FRAME:-rotated}"; ROTATE="${ROTATE:-cw}"; CAMERA_INDEX="${CAMERA_INDEX:-0}"; PORT="${PORT:-8090}"
[ -x .venv/bin/python ] || { echo "Chưa có .venv: chạy ./setup_jetson.sh trước (không cần sudo)"; exit 1; }
as_user() { sudo -u "$RUN_USER" "$@"; }
chmod +x kiosk.sh start_demo.sh setup_jetson.sh network/install_ap.sh network/90-deafconnect-ap

echo "== 1. Token và cấu hình camera (tạo một lần, server và camera dùng chung)"
as_user mkdir -p logs
as_user .venv/bin/python -m server.tools.create_client_config --server-ip 127.0.0.1 --web \
    --port "$PORT" --frame "$FRAME" --rotate "$ROTATE" --camera-index "$CAMERA_INDEX" ${UPSIDE_DOWN:+--upside-down}
[ "$FRAME" = "rotated" ] && echo "   Khung: webcam DỰNG DỌC, xoay ảnh $ROTATE. Ảnh ngược đầu: ROTATE=ccw. Webcam để ngang: FRAME=portrait."

echo "== 2. WiFi DeafConnect tự theo kênh"
bash network/install_ap.sh

echo "== 3. Dịch vụ server và camera"
cat > "$UNITS/deafconnect-server.service" <<EOF
[Unit]
Description=Deaf Connect: server nhận diện và website (cổng $PORT)
After=network.target
Wants=network.target

[Service]
User=$RUN_USER
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python -m server --port $PORT --scanner $SCANNER --llm $LLM --public-view$ACCESS_FLAGS
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
cat > "$UNITS/deafconnect-camera.service" <<EOF
[Unit]
Description=Deaf Connect: camera gửi ảnh cho server
After=deafconnect-server.service
Wants=deafconnect-server.service

[Service]
User=$RUN_USER
SupplementaryGroups=video
WorkingDirectory=$DIR
ExecStart=/usr/bin/python3 -m yanshee_client --no-ui --config dist/private/config.web.json
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now deafconnect-server.service deafconnect-camera.service

echo "== 4. Màn hình Jetson: Firefox toàn màn hình khi đăng nhập"
as_user mkdir -p "$(dirname "$AUTOSTART")"
cat > "$AUTOSTART" <<EOF
[Desktop Entry]
Type=Application
Name=Deaf Connect
Exec=env PORT=$PORT $DIR/kiosk.sh
X-GNOME-Autostart-enabled=true
EOF
chown "$RUN_USER": "$AUTOSTART"

echo "== Kiểm tra"
for _ in $(seq 1 60); do curl -sf "http://127.0.0.1:$PORT/v1/health" > /dev/null && break; sleep 2; done
curl -s "http://127.0.0.1:$PORT/v1/health" && echo
systemctl --no-pager --lines=0 status deafconnect-server.service deafconnect-camera.service | grep -E "●|Active:" || true
echo
echo "Xong. Từ giờ bật máy là demo tự chạy. Thiết bị vào WiFi DeafConnect mở: http://192.168.50.1:$PORT/"
echo "Log: journalctl -u deafconnect-server -u deafconnect-camera -t deafconnect-ap -f"
echo "Màn hình Firefox mở ở lần đăng nhập desktop tiếp theo (hoặc chạy ngay: $DIR/kiosk.sh &)."
