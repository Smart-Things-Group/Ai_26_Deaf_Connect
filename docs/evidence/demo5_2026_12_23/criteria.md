# Model Demo 5 từ (k5_demo): tiêu chí chốt 2026-12-23 TRƯỚC khi train và chấm

Trạng thái: **APPROVED_LOCKED**. Nguồn: `docs/project/decisions.md`, quyết định 23-12-2026. Chủ dự án giao AI chọn 5 từ và xử lý theo quyết định trong phiên. AI viết tiêu chí, khóa hash trong `criteria_lock.json` trước khi train. Không sửa tiêu chí sau khi khóa.
Người phụ trách: chủ dự án. Mục đích: model riêng cho bản Demo laptop, không phân phối model 16 từ.

## 0. Dữ liệu
- Dùng lại nguyên tensor A6 vòng 6 (`AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10/tensors/*.npz`, 317 số, cùng augment, cùng fold giấu từng người S01–S11). Không trích hay tạo dữ liệu mới.
- **Đổi nhãn:** K01, K03, K07, K10, K15 giữ là từ; K02, K04, K05, K06, K09, K11, K12, K13, K14, K16, K17 và UNKNOWN gộp thành UNKNOWN ("không phải từ"). 6 lớp đầu ra.
- Số clip ký hiệu mỗi điều kiện: 5 từ Demo 185 (K01 50, K03 25, K07 25, K10 25, K15 60); 11 từ ngoài phạm vi 572; video cử động thường 210 lượt (fold S01–S05, như vòng 6).

## 1. Train
Công thức A6 vòng 6 giữ nguyên (VSLBiLSTM, AdamW, 40 epoch, seed 41, hiệu chỉnh BatchNorm, chặn 97%). Chỉ đổi:
- 6 lớp;
- trọng số UNKNOWN: nghịch tần suất × 5, để từ và UNKNOWN mỗi bên 50% tổng trọng số loss. Đây là ý gốc của công thức (12 từ × 12). Vòng 6 giữ × 12 cho 16 từ.

11 fold giấu từng người. FINAL (train trên cả 11 người) chỉ làm khi ĐẠT.

## 2. Ngưỡng
Như vòng 6 mục 3: mỗi lớp trong {0,4..0,97}, chọn trên 10 người, chấm người còn lại. Cấu hình hợp lệ khi, trên 10 người dùng để chọn:
- cử động thường thành từ ≤ 3,5%;
- clip ký hiệu (cả trong lẫn ngoài phạm vi) ra từ Demo sai ≤ 5% số clip ký hiệu.

Ngưỡng cho server là ngưỡng chọn trên cả 11 người.

## 3. Chấm
Đường server như vòng 6: `RollingRecognizer`, khung dọc cắt (webcam laptop) và xoay dọc, 15 và 30 ảnh/s. Không chấm biến thể vị trí.

## 4. ĐẠT (ở mỗi điều kiện trong 4 điều kiện: 2 khung × 2 tốc độ)
1. 5 từ Demo: đúng ≥ 176/185 (95%). Mốc A6: 180–181.
2. Mỗi từ Demo đúng ≥ 80% số clip của từ đó.
3. Cử động thường thành từ ≤ 10/210.
4. Clip 11 từ ngoài phạm vi ra từ Demo ≤ 28/572 (5%). Đếm theo clip có ít nhất một từ Demo được hiện.
5. Nhầm giữa 5 từ Demo (một từ Demo ra từ Demo khác) ≤ 9 lượt (5% của 185).

Không ĐẠT thì không train FINAL. Báo bằng số và chờ chủ dự án.

## 5. Kiểm tra cài đặt
- Nhãn đổi đúng: số mẫu mỗi lớp sau đổi = tổng các lớp gốc tương ứng.
- Bộ giải mã nhanh = `RollingDecoder` thật trên mẫu bản ghi.
- ONNX FINAL = model gốc: sai số xác suất < 1e-5, nhãn trùng 100%.

## 6. Giới hạn
- K03, K07, K10 chỉ có 5 người (S01–S05); K15 có 6 người (S06–S11); K01 có 6 người.
- Đánh giá offline trên video quay sẵn, cùng 11 người, không có tập kiểm tra độc lập; chưa ký thật bằng webcam laptop.
- Đây là model Demo, không thay A6 của bản Full.
