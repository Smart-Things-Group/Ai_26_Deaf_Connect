# Tiêu chí bật dò tay bằng GPU (khoá 30-12-2026, trước khi chấm đủ 427 video; chủ dự án đồng ý)

Gốc: MediaPipe 0.10.18 trên Jetson. Ứng viên: `--gpu-hands` FP32 trên cùng Jetson. Cùng 427 video của `source_manifest.csv`, khung dọc 480x640 như client, JPEG 80, ở 30 và 15 ảnh/s (854 lượt chấm). Chấm bằng A6 + `--live-signing`.

ĐẠT khi đủ cả:
1. Từ nhận ra khác gốc ở không quá 6/854 lượt, và số lượt đúng (ra đúng một từ, đúng nhãn) không giảm.
2. Tỉ lệ ảnh thấy tay (bất kỳ) lệch gốc không quá 1 điểm phần trăm.
3. Jetson: từ 20 ảnh/s trở lên ở cả luồng khi có hai tay.
4. Chạy 30 phút với 3 phiên: không lỗi, bộ nhớ không tăng dần.

Đạt vẫn chưa tự bật trên 8443: còn người ký thật thử và chủ dự án đồng ý. Clip đã dùng để train nên đây là phép đo độ giống nhau, không phải độ chính xác. Gate dự án không đổi.
