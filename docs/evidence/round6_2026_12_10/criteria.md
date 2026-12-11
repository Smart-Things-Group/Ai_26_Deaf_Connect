# Vòng 6: nhánh 1 "A5 học lại" và nhánh 2 "A6 = A5 + B+", 16 từ. Chốt 2026-12-10 TRƯỚC khi tạo tensor, train và chấm

Trạng thái: **APPROVED_LOCKED**. Chủ dự án duyệt trong phiên 10-12-2026 ("duyệt"), sau khi xem kế hoạch 7 bước
(khoá tiêu chí, code + kiểm tra, tensor, train 22 model, chạy đường server, chấm/chọn nhánh, báo kết quả rồi dừng).
Không sửa tiêu chí sau khi khoá; hash trong `criteria_lock.json`.
Căn cứ: `docs/project/decisions.md`, quyết định 09-12-2026 (hai nhánh, giữ tiêu chí vòng A5, Khó thở không kém A5, A6 chỉ
được chọn nếu hơn rõ ràng) và 10-12-2026 (**16 từ: K01–K17 bỏ K08, K13–K17 là từ**; dùng 10 clip K09 S04/S05).
Tiêu chí vòng A5: `../v12_round5_2026_12_07/criteria.md`. Cách chọn ngưỡng: `../v12_round2_2026_12_06/criteria.md` mục 2–3.

## 0. Dữ liệu (khoá bằng `outputs/round6_2026_12_10/inventory_summary.json`)
Nguồn: 7 CSV duyệt vùng ký (snapshot + sha256), `training_exclusions.json`, 128 video UNKNOWN cũ. Không trùng video.
- **Lớp:** 16 từ (K01–K07, K09–K17) + UNKNOWN. Bỏ K08 (25 clip). K01 của S02, S03, S05 bỏ (15 clip).
- **757 clip ký hiệu:**
  - S01–S05: 259 clip, 11 từ cũ.
  - S06–S09: 201 clip (K01, K02, K05, K09, K12).
  - S06–S11: 297 clip K13–K17.
- Số người mỗi từ: K03, K04, K06, K07, K10, K11 có 5 người; K01 có 6; K02, K05, K09, K12 có 9; K13–K17 có 6.
- **UNKNOWN:** 128 video cũ (U-A, U-B, U-C = S04), dùng như A5.
- Vùng ký: 797 dòng duyệt (kể cả K08 và K01 bị bỏ). Gồm 753 dòng Giang duyệt, 34 dòng AI được chấp nhận ngày 29-11
  và 10 dòng K09 S04/S05 được chấp nhận ngày 10-12. Chuỗi người duyệt giữ nguyên.
- Mốc tay và Pose dùng đúng cấu hình 299 clip cũ (MediaPipe 0.10.31, cùng file model, cùng thời điểm khung). Chạy lại trên
  clip cũ cho kết quả trùng từng bit. 498/498 clip mới không lỗi; mọi clip ký thấy tay và vai trong vùng ký.

## 1. Đặc trưng
- **Nhánh 1 (A5):** `features_a5`, 197 số, không đổi.
- **Nhánh 2 (A6):** A5 + B+. Mỗi tay thêm 60 số, tính với 5 đầu ngón (điểm 4, 8, 12, 16, 20) và 6 mốc (giữa hai mắt,
  mũi, giữa miệng, tai gần nhất, ngực, bụng; như A5 mục 4):
  - 30 khoảng cách theo hệ vai, đơn vị bề rộng vai;
  - 30 mức chạm mềm = max(0, 1 − khoảng cách / 0,25).

  Tay hoặc mốc không thấy: khoảng cách = 3,0 ("xa"), mức chạm = 0. Cờ thấy tay đã có trong A5. Tổng 197 + 2 × 60 = 317 số.

## 2. Train (cả hai nhánh, cùng dữ liệu, cùng công thức A5)
Giữ nguyên công thức A5: sampler, augment, `canonical()`, TRAIN_MIRROR, VSLBiLSTM, AdamW, 40 epoch, trọng số lớp, số bản
sao, seed 41, chặn 97%. Chỉ đổi số lớp đầu ra (17 = 16 từ + UNKNOWN).

Giấu từng người: **11 fold S01–S11** mỗi nhánh. Fold S01–S05 giữ ánh xạ giấu nhóm UNKNOWN cũ của A5; fold S06–S11 không
giấu nhóm UNKNOWN cũ. FINAL (train trên tất cả) chỉ làm cho nhánh được chọn và chỉ khi ĐẠT.

## 3. Ngưỡng
Theo quy trình vòng 2 mục 2–3, mỗi lớp trong {0,4..0,97}: chọn trên 10 người, chấm người còn lại, cộng 11 lượt.
Một cấu hình hợp lệ khi, trên 10 người dùng để chọn:
- UNKNOWN thành từ ≤ 3,5%;
- nhầm sang từ khác ≤ 5% số clip ký hiệu.

## 4. Chấm
Đường server như vòng 5: `RollingRecognizer`, khung dọc cắt và xoay dọc, 15 và 30 ảnh/s, 0,5 s trống trước, 2 s sau.
- **Tập cũ:** 259 clip S01–S05, 210 lượt UNKNOWN (như A5), 4 biến thể vị trí trên 259 clip.
- **Tập mới:** 498 clip S06–S11 (201 clip từ cũ + 297 clip K13–K17).
- **Mốc so sánh A5:**
  - tập cũ: kết quả lồng nhau đã ghi của A5, giới hạn đúng 259 clip;
  - 201 clip từ cũ của S06–S09: A5 bản chính thức (ngưỡng 0,7, chưa từng thấy những người này).

  A5 ra Chữ viết (K08) thì tính là nhầm.

## 5. ĐẠT (ở mỗi điều kiện: 2 khung × 2 tốc độ)
Giữ tiêu chí vòng A5:
1. Đúng trên 259 clip cũ > V11.
2. UNKNOWN thành từ ≤ 10/210.
3. Nhầm sang từ khác ≤ 15 trên tập cũ, ≤ 25 trên tập mới (5%).
4. Mỗi biến thể vị trí: đúng ≥ V11.

Thêm:

5. Trên 460 clip của 11 từ A5 đã biết (259 cũ + 201 mới): đúng > A5.
6. Khó thở (K12, 66 clip): đúng ≥ A5.
7. **Từ mới K13–K17 (297 clip): đúng ≥ 80% (≥ 238), và mỗi từ ≥ 60%** (đề xuất của AI; chưa có model cũ để so).

## 6. Chọn nhánh
Chỉ xét nhánh ĐẠT. A6 được chọn khi đủ cả ba điều kiện so với nhánh 1:
- tổng đúng (757 clip × 4 điều kiện = 3.028 lượt) cao hơn ít nhất 1% (≥ 31 lượt);
- không cặp nhầm nào (từ thật → từ ra, cộng 4 điều kiện) tăng quá 2;
- Khó thở và K13–K17 không kém.

Ngang nhau hoặc thiếu một điều kiện thì chọn nhánh 1. Không nhánh nào ĐẠT: giữ A5, báo bằng số.

## 7. Kiểm tra cài đặt
- Unit test phần B+: dời và thu phóng người không đổi khoảng cách; lật gương đổi bên đúng; tay hoặc mốc mất ra 3,0 và 0.
- Code tensor nhánh 1 chạy trên dữ liệu và lớp của A5 phải tái tạo tensor A5 cũ từng bit.
- Không rò rỉ: người được chấm không có trong train của fold đó.
- Bộ ghi online = offline. Parity ONNX khi xuất.

## 8. Giới hạn
- 6 từ K03, K04, K06, K07, K10, K11 vẫn chỉ có 5 người (S01–S05). S10, S11 chỉ có K13–K17.
- K13–K17 chưa có video "cử động thường" dễ nhầm riêng cho chúng ngoài 128 video UNKNOWN cũ.
- Đánh giá offline trên video quay sẵn. ĐẠT chưa có nghĩa là đổi server: cần đo tốc độ Jetson, ký thật so với A5, và
  thêm 5 từ mới vào server, câu mẫu, giao diện. A5 vẫn chạy cho tới khi có model mới được duyệt.
