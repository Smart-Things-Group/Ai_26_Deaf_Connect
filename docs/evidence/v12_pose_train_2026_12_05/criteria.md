# V12 (tay + khung xương thân trên): tiền xử lý, train và tiêu chí. Chốt 2026-12-05 TRƯỚC khi train

Người duyệt: chủ dự án, trong phiên ngày 05-12-2026 (sau báo cáo khả thi bước 1:
[pose_feasibility_2026_12_05](../pose_feasibility_2026_12_05/)). Không sửa file này sau khi đã xem bất kỳ kết quả train/chấm nào;
muốn đổi thì ghi file tiêu chí mới, có ngày giờ, và nêu lý do.

## 0. Việc bắt buộc trước và song song

1. **Trước khi train: kiểm tra Pose bằng mắt.** Mỗi người S01..S05 lấy 10 frame trong vùng SIGN (gồm K01, K05, K09, K10),
   cộng 10 frame UNKNOWN, vẽ điểm Pose (vai, khuỷu, cổ tay, mũi, mắt, tai) lên ảnh ở khung dọc cắt và xoay dọc, ghép thành
   bảng ảnh `pose_check.jpg`. Vai hoặc khuỷu lệch rõ khỏi người ở hơn 1/10 frame của một người thì DỪNG và báo.
2. **Song song: tốc độ Jetson** (MediaPipe 0.10.18, CPU): tay + Pose Lite + ONNX, chạy tuần tự trên ảnh 360x640.
   Đây là điều kiện của bước đưa vào server, không chặn train. Không đạt ≥ 12 ảnh/s thì báo, đề xuất Pose cách một ảnh
   (nội suy) rồi đo lại; không tự đổi tiêu chí.

## 1. Giữ nguyên như V11 (một biến số: đầu vào)

Video, nhãn, ranh giới SIGN đã duyệt, manifest `k12_demo_v11_loose_2026_11_30/source_manifest.csv`; 5 fold giữ người
S01..S05 + FINAL; nhóm UNKNOWN và arm `loose` (giữ đủ UNKNOWN); lấy 30 mốc như `sample`/`resample` (cùng luật nội suy khi mất
tay); bản nới tối đa 0,15 s mỗi đầu (chỉ train); augment thời gian (phase clock v6–v9b); augment hình học V4; class weight;
`VSLBiLSTM` hidden 128, 2 lớp, dropout 0,3; AdamW lr 1e-3, weight decay 1e-4; cùng số epoch cố định và cùng seed 41 như V11.
Bộ quét V11 giữ nguyên (mean ≥ 0,7, stable 1, settle 5, release 3, luật ghép K12). Không chọn epoch, ngưỡng hay cấu hình sau khi xem kết quả.
Pose: `pose_landmarker_lite.task` (SHA256 59929e1d…690d574a), VIDEO mode, confidence 0,5. Train trên landmark của video gốc;
ba kiểu khung mô phỏng chỉ dùng để chấm.

## 2. Đặc trưng mới (mỗi đoạn 30 mốc, cùng một hàm cho train, chấm và server)

1. Đổi x, y của tay và Pose sang **đơn vị điểm ảnh** của đúng ảnh đã xử lý (x × rộng, y × cao).
2. **Gốc** = trung vị điểm giữa hai vai trong đoạn; **đơn vị** = trung vị bề rộng vai trong đoạn (một giá trị cho cả đoạn).
3. **Tay** 2 × 21 × 3: (x, y) = (điểm − gốc) / bề rộng vai; z giữ như V11. Tay không thấy: 0.
4. **Thân trên** 11 điểm × (x, y): mũi, mắt trái/phải, tai trái/phải, vai trái/phải, khuỷu trái/phải, cổ tay trái/phải,
   cùng gốc và đơn vị. Không dùng z của Pose. Điểm có visibility < 0,5: 0.
5. **Cờ:** thấy tay Left, thấy tay Right, thấy đủ hai vai (0/1 mỗi mốc).
6. Vai mất ở vài mốc: nội suy tuyến tính từ mốc gần nhất có vai. Cả đoạn không có hai vai: đoạn không được chấm (không ra từ);
   đếm số lần xảy ra cho cả ký hiệu và UNKNOWN.
7. Luật tay `canonical`, `two_handed` tính trên **toạ độ ảnh gốc** trước bước 2 (như V11). `mirror` đổi chỗ hai tay, đổi chỗ
   các cặp điểm Pose trái/phải và đổi dấu x (sau khi đã về toạ độ theo vai).
8. Augment hình học V4 áp lên toạ độ ảnh trước bước 1, cho tay và Pose cùng một phép biến đổi; thêm rung Pose xy N(0; 0,003).
Kích thước: 126 + 22 + 3 = **151** số mỗi mốc; đầu vào model **30 × 151**.

## 3. Ba nhánh, cùng điều kiện

- **A0 đối chứng:** tay theo khung ảnh (126), train lại bằng đúng pipeline mới. Kiểm tra cài đặt: đúng khác V11 không quá
  ±10/299 ở mỗi tốc độ; không thì DỪNG, tìm lỗi pipeline, không chấm A1/A2.
- **A1:** tay theo vai + cờ tay (128), không có điểm thân. Chỉ báo cáo.
- **A2 = ứng viên V12, chốt trước.** Chỉ A2 được xét ĐẠT.

## 4. Cách chấm

Đi qua toàn bộ đường server như `scanner_reselect_2026_12_04/record.py` (model fold giữ người; 15 và 30 ảnh/s; 0,5 s không tay
trước clip, 2 s sau), khung **dọc cắt** và **xoay dọc**. Cùng một phiên bản MediaPipe cho V11 và A0/A1/A2: ưu tiên 0.10.18
(như Jetson và như mốc 204 | 197). Nếu dùng 0.10.31 thì chấm lại V11 cùng phiên bản và dùng số đó làm mốc (ghi cả hai).
Biến thể vị trí (áp lên video trước khi tạo khung, như `extract_portrait.py`): phóng 0,8× và 1,2×; dịch trái và phải 15% bề rộng.

## 5. ĐẠT khi A2, ở CẢ 15 và 30 ảnh/s

1. Đúng /299 cao hơn V11 cùng điều kiện (mốc khung dọc cắt, 0.10.18: 204 | 197), ở cả khung dọc cắt và xoay dọc.
2. UNKNOWN thành từ ≤ 10/210 (5%).
3. Nhận nhầm sang từ khác ≤ 15.
4. Ở mỗi biến thể vị trí (4 biến thể × 2 khung), đúng của A2 ≥ V11.
Báo thêm (không phải tiêu chí): đúng theo từng ký hiệu, nhất là K01, K05, K09, K10; số đoạn bị bỏ vì không có vai; A0, A1.
Đưa vào server còn cần: Jetson ≥ 12 ảnh/s (mục 0.2) và ký thật trên Jetson bằng `sign_session` (K01, K03, K05, K10).
Không đạt: server giữ V11, báo bằng số và hỏi chủ dự án; A2 không được tự bật làm mặc định.
