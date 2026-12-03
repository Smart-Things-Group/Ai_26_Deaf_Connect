#!/usr/bin/env bash
# Màn hình Jetson: chờ server sẵn sàng rồi mở Firefox toàn màn hình. Desktop tự gọi khi đăng nhập
# (~/.config/autostart/deafconnect-kiosk.desktop, do install_autostart.sh tạo). Firefox bị đóng thì mở lại.
cd "$(dirname "$0")"
PORT="${PORT:-8090}"
URL="http://127.0.0.1:${PORT}/"
PROFILE="$PWD/logs/firefox-profile"
mkdir -p "$PROFILE"
cat > "$PROFILE/user.js" <<'EOF'
user_pref("media.autoplay.default", 0);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("browser.shell.checkDefaultBrowser", false);
EOF
until curl -sf "${URL}v1/health" > /dev/null; do sleep 2; done
while true; do
    firefox --kiosk --no-remote --profile "$PROFILE" "$URL" >> logs/kiosk.out 2>&1
    sleep 3
done
