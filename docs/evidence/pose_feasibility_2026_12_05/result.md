# Kết quả khả thi Pose V12 — bước 1

**EVIDENCE — 05-12-2026.** Nguồn: mục 5 của handoff_v12_pose.md; phụ trách Codex/chủ dự án. Báo cáo được viết lại bằng UTF-8 từ report.json và benchmark.json.

Đã trích 427/427 video nguồn: 299 video ký và 128 UNKNOWN; 37.613 frame nguồn, ba khung hình, 112.839 lượt Pose Lite CPU, MediaPipe 0.10.31. Kiểm tra artifact: 0 lỗi shape, giá trị hữu hạn và thứ tự timestamp.

Điểm thấy khi visibility và presence ≥0,5, x/y nằm trong ảnh. Tỷ lệ tracker này chưa chứng minh landmark bám đúng bằng mắt. SIGN dùng mốc đã duyệt; UNKNOWN dùng toàn clip.

| Người | Khung | Frame | Hai vai % | Hai khuỷu % | Mũi % | Hai tai % |
|---|---|---:|---:|---:|---:|---:|
| S01 | landscape | 1844 | 100.00 | 100.00 | 100.00 | 100.00 |
| S01 | portrait_crop | 1844 | 100.00 | 100.00 | 100.00 | 100.00 |
| S01 | rotated | 1844 | 100.00 | 100.00 | 100.00 | 100.00 |
| S02 | landscape | 1662 | 100.00 | 100.00 | 100.00 | 100.00 |
| S02 | portrait_crop | 1662 | 100.00 | 100.00 | 100.00 | 100.00 |
| S02 | rotated | 1662 | 100.00 | 96.87 | 100.00 | 100.00 |
| S03 | landscape | 1659 | 100.00 | 100.00 | 100.00 | 100.00 |
| S03 | portrait_crop | 1659 | 100.00 | 100.00 | 100.00 | 100.00 |
| S03 | rotated | 1659 | 100.00 | 100.00 | 100.00 | 100.00 |
| S04 | landscape | 1105 | 100.00 | 100.00 | 100.00 | 100.00 |
| S04 | portrait_crop | 1105 | 100.00 | 100.00 | 100.00 | 100.00 |
| S04 | rotated | 1105 | 100.00 | 100.00 | 100.00 | 100.00 |
| S05 | landscape | 1591 | 100.00 | 97.55 | 100.00 | 100.00 |
| S05 | portrait_crop | 1591 | 100.00 | 100.00 | 100.00 | 100.00 |
| S05 | rotated | 1591 | 100.00 | 100.00 | 100.00 | 100.00 |
| UNKNOWN | landscape | 15471 | 95.95 | 94.98 | 95.75 | 95.76 |
| UNKNOWN | portrait_crop | 15471 | 96.02 | 95.17 | 95.81 | 95.83 |
| UNKNOWN | rotated | 15471 | 95.60 | 95.23 | 95.13 | 95.42 |

Hai vai đạt mốc khả thi 90% trên 7.861 frame SIGN × ba khung; chưa kết luận chất lượng model.

| Laptop CPU: 300 lượt, 30 warmup | p50 ms | p95 ms |
|---|---:|---:|
| hands | 17.04 | 21.41 |
| pose | 10.87 | 13.04 |
| combined | 29.87 | 36.96 |

Tay + Pose trung bình 30.93 ms; 32.33 lượt/s. Chạy tuần tự frame video S01_K01_T01 lặp, chưa gồm camera, mạng, ONNX, UI. Thời gian trích song song trong report.json không phải FPS thiết bị.

**Jetson: NOT_RUN.** Kết nối SSH tới hai địa chỉ trong tài liệu hết thời gian chờ; chưa kiểm tra mốc 12 FPS hoặc MediaPipe 0.10.18.

Lệnh đã chạy: `python extract_pose.py`, `python benchmark.py` từ thư mục bằng chứng (hoặc dùng đường dẫn đầy đủ từ root). Cached resume của extract_pose.py exit 0; shell lượt redirect ban đầu trả 1, xem execution.json. Benchmark có đủ 300 mẫu trong benchmark.json; không gán exit 0 cho shell lượt đó.

Pose Lite SHA256: `59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a`. Nguồn tải: https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task

Phạm vi báo cáo này chỉ là bước 1; tiến trình train mới theo tiêu chí riêng tại ../v12_pose_train_2026_12_05/criteria.md.
