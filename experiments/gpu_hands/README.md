# Dò bàn tay bằng GPU trên Jetson: giải pháp và số đo (30-12-2026)

- **Trạng thái:** thử nghiệm trên nhánh `jetson-gpu-hands`. Server trên nhánh có tùy chọn `--gpu-hands`, mặc định tắt; chưa bật ở đâu, chưa gộp vào `main`. Gate không đổi.
- **Yêu cầu:** chủ dự án 30-12: làm trên nhánh riêng, không ảnh hưởng mã đang chạy, tìm hướng tốt nhất.
- **Máy:** Jetson Orin Nano, JetPack 5.1.3, 15W, CUDA 11.4, TensorRT 8.5.2, MediaPipe 0.10.18, Python 3.12.

## Hướng chọn

Giữ hai model tay của MediaPipe, chạy bằng TensorRT **FP32**; viết lại phần MediaPipe làm quanh model (`server/recognition/gpu_hands.py`) theo đúng mã nguồn v0.10.18; gọi TensorRT thẳng từ Python 3.12 qua một lớp C++ mỏng (`server/native/trt_run.cpp`). Pose, model A6, ngưỡng và giao diện giữ nguyên.

| Hướng | Kết luận |
|---|---|
| **TensorRT gọi thẳng qua lớp C++** | **Chọn.** Biên dịch bằng g++ có sẵn trên máy, không cài thêm gì |
| Tiến trình phụ Python 3.8 (kế hoạch 29-12) | Không cần nữa: phải truyền ảnh qua lại, thêm chỗ hỏng |
| ONNX Runtime GPU | Không tìm thấy gói sẵn cho JetPack 5 + Python 3.12, phải tự build |
| Tự build MediaPipe có GPU | Chưa thử. Build lâu, khó; vẫn phải kiểm lại độ khớp |
| Đổi sang model tay khác | Loại: khung xương đổi, phải train lại A6 |

## Số đo

| Phép đo | MediaPipe hiện tại | Bản viết lại, GPU FP32 |
|---|---|---|
| Jetson, giải mã JPEG + tay, p50 / p95 (3 clip) | 78,4–78,7 / 122–123 ms | 14,8–15,2 / 22 ms |
| Jetson, cả luồng A6 + `--live-signing` (3 clip) | 10,7–11,1 ảnh/s | 28,0–29,9 ảnh/s |
| Jetson, từ nhận ra (3 clip) | K01, K02, K12 | giống hệt |

Độ khớp với MediaPipe:
- Jetson, FP32, 3 clip: 0/900 chỗ khác nhau về thấy tay; lệch trung vị 0,02–0,05, p99 tối đa 0,58 điểm ảnh. FP16 nhanh hơn khoảng 2 ms nhưng khác 7/300 ở một clip, nên chọn FP32.
- Laptop (ONNX, MediaPipe 0.10.31), từng ảnh độc lập, 394 chỗ: khác 0, lệch trung vị 0,007 điểm ảnh.
- Laptop, chạy liên tục 18 clip, 1.637 ảnh: khác 1,07% số tay, chủ yếu 1–3 ảnh lúc tay mới hiện hoặc hai tay chạm nhau; lệch trung vị 0,03, p95 0,33 điểm ảnh.
- Laptop, cả luồng A6, 24 clip (14 clip ra từ): kết quả giống hệt 24/24.

Clip là dữ liệu đã dùng để train: các số trên đo **độ giống nhau**, không phải độ chính xác. Ảnh lặp từ video, chưa có người ký thật.

## Điểm phải giữ y nguyên

`hand_detector_graph.cc` đặt `rotation_vector_target_angle(90)`, trường này tính bằng radian nên vùng tay đầu tiên xoay lệch khoảng 27°. "Sửa cho đúng" sẽ làm lệch khoảng 1 điểm ảnh và mất tay ở 30/394 chỗ.

## Chưa biết

- Toàn bộ 427 video, ngược sáng, nhiều người trong khung.
- Nhiều phiên cùng lúc, chạy lâu, nhiệt độ, chạy cùng nhận giọng nói.
- Người ký thật qua điện thoại và WiFi. Mạng chậm thì vẫn ít ảnh dù xử lý nhanh.
- Pose vẫn chạy CPU (khoảng 35 ms), nên p95 cả luồng còn khoảng 95–107 ms ở ảnh có Pose và chấm từ.

## Tiêu chí

Xem `criteria.md` (khoá trước khi chấm).

## Các bước

1. Đưa vào server dưới dạng tùy chọn `--gpu-hands`, mặc định tắt; kèm test và tự quay về MediaPipe khi lỗi.
2. Chấm 427 video theo tiêu chí trên.
3. Chạy lâu và nhiều phiên trên Jetson ở cổng thử, không đụng 8443.
4. Người ký thật thử. Đạt và chủ dự án đồng ý thì mới gộp nhánh và bật trên 8443.

## Tốc độ qua HTTPS như điện thoại (30-12)

Máy chủ thử trên Jetson, ảnh/s xử lý được của **mỗi** phiên, đo khoảng 11 giây mỗi ô. Hai phiên cùng lúc: phiên thứ ba bị từ chối vì phiên của lượt đo trước chưa hết hạn.

| Điện thoại gửi | MediaPipe, 1 phiên | GPU, 1 phiên | MediaPipe, 2 phiên | GPU, 2 phiên |
|---|---|---|---|---|
| 10 ảnh/s | 6,9 | 10,1 | 5,0 | 6,3 |
| 20 ảnh/s | 6,7 | 14,4 | 4,1 | 4,9 |

- Một người dùng: GPU giúp rõ. Nhiều người cùng lúc: chỉ giúp ít, vì chỗ nghẽn chuyển sang khâu chấm từ.
- Bộ quét chấm 30 cửa sổ mỗi giây dù ảnh đến thưa. Ở 10 ảnh/s là 726 lần chấm cho 200 ảnh, mỗi lần khoảng 10 ms, tức khoảng 37 ms mỗi ảnh, chạy trên CPU.
- Các luồng ONNX Runtime chờ bận: tắt `allow_spinning` cho 3 phiên trong một tiến trình (nguồn 30 ảnh/s) tăng tổng từ 36,6 lên 46,2 ảnh/s, từ nhận ra không đổi trên một clip. Chưa đưa vào nhánh.

## Bật thử

1. Chép ba file ONNX vào `server/models/gpu_hands/` (mã SHA-256 ghi trong `server/recognition/gpu_hands.py`).
2. Trên Jetson: `python -m server.tools.setup_gpu_hands` (không cần sudo).
3. Chạy server thêm `--gpu-hands`. Log phải có `GPU hands: ON`. Thiếu file hoặc lỗi thì log `GPU hands: OFF` và dùng MediaPipe.

## Chạy lại các phép đo

- Laptop: `python parity.py <thư mục onnx> 25`, `python full.py ort <thư mục onnx> 18`.
- Tốc độ, Jetson: `python -m server.tools.bench_recognition --video <mp4> --models k16_a6 --live-signing --gpu-hands`.
- 427 video: `extract.py` trên Jetson rồi `score.py` trên laptop.
- Nhiều phiên, chạy lâu: `python soak.py 8543 3 1800 10 <zip ảnh>...`.
