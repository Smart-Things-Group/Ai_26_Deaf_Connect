# V12 vòng 4: train lại với cửa sổ cắt dở. Chốt 2026-12-06 TRƯỚC khi tạo tensor, train và đo

Người duyệt: chủ dự án, 06-12-2026: "Được tôi chấp nhận train lại cho phù hợp" (sau `v12_round3_2026_12_06/result.md`:
V12-B trượt 1 ở tiêu chí 2 và 3; không thu được dữ liệu mới).

## Lý do (đo trên bản ghi vòng 3, lồng nhau, 15 ảnh/s)
Cửa sổ của server dài 0,4–2,0 s trượt mỗi 0,15 s, nên phần lớn cửa sổ chỉ phủ một phần ký hiệu. Model hiện chỉ học đoạn ký
trọn (có đệm 0–0,15 s). Cửa sổ sai nhãn có độ phủ đoạn ký < 80%: K02 → K04 72% (448/625), K01 → K10 65%,
K11 → K02 47%, K08 → K09 97%.

## 1. Thay đổi duy nhất: thêm mẫu train dạng cửa sổ server, chỉ từ video ký của người train
Với mỗi video ký (`kind == sign`) của người train trong fold, mọi cửa sổ [now − L, now], L ∈ {0,4; 0,6; 0,8; 1,1; 1,5; 2,0},
now đi mỗi 0,15 s, nằm trong video. Độ phủ c = (độ dài giao với đoạn ký) / (độ dài đoạn ký).
- c < 0,5 → UNKNOWN, trừ K12 Khó thở (ký hiệu ghép, một phần của nó đúng là K01/K10): không lấy.
- c ≥ 0,8 và ≥ 50% cửa sổ nằm trong đoạn ký → nhãn của ký hiệu.
- Còn lại: bỏ. Bỏ cửa sổ có < 2 khung nguồn hoặc không khung nào thấy tay.
Mỗi video lấy ngẫu nhiên (seed cố định) tối đa 6 cửa sổ UNKNOWN và 3 cửa sổ ký hiệu. Không biến dạng thêm.
Lấy mẫu tay/Pose, `canonical()`, TRAIN_MIRROR, đặc trưng A1–A4 giống hệt tensor hiện có. Mẫu cũ giữ nguyên, chỉ nối thêm.
Công thức train giữ nguyên (V11: AdamW, 40 epoch, trọng số lớp, UNKNOWN ×12, seed 41, chặn 97% train).
Train A1, A2, A3, A4 × S01–S05 (fold giữ người). FINAL chỉ train khi ĐẠT.

## 2. Chọn và chấm
Giữ nguyên `v12_round3_2026_12_06/criteria.md` (không lật khi ký hai tay) và quy trình chọn
`v12_round2_2026_12_06/criteria.md` mục 1–3: ghi điểm cửa sổ của 4 model mới, 15 tập con × ngưỡng, chọn trên 4 người
(UNKNOWN <= 3,5%, nhầm <= 12 mỗi điều kiện), chấm người thứ 5, cộng 5 lượt.

## 3. ĐẠT (giữ nguyên, trên kết quả lồng nhau, ở CẢ 15 và 30 ảnh/s, cả dọc cắt và xoay dọc)
1. Đúng /299 > V11 cùng điều kiện (204 | 196 ; 208 | 200).
2. UNKNOWN thành từ <= 10/210.
3. Nhận nhầm sang từ khác <= 15.
4. Mỗi biến thể vị trí (4 × 2 khung): đúng >= V11.

## 4. Kiểm tra cài đặt
- Mẫu cũ trong tensor mới trùng từng bit với tensor hiện có; mẫu thêm chỉ từ người train (không có người được chấm).
- Bộ ghi: online A1 = offline A1 mọi lớp 0,7; cấu hình chọn trên cả 5 người qua `RollingDecoder._label` thật khớp.

## 5. Giới hạn, sau khi có kết quả
Đây là vòng thứ 4 trên cùng 5 người, và cách sửa được gợi ý từ phân tích lỗi trên chính họ: kết quả lạc quan hơn thực tế.
ĐẠT: chưa đổi server; train FINAL, đo tốc độ Jetson, ký thật `sign_session` so với V11. Không đạt: giữ V11, báo bằng số.
