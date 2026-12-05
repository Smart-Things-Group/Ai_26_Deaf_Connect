# Kết quả ngưỡng riêng cho từng lớp (05-12-2026): KHÔNG ĐẠT, giữ V11

Tiêu chí chốt trước: [criteria.md](criteria.md). Bản ghi của phương án A (427 video, khung dọc, MediaPipe 0.10.18,
model fold giữ người). Script: `select_thresholds.py <rec_portrait.pkl> result.json` (11 giây). Số liệu: `result.json`.
Kiểm tra cài đặt: mọi lớp 0,7 ra đúng 204 | 197; ngưỡng chọn chạy qua `_label` thật của server khớp phép tính nhanh.

| Lồng nhau theo người (15 \| 30 ảnh/s) | V11 | Ngưỡng theo lớp | Tiêu chí |
|---|---|---|---|
| Đúng /299 | 204 \| 197 | **248 \| 245** | đạt (> V11) |
| UNKNOWN thành từ /210 | 7 \| 7 | **13 \| 13 (6,2%)** | **không đạt** (<= 10) |
| Nhận nhầm sang từ khác | 10 \| 10 | 14 \| **17** | **không đạt ở 30 ảnh/s** (<= 15) |

Theo từng người được chấm (đúng 15 ảnh/s, UNKNOWN ra từ): S01 49/60 (V11 36), 1/35; S02 53/60 (50), 0/35;
S03 50/59 (43), 2/47; S04 52/59 (37), **10/46** (V11 đã 6/46); S05 44/61 (38), 0/47.
Vượt trần gần như hoàn toàn do video UNKNOWN của S04, giống phương án A.

Ngưỡng chọn ổn định giữa các lượt (khác phương án A): K01, K02, K10 = 0,4; K09 = 0,4–0,5; K07, K08, K11 = 0,5;
K03, K04, K06 = 0,6; K05 dao động 0,5–0,8; K12 giữ 0,7.

Chỉ để tham khảo (chọn trên cả 5 người, chấm trên chính dữ liệu đó, lạc quan):
K01 .4, K02 .4, K03 .6, K04 .6, K06 .6, K07 .5, K08 .5, K09 .4, K10 .4, các lớp còn lại .7 →
đúng 254 | 245, nhầm 11 | 15, UNKNOWN 7 | 7.

Theo tiêu chí: server giữ V11. Bộ giải mã đã có `DecoderConfig.class_thresholds` (mặc định rỗng = V11), chưa có
cấu hình ngưỡng theo lớp nào được đưa vào server.
