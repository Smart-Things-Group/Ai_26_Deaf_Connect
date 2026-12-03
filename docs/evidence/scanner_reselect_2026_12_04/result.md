# Kết quả phương án A (04-12-2026): KHÔNG ĐẠT, giữ V11

Tiêu chí chốt trước: [criteria.md](criteria.md). Bản ghi 427 video (khung dọc, MediaPipe 0.10.18, model fold giữ người), 1944 cấu hình.
Kiểm tra cài đặt: cấu hình V11 qua bộ giải mã mới ra đúng 204 | 197 (khớp phép đo B).

| | V11 khoá (B) | Lồng nhau theo người | Tiêu chí |
|---|---|---|---|
| Đúng /299, 15 ảnh/s | 204 | 237 | đạt |
| Đúng /299, 30 ảnh/s | 197 | 230 | đạt |
| UNKNOWN thành từ /210 (15 \| 30) | 7 \| 7 | **17 \| 18 (8,1–8,6%)** | **không đạt** (<= 10) |

Cấu hình chọn trên từng 4 người khác nhau giữa các lượt (mean/max, ngưỡng 0,5–0,97): lựa chọn chưa ổn định.
Lượt chấm S03 và S04 chọn cấu hình "dễ ra từ" hơn, nhận nhầm 5/47 và 10/46.

Chỉ để tham khảo (chấm trên chính dữ liệu dùng để chọn, lạc quan):
- Chọn trên cả 5 người: mean, ngưỡng 0,5, stable 3, settle 5, bỏ cửa sổ < 80% có tay: 226 | 229 đúng, nhận nhầm 7 | 8.
- V11 + chỉ bỏ cửa sổ < 80% có tay: 225 | 228 đúng, nhận nhầm 10 | 9.
- Tốt nhất nếu bỏ trần: max, ngưỡng 0,6: 276 | 279 đúng nhưng nhận nhầm 47 | 46 (22%). Không dùng.
Nhận nhầm của mọi cấu hình tập trung ở video UNKNOWN của S04 (V11 đã 6/46).

Theo tiêu chí: server giữ V11 (`--scanner v11`). Không có cấu hình mới nào được đưa vào server.

## Quyết định sau kết quả (chủ dự án, 04-12-2026)

Giữ V11 làm mặc định. Thêm ứng viên thử `--scanner v11_hands80` (`SCANNER=v11_hands80 ./start_demo.sh`), chưa kiểm chứng độc lập,
chỉ bật để so trực tiếp khi ký thật. Chạy qua toàn bộ đường server (`score_portrait_hands80.json`): đúng 225 | 228/299, không ra từ 62 | 54,
nhầm từ khác 11 | 14 (V11: 10 | 10), hiện lặp 1 | 3, UNKNOWN thành từ 10 | 9/210.
