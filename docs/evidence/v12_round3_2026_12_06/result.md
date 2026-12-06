# V12 vòng 3 (bỏ chấm hai chiều khi ký hai tay, hướng B). Kết quả 06-12-2026: KHÔNG ĐẠT (cả V11-B và V12-B)

Tiêu chí: `criteria.md` (commit 7c89128, chốt trước khi đo). Số liệu: `result_v12b.json`, `score_a0b_<biến thể>.json`,
`score_a0_default_check.json`. Script: `../v12_round2_2026_12_06/record.py --no-two-hand-mirror`,
`choose_config.py` (V12_RECORDS, V12_RESULT, V12_NO_REF), `../v12_pose_train_2026_12_05/score_base.py --no-two-hand-mirror`.

## Kiểm tra cài đặt
- V11 mặc định (cờ tắt) chạy lại: 204 | 196 ; 208 | 200, UNKNOWN 7 (khớp).
- Bộ ghi không lật: kết quả online A1 = giải mã offline A1 mọi lớp 0,7, 8.144/8.144 dòng.
- Cấu hình chọn trên cả 5 người qua `RollingDecoder._label` thật: khớp 2.036/2.036.

## V11-B (model V11, chỉ bỏ chấm hai chiều), 15 | 30 ảnh/s
| | V11-B | V11 |
|---|---|---|
| Đúng /299 dọc cắt | 204 \| 192 | 204 \| 196 |
| Đúng /299 xoay dọc | 204 \| 196 | 208 \| 200 |
| Nhầm từ khác | 8 \| 9 ; 8 \| 9 | 10 \| 10 ; 10 \| 8 |
| UNKNOWN → từ /210 | 7 | 7 |
| K02 Giúp đỡ đúng /25 | 18 \| 15 ; 18 \| 15 | 12 \| 13 ; 15 \| 13 |
Biến thể: 13/16 ô thấp hơn V11 (1–8), ví dụ thu nhỏ 80% 175/181, lệch phải xoay dọc 182/188.
**KHÔNG ĐẠT** tiêu chí 1 (không cao hơn V11) và 4. Bỏ lật giúp K02 nhưng mất ở ký hiệu khác.

## V12-B (gộp model × ngưỡng, lồng nhau theo người)
Cấu hình chọn: S01, S03, S05, cả 5 người: A2 + A3 + A4; S02: A3 + A4; S04: A3. Ngưỡng: K01, K05, K06, K10, K11 hạ
(0,4–0,6), K04 giữ 0,7 (vòng 2 nâng lên 0,8). Chi tiết: `result_v12b.json`.

| Khung cơ bản | 15 dọc cắt | 30 dọc cắt | 15 xoay | 30 xoay |
|---|---|---|---|---|
| Đúng /299 (V11) | 253 (204) | 251 (196) | 255 (208) | 257 (200) |
| Nhầm từ khác (≤ 15) | **16** ✗ | 15 ✓ | **16** ✗ | **16** ✗ |
| UNKNOWN → từ /210 (≤ 10) | 10 ✓ | **11** ✗ | **11** ✗ | **11** ✗ |
| Biến thể ≥ V11 | ✓ | ✓ | ✓ | ✓ |
Vòng 2 (có lật) để so: đúng 248 | 248 ; 250 | 255, nhầm 19 | 22 ; 18 | 17, UNKNOWN 8–10.
Biến thể (đúng V12-B / V11): cả 16 ô ≥ V11, ví dụ lệch trái dọc cắt 176/22, lệch phải dọc cắt 110/31.
**KHÔNG ĐẠT**: tiêu chí 3 trượt 1 ở 3/4 điều kiện, tiêu chí 2 trượt 1 ở 3/4 điều kiện. Không nới trần.

Trên cả 5 người (cấu hình "cả 5", trong mẫu, chỉ tham khảo, không dùng để xét ĐẠT): đúng 265–272, nhầm 11–12, UNKNOWN 4–6.

## Nhầm (lồng nhau, cộng 4 điều kiện)
Sang từ khác 63 (vòng 2: 76): K02 Giúp đỡ → K04 Nguy hiểm 20 (vòng 2: 28); K01 Tôi → K10 Đau bụng 15; K12 Khó thở → K01 Tôi 12;
K12 → K09 8; K04 → K11 4; K11 → K02 4.
UNKNOWN thành từ (số từ hiện ra, 43): K01 Tôi 30, K10 8, K08 4, K05 1.
Nhận xét: bỏ lật chỉ giảm K02 → K04 từ 28 xuống 20; phần còn lại xảy ra ngay trên hình gốc (model gộp A2–A4), không do
luật lật. Hai nguồn lớn còn lại: K01 Tôi (nhận từ cử động thường và từ K12) và cặp K01 ↔ K10 gần trùng về landmark.

## Giới hạn
- Vẫn 5 người đã xem kết quả tổng; 82 video UNKNOWN (U-A, U-B) nằm trong nhiều fold (như vòng 2).
- Đây là vòng thứ ba trên cùng dữ liệu: thêm một vòng chọn nữa trên 5 người này sẽ càng lạc quan.
Server giữ V11.
