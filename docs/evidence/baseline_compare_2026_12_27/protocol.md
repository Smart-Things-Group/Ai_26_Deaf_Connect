# Đối chứng thuật toán yếu hơn với pipeline A6 — giao thức

- **Trạng thái:** EVIDENCE (nghiên cứu offline). Viết và khoá hash 27-12-2026 TRƯỚC khi chấm bất kỳ đối chứng nào.
- **Nguồn:** yêu cầu chủ dự án 27-12-2026 (so thuật toán yếu hơn với thuật toán của dự án); dữ liệu, tensor, checkpoint vòng 6.
- **Phụ trách:** chủ dự án. **Mục đích:** số liệu đối chứng cho `thuat-toan-va-toi-uu.html`.
- **Không đổi:** server, model, ngưỡng đang chạy, tiêu chí, gate.

## Dữ liệu và chia tập
757 clip ký hiệu, 11 người, 16 từ + UNKNOWN; giấu từng người (11 fold) đúng như vòng 6. Mọi phương pháp học trên cùng mẫu,
cùng augment, cùng nhãn (tensor vòng 6). Không chọn siêu tham số theo kết quả chấm; giá trị cố định dưới đây.

## Đầu vào
- **RAW** 30 × 126: toạ độ MediaPipe hai tay đã lật gương, không chuẩn hoá theo cơ thể.
- **A5** 30 × 197, **A6** 30 × 317: đặc trưng của dự án.

## Bộ phân loại
| Mã | Cấu hình |
|---|---|
| DTW-1NN | mẫu = clip train không augment; 15 mốc, dải Sakoe–Chiba 3, khoảng cách Euclid; điểm lớp = −khoảng cách nhỏ nhất |
| Softmax | hồi quy logistic đa lớp trên vector duỗi, L2 |
| SVM | nhân RBF, C = 10, gamma = 1/(số chiều) sau chuẩn hoá z |
| RF | 300 cây |
| MLP | duỗi → 256 → 17, dropout 0,4, AdamW, 40 epoch |
| LSTM | 1 tầng, một chiều, 128, lấy trạng thái cuối, AdamW, 40 epoch |
| BiLSTM | mô hình của dự án (checkpoint vòng 6 cho A5, A6) |

Tổ hợp chạy: DTW, Softmax, SVM, RF, MLP trên RAW và A6; LSTM trên A6; BiLSTM trên RAW (train mới, cùng công thức vòng 6), A5, A6.

DTW, Softmax, SVM, RF, MLP: nhiệt độ softmax chọn trên 1/3 số người trong tập train (học trên 2/3 còn lại), rồi học lại trên toàn tập train. Trọng số lớp như vòng 6 khi thuật toán hỗ trợ.

## Phép đo
1. **Vùng ký rời:** phân loại đúng vùng ký đã duyệt của người bị giấu, lấy lớp cao nhất trong 17 lớp, không ngưỡng. Độ đúng /757 và macro-F1 16 từ.
2. **Luồng liên tục:** cùng bộ giải mã `RollingDecoder`, khung dọc cắt, 15 ảnh/s. Đúng khi chuỗi từ phát ra bằng đúng [từ thật].
   Kèm số từ phát sai và UNKNOWN thành từ /210. Ngưỡng từng lớp chọn trên 10 fold còn lại bằng thuật toán tìm của vòng 6,
   lưới thêm 0,1; 0,2; 0,3 cho MỌI phương pháp; ràng buộc UNKNOWN ≤ 3,5%, sai ≤ 5%. Không có cấu hình hợp lệ thì nhân đôi cả hai trần cho tới khi có, và báo hệ số.
3. Chênh lệch so với A6 + BiLSTM: bootstrap 10.000 lần theo người ký, khoảng 95%.

Mọi phương pháp đều được báo, kể cả khi bằng hoặc hơn A6.

## Giới hạn biết trước
Dữ liệu đã được xem khi phát triển A6 (có lợi cho A6). Chọn ngưỡng như vòng 6 còn phụ thuộc gián tiếp vào người được chấm, giống nhau ở mọi phương pháp. Một seed.

## Sửa trước khi chấm
27-12-2026: bước chọn nhiệt độ đổi từ 3 phần luân phiên thành 1 phần, để giảm thời gian chạy. Lúc sửa chưa có dự đoán hay điểm nào được tạo. Độ đúng vùng ký rời không phụ thuộc nhiệt độ.

## Rút gọn phạm vi (27-12-2026, trước khi có điểm nào)
Chủ dự án yêu cầu làm nhanh, trang dùng để giới thiệu với khách hàng. Chỉ chạy phép đo 1 (vùng ký rời), bằng `quick.py`:
DTW-1NN, Softmax, RF (100 cây), MLP trên RAW và A6 (mạng: 20 epoch, lô 128, không chọn nhiệt độ), và BiLSTM A5, A6 từ checkpoint vòng 6.
KHÔNG chạy: SVM, LSTM, BiLSTM trên RAW, và phép đo 2 (luồng liên tục). `score_all.py`, `deep.py`, `windows.py` để lại, chưa có kết quả.
