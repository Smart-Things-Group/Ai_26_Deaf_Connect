# Model Demo 5 từ, lần 2 (k5_demo, K12 ẩn): kết quả 2026-12-24

Trạng thái: **EVIDENCE**. Tiêu chí: [`criteria.md`](criteria.md), khóa trước khi train (`criteria_lock.json`, sha256 ecacad41…). Số liệu: `result.json`, `score.log`.
Lần 1 KHÔNG ĐẠT: [`../demo5_2026_12_23/result.md`](../demo5_2026_12_23/result.md).

## Kết luận
**ĐẠT** cả 5 tiêu chí ở cả 4 điều kiện. Đánh giá lồng nhau, giấu từng người S01–S11; chạy đường server thật (`RollingRecognizer`).
Giới hạn: lần 2 được thiết kế sau khi xem kết quả lần 1 trên cùng dữ liệu; chưa ký thật bằng webcam laptop; không có tập kiểm tra độc lập.

| Tiêu chí (mỗi điều kiện) | dọc cắt 15 | dọc cắt 30 | xoay 15 | xoay 30 |
|---|---|---|---|---|
| 1. 5 từ đúng ≥ 176/185 | 178 | 179 | 176 | 179 |
| 2. Mỗi từ ≥ 80% (thấp nhất) | Đau bụng 20/25 | Đau bụng 20/25 | Đau bụng 20/25 | Đau bụng 20/25 |
| 3. Cử động thường thành từ ≤ 10/210 | 2 | 2 | 3 | 3 |
| 4. Ngoài phạm vi ra từ Demo ≤ 28/572 | 4 | 5 | 3 | 4 |
| 5. Nhầm giữa 5 từ ≤ 9 | 0 | 0 | 0 | 0 |

Từng từ (dọc cắt 15 ảnh/s): Tôi 49/50, Cấp cứu 25/25, Bác sĩ 25/25, Đau bụng 20/25, Tiêu chảy 59/60.

## So với lần 1
- Ngoài phạm vi ra từ Demo: 34–35 → 3–5 mỗi điều kiện. Khó thở → Đau bụng: 26–33 → 2–3. Còn lại: Khó thở → Tôi 0–2, Giúp đỡ/Nguy hiểm → Đau bụng 1.
- 5 từ đúng: 174–177 → 176–179.
- **Đau bụng vừa đúng mốc 80% (20/25)** và là từ yếu nhất: cả 5 clip lỡ là của người S01 (S01 không ra Đau bụng clip nào, ở cả 4 điều kiện; không hiện ra từ khác). Khi giấu S01, ngưỡng Đau bụng chọn trên 10 người còn lại là 0,97, tức gần như tắt từ này. Với người ký giống S01, Đau bụng có thể không nhận được.

## Ngưỡng cho server (chọn trên cả 11 người)
Tôi 0,5 · Cấp cứu 0,6 · Bác sĩ 0,7 · Đau bụng 0,4 · Tiêu chảy 0,5 · Khó thở (ẩn) 0,7.

## Kiểm tra cài đặt
- Đổi nhãn: đúng trên 11 fold + FINAL (`train.py check`).
- 11 fold: train accuracy 1,0, chặn 97% đạt.
- Bộ giải mã nhanh = `RollingDecoder` thật: 553/553 (ngưỡng 0,7), 774/774 (ngưỡng chọn).
- Server: `hidden_labels` trong metadata; `RollingRecognizer` không hiện lớp ẩn và coi đoạn đó như ký hiệu ngoài phạm vi (`tests/test_rolling.py`).

## FINAL, ONNX, server (24-12)
- FINAL (cả 11 người): train accuracy 1,0. ONNX `k5_demo.onnx` = model gốc: sai số xác suất lớn nhất 3,3e-7 (cửa sổ thật, 288), 2,4e-11 (3.000 mẫu tensor), nhãn trùng 100% (`export_d5.json`).
- Đưa vào `jetson/server/models/k5_demo/`, `SHA256SUMS.txt` và `MODELS` (`classifier.py`); chỉ chạy khi `--edition demo`. Full (A6, 8443/8090) không đổi.

## Chạy thử exe (24-12, laptop phát triển, không phải máy sạch)
`DeafConnectDemo.exe` (251 MB, `jetson/dist/demo/manifest.json`) mở trong ~10 s, preflight PASS, giọng đọc và nghe offline sẵn sàng; `/patient/`, `/doctor/`, `consult.js`, `patient.js` trả 404; avatar ký "Tôi bị đau bụng", từ chối "Tôi bị ho".

Phát lại clip quay sẵn qua API frame của exe (`replay_exe.py`, ảnh 360x640, 15 ảnh/s thời gian thực, 1 s đứng yên trước, 3 s sau). **Đây là clip đã dùng để train FINAL**, cách đưa ảnh khác bộ chấm ở trên, và hai server chạy cùng lúc trên một máy; chỉ là kiểm tra khói, không phải số đo độ chính xác. Đối chứng là A6 (`--model k16_a6`) với cùng clip:

| 25 clip (T03/T02) | Demo k5_demo | Full A6 |
|---|---|---|
| Tôi | 3/5 (2 ra Đau bụng) | 2/5 (1 ra Đau bụng, 2 không ra) |
| Cấp cứu | 5/5 (1 clip hiện 2 lần) | 5/5 |
| Bác sĩ | 3/5 (2 không ra) | 4/5 (1 ra Gọi điện) |
| Đau bụng | 5/5 | 2/5 |
| Tiêu chảy | 5/5 | 5/5 |

Thêm 4 clip Bác sĩ T01/T02: Demo 1/4 (1 ra Đau bụng), A6 3/4. Khó thở và Ho: Demo không hiện từ nào (đúng).
Nhận xét: theo cách đưa ảnh này cả hai model đều thấp hơn bộ chấm; Bác sĩ và Tôi của bản Demo yếu hơn bảng ĐẠT gợi ý. Cần ký thật bằng webcam laptop trước khi đưa cho người khác.
