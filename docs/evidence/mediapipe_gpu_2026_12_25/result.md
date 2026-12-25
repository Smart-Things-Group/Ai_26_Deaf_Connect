# Chuyển bước dò bàn tay sang GPU trên Jetson: thử khả thi (25-12-2026)

- **Trạng thái:** EVIDENCE (spike khả thi). Không đổi mã server, model hay cấu hình đang chạy. Gate không đổi.
- **Nguồn yêu cầu:** chủ dự án hỏi mục "(3) Chuyển bước dò bàn tay sang GPU để tăng tốc độ và rút ngắn thời gian tạo câu" có làm được không, rồi yêu cầu xử lý (25-12-2026).
- **Phụ trách:** chủ dự án; AI chạy lệnh qua SSH (không dùng sudo).
- **Máy:** Jetson Orin Nano `ailab`, JetPack 5.1.3 (L4T R35.5.0), chế độ 15W, CUDA 11.4, TensorRT 8.5.2.2, cuDNN 8.6. Dịch vụ `deafconnect-https` (8443) vẫn chạy trong lúc đo nhưng không có người dùng; 8090 và camera USB tắt.
- **Giới hạn bằng chứng:** số GPU là thời gian chạy riêng hai model (trtexec, ảnh ngẫu nhiên), **chưa phải toàn luồng** (thiếu cắt/xoay ảnh, giải mã kết quả, theo dõi tay giữa các khung). Chưa so điểm mốc với MediaPipe trên video thật. Chưa có mã chạy trong server.

## 1. Cách 1: bật GPU sẵn có trong MediaPipe: KHÔNG LÀM ĐƯỢC

MediaPipe Python có tùy chọn `Delegate.GPU` (trên Linux dùng OpenGL ES, không dùng CUDA). Jetson có sẵn `libEGL_nvidia`, `libGLESv2_nvidia`.

| Bản MediaPipe (aarch64, cp312) | CPU | GPU |
|---|---|---|
| 0.10.18 (đang dùng) | chạy | lỗi: `ImageCloneCalculator: GPU processing is disabled in build flags` |
| 0.10.15 (venv tạm, đã xóa) | chạy | cùng lỗi |

PyPI chỉ có hai bản này cho aarch64 + Python 3.12, cả hai build tắt GPU. Muốn dùng đường này phải tự build MediaPipe từ mã nguồn (Bazel) có bật GPU trên Jetson; chưa thử. Script: [`gpu_probe.py`](gpu_probe.py), log: [`logs/probe_and_tegrastats.txt`](logs/probe_and_tegrastats.txt).

## 2. Cách 2: chạy hai model dò tay bằng TensorRT: KHẢ THI VỀ TỐC ĐỘ

File `hand_landmarker_float16_v1.task` gồm hai model: `hand_detector.tflite` (dò lòng bàn tay, vào 192×192) và `hand_landmarks_detector.tflite` (21 điểm mốc, vào 224×224, chạy cho từng tay).

1. Chuyển TFLite → ONNX bằng tf2onnx 1.17 (TensorFlow 2.15.1, opset 13) trên laptop.
2. So ONNX với TFLite gốc (5 ảnh ngẫu nhiên mỗi model): sai lệch lớn nhất 1,6e-4 (dò lòng bàn tay) và 1,1e-4 (điểm mốc). Script: [`onnx_parity.py`](onnx_parity.py).
3. Dựng engine TensorRT bằng `trtexec` trên Jetson, 1.000 ms khởi động + 500 lần chạy.

| Model | TensorRT FP16 (GPU) | TensorRT FP32 (GPU) | ONNX Runtime CPU (cùng file ONNX) |
|---|---|---|---|
| Dò lòng bàn tay 192×192 | 3,21 ms (p99 3,26) | 4,36 ms | 19,9 ms (p95 26,8) |
| Điểm mốc 224×224, mỗi tay | 1,81 ms (p99 1,83) | 2,86 ms | 14,4 ms (p95 20,7) |

Log: [`logs/`](logs/), script CPU: [`ort_cpu.py`](ort_cpu.py).

SHA-256: `hand_detector.tflite` 945f713b…7a7d, `hand_landmarks_detector.tflite` 6acda74a…b9; `hand_detector.onnx` f6b1a9c9…0c09, `hand_landmarks_detector.onnx` c046d32a…2d47. ONNX và engine nằm ở `~/bench/mp_gpu/` trên Jetson (41 MB), không đưa vào git.

## 3. Mốc so sánh: luồng CPU hiện tại (cùng buổi)

`python -m server.tools.bench_recognition --video <clip> --models k16_a6 --frames 300`, ba clip S06 (K01 Tôi, K02 Giúp đỡ, K12 Khó thở):

| Clip | ms/ảnh p50 | p95 | ảnh/s | bước tay (`track`) trung bình | chấm cửa sổ |
|---|---|---|---|---|---|
| K01 | 85,8 | 161,0 | 9,6 | 89,5 ms | 9,5 ms/lần |
| K02 | 86,1 | 171,6 | 9,6 | 90,6 ms | 9,5 ms/lần |
| K12 | 85,7 | 155,5 | 9,7 | 89,9 ms | 9,5 ms/lần |

Cả ba clip đều ra đúng từ. Bước tay (giải mã JPEG + MediaPipe Hands trên CPU) chiếm phần lớn thời gian mỗi ảnh, khớp đo 23-12 (77–84 ms).

## 4. Đọc kết quả

- Riêng phần chạy model, GPU nhanh hơn CPU khoảng 6–8 lần: một ảnh hai tay cần khoảng 3,2 + 2 × 1,8 ≈ 7 ms trên GPU, so với khoảng 20 + 2 × 14 ≈ 48 ms nếu chạy cùng model trên CPU bằng ONNX Runtime.
- Bước tay hiện tại 90 ms còn gồm phần MediaPipe tự làm ngoài model (đổi ảnh, cắt/xoay vùng tay, giải mã, theo dõi). Phần này phải tự viết lại khi dùng TensorRT nên thời gian toàn luồng sau khi chuyển **chưa biết**; không suy ra số ảnh/s từ bảng trên.
- "Rút ngắn thời gian tạo câu": GPU chỉ rút phần xử lý ảnh. Khoảng chờ sau khi dừng ký (`phrase_pause_s` ≈ 2 s) và lần gọi Gemini (nếu có) không đổi.

## 5. Việc còn lại nếu làm tiếp (chưa làm, cần chủ dự án duyệt)

1. **Cầu nối Python:** TensorRT trên JetPack 5.1.3 chỉ có bản Python 3.8 (hệ thống), server dùng Python 3.12; chưa có `pycuda`/`cuda-python`. Cần một tiến trình phụ Python 3.8 (truyền ảnh qua bộ nhớ chung) hoặc gọi thư viện C++ qua lớp bọc.
2. **Viết lại luồng của MediaPipe Hands:** giải mã 2.016 anchor của bộ dò, NMS, cắt và xoay vùng tay, chiếu điểm mốc về ảnh gốc, tay trái/phải, dùng lại vùng tay của khung trước (chế độ VIDEO).
3. **So khớp trước khi dùng:** khóa tiêu chí trước rồi so với MediaPipe 0.10.18 trên bộ 427 video như lần so phiên bản 02–03-12 (số lượt chấm đổi kết quả, tỉ lệ thấy tay, lệch tọa độ), rồi chấm lại A6.
4. **Đo toàn luồng** trên Jetson: ảnh/s, p95, nhiệt độ, GPU %, khi chạy cùng giọng đọc/nghe.
