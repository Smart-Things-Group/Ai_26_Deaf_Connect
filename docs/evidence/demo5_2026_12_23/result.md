# Model Demo 5 từ (K01, K03, K07, K10, K15): kết quả 24-12-2026. KHÔNG ĐẠT

Trạng thái: **EVIDENCE**. Tiêu chí: [criteria.md](criteria.md) (khóa 23-12, `criteria_lock.json`). Đánh giá offline, lồng nhau theo người (11 fold), đường server `RollingRecognizer`. Số liệu gốc: `result.json`, `score.log`.
Theo criteria mục 4: không ĐẠT thì không train FINAL, không xuất ONNX, chờ chủ dự án.

## Kết quả, cột: dọc cắt 15 | 30 ; xoay dọc 15 | 30
| Tiêu chí | Kết quả | Mốc |
|---|---|---|
| 1. 5 từ Demo đúng | **174 \| 175** ; 177 \| 176 | ≥ 176/185 |
| 2. Mỗi từ ≥ 80% | ✓ (thấp nhất: Cấp cứu 21/25, Đau bụng 21/25) | |
| 3. Cử động thường thành từ | 1 \| 0 ; 0 \| 0 ✓ | ≤ 10/210 |
| 4. Từ ngoài phạm vi ra từ Demo | **34 \| 34 ; 35 \| 35** | ≤ 28/572 |
| 5. Nhầm giữa 5 từ Demo | 0 ✓ | ≤ 9 |

Theo từ (dọc cắt 15): Tôi 47/50, Cấp cứu 21/25, Bác sĩ 25/25, Đau bụng 21/25, Tiêu chảy 60/60. Mốc A6: 180–181/185.

## Nguyên nhân chính
Clip ngoài phạm vi ra thành từ Demo, cộng 4 điều kiện:

| Ký thật → hiện ra | Lượt |
|---|---|
| Khó thở (K12) → Đau bụng | **118** |
| Chảy máu (K06) → Cấp cứu | 7 |
| Nôn ói (K13) → Cấp cứu | 7 |
| Khó thở → Tôi | 4 |
| Nôn ói → Đau bụng | 2 |

Ký hiệu Khó thở chứa động tác giống Tôi + Đau bụng; luật "ký hiệu ghép" của server đã ghi điều này (`rolling_decoder.COMPOUND`). Model Demo không có Khó thở nên không dùng được luật đó. Bỏ riêng Khó thở → Đau bụng thì còn khoảng 5 lượt mỗi điều kiện, tức tiêu chí 4 đạt.

## Thay đổi code kèm theo
`jetson/server/recognition/rolling_decoder.py`: luật ký hiệu ghép K12 chỉ bật khi model có K12, để server chạy được model không có K12. Model A5/A6 không đổi hành vi. 414 test server đạt.

## Hướng tiếp theo (chờ chủ dự án)
Phương án dự phòng trong quyết định 23-12: thay Đau bụng (K10) bằng Đau mắt (K09). Cần khóa tiêu chí mới cho bộ 5 từ mới rồi train lại toàn bộ.
