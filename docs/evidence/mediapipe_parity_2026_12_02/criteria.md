# Tiêu chí so MediaPipe (chốt 2026-12-02 16:26 trước khi xem kết quả, chủ dự án đồng ý)
Gốc: 0.10.31 (server hiện tại). Ứng viên: 0.10.18, 1.2.3. Cùng 509 video (299 ký hiệu + 210 UNKNOWN), khung 640x480 pad, 30 ảnh/s, JPEG 80.
ĐẠT khi cả hai:
1. Không video nào đổi kết quả nhận diện so với gốc (chế độ mp30 và mp15 của score.py, model fold giữ người).
2. Tỉ lệ ảnh thấy tay (bất kỳ) trên 299 video ký hiệu lệch gốc không quá 1 điểm phần trăm.
Đo thêm (không phải tiêu chí): lệch toạ độ landmark khi cả hai cùng thấy tay, số ảnh đổi tay trái/phải.
Nếu gốc chạy lại hai lần cũng ra khác nhau thì báo riêng, không đổi tiêu chí.
