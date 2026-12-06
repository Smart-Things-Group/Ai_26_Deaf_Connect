# V12 vòng 2 (gộp model × ngưỡng, lồng nhau theo người). Kết quả 06-12-2026: KHÔNG ĐẠT

Tiêu chí: `criteria.md` (commit cf7848e, chốt trước khi ghi điểm). Số liệu: `result.json`. Script: `record.py`, `choose_config.py`.

## Kiểm tra cài đặt
- Giải mã offline A1, A2, A3, A4 riêng lẻ, mọi lớp 0,7: khớp `score_fixed_base.json` 8.144/8.144 dòng.
  Lần đầu báo lệch 28 dòng: lỗi của bảng đối chiếu (khoá thiếu fold; 82 video UNKNOWN của U-A, U-B thuộc nhiều fold,
  mỗi fold chấm bằng model khác). Đã sửa khoá trong `check` và trong cột V11 rồi chạy lại toàn bộ chọn/chấm.
- Cấu hình chọn trên cả 5 người chạy qua `RollingDecoder._label` thật (class_thresholds): khớp 2.036/2.036.
- Cột V11 = A0 của `score_fixed_base.json` và `score_a0_<biến thể>.json`: 204 | 196 ; 208 | 200, UNKNOWN 7.

## Cấu hình được chọn (trên 4 người, mỗi lượt)
| Người chấm | Model gộp |
|---|---|
| S01 | A2 + A3 + A4 |
| S02 | A2 + A3 + A4 |
| S03 | A1 + A2 + A4 |
| S04 | A2 + A4 |
| S05 | A1 + A2 + A3 + A4 |
| cả 5 | A1 + A2 + A4 |
Ngưỡng lặp lại ở mọi lượt: K01, K02, K05 hạ (0,4–0,6); K04 Nguy hiểm nâng lên 0,8; K10 0,6–0,8. Chi tiết: `result.json`.

## Lồng nhau, khung cơ bản (15 | 30 ảnh/s)
| | Đúng /299 dọc cắt | Đúng /299 xoay dọc | Nhầm từ khác (≤ 15) | UNKNOWN → từ /210 (≤ 10) |
|---|---|---|---|---|
| V11 | 204 \| 196 | 208 \| 200 | 10 \| 10 ; 10 \| 8 | 7 |
| Vòng 2 | **248 \| 248** | **250 \| 255** | **19 \| 22 ; 18 \| 17** ✗ | 8 \| 9 ; 10 \| 8 ✓ |

## Biến thể vị trí, đúng /299 (vòng 2 / V11), 15 | 30 ảnh/s
| | Dọc cắt | Xoay dọc |
|---|---|---|
| Thu nhỏ 80% | 244/181 \| 248/171 | 240/182 \| 235/172 |
| Phóng to 120% | 147/129 \| 143/130 | 145/129 \| 142/128 |
| Lệch trái | 169/22 \| 164/15 | 231/155 \| 236/143 |
| Lệch phải | 93/31 \| 97/25 | 246/188 \| 250/175 |
Mọi ô vòng 2 ≥ V11 (tiêu chí 4 đạt). Nhầm từ khác trên biến thể vẫn ít hơn V11 ở dọc cắt lệch trái/phải (29–48 so với 61–205).

## Tiêu chí
| | 15 dọc cắt | 30 dọc cắt | 15 xoay | 30 xoay |
|---|---|---|---|---|
| 1. Đúng > V11 | ✓ | ✓ | ✓ | ✓ |
| 2. UNKNOWN ≤ 10 | ✓ | ✓ | ✓ | ✓ |
| 3. Nhầm ≤ 15 | ✗ 19 | ✗ 22 | ✗ 18 | ✗ 17 |
| 4. Biến thể ≥ V11 | ✓ | ✓ | ✓ | ✓ |
**KHÔNG ĐẠT** (tiêu chí 3). Server giữ V11.

## Nhầm sang từ khác (cộng 4 điều kiện, 76)
K02 Giúp đỡ → K04 Nguy hiểm 28; K01 Tôi → K10 Đau bụng 13; K11 Ốm → K02 12; K12 Khó thở → K01 Tôi 12; K04 → K02 6; khác 5.
So với A4 đơn lẻ vòng 1 (80): K02→K04 giảm 63 → 28 nhờ nâng ngưỡng K04, nhưng Tôi→Đau bụng và Khó thở→Tôi quay lại.
Đúng theo ký hiệu (lồng nhau, 4 điều kiện / V11): K01 79/40, K02 38/53, K05 98/34, K09 90/59, K10 78/53, K11 71/49.

## Giới hạn
- 82 video UNKNOWN (U-A, U-B) nằm trong nhiều fold: khi chấm người X, các video đó cũng có trong dữ liệu chọn (chấm bằng
  model khác). Số UNKNOWN lồng nhau vì vậy có thể lạc quan; không đổi kết luận vì tiêu chí 3 đã không đạt.
- Vẫn là 5 người đã xem kết quả tổng của từng nhánh.
