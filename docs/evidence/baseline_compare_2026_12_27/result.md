# Đối chứng thuật toán đơn giản — 27-12-2026

- **Trạng thái:** EVIDENCE, phân tích offline. **Phụ trách:** chủ dự án. **Giao thức:** `protocol.md` (đã rút gọn phạm vi trước khi có điểm). **Mã:** `quick.py`, `fluency.py`, `word_order.py`.
- **Mục đích:** số liệu cho `thuat-toan-va-toi-uu.html`. Không đổi server, model, ngưỡng hay gate.

## Vùng ký rời, giấu từng người
RAW = toạ độ tay MediaPipe; A5/A6 = đặc trưng dự án. Cột cuối: BiLSTM A6 trừ phương pháp đó, điểm %, bootstrap 95% theo người.

| Phương pháp | Đúng | Tỷ lệ | Macro-F1 | Chênh lệch A6 |
|---|---|---|---|---|
| DTW + RAW | 683/757 | 90,22% | 0,910 | +4,4 … +12,3 |
| Softmax + RAW | 709/757 | 93,66% | 0,930 | +2,1 … +7,6 |
| MLP + RAW | 699/757 | 92,34% | 0,928 | +2,7 … +9,5 |
| RF + RAW | 702/757 | 92,73% | 0,920 | +2,7 … +9,5 |
| DTW + A6 | 736/757 | 97,23% | 0,967 | +0,4 … +1,7 |
| Softmax + A6 | 740/757 | 97,75% | 0,972 | -0,5 … +1,6 |
| MLP + A6 | 736/757 | 97,23% | 0,974 | +0,0 … +2,5 |
| RF + A6 | 727/757 | 96,04% | 0,965 | +0,1 … +5,3 |
| BiLSTM + A5 | 748/757 | 98,81% | 0,986 | -1,6 … +0,0 |
| BiLSTM + A6 | 744/757 | 98,28% | 0,980 | +0,0 … +0,0 |

- Đặc trưng tạo phần lớn cải thiện. Với cùng đặc trưng A6, khoảng tin cậy so với Softmax và MLP chứa hoặc chạm 0.
- A5 hơn A6 4 clip ở phép đo này. A6 được chọn ở vòng 6 theo phép đo luồng liên tục và UNKNOWN.

## Độ tự nhiên của câu (302 chuỗi, 2 mô hình ngôn ngữ; `fluency.json`)
Perplexity mỗi âm tiết, nối thô → hệ thống: 1.605 → 149 (NlpHUST/gpt2-vietnamese), 1.906 → 126 (imthanhlv/gpt2news); hơn ở 301/302 câu với cả hai.
Tổng log-xác suất cả câu: hệ thống hơn ở 150/302 và 206/302.

## Trật tự ký hiệu (`word_order.json`)
87/130 câu mẫu từ điển có trật tự khác câu tiếng Việt.

## Hình học không gian đặc trưng (`figures.json`)
Silhouette theo từ: RAW 0,135 → A6 0,332. Láng giềng gần nhất ở người ký khác cùng từ: 667 → 736/757. t-SNE chỉ để vẽ hình.

## Giới hạn
Dữ liệu đã dùng khi phát triển A6; một seed; vùng ký đã cắt sẵn. SVM, LSTM, BiLSTM trên RAW và luồng liên tục cho đối chứng: NOT_RUN. Độ tự nhiên chưa có người chấm.
