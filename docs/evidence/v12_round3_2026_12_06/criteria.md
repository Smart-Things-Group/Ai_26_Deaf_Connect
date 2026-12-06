# V12 vòng 3: bỏ chấm hai chiều khi ký hai tay (hướng B). Chốt 2026-12-06 TRƯỚC khi ghi điểm cửa sổ

Người duyệt: chủ dự án, 06-12-2026: "Dùng hướng B và chỉ tập trung vào người thuận tay phải, không cần thiết lật gương cho
người tay trái".
Lý do (đo 06-12, `v12_round2_2026_12_06`): trên đoạn ký của người chưa thấy khi train, model A2 nhận đúng hình gốc Giúp đỡ
24/24, nhưng hình lật gương của Giúp đỡ ra Nguy hiểm 22/24 (và Nguy hiểm lật ra Giúp đỡ 20/25). Luật "ký hai tay: chấm cả hình
lật, giữ hướng có xác suất lớn nhất cao hơn" (`classifier.py`, `two_pass_rule` của V11) vì vậy đổi Giúp đỡ thành Nguy hiểm;
76% cửa sổ nằm gọn trong lúc ký Giúp đỡ có điểm cao nhất là Nguy hiểm.

## 1. Thay đổi duy nhất
Bỏ bước chấm hình lật khi `two_handed(x)`: chỉ chấm hướng sau `canonical()`. Giữ `canonical()` (lật khi chỉ tay trái giơ
lên còn tay phải buông; metadata model ghi là bắt buộc). Không train lại, không đổi đặc trưng, model, bộ quét hay luật ghép.
Hệ quả chấp nhận: người thuận tay trái ký hai tay có thể bị nhận sai Giúp đỡ ↔ Nguy hiểm.

## 2. Ứng viên
- **V12-B**: đúng quy trình `v12_round2_2026_12_06/criteria.md` mục 1–3 (15 tập con của {A1..A4} × ngưỡng, chọn lồng nhau
  theo người, cùng giới hạn khi chọn: UNKNOWN <= 3,5%, nhầm <= 12 ở mỗi điều kiện), trên bản ghi điểm cửa sổ mới không lật.
- **V11-B**: model V11 (A0, fold giữ người), ngưỡng 0,7, bộ quét V11, chỉ bỏ chấm hai chiều. Không chọn gì.
Cả hai so với V11 hiện tại (có chấm hai chiều): 204 | 196 ; 208 | 200, UNKNOWN 7, và V11 trên 4 biến thể
(`score_a0_<biến thể>.json`).

## 3. ĐẠT (giữ nguyên `v12_pose_train_2026_12_05/criteria.md` mục 5), mỗi ứng viên, ở CẢ 15 và 30 ảnh/s
1. Đúng /299 > V11 cùng điều kiện, cả khung dọc cắt và xoay dọc.
2. UNKNOWN thành từ <= 10/210.
3. Nhận nhầm sang từ khác <= 15.
4. Mỗi biến thể vị trí (4 × 2 khung): đúng >= V11.
V12-B tính trên kết quả lồng nhau. Cả hai cùng ĐẠT: báo cả hai, chủ dự án chọn (V11-B không cần Pose nên nhẹ hơn trên Jetson).

## 4. Kiểm tra cài đặt
- V12-B: kết quả online của bộ ghi (A1, không lật) = giải mã offline A1 mọi lớp 0,7, mọi dòng; cấu hình chọn trên cả 5
  người qua `RollingDecoder._label` thật khớp phép tính nhanh.
- V11-B: chạy bằng `score_base.py A0 --no-two-hand-mirror`; khi tắt cờ, A0 vẫn ra đúng 204 | 196 ; 208 | 200.

## 5. Sau khi ĐẠT
Chưa đổi server: đo tốc độ Jetson (V12-B cần Pose), ký thật bằng `sign_session` (K01, K02, K03, K04, K05, K10) so với V11.
Không đạt: server giữ V11, báo bằng số.
