# Bổ sung tiêu chí V12, chốt 2026-12-05 TRƯỚC khi tiền xử lý và train

Bổ sung cho [criteria.md](criteria.md); file đó giữ nguyên. Chủ dự án duyệt trong phiên ngày 05-12-2026, sau báo cáo kiểm tra
Pose bằng mắt (mục 0.1). Chưa có tensor, model hay điểm chấm nào được tạo trước khi ghi file này.

## 1. Kết quả mục 0.1 được chấp nhận

S01–S05: 0/50 frame vai/khuỷu lệch. UNKNOWN: 2/10 frame khuỷu lệch, cả hai ở nhóm U-A (A_UNKNOWN_IMG_7578 1,768 s;
A_UNKNOWN_IMG_7592 1,702 s). Lỗi chỉ ở khuỷu, trong video không ký, vai đúng nên gốc toạ độ không bị ảnh hưởng.
Chủ dự án chấp nhận và cho đi tiếp. Ảnh hưởng (nếu có) được kiểm qua tiêu chí 2 (UNKNOWN thành từ ≤ 10/210), không đổi.
Báo thêm trong result.md: số đoạn UNKNOWN của U-A ra từ ở A2 so với V11.

## 2. Nhánh A3 (CHỈ BÁO CÁO, không được xét ĐẠT, không được chọn thay A2 ở vòng này)

A3 = đầu vào A2 (151) + đặc trưng khớp dưới đây, cùng gốc và đơn vị bề rộng vai, mỗi mốc:
- **Vector xương (8):** vai→khuỷu và khuỷu→cổ tay (Pose), trái và phải, (dx, dy).
- **Góc (4):** góc khuỷu (giữa vai–khuỷu–cổ tay) và góc nâng cánh tay (giữa đường hai vai và vai→khuỷu), trái và phải,
  chia cho π (0..1).
- **Khoảng cách tay tới cơ thể (16):** từ cổ tay (Hand điểm 0) và đầu ngón trỏ (Hand điểm 8) của mỗi tay tới 4 mốc:
  mũi, tai gần hơn trong hai tai, giữa hai mắt, giữa ngực (= gốc + 0,5 bề rộng vai theo chiều xuống), chia bề rộng vai.
- Điểm Pose hoặc tay không thấy: các giá trị dùng điểm đó = 0 (cờ có/không của A2 đã có sẵn).
- `mirror`: đổi chỗ các cặp trái/phải và đổi dấu dx; khoảng cách và góc giữ nguyên giá trị, đổi chỗ trái/phải.
Kích thước A3: 151 + 8 + 4 + 16 = **179**. Mọi thứ khác giống A2 (dữ liệu, augment, model ngoài `input_size`, epoch, seed, chấm).
Nếu A3 tốt hơn A2 rõ, đó chỉ là căn cứ để chốt A3 làm ứng viên ở một vòng SAU, với tiêu chí mới ghi trước.

## 3. Thử Pose Full (CHỈ GHI LẠI)

Chạy `pose_landmarker_full.task` (tải từ storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/,
ghi SHA256, không đưa vào git) trên đúng 120 ảnh của mục 0.1. Báo: số frame khuỷu lệch (Lite và Full), thời gian p50/p95 trên laptop.
Không đổi model Pose của A0–A3 ở vòng này.

## 4. Thứ tự

Tiền xử lý A1, A2, A3 (kiểm tra shape, giá trị hữu hạn, mirror đổi đúng cặp trái/phải bằng test nhỏ) → train A0 → kiểm tra
A0 khớp V11 ±10/299 (không khớp thì DỪNG) → train A1, A2, A3 → chấm theo mục 4–5 của criteria.md → result.md → DỪNG báo cáo.
