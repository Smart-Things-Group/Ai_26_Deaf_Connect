# Đo hiệu năng trên Jetson Orin — 23-12-2026

- **Trạng thái:** EVIDENCE (đo thăm dò, chưa nghiệm thu)
- **Nguồn yêu cầu:** TRI-05, TRI-06 trong `docs/project/decisions.md` (yêu cầu khách 18-12) và danh mục "Việc cần đo" chủ dự án gửi 23-12
- **Người phụ trách:** chủ dự án; AI chạy lệnh qua SSH, chủ dự án ký và thao tác iPhone
- **Cập nhật:** 23-12-2026
- **Mục đích:** có số đo trên phần cứng nhúng thật cho báo cáo: FPS, độ trễ, RAM/GPU, nhiệt độ, tải liên tục
- **Giới hạn của bằng chứng:** một người ký, một chỗ, một buổi; thời lượng và ngưỡng đạt **chưa được chốt trước khi đo** nên toàn bộ là đo thăm dò, không phải kết quả nghiệm thu. Chưa có số trước/sau tối ưu (mới có bản chưa tối ưu). Mọi số đo trên Jetson; không dùng số laptop.

Dữ liệu gốc: [`raw/`](raw/). Tính lại bảng và biểu đồ: `python analyze.py` → [`summary.json`](summary.json), [`load_fps.png`](load_fps.png), [`timeline.png`](timeline.png).

## Cấu hình

| Mục | Giá trị |
|---|---|
| Máy | Jetson Orin `ailab`, 7,45 GB RAM, ổ NVMe |
| Phần mềm hệ thống | JetPack 5.1.3 (L4T R35.5.0), kernel 5.10.192-tegra |
| Chế độ nguồn | 15W (`nvpmodel -q`); không chạy `jetson_clocks` |
| Code | `main` `e801ce0`, trùng `origin/main` |
| Model nhận diện | `k16_a6` (A6, 16 từ); so sánh `k12_a5`. SHA-256 trong [`raw/00_info.txt`](raw/00_info.txt), trùng laptop |
| Thư viện | MediaPipe 0.10.18, ONNX Runtime 1.32.0 (chỉ CPU), OpenCV 4.11.0, piper-tts 1.9.2, sherpa-onnx 2.0.4 |
| Camera USB | HIK 720P (uvcvideo), đọc 640×480 @ 30 khung hình/s; ảnh cắt dọc 480×640, JPEG 80 như client |
| Máy khách thử | iPhone (Safari) qua WiFi DeafConnect `192.168.50.151`, server 8443 |
| Trạng thái máy khi đo | Đã tắt desktop (tạm), VS Code, TeamViewer, AnyDesk, nginx/điểm danh, Docker, CUPS, ModemManager. Server 8090 tắt. Server 8443 chạy (`--model k16_a6 --extras`, khởi động lại 15:10) |

## Kết quả theo hạng mục

### 1. FPS camera và FPS xử lý

| Kịch bản | Camera/nhận vào | Xử lý (ảnh/s) | ms/ảnh p50 / p95 | Ghi chú |
|---|---|---|---|---|
| Camera USB, chỉ phần server, có người ký nhẹ (14:31) | 30,0 | A6 **11,6**; A5 11,6 | A6 87,3 / 144,1 | `bench_recognition`, 570 ảnh |
| Camera USB, ký nhiều ký hiệu (15:01) | 30,0 | A6 **10,3** | 88,6 / 154,6 | 7 từ nhận được |
| Như trên, đồng thời đọc + nghe giọng liên tục | 30,0 | A6 **10,6** | 88,5 / 149,7 | 73 lượt đọc/nghe trong lúc ký |
| iPhone qua 8443, ký 16 ký hiệu (15:18–15:24) | **30,0** ảnh/s gửi tới server | **12,3** | 58,2 / 157,8 (xử lý 1 ảnh) | 9.292 ảnh nhận, 3.816 xử lý; 4.957 ảnh bị thay bằng ảnh mới hơn và 519 ảnh bỏ qua (server chỉ xử lý ảnh mới nhất) |

Tiêu chí ≥ 12 ảnh/s xử lý khi có người ký: **không đạt** với camera USB (10,3–11,6); đạt sát ngưỡng với iPhone (12,3). Khoảng 90% thời gian mỗi ảnh là dò tay MediaPipe trên CPU (77–84 ms).

### 2. Độ trễ (phiên iPhone, n = 30 từ)

| Đoạn đo | Điểm bắt đầu → điểm kết thúc | p50 | p95 |
|---|---|---|---|
| L1 nhận diện trên server | Server nhận khung ảnh đầu tiên tại/sau mốc kết thúc động tác (mốc do bộ phân đoạn đặt, khung lệch tối đa 136 ms) → từ được chấp nhận trên server | **192 ms** | **797 ms** |
| L2 từ → câu | Từ được chấp nhận → câu phiên dịch sẵn sàng (gồm chờ ngưng 2,0 s + Gemini) | 3.305 ms | 6.173 ms |
| Gemini | Gọi Gemini → trả câu (n = 27) | 1.287 ms | 4.357 ms (max 8.012) |
| Hàng chờ ảnh | Server nhận ảnh → bắt đầu xử lý | 17 ms | 34 ms |

**Độ trễ toàn luồng chưa đo được.** L1 chưa gồm: chụp và gửi ảnh từ iPhone, trình duyệt lấy kết quả và vẽ lên màn hình. Mốc bắt đầu là mốc máy tự đặt, không phải mốc người duyệt đánh dấu như TRI-06 yêu cầu.

### 3. RAM, GPU

| Thời điểm | RAM toàn máy | GPU |
|---|---|---|
| Sau khi dọn máy, rảnh | 1.091–1.200 MB / 7.451 MB | 0% |
| Nạp thêm giọng đọc + nhận lời nói | +350 MB (tiến trình đo 41 → 390 MB) | 0% |
| Tải liên tục | 2.034–2.543 MB | 0% |
| Cả buổi 14:31–16:35 | tối đa 2.600 MB | **0%**: nhận diện, giọng đọc, nhận lời nói đều chạy trên CPU |

### 4. Công suất (W)

**NOT_MEASURED.** `tegrastats` chạy không có quyền root nên không có dòng công suất `VDD_IN`; sudo trên Jetson đòi mật khẩu.

### 5. Tải liên tục

| Mục | Kết quả |
|---|---|
| Kịch bản | A6, camera USB, **không có người ký**, 30 lượt × 1.200 ảnh liên tiếp |
| Thời lượng thực | **56,6 phút** (15:28:54 → 16:25:29); chưa phải "nhiều giờ" |
| Lỗi / treo / khởi động lại | 0 / 0 / 0; 30/30 lượt xong |
| Ảnh xử lý/giây | 16,9–18,2 (trung bình 18,0); từ lượt 2 ổn định 17,8–18,2 |
| ms/ảnh p50 / p95 | 51,5–53,5 / 71,9–88,3 |
| RAM | 2.034–2.543 MB, không tăng dần |

Không có tay trong khung nên mỗi ảnh nhẹ hơn lúc dùng thật; 18 ảnh/s không đại diện cho lúc ký.

![Tải liên tục](load_fps.png)

### 6. Nhiệt độ và giảm xung

| Mục | Kết quả |
|---|---|
| CPU trong tải liên tục | 52,3 → tối đa **55,0** → 53,7 °C |
| CPU cả buổi | tối đa **58,3 °C** (14:52, ký + giọng nói chạy cùng, CPU 93%) |
| Giảm xung | Không thấy trong tải liên tục: 2/3.387 mẫu CPU bận > 30% mà chưa ở xung tối đa 1.510 MHz (cả buổi 45/7.469, trùng lúc xung đang tăng) |

![Diễn biến theo thời gian](timeline.png)

### Giọng nói offline (bổ sung)

| Mục | Kết quả |
|---|---|
| Piper đọc câu khoảng 3,1 s | 0,57–0,60 s / câu (5 lượt) |
| Nhận lời nói (zipformer 30M int8) | 0,18–0,20 s / câu; 5/5 nghe đúng chữ (giọng do Piper tạo, không phải người thật) |
| Mic người thật trên iPhone, giọng đọc phát trên iPhone | Chủ dự án đã thử 15:24–15:27; **chưa có kết quả** (server không ghi chữ nhận được và không ghi lần đọc thành công). Không có lỗi giọng đọc/nhận lời nói trong log sau khi khởi động lại 15:10 |

### Độ chính xác ký thật (bổ sung, iPhone, ký tự do 16 ký hiệu × 2)

Đúng 26/32 (81%), nhầm 4 (Giúp đỡ → Nguy hiểm ×2, Nguy hiểm → Ốm đau ×2), bỏ lỡ 2 (Bác sĩ, Đau mắt), không có từ thừa. Ghép từng từ với lần ký suy theo thứ tự vì ký tự do không có mốc giờ; file hẹn giờ `logs/session_20261223_151500.json` trên Jetson không dùng.

### WiFi DeafConnect tới iPhone

Hai lần đều dừng sớm khi iPhone ngừng trả lời (`Destination Host Unreachable`): 727 s mất 8,3%; 375 s mất 15,5%, trễ trung bình 5,2 ms, tối đa 341 ms. Khớp với iPhone khóa màn hình/tự rời WiFi nhưng chưa loại trừ lỗi WiFi: **chưa kết luận**.

## Tiêu chí hoàn thành

| Tiêu chí | Trạng thái |
|---|---|
| Bảng đo, log gốc, biểu đồ theo thời gian | Có (file này, `raw/`, 2 biểu đồ) |
| Cấu hình, phần mềm/model, chế độ nguồn, kịch bản tải | Có (mục Cấu hình, `raw/00_info.txt`, `raw/06_load.sh`) |
| Chốt thời lượng và ngưỡng trước khi đo | **Chưa**: chỉ có sẵn ngưỡng ≥ 12 ảnh/s |
| Đo trên Jetson | Đạt |

**Còn thiếu:** công suất W; độ trễ toàn luồng theo mốc người duyệt; tải nhiều giờ có người ký hoặc video ký phát lặp; kết quả Mic/giọng đọc trên iPhone; WiFi 30 phút với máy giữ kết nối; số sau tối ưu để so sánh.

## Thay đổi trên Jetson trong buổi đo

- Cài `piper-tts`, `sherpa-onnx` vào `.venv` và tải model giọng nói (`server/models/piper`, `server/models/zipformer-vi-30M-int8`, SHA-256 khớp `setup_voice`).
- Cài lại dịch vụ `deafconnect-https` (`--model k16_a6 --extras`) và khởi động lại 15:10. `start_https.sh --install` không tự khởi động lại dịch vụ đang chạy.
- Tắt và gỡ khỏi khởi động: dịch vụ người dùng `nhandienkhuonmat` (điểm danh), AnyDesk, nginx, CUPS (4 dịch vụ), ModemManager, Docker/containerd, TeamViewer. Desktop tắt tạm (`isolate multi-user.target`), mặc định khởi động vẫn là desktop.
- Thêm khóa SSH `laptop-to-jetson-ailab` (không mật khẩu) vào `~/.ssh/authorized_keys` của `proe`.
