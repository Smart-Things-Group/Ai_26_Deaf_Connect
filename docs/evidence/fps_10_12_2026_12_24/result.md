# Kiểm định chéo lồng nhau ở 10 và 12 khung/giây — 24-12-2026

Trạng thái: EVIDENCE (phân tích lại offline trên dữ liệu đã có; không đổi server, model, ngưỡng hay gate).

Lý do: Jetson đo 23-12 xử lý 10,3–12,3 ảnh/s khi có người ký, thấp hơn tốc độ phát lại 15/30 khung/s của kiểm định chéo vòng 6.

Cách làm: `run_fps.py` phát lại 757 clip + 210 đoạn UNKNOWN qua checkpoint outer vòng 6 (A5, A6), hai cách đặt khung,
ở 10 và 12 khung/s; chấm bằng ngưỡng lồng nhau đã chọn sẵn (`paper_nested_2026_12_12/thresholds`) và `score.py`.
Kiểm tra trước: chấm lại bản ghi 15/30 cũ cho đúng A6 2836/3028, UNKNOWN 29/840 (khớp kết quả đã công bố).

| Nhánh | Đúng / lượt | 10 khung/s | 12 khung/s | Từ phát sai | UNKNOWN phát thành từ | Theo người ký |
|---|---|---|---|---|---|---|
| A6 (317 đặc trưng) | 2848/3028 = 94,06% | 1422/1514 | 1426/1514 | 82 | 30/840 (3,6%) | 78,5–99,2% |
| A5 (197 đặc trưng) | 2813/3028 = 92,90% | 1407/1514 | 1406/1514 | 71 | 54/840 (6,4%) | 76,5–100% |
| A6 ở 15/30 (đối chiếu) | 2836/3028 = 93,66% | | | 89 | 29/840 | |

Kết luận: ở tốc độ khớp Jetson, độ đúng và tỷ lệ phát nhầm của A6 tương đương 15/30 khung/s.
Giới hạn: vẫn là phát lại video đã quay, không phải ký trực tiếp; các lượt của cùng clip không độc lập.

Tệp: `result.json`, `records/` (22 tệp npz), `record.log`.
