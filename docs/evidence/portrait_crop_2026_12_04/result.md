# Kết quả phương án B (04-12-2026): ĐẠT

Tiêu chí chốt trước: [criteria.md](criteria.md). MediaPipe 0.10.18, model fold giữ người, 0,5 s không tay trước clip, 2 s sau.

| | Khung ngang 640x480 | Khung dọc cắt từ 1280x720 |
|---|---|---|
| Đúng /299, 15 ảnh/s | 184 | **204** |
| Đúng /299, 30 ảnh/s | 171 | **197** |
| Không ra từ (15 \| 30) | 105 \| 118 | 85 \| 92 |
| Nhận nhầm từ khác (15 \| 30) | 10 \| 10 | 10 \| 10 |
| UNKNOWN thành từ /210 (15 \| 30) | 7 \| 5 | 7 \| 7 (3,3%) |
| Ảnh thấy tay (299 video ký) | 98,13% | 98,27% |

Tiêu chí 1 (đúng nhiều hơn ở cả 15 và 30 ảnh/s): ĐẠT. Tiêu chí 2 (UNKNOWN <= 10/210 ở cả hai): ĐẠT.
71/854 lượt chấm khác khung ngang. Vẫn thấp hơn 279/299 của video cắt sẵn: phần còn thiếu do camera chạy liên tục (bộ quét V11), chưa xử lý.
Mô phỏng: video đặt giữa khung 1280x720 rồi qua đúng `crop_portrait` của client; không phải người ký thật trước webcam.
Script: `extract_portrait.py` (trích), `score.py <thư mục> <ra.json> portrait` (chấm).
