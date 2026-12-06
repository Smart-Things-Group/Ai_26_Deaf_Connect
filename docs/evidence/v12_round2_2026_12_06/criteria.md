# V12 vòng 2: tối ưu chung {nhánh / gộp model} × ngưỡng. Chốt 2026-12-06 TRƯỚC khi ghi điểm cửa sổ và giải mã

Người duyệt: chủ dự án, 06-12-2026: "Tiến hành hướng 2" (sau `v12_pose_train_2026_12_05/result_fixed_2026_12_06.md`:
A1–A4 đều đúng nhiều hơn V11 nhưng nhầm sang từ khác > 15, chủ yếu K02 Giúp đỡ → K04 Nguy hiểm).
Không train lại, không đổi đặc trưng: dùng nguyên 24 model fold giữ người A1–A4 (S01–S05) đã có.

## 1. Ghi điểm cửa sổ (`record.py`)
Đường server như `score_base.py` (đã sửa lỗi đồng hồ): `RollingRecognizer`, khung dọc cắt và xoay dọc, 15 và 30 ảnh/s,
0,5 s không tay trước clip, 2 s sau. Model fold giữ người: video của người X chỉ chấm bằng model không train trên X.
Ghi mỗi bước: thời điểm, các cửa sổ (độ dài, 13 xác suất, tỉ lệ thấy tay), và các lần reset.
Nguồn: khung cơ bản (299 video ký + 210 UNKNOWN) và 4 biến thể vị trí zoom_080, zoom_120, shift_left, shift_right
(299 video ký). Cửa sổ của A1–A4 trùng nhau (cùng tay, cùng Pose, cùng luật bỏ cửa sổ không thấy vai), nên gộp được.

## 2. Không gian cấu hình (đặt trước)
- Model: mọi tập con khác rỗng của {A1, A2, A3, A4} = 15 lựa chọn. Gộp = trung bình xác suất 13 lớp của các model trong
  từng cửa sổ, trước mọi bước khác (gộp cửa sổ "mean", luật ghép Khó thở, ngưỡng).
- Ngưỡng: ký hiệu điểm cao nhất được nhận khi điểm >= ngưỡng của chính nó (như `DecoderConfig.class_thresholds`).
  Giá trị cho mỗi lớp trong {0,4; 0,5; 0,6; 0,7; 0,8; 0,9; 0,97}.
  Cách dò: thử ngưỡng chung {0,6; 0,7; 0,8; 0,9; 0,97} cho mọi lớp, lấy ngưỡng chung tốt nhất làm điểm xuất phát; rồi
  lần lượt K01..K12 thử mọi giá trị, giữ giá trị tốt hơn; tối đa 3 vòng.
- Bộ quét V11 còn lại giữ nguyên: bước 0,15 s, cửa sổ 0,4–2,0 s, mean, stable 1, settle 5, release 3, luật ghép K12.

## 3. Chọn (chỉ dùng khung cơ bản, 4 người)
"Hợp lệ" khi ở MỖI điều kiện (2 khung × 2 tốc độ): UNKNOWN thành từ <= 3,5% số UNKNOWN của 4 người, và nhận nhầm sang
từ khác <= 12 (= 15 × 4/5). "Tốt nhất" trong các cấu hình hợp lệ: nhiều ký hiệu đúng nhất (cộng 4 điều kiện); hoà thì
ít UNKNOWN thành từ hơn, rồi ít nhầm hơn, rồi ít model hơn, rồi ngưỡng gần 0,7 hơn. Không có cấu hình hợp lệ ở một
lượt: lượt đó dùng V11 (A0, mọi lớp 0,7) cho người được chấm.
Đánh giá lồng nhau theo người: chọn trên 4 người, chấm người thứ 5 bằng cấu hình đã chọn, cộng 5 lượt.
Cấu hình đưa vào server (nếu ĐẠT): chọn bằng cùng quy tắc trên cả 5 người.

## 4. ĐẠT (giữ nguyên `v12_pose_train_2026_12_05/criteria.md` mục 5), trên kết quả lồng nhau, ở CẢ 15 và 30 ảnh/s
1. Đúng /299 cao hơn V11 cùng điều kiện, ở cả khung dọc cắt (204 | 196) và xoay dọc (208 | 200) (MediaPipe 0.10.31).
2. UNKNOWN thành từ <= 10/210.
3. Nhận nhầm sang từ khác <= 15.
4. Ở mỗi biến thể vị trí (4 biến thể × 2 khung), đúng >= V11 cùng biến thể, khung, tốc độ. Biến thể chấm bằng cấu hình
   lồng nhau của lượt tương ứng (người được chấm không dùng để chọn); V11 = A0 qua `score_base.py --variant`.
Báo thêm: theo ký hiệu (nhất là K02, K04), cấu hình được chọn ở từng lượt, cấu hình chọn trên cả 5 người.

## 5. Kiểm tra cài đặt
- Giải mã offline A1, A2, A3, A4 riêng lẻ, mọi lớp 0,7 phải ra đúng số của `score_fixed_base.json`.
- Cấu hình chọn trên cả 5 người chạy lại qua `RollingDecoder._label` thật (DecoderConfig.class_thresholds) với xác suất
  gộp phải khớp phép tính nhanh.

## 6. Giới hạn
Vẫn chọn trên 5 người đã xem kết quả tổng của từng nhánh; lồng nhau giảm lạc quan nhưng không thay dữ liệu mới.
Không đạt: server giữ V11, báo bằng số. Đạt: chưa đưa vào server trước khi đo tốc độ Jetson (A1–A4 cần Pose) và ký thật
bằng `sign_session` (K01, K02, K03, K04, K05, K10) so với V11.
