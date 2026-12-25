# Model Demo 5 từ, lần 2 (k5_demo): tiêu chí chốt 2026-12-24 TRƯỚC khi train và chấm

Trạng thái: **APPROVED_LOCKED**. Nguồn: `docs/project/decisions.md`, quyết định 23-12-2026; chủ dự án 24-12-2026: "vẫn giữ đau bụng, xử lý tiếp". AI viết tiêu chí, khóa hash trong `criteria_lock.json` trước khi train. Không sửa tiêu chí sau khi khóa.
Người phụ trách: chủ dự án. Lần 1 (`../demo5_2026_12_23/`) KHÔNG ĐẠT; kết quả đó giữ nguyên, không chấm lại.

## Khác lần 1
Lần 1 trượt mục 4 vì Khó thở (K12) hiện thành Đau bụng (118/138 lượt ngoài phạm vi, cộng 4 điều kiện): ký hiệu Khó thở có đoạn giống Tôi + Đau bụng.
Lần 2 **giữ 5 từ và giữ nguyên mức ĐẠT** (mục 4 dưới đây chép đúng lần 1). Chỉ đổi công thức: K12 là **lớp ẩn**.
- Model học K12 như một lớp riêng; bộ giải mã dùng luật ký hiệu ghép K12 sẵn có (`COMPOUND`, như A5/A6).
- K12 **không bao giờ hiện ra** cho người dùng: khi chấm và trong server Demo, K12 được bỏ khỏi chuỗi từ hiện ra (tương đương "ngoài phạm vi").
- Model không có 10 từ ngoài phạm vi còn lại; bản Demo vẫn không chứa model 16 từ.

## 0. Dữ liệu
- Dùng lại nguyên tensor A6 vòng 6 (`AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10/tensors/*.npz`, 317 số, cùng augment, cùng fold giấu từng người S01–S11). Không trích hay tạo dữ liệu mới.
- **Đổi nhãn:** K01, K03, K07, K10, K15 là từ; K12 là lớp ẩn; K02, K04, K05, K06, K09, K11, K13, K14, K16, K17 và UNKNOWN gộp thành UNKNOWN. 7 lớp đầu ra theo thứ tự K01, K03, K07, K10, K15, K12, UNKNOWN.
- Số clip mỗi điều kiện như lần 1: 5 từ Demo 185; 11 từ ngoài phạm vi (gồm K12) 572; cử động thường 210.

## 1. Train
Công thức A6 vòng 6 giữ nguyên (VSLBiLSTM, AdamW, 40 epoch, seed 41, hiệu chỉnh BatchNorm, chặn 97%). Chỉ đổi:
- 7 lớp;
- trọng số: nghịch tần suất, UNKNOWN × 5 như lần 1 (K12 là một lớp thường).

11 fold giấu từng người. FINAL chỉ làm khi ĐẠT.

## 2. Ngưỡng
Như lần 1: mỗi lớp trong {0,4..0,97} (gồm cả K12), chọn trên 10 người, chấm người còn lại. Cấu hình hợp lệ khi, trên 10 người dùng để chọn:
- cử động thường ra từ hiện được ≤ 3,5%;
- clip ký hiệu (cả trong lẫn ngoài phạm vi) ra từ Demo sai ≤ 5% số clip ký hiệu.

"Từ hiện ra" = chuỗi bộ giải mã đã bỏ K12. Ngưỡng cho server là ngưỡng chọn trên cả 11 người.

## 3. Chấm
Đường server như lần 1: `RollingRecognizer`, khung dọc cắt (webcam laptop) và xoay dọc, 15 và 30 ảnh/s.

## 4. ĐẠT (ở mỗi điều kiện trong 4 điều kiện), chép đúng lần 1
1. 5 từ Demo: đúng ≥ 176/185 (95%).
2. Mỗi từ Demo đúng ≥ 80% số clip của từ đó.
3. Cử động thường thành từ ≤ 10/210.
4. Clip 11 từ ngoài phạm vi ra từ Demo ≤ 28/572 (5%). Đếm theo clip có ít nhất một từ Demo được hiện.
5. Nhầm giữa 5 từ Demo ≤ 9 lượt.

Không ĐẠT thì không train FINAL. Báo bằng số và chờ chủ dự án.

## 5. Kiểm tra cài đặt
- Nhãn đổi đúng: số mẫu mỗi lớp sau đổi = tổng các lớp gốc tương ứng.
- Bộ giải mã nhanh = `RollingDecoder` thật trên mẫu bản ghi.
- ONNX FINAL = model gốc: sai số xác suất < 1e-5, nhãn trùng 100%.

## 6. Giới hạn
- Như lần 1 (K03, K07, K10 chỉ có 5 người; offline, không có tập kiểm tra độc lập; chưa ký thật bằng webcam laptop).
- Lần 2 được thiết kế sau khi thấy kết quả lần 1 trên cùng dữ liệu, nên kết quả lần 2 thiên lạc quan hơn lần 1.
- Server Demo phải ẩn K12; việc này làm khi tích hợp và có test riêng.
