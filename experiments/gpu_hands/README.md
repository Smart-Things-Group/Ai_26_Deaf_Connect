# Dò bàn tay bằng GPU trên Jetson: giải pháp và số đo (30-12-2026)

- **Trạng thái:** 30-12 chiều, chủ dự án yêu cầu triển khai: đã gộp vào `feat/doctor-patient`, bật trên Jetson 8443 cùng `--low-light`. Laptop không dùng (GPU Intel chậm hơn CPU). Gate không đổi.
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

- Ngược sáng, nhiều người trong khung, chạy cùng nhận giọng nói.
- Người ký thật qua điện thoại và WiFi. Mạng chậm thì vẫn ít ảnh dù xử lý nhanh.
- Pose vẫn chạy CPU (khoảng 35 ms), nên p95 cả luồng còn khoảng 95–107 ms ở ảnh có Pose và chấm từ.

## Kết quả theo tiêu chí (`criteria.md`, khoá trước khi chấm)

| Tiêu chí | Kết quả | |
|---|---|---|
| 1. Từ khác không quá 6/854 lượt, số lượt đúng không giảm | khác 6/854 (**sát mức tối đa**); đúng 462 so với 460, trên 598 lượt có từ cần nhận | ĐẠT |
| 2. Tỉ lệ ảnh thấy tay lệch không quá 1 điểm phần trăm | 95,966% so với 95,965% (69.336 ảnh) | ĐẠT |
| 3. Từ 20 ảnh/s cả luồng khi có hai tay | 25,1–26,0 ảnh/s, 3 clip, một luồng xử lý, không qua mạng | ĐẠT |
| 4. 30 phút, 3 phiên, không lỗi, bộ nhớ không tăng dần | 54.000 ảnh gửi, 0 lỗi, không lần nào lùi về MediaPipe; RSS 2.569 MB phút đầu, 2.587 MB phút cuối, 10 phút cuối nằm trong 2.581–2.589; 55–59 °C | ĐẠT |

- Sáu lượt khác: GPU đúng thêm 3 (`S01_K03_T02`, `S02_K09_T05`, `S05_K11_T03`), mất 1 (`S05_K11_T04` ở 15 ảnh/s), 2 lượt cả hai bên đều sai.
- 256 lượt không có từ cần nhận: cả hai bên đều không ra từ nào. Clip đã dùng để train: đây không phải độ chính xác.
- Tiêu chí 4 chỉ đo ổn định. Khi 3 phiên cùng gửi 10 ảnh/s, mỗi phiên chỉ xử lý được 3,3–5,2 ảnh/s.
- Tay lấy từ Jetson; Pose và phần chấm từ chạy trên laptop (MediaPipe 0.10.31) cho cả hai bên.
- Số gốc: `score_427.json`, `soak_30min.log`, `speed_*.json`.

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
- Hai chỗ nghẽn này đã sửa, xem mục dưới. Bảng trên đo trước khi sửa.

## Chấm từ nhanh hơn (30-12, chiều)

Mỗi bước quét chấm tối đa 6 cửa sổ. Trước: tính đặc trưng và chạy 3 model riêng cho từng cửa sổ. Nay `server/recognition/batch_windows.py` gộp cả 6 vào một lần, và ONNX Runtime không quay vòng chờ (`allow_spinning` = 0). Áp dụng cho A6 cả khi không bật GPU.

| Jetson, GPU, trong một tiến trình, 1 clip | Trước | Sau |
|---|---|---|
| 1 phiên, nguồn 15 ảnh/s | 15,8 ảnh/s, p95 113 ms | 23,4 ảnh/s, p95 65 ms |
| 3 phiên, nguồn 10 ảnh/s, tổng | 11,9 ảnh/s | 31,2–32,7 ảnh/s |

- Kết quả không đổi: 36 clip (18 clip ra từ), 3.237 cửa sổ, lệch xác suất 0,0; từ nhận ra giống hệt 36/36 (`batch_check.py 12`). Test so từng giá trị đạt trên laptop và Jetson.
- Chưa đo lại qua HTTPS với điện thoại, chưa chạy lại 30 phút.

## Chủ dự án thử bằng điện thoại (30-12, 15:53–15:58, trước khi sửa phần chấm từ)

114 lần ra từ, đủ 15/16 từ (chưa thấy "Mệt mỏi"), không lỗi. Lúc có tay trong khung: trung vị 14,6 ảnh/s, thấp nhất 9,2. Chủ dự án nhận xét độ chính xác khá tốt. Không ghi lại đã ký từ gì nên không tính được tỉ lệ đúng.

## Ngược sáng trên GPU và số đo bản triển khai (30-12, chiều)

Hai model của `--low-light` cũng chạy TensorRT FP32 (sai lệch lớn nhất 0,00143). 32 clip, ánh sáng mô phỏng bằng `backlight_spike`, 15 ảnh/s:

| Cách chạy | Ngược sáng mạnh: đúng | Ánh sáng thường: đúng |
|---|---|---|
| GPU + `--low-light` | 26/32 | 28/32 |
| CPU + `--low-light` | 28/32 | không đo |
| GPU, không `--low-light` | 3/32 | 28/32 |

Hai clip chênh giữa CPU và GPU: từ đúng vẫn có, GPU ra thêm một từ thừa ở cuối.

HTTPS, gửi 20 ảnh/s, có `--low-light`: 1 phiên 19 ảnh/s, 3 phiên 11 ảnh/s mỗi phiên; ngược sáng mạnh 13 và 9 ảnh/s; 0 lỗi. Mỗi ô chỉ 20 giây; chưa chạy lại 30 phút.

## Bật thử

1. Chép ba file ONNX vào `server/models/gpu_hands/` (mã SHA-256 ghi trong `server/recognition/gpu_hands.py`).
2. Trên Jetson: `python -m server.tools.setup_gpu_hands` (không cần sudo).
3. Chạy server thêm `--gpu-hands`. Log phải có `GPU hands: ON`. Thiếu file hoặc lỗi thì log `GPU hands: OFF` và dùng MediaPipe.

## Chạy lại các phép đo

- Laptop: `python parity.py <thư mục onnx> 25`, `python full.py ort <thư mục onnx> 18`.
- Tốc độ, Jetson: `python -m server.tools.bench_recognition --video <mp4> --models k16_a6 --live-signing --gpu-hands`.
- 427 video: `extract.py` trên Jetson rồi `score.py` trên laptop.
- Nhiều phiên, chạy lâu: `python soak.py 8543 3 1800 10 <zip ảnh>...`.
