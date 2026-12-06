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
