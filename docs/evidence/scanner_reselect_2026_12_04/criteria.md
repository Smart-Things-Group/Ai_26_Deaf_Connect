# Phương án A: chọn lại bộ quét V11 cho camera chạy liên tục. Tiêu chí chốt 2026-12-04 01:42 TRƯỚC khi đo

Nguồn: chủ dự án chọn A ngày 04-12-2026, mục tiêu tăng độ chính xác, giữ trần 5% động tác thường bị nhận thành từ.
Nền: khung dọc (phương án B), MediaPipe 0.10.18, model fold giữ người, 0,5 s không tay trước clip và 2 s sau, 15 và 30 ảnh/s.
Model, xác suất của model và cách lấy mẫu KHÔNG đổi. Chỉ đổi cách bộ quét gộp các cửa sổ thành nhãn.

Không gian cấu hình (đặt trước):
- cách gộp: mean | max | second; ngưỡng: 0,5 | 0,6 | 0,7 | 0,8 | 0,9 | 0,97
- số bước ổn định (stable): 1..4; số bước chờ (settle): 0 | 3 | 5; luật ghép "Khó thở": bật (như V11)
- MỚI: bỏ cửa sổ có tỉ lệ ảnh thấy tay < 0 (như V11, chỉ cần 1 ảnh) | 0,5 | 0,8
- MỚI: độ dài cửa sổ tối đa 2,0 (như V11) | 1,5 | 1,1 giây

Cách chọn: trên dữ liệu dùng để chọn, chỉ xét cấu hình có UNKNOWN thành từ <= 5% ở CẢ 15 và 30 ảnh/s;
trong đó lấy cấu hình có tổng số ký hiệu đúng (15 + 30 ảnh/s) cao nhất; hoà thì ít nhận nhầm hơn, rồi gần V11 hơn.
Đánh giá lồng nhau theo người: chọn trên 4 người, chấm trên người thứ 5, cộng 5 lượt. Cấu hình đưa vào server: chọn trên cả 5 người.

ĐẠT khi trên kết quả lồng nhau (người được chấm không dùng để chọn):
1. Số ký hiệu đúng /299 cao hơn B (204 ở 15 ảnh/s, 197 ở 30 ảnh/s) ở CẢ hai tốc độ.
2. UNKNOWN thành từ <= 10/210 (5%) ở CẢ hai tốc độ.
Kiểm tra cài đặt: chạy lại cấu hình V11 qua bộ giải mã mới phải ra đúng 204 và 197.
Không đạt thì giữ V11 và báo lại; cấu hình tốt nhất vượt trần chỉ được báo, không dùng.
