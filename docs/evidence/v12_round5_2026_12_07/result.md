# V12 vòng 5 (nhánh A5 "4 tham số ký hiệu"). Kết quả 07-12-2026: ĐẠT (đánh giá offline, lồng nhau theo người)

Tiêu chí: `criteria.md` (commit 9d0b383, chốt trước khi tạo tensor/train/đo). Số liệu: `result.json`,
`preprocessing_a5.json`, `training_results/`. Code: `features_a5` trong `../v12_pose_train_2026_12_05/pose_features.py`,
`build_tensors_a5.py`, `run_build.py`, `train_a5.py`, `../v12_round2_2026_12_06/record.py --arms A5`,
`choose_config.py` (V12_ARMS=A5, V12_RECORDS, V12_RESULT, V12_NO_REF).

## Kiểm tra cài đặt
- Unit test `features_a5`: dời/thu phóng tay không đổi hình dạng, gập, hướng; lật gương tay + Pose cho đúng dấu và đổi
  bên; khung thiếu tay = 0, mẫu ngay sau khi mất tay không có chuyển động. 6/6 test của file qua.
- Tensor A5 5 fold: A0 trùng V11 từng bit; sha256 tensor khớp `training_results/`.
- Không rò rỉ: nhóm train của mỗi fold không chứa người/nhóm được chấm (kiểm tra từ `tensors_a5/{fold}.json` và bản ghi).
- 5/5 model qua chặn 97% (train 100%).
- Bộ ghi: online = offline A5 mọi lớp 0,7, 2.036/2.036. Cấu hình chọn trên cả 5 người qua `_label` thật: 2.036/2.036.
- Ghi nhận: khoảng 0,3% khung có giá trị hình dạng > 5 (tay nghiêng, lòng bàn tay rất nhỏ); giữ nguyên theo đặc tả.

## Ngưỡng chọn (chỉ A5)
Gần như giống nhau ở 5 lượt. Cả 5 người: K01 0,5; K02 0,4; K03 0,7; K04 0,5; K05 0,5; K06 0,4; K07 0,7; K08 0,6;
K09 0,4; K10 0,5; K11 0,4; K12 0,7.

## Lồng nhau, khung cơ bản (15 | 30 ảnh/s)
| | 15 dọc cắt | 30 dọc cắt | 15 xoay | 30 xoay |
|---|---|---|---|---|
| Đúng /299: A5 (V11; V12-B vòng 3) | **273** (204; 253) | **272** (196; 251) | **273** (208; 255) | **272** (200; 257) |
| Nhầm từ khác (≤ 15) | 10 ✓ | 10 ✓ | 10 ✓ | 12 ✓ |
| UNKNOWN → từ /210 (≤ 10) | 5 ✓ | 5 ✓ | 6 ✓ | 6 ✓ |

## Biến thể vị trí, đúng /299 (A5 / V11), 15 | 30 ảnh/s
| | Dọc cắt | Xoay dọc |
|---|---|---|
| Thu nhỏ 80% | 263/181 \| 260/171 | 264/182 \| 262/172 |
| Phóng to 120% | 255/129 \| 251/130 | 253/129 \| 250/128 |
| Lệch trái | 206/22 \| 204/15 | 267/155 \| 261/143 |
| Lệch phải | 212/31 \| 212/25 | 269/188 \| 268/175 |
Mọi ô ≥ V11. Nhầm trên biến thể: phóng to 120% 33–40, lệch phải dọc cắt 52–54 (V11: 39–43 và 203–205).

## Tiêu chí: ĐẠT cả 4 ở cả 4 điều kiện.

## Theo ký hiệu (cộng 4 điều kiện): A5 / V12-B / V11
K01 74/77/40, K02 92/76/53, K03 100/100/98, K04 102/95/86, K05 94/78/34, K06 93/82/89, K07 100/97/82, K08 87/94/69,
K09 80/87/59, K10 98/96/53, K11 76/54/49, K12 94/80/96.
Nhầm (42): K01 Tôi → K10 Đau bụng 23; K06 → K08 7; K12 → K10 6; K02 Giúp đỡ → K04 Nguy hiểm 4 (V12-B: 20); khác 2.
UNKNOWN thành từ (22 từ): K04 13, K10 4, K06 3, khác 2.

## Giới hạn
- Vòng thứ 5 trên cùng 5 người; 82 video UNKNOWN (U-A, U-B) nằm trong nhiều fold (như các vòng trước).
- Đây là đánh giá offline trên video quay sẵn. Theo mục 6 criteria: CHƯA đổi server. Tiếp theo: train FINAL, đo tốc độ
  Jetson (A5 cần Pose), ký thật `sign_session` so với V11.

## Đưa vào server (07-12-2026): chủ dự án chọn A5 làm bản chính thức
Chủ dự án quyết định dùng A5 làm bản chính thức trước khi đo Jetson và ký thật (ghi trong `docs/project/decisions.md`).
Server: model `k12_a5` (mặc định), `server/recognition/pose_a5.py`, `HandPoseTracker` (Pose Lite chỉ chạy ở mẫu của
bộ quét, 10 lần/giây), bộ quét chấm theo cửa sổ, ngưỡng từng lớp đọc từ metadata đã khoá hash. V11: `--model k12_v11`.
- Xuất: `export_a5.py` -> `export_a5.json` (ONNX từ FINAL, metadata, parity 192 cửa sổ thật, 27 cửa sổ lật tay).
  Parity server (bản port + ONNX) so với code lúc train + PyTorch: sai số lớn nhất 8,0e-7 (ngưỡng 1e-5).
- Bản port đặc trưng (viết lại dạng mảng cho nhanh) trùng từng bit với `pose_features.py` (`tests/test_pose_a5.py`).
- Đường server trên video: `replay_server_a5.py` -> `replay_server_a5.json`. Chạy đúng RollingRecognizer + Pose chỉ ở
  mẫu, model fold (người được chấm không có trong train), cấu hình ALL: **2.036/2.036 lượt ra cùng chuỗi từ** với bản
  ghi lúc đánh giá; đúng 282|280 ; 284|279 /299, nhầm 7|9 ; 6|9, UNKNOWN thành từ 6|4 ; 6|7 /210 (trùng `all_in_sample`).
  Đây là cấu hình chọn trên cả 5 người chấm lại trên chính họ, không phải số lồng nhau.
- Tốc độ laptop (Windows, CPU, `python -m server.tools.bench_recognition`, 370 ảnh dọc cắt từ video, chỉ phần server):
  V11 45 ảnh/s; A5 31,6 ảnh/s (p50 21,8 ms, p95 62,9 ms). Trước khi viết lại dạng mảng, đặc trưng mất ~74 ms/cửa sổ.
- Jetson (07-12-2026, chủ dự án chạy tại máy `ailab`, Linux 5.10.192-tegra aarch64, MediaPipe 0.10.18):
  `verify_models` ĐẠT (24/24 SHA256, k12_a5 parity 6,85e-7, Pose Lite mở được).
  `bench_recognition` webcam 0, 270 ảnh đo: V11 13,3 ảnh/s (p50 87,6, p95 111,1 ms); **A5 11,1 ảnh/s (p50 87,3, p95
  170,8, max 216,9 ms): KHÔNG ĐẠT tiêu chí >= 12 ảnh/s** (criteria.md mục 0.2). Cả hai không ra từ nào trong lần đo.
  Đo lại cùng ngày (Jetson 6 nhân, `nvpmodel` 15W, chưa chạy `jetson_clocks`): không ai ký trước camera V11 19,7, A5 15,3
  ảnh/s; **có ký (ra K03 / K03, K04) V11 13,5, A5 10,6 ảnh/s (p95 181,8, max 341 ms)**. Lúc ký mới là lúc dùng thật,
  nên vẫn KHÔNG ĐẠT. Tay trong khung làm phần dò tay chậm gần gấp đôi (p50 48 -> 80-87 ms) ở cả hai model.
  Pose đã chỉ chạy ở mẫu của bộ quét (1/3 số ảnh ở 30 ảnh/s), tức đã thưa hơn phương án "Pose cách một ảnh" của mục 0.2.
  Trên laptop, phần tách thời gian (`parts`, 120 ảnh S01_K01_T01) cho thấy phần thêm của A5 gồm Pose ~16 ms/lần (1/3 số
  ảnh) và chấm cửa sổ 4,4 ms/lần thay vì 1,4 ms (3 cửa sổ mỗi mẫu). Cần đo `parts` trên Jetson trước khi chọn cách tăng tốc.
  Jetson chỉ có chế độ 15W và 7W (`/etc/nvpmodel.conf`), đang ở 15W: không tăng được bằng công suất.
- Tăng tốc (07-12-2026): Pose chạy trên một luồng riêng song song với phần dò tay của cùng ảnh (`HandPoseTracker.want_pose`,
  bộ quét báo trước ảnh sẽ lấy mẫu). Cùng ảnh, cùng mốc nên cùng kết quả: `tests/test_pose_a5.py` so từng số tay và Pose
  giữa chạy nối tiếp và song song trên 45 ảnh video thật. Laptop (300 ảnh S01_K01_T01): A5 31,6 -> 39,6 ảnh/s, thời gian chờ
  Pose ~0 ms (V11 46,1); ra cùng chuỗi từ với V11 (4 lần K01).
  Jetson sau khi đẩy 808c564 (cùng 300 ảnh cho cả hai model):
  - không ai ký: V11 20,7, A5 20,1 ảnh/s (chờ Pose 4,7 ms/lần; trước đó A5 15,3);
  - **có ký (ra K04 / K04, K10, K12): V11 11,8, A5 11,2 ảnh/s: cả hai KHÔNG ĐẠT >= 12.** `parts`: dò tay 80 ms/ảnh ở cả hai
    (chiếm ~90% thời gian), chờ Pose 0,1 ms/lần, chấm cửa sổ A5 7,0 ms/lần (V11 3,0), 346 lần / 300 ảnh.
  Phần riêng của A5 còn ~4,6 ms/ảnh (đặc trưng 197 số). Dù bỏ hết phần đó A5 cũng chỉ bằng V11, vẫn dưới 12: giới hạn là
  MediaPipe Hands trên CPU Jetson 15W khi có tay trong khung, chung cho mọi model. Không hạ tiêu chí.
  Ký thật `sign_session` so với V11: NOT_RUN.
- Triển khai: `server/models/mediapipe/pose_landmarker_lite.task` không có trong git. Chép từ laptop hoặc tải
  https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task
  rồi kiểm SHA256 (`server/models/SHA256SUMS.txt`, `python -m server.tools.verify_models`). Thiếu file thì preflight
  báo lỗi và server không chạy.
