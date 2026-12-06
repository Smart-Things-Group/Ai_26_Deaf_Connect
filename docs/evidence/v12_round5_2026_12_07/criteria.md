# V12 vòng 5: nhánh A5 "4 tham số ký hiệu". Chốt 2026-12-07 TRƯỚC khi tạo tensor, train và đo

Người duyệt: chủ dự án, 07-12-2026 (duyệt kế hoạch "Thuật toán phù hợp cho nhận diện dựa trên ngón tay + vai, mắt,
miệng, bụng, mặt"). Thiết kế theo 4 tham số của ngôn ngữ ký hiệu (hình dạng tay, vị trí, hướng lòng bàn tay, chuyển
động), không dò từ lỗi của vòng trước.

## 1. Đặc trưng A5 (`pose_features.features_a5`), mỗi khung, 197 số
Nguồn: tay MediaPipe Hands (2 × 21 × 3) và Pose 13 điểm `IDS_A4` (mũi, mắt, tai, vai, khuỷu, cổ tay, miệng).
Toạ độ điểm ảnh: x·rộng, y·cao, z·rộng. Mỗi tay thấy được (≥ 30 số khác 0), 97 số:
1. Hình dạng (60): 20 điểm trừ cổ tay, chia cỡ lòng bàn tay = khoảng cách 2D cổ tay → gốc ngón giữa (điểm 9).
2. Độ gập 5 ngón (5): góc giữa (gốc → khớp giữa) và (khớp giữa → đầu ngón), chia π; ngón cái (2,3,4), trỏ (5,6,8),
   giữa (9,10,12), áp út (13,14,16), út (17,18,20).
3. Hướng (6): pháp tuyến đơn vị của (gốc trỏ − cổ tay) × (gốc út − cổ tay); hướng đơn vị gốc trỏ → đầu trỏ.
4. Vị trí (24): tâm lòng bàn tay (điểm 0,5,9,13,17) và đầu ngón trỏ, theo hệ vai (gốc giữa hai vai, đơn vị bề rộng
   vai, như A1–A4), trừ 6 mốc: giữa hai mắt, mũi, giữa miệng, tai gần nhất, ngực (0; 0,45), bụng (0; 1,10).
   Mốc không thấy: 0.
5. Chuyển động (2): tâm lòng bàn tay theo hệ vai, hiệu với mẫu trước (mẫu đầu hoặc mẫu trước không thấy tay: 0).
Tay không thấy: 97 số 0. Thêm 3 cờ: thấy tay trái, thấy tay phải, thấy hai vai. Không có toạ độ tuyệt đối của đầu,
vai, khuỷu. Không thấy vai: bỏ cửa sổ (như A1–A4).

## 2. Train
Cùng sampler, augment, `canonical()`, TRAIN_MIRROR với `build_tensors_a4.py` (A0 phải trùng V11 từng bit).
Công thức V11 giữ nguyên (VSLBiLSTM, AdamW, 40 epoch, trọng số lớp, UNKNOWN ×12, seed 41, chặn 97%). Fold S01–S05;
FINAL chỉ khi ĐẠT.

## 3. Chọn và chấm
Không lật khi ký hai tay (`v12_round3_2026_12_06/criteria.md`). Chỉ A5 đơn lẻ (không gộp với A1–A4). Ngưỡng: quy trình
`v12_round2_2026_12_06/criteria.md` mục 2–3 (ngưỡng chung rồi từng lớp {0,4..0,97}, chọn trên 4 người với UNKNOWN
<= 3,5% và nhầm <= 12 mỗi điều kiện, chấm người thứ 5, cộng 5 lượt).

## 4. ĐẠT (giữ nguyên), trên kết quả lồng nhau, ở CẢ 15 và 30 ảnh/s, cả dọc cắt và xoay dọc
1. Đúng /299 > V11 (204 | 196 ; 208 | 200). 2. UNKNOWN thành từ <= 10/210. 3. Nhầm sang từ khác <= 15.
4. Mỗi biến thể vị trí (4 × 2 khung): đúng >= V11.

## 5. Kiểm tra cài đặt
Unit test `features_a5` (dời/thu phóng tay không đổi hình dạng; lật gương tay + Pose cho hình dạng đổi dấu x và đổi
bên; thiếu tay = 0). Bộ ghi: online = offline A5 mọi lớp 0,7. Cấu hình chọn trên cả 5 người qua `_label` thật khớp.

## 6. Giới hạn
Vòng thứ 5 trên cùng 5 người; không thay được người ký mới. Không đạt: giữ V11 và dừng thử nghiệm trên dữ liệu này.
Đạt: chưa đổi server; train FINAL, đo tốc độ Jetson, ký thật `sign_session` so với V11.
