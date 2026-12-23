#!/usr/bin/env bash
# Server HTTPS cổng 8443 cho demo ký bằng camera điện thoại. Không đụng tới server 8090 (app WebView, màn Jetson).
#   ./start_https.sh                  chạy ngay (Ctrl+C để tắt)
#   sudo ./start_https.sh --install   tự chạy mỗi khi bật Jetson (dịch vụ deafconnect-https)
#   sudo ./start_https.sh --remove    gỡ tự chạy
# Trang chủ có thêm avatar Chữ → Ký hiệu và Mô tả triệu chứng (tắt: EXTRAS=0). Giọng đọc và Mic offline: requirements-voice.txt.
# Tuỳ chọn: MODEL=k12_a5 (mặc định k16_a6, 16 từ), MAX_SESSIONS=3, PORT=8443, LLM=assist|strict, STT=0 (không nạp nhận lời nói offline).
# Cần dist/private/tls/server.crt và server.key (tạo trên laptop: python -m server.tools.create_local_tls --server-ip 192.168.50.1).
# Điện thoại mở: https://192.168.50.1:8443/?camera=phone
set -euo pipefail
cd "$(dirname "$0")"
DIR="$PWD"
PORT="${PORT:-8443}"
MAX_SESSIONS="${MAX_SESSIONS:-3}"
LLM="${LLM:-assist}"
MODEL="${MODEL:-k16_a6}"   # riêng 8443; 8090 vẫn theo server/config.local.json
CERT=dist/private/tls/server.crt
KEY=dist/private/tls/server.key
UNIT=/etc/systemd/system/deafconnect-https.service

if [ "${1:-}" = "--remove" ]; then
    systemctl disable --now deafconnect-https.service 2>/dev/null || true
    rm -f "$UNIT"; systemctl daemon-reload
    echo "Đã gỡ dịch vụ deafconnect-https. Server 8090 không đổi."
    exit 0
fi

[ -f "$CERT" ] && [ -f "$KEY" ] || { echo "Thiếu $CERT hoặc $KEY. Chép từ laptop (jetson/dist/private/tls/) sang Jetson trước."; exit 1; }
[ -x .venv/bin/python ] || { echo "Chưa có .venv: chạy ./setup_jetson.sh trước"; exit 1; }
ARGS=(--port "$PORT" --multi-session --max-sessions "$MAX_SESSIONS" --llm "$LLM" --model "$MODEL"
      --tls-cert "$CERT" --tls-key "$KEY" --public-view)
[ "${EXTRAS:-1}" = "1" ] && ARGS+=(--extras)
[ "${STT:-1}" = "1" ] || ARGS+=(--no-stt)

if [ "${1:-}" = "--install" ]; then
    [ "$(id -u)" = 0 ] || { echo "Hãy chạy: sudo $0 --install"; exit 1; }
    RUN_USER="${SUDO_USER:-$(logname)}"
    cat > "$UNIT" <<EOF
[Unit]
Description=Deaf Connect: server HTTPS $PORT cho camera điện thoại
After=network.target

[Service]
User=$RUN_USER
WorkingDirectory=$DIR
ExecStart=$DIR/.venv/bin/python -m server ${ARGS[*]}
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable --now deafconnect-https.service
    echo "Đã cài. Xem: systemctl status deafconnect-https · log: journalctl -u deafconnect-https -f"
    echo "Điện thoại mở: https://192.168.50.1:$PORT/?camera=phone"
    [ "${EXTRAS:-1}" = "1" ] && echo "Phiên khám: bác sĩ mở https://192.168.50.1:$PORT/doctor/ · iPad bệnh nhân mở https://192.168.50.1:$PORT/patient/"
    exit 0
fi

[ "${EXTRAS:-1}" = "1" ] && echo "Phiên khám: bác sĩ mở https://192.168.50.1:$PORT/doctor/ · iPad bệnh nhân mở https://192.168.50.1:$PORT/patient/"
echo "Điện thoại (WiFi DeafConnect) mở: https://192.168.50.1:$PORT/?camera=phone   · Ctrl+C để tắt"
exec .venv/bin/python -m server "${ARGS[@]}"
