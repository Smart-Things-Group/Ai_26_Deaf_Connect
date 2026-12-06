# V12 vòng 1 sau khi sửa 2 lỗi: A1, A2, A3, A4. Chấm 06-12-2026

Tiêu chí: `criteria.md` mục 5, `criteria_addendum_2026_12_05.md`, `criteria_A4_2026_12_06.md` (đều chốt TRƯỚC khi chạy, không đổi).
Số liệu: `score_fixed_base.json` (MediaPipe 0.10.31, khung cơ bản, đường server `RollingRecognizer`, model fold giữ người).

## Hai lỗi đã sửa
1. Tiền xử lý (`pose_features.sample_pose`): cờ vai chỉ bật khi mốc trùng đúng thời điểm frame, nên ~85% mốc mất toạ độ vai.
   Sau sửa: cờ vai 15–17% → 100% ở cả 6 fold; A0 và A1 giống hệt từng bit bản cũ (`verify_fixed_tensors.json`: PASS),
   nên checkpoint A1 giữ nguyên; A2, A3 train lại; A4 train mới.
2. Chấm (`score_base.py`): Pose dùng đồng hồ lệch 1 s so với tay. Sau sửa Pose và tay cùng đồng hồ.
Bản lỗi và kết quả cũ: `archive_bug_shoulder_clock_2026_12_06/`.

## Train
18 model mới (A2, A3, A4 × S01–S05, FINAL): train_accuracy 1,0; guard 97% đạt; số mẫu A2 = A3 = A4 (4.539–6.657).

## Khung cơ bản (15 ảnh/s | 30 ảnh/s)

| Nhánh | Đúng /299 dọc cắt | Đúng /299 xoay dọc | Nhầm từ khác | UNKNOWN → từ /210 | ĐẠT? |
|---|---|---|---|---|---|
| A0 = V11 (kiểm tra cài đặt) | 204 \| 196 | 208 \| 200 | 8–10 | 7 | mốc so sánh |
| A1 tay theo vai (128) | 224 \| 233 | 232 \| 237 | 22–27 | 7–10 | không (tiêu chí 3) |
| A2 tay + 11 điểm thân (151) | 239 \| 232 | 245 \| 236 | 18–25 | 11–13 | **không** (tiêu chí 2, 3) |
| A3 = A2 + xương/góc/khoảng cách (179), chỉ báo cáo | 241 \| 235 | 245 \| 242 | 25–27 | 3–5 | không (tiêu chí 3) |
| A4 tay + thân 9 điểm + mốc cơ thể (167) | 236 \| 234 | 234 \| 234 | 19–21 | 7–10 | **không** (tiêu chí 3) |

A0 ra lại đúng số V11 trước đó, nên đường chấm đúng. Tiêu chí 1 (đúng > V11) đạt ở mọi nhánh; tiêu chí 2 (≤ 10/210) đạt ở
A1, A3, A4; tiêu chí 3 (nhầm ≤ 15) không nhánh nào đạt. Vì tiêu chí 3 đã hỏng ở khung cơ bản, chưa chấm 4 biến thể
vị trí (tiêu chí 4 không đổi được kết luận). Server giữ V11.

So với kết quả trước khi sửa lỗi: A2 từ 199–201 đúng lên 232–245; UNKNOWN 13–15 → 11–13; nhầm 16–21 → 18–25.

## Nhầm sang từ khác: gần như là một cặp
Cộng 4 điều kiện (2 khung × 2 tốc độ):

| Nhánh | K02 Giúp đỡ → K04 Nguy hiểm | K01 Tôi → K10 Đau bụng | Tổng nhầm | Trừ K02→K04, mỗi điều kiện |
|---|---|---|---|---|
| A0 | 24 | 12 | 38 | 3–4 |
| A1 | 59 | 13 | 99 | ~10 |
| A2 | 53 | 17 | 87 | ~8–9 |
| A3 | 67 | 17 | 105 | ~9–10 |
| A4 | 63 | 0 | 80 | ~4 |

Toạ độ theo vai làm cặp Giúp đỡ/Nguy hiểm dễ lẫn hơn V11 (24 → 53–67). A4 (mốc cơ thể) xoá hẳn lỗi Tôi → Đau bụng.

## Đúng theo ký hiệu (cộng 4 điều kiện)

| | K01 Tôi | K02 Giúp đỡ | K03 | K04 | K05 Gọi điện | K06 | K07 Bác sĩ | K08 | K09 Đau mắt | K10 Đau bụng | K11 Ốm | K12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A0 | 40 | 53 | 98 | 86 | 34 | 89 | 82 | 69 | 59 | 53 | 49 | 96 |
| A1 | 68 | 26 | 100 | 96 | 77 | 92 | 96 | 87 | 62 | 90 | 51 | 81 |
| A2 | 64 | 18 | 100 | 102 | 83 | 78 | 87 | 99 | 95 | 85 | 61 | 80 |
| A3 | 55 | 22 | 98 | 82 | 80 | 85 | 97 | 94 | 87 | 91 | 72 | 100 |
| A4 | 83 | 23 | 100 | 99 | 59 | 80 | 100 | 99 | 80 | 82 | 53 | 80 |

(Mỗi ký hiệu /100, riêng K02, K11 /96, K04 /104.) K02 Giúp đỡ là ký hiệu duy nhất mọi nhánh Pose đều kém V11 rõ.

## UNKNOWN → từ: chủ yếu một người
Cộng 4 điều kiện: A0 U-C 26/28; A2 U-C 36/47; A3 U-C 14/15; A4 U-C 26/36. Cửa sổ bị bỏ vì không thấy vai: 38–56 mỗi điều kiện.

## Kết luận
KHÔNG ĐẠT ở cả A2 và A4 (A3 chỉ báo cáo, cũng không đạt tiêu chí 3). Theo `criteria.md` mục 5: server giữ V11, báo chủ dự án.
Không đổi ngưỡng, epoch hay cấu hình sau khi xem kết quả trong vòng này.
