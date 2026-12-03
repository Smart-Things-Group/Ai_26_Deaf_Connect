# Phương án B: cắt khung dọc từ webcam. Tiêu chí chốt 2026-12-04 01:18 TRƯỚC khi đo

Nguồn: chủ dự án chọn B ngày 04-12-2026, giữ trần 5% động tác thường bị nhận thành từ.

Cách làm: client lấy ảnh webcam (1280x720), cắt vùng dọc 3:4 ở giữa (540x720), đưa về 480x640; server nhận 480x640 và đổi toạ độ
về khung 9:16 theo đúng cỡ ảnh. Model, ngưỡng và cấu hình bộ quét V11 KHÔNG đổi.

Mô phỏng: mỗi video được đặt vào khung 1280x720 (người cao hết khung, như đứng giữa trước webcam), rồi đi qua ĐÚNG hàm cắt của client,
JPEG 80, MediaPipe 0.10.18 (bản chạy trên Jetson). Chấm bằng score.py (model fold giữ người, 0,5 s không tay trước clip, 2 s sau), 15 và 30 ảnh/s.

So với: khung ngang 640x480 cùng cách chấm, MediaPipe 0.10.18: đúng 184/299 (15 ảnh/s), 171/299 (30 ảnh/s); UNKNOWN thành từ 7/210 và 5/210.

ĐẠT khi cả hai:
1. Số ký hiệu đúng trên 299 cao hơn khung ngang ở CẢ 15 và 30 ảnh/s.
2. UNKNOWN bị nhận thành từ <= 5% (<= 10/210) ở CẢ 15 và 30 ảnh/s.
Không đạt thì giữ khung ngang và báo lại. Đây là mô phỏng trên video đã dùng để phát triển, không phải ký thật.
