# Ngưỡng riêng cho từng lớp. Tiêu chí chốt 2026-12-05 TRƯỚC khi đo

Nguồn: chủ dự án chọn "ngưỡng riêng cho từng lớp" ngày 05-12-2026, sau khi thấy K01, K05, K10, K11 hay bị bỏ lỡ
(không đạt ngưỡng 0,7) chứ ít khi bị nhận nhầm. Giữ trần 5% động tác thường bị nhận thành từ.
Nền: bản ghi điểm cửa sổ của phương án A (427 video, khung dọc, MediaPipe 0.10.18, model fold giữ người,
0,5 s không tay trước clip và 2 s sau, 15 và 30 ảnh/s). Model, xác suất và mọi tham số V11 khác KHÔNG đổi
(mean, stable 1, settle 5, release 3, mọi cửa sổ, luật ghép "Khó thở"). Chỉ đổi: ký hiệu có điểm gộp cao nhất được
nhận khi điểm đó >= ngưỡng CỦA CHÍNH ký hiệu đó (V11: 0,7 cho mọi ký hiệu).

Không gian (đặt trước): ngưỡng mỗi lớp trong {0,4; 0,5; 0,6; 0,7; 0,8; 0,9}.
Cách chọn: bắt đầu từ 0,7 cho mọi lớp; lần lượt K01..K12, thử mọi giá trị của lớp đó, giữ giá trị tốt nhất; lặp tối đa
3 vòng hoặc tới khi không đổi. "Tốt nhất" = trong các lựa chọn có UNKNOWN thành từ <= 3,5% ở CẢ 15 và 30 ảnh/s trên
dữ liệu chọn (chặt hơn trần 5% để chừa biên: phương án A dùng 5% khi chọn và vượt trần khi chấm người mới),
nhiều ký hiệu đúng nhất (15 + 30); hoà thì ít UNKNOWN thành từ hơn, rồi ít nhận nhầm hơn, rồi gần 0,7 hơn.
Đánh giá lồng nhau theo người: chọn trên 4 người, chấm trên người thứ 5, cộng 5 lượt. Ngưỡng đưa vào server: chọn trên cả 5.

ĐẠT khi trên kết quả lồng nhau (người được chấm không dùng để chọn), ở CẢ 15 và 30 ảnh/s:
1. Số ký hiệu đúng /299 cao hơn V11 khung dọc (204 | 197).
2. UNKNOWN thành từ <= 10/210 (5%).
3. Nhận nhầm sang từ khác <= 15 (V11: 10 | 10), để đầu ra không sai nhiều hơn rõ rệt.
Kiểm tra cài đặt: mọi ngưỡng 0,7 phải ra đúng 204 | 197 như V11; ngưỡng chọn được chạy qua _label thật của server
phải ra cùng kết quả với phép tính nhanh.
Không đạt thì server giữ V11 và báo lại; ngưỡng tốt nhất vượt tiêu chí chỉ được báo, không dùng.
