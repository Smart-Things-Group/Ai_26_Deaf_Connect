#!/usr/bin/env bash
# Demo giao diện web trên Jetson (hoặc Linux bất kỳ): server + camera + Firefox toàn màn hình.
#   ./start_demo.sh                 camera /dev/video0
#   CAMERA_INDEX=1 ./start_demo.sh  camera khác
#   NO_BROWSER=1 ./start_demo.sh    chỉ chạy server và camera
#   PORT=8000 ./start_demo.sh       đổi cổng (mặc định 8090; cổng 8000 trên Jetson đang có app điểm danh)
# Biến môi trường: SERVER_PY (Python 3.12 của server), CLIENT_PY (Python có OpenCV cho camera).
set -euo pipefail
cd "$(dirname "$0")"

SERVER_PY="${SERVER_PY:-.venv/bin/python}"
CLIENT_PY="${CLIENT_PY:-python3}"
CAMERA_INDEX="${CAMERA_INDEX:-0}"
PORT="${PORT:-8090}"
SCANNER="${SCANNER:-v11}"
LLM="${LLM:-assist}"         # assist | strict    # v11 (đã khoá) | v11_hands80 (ứng viên thử, chưa kiểm chứng độc lập)
FRAME="${FRAME:-rotated}"   # webcam dựng dọc, 9:16 như video train; FRAME=portrait (webcam ngang, cắt 3:4) | landscape
ROTATE="${ROTATE:-cw}"      # ảnh ngược đầu thì ROTATE=ccw
# Mạng được tự nhận token camera: mặc định KHÔNG có (người xem không cần token khi bật xem công khai).
# Mặc định mở cho máy trong mạng nội bộ 192.168.x (yêu cầu chủ dự án 04-12), không mở cho Internet; TRUST_NET= để chỉ Jetson.
TRUST_NET="${TRUST_NET:-192.168.0.0/16}"
# Xem công khai (mặc định): máy nào vào được mạng, gõ http://<IP Jetson>:PORT là xem được, không cần token.
# Gửi ảnh camera vẫn cần token. Tắt: PUBLIC_VIEW=0 ./start_demo.sh
PUBLIC_VIEW="${PUBLIC_VIEW:-1}"
VIEW_FLAG=""; [ "$PUBLIC_VIEW" = "1" ] && VIEW_FLAG="--public-view"
URL="http://127.0.0.1:${PORT}/"
mkdir -p logs

"$SERVER_PY" -m server.tools.create_client_config --server-ip 127.0.0.1 --web --camera-index "$CAMERA_INDEX" --port "$PORT" --frame "$FRAME" --rotate "$ROTATE" ${UPSIDE_DOWN:+--upside-down}

PIDS=()
cleanup() { for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done; }
trap cleanup EXIT INT TERM

"$SERVER_PY" -m server --port "$PORT" --scanner "$SCANNER" --llm "$LLM" ${TRUST_NET:+--trust-web-network "$TRUST_NET"} $VIEW_FLAG >> logs/demo_server.out 2>&1 &
PIDS+=($!)
echo "Đang chờ server (MediaPipe và model mất vài giây)..."
for _ in $(seq 1 90); do
  if curl -sf "${URL}v1/health" > /dev/null; then break; fi
  kill -0 "${PIDS[0]}" 2>/dev/null || { echo "Server dừng. Xem logs/demo_server.out"; exit 1; }
  sleep 1
done

"$CLIENT_PY" -m yanshee_client --no-ui --config dist/private/config.web.json >> logs/demo_camera.out 2>&1 &
PIDS+=($!)

if [ -z "${NO_BROWSER:-}" ]; then
  # Hồ sơ Firefox riêng: cho phép tự phát tiếng, không hỏi khôi phục phiên.
  PROFILE="$PWD/logs/firefox-profile"
  mkdir -p "$PROFILE"
  cat > "$PROFILE/user.js" <<'EOF'
user_pref("media.autoplay.default", 0);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.shell.checkDefaultBrowser", false);
EOF
  firefox --kiosk --no-remote --profile "$PROFILE" "$URL" >> logs/demo_browser.out 2>&1 &
  PIDS+=($!)
fi

echo "Đang chạy: $URL  (Ctrl+C để dừng tất cả)"
wait "${PIDS[0]}"
