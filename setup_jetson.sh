#!/usr/bin/env bash
# Cài server nhận diện lên Jetson (JetPack 5.1.3, Ubuntu 20.04, Python hệ thống 3.8).
#   ./setup_jetson.sh            cài Python 3.12 riêng (uv), gói requirements-jetson.txt, rồi kiểm tra
# Không cần sudo, không đổi Python của hệ thống. Cần Internet. Chạy lại được nhiều lần.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"

echo "== 1. uv (quản lý Python 3.12 riêng cho server)"
if ! command -v uv > /dev/null; then
    python3 -m pip install --user --upgrade uv
fi
uv --version

echo "== 2. Python 3.12 và .venv"
uv python install 3.12
[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-jetson.txt
.venv/bin/python -c "import mediapipe, onnxruntime, numpy, cv2; print('mediapipe', mediapipe.__version__, '| onnxruntime', onnxruntime.__version__, '| numpy', numpy.__version__, '| cv2', cv2.__version__)"

echo "== 3. Camera: Python hệ thống cần OpenCV cho yanshee_client"
if python3 -c "import cv2" 2> /dev/null; then
    python3 -c "import cv2; print('python3 cv2', cv2.__version__)"
else
    echo "THIẾU: python3 không có cv2. Cài: sudo apt install -y python3-opencv"
fi
ls /dev/video* 2> /dev/null || echo "Không thấy /dev/video*: kiểm tra webcam"

echo "== 4. Kiểm tra model (hash, metadata, MediaPipe, ONNX)"
.venv/bin/python -m server.tools.verify_models

echo "== 5. Test tự động"
# Đã biết: test_k12 test_matches_original_python_sampler_exactly lệch 6e-8 (1 bước làm tròn float32)
# với numpy 1.26 mà MediaPipe 0.10.18 bắt buộc. Xem README mục "So MediaPipe cho Jetson".
.venv/bin/python -m unittest discover -s tests -t . 2>&1 | tail -15 || true

echo
echo "Xong. Cho demo tự chạy mỗi khi bật máy (một lần): sudo bash install_autostart.sh"
echo "Hoặc chạy tay: bash start_demo.sh"
