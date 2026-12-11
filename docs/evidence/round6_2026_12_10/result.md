# Vòng 6 (16 từ): kết quả 11-12-2026. A6 ĐẠT, A5 học lại KHÔNG ĐẠT → chọn A6 (đánh giá offline, lồng nhau theo người)

- **Trạng thái:** EVIDENCE.
- **Tiêu chí:** `criteria.md`, khoá 10-12-2026 trước khi tạo tensor/train/chấm (hash trong `criteria_lock.json`).
- **Số liệu:** `result.json`.
- **Code:** `prepare_data.py`, `features_a6.py` (+ `test_features_a6.py`), `build_tensors.py`, `train.py`, `record.py`, `score.py`.
- **Dữ liệu lớn** (không đưa lên git): `AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10/`.
- **Checkpoint:** `checkpoints/` (22 model fold), `records/`.
- **Bản cuối (FINAL, 11-12, chủ dự án duyệt):** A6 train trên cả 11 người + 3 nhóm UNKNOWN (11.032 mẫu). Độ đúng trên dữ liệu train 100%, qua mốc 97%. Checkpoint `checkpoints/A6__41__FINAL.pt`.
- **ONNX:** `export/k16_a6.onnx` (sha256 `28e3e1fe…2cf2db`), opset 17, vào `[batch, 30, 317]`, ra 17 lớp. Kèm `export/candidate_metadata.json` (trạng thái CANDIDATE_NOT_DEPLOYED, ngưỡng chọn trên 11 người) và `export/parity.npz`. Code: `export_a6.py`. Chưa chép vào `server/models`.
- **ONNX so với model gốc: ĐẠT.** 375 cửa sổ từ 15 video thật (từ cũ, người mới, 5 từ mới, UNKNOWN; 31 cửa sổ tay trái được lật), chạy từng cửa sổ như server: sai lệch xác suất lớn nhất 4,5e-7, nhãn trùng 100%. 3.000 mẫu tensor: sai lệch lớn nhất 3,6e-7, nhãn trùng 100%. Mốc: < 1e-5 và trùng 100%.
- **Server (11-12, chủ dự án duyệt):** chép vào `jetson/server/models/k16_a6/`, chạy bằng `--model k16_a6`; A5 vẫn mặc định. Đặc trưng server (`server/recognition/pose_a6.py`) trùng từng số với `features_a6.py` (375/375 đoạn video thật). Câu mẫu thêm 5 từ (Mệt mỏi → "thấy mệt").
- **Ngưỡng trên server (11-12, chủ dự án):** K04 0,8, 15 từ còn lại 0,7, thay ngưỡng chọn ở mục dưới. Chấm lại bằng `replay_owner_thresholds.py` (cùng bản ghi, 4 điều kiện): vẫn ĐẠT cả 7 tiêu chí. 259 clip cũ đúng 236–240; 201 clip người mới 186–192; 5 từ mới 270–280/297; cử động thường thành từ 4/210; số từ sai 14–23.
- **Chưa làm:** đo Jetson, ký thật, đổi mặc định. Chờ chủ dự án.

## Kiểm tra cài đặt
- Trích tay và Pose cho clip mới bằng code mới: chạy lại trên 2 clip cũ trùng từng bit với file cũ (cả khung train và khung chấm server).
- Code tạo tensor, chạy trên đúng dữ liệu A5: meta trùng ở 5/5 fold, tensor A5 trùng từng bit ở 5/5 fold.
- A6: 6/6 unit test. A6[:, :, :197] đúng bằng A5. Tay hoặc mốc mất ghi "xa" (3,0), không ghi 0.
- Không rò rỉ: assert trong `build_tensors.py`; người được chấm và nhóm UNKNOWN của họ không có trong train.
- 22/22 model qua chặn 97% (train 100%).
- Bộ ghi: script mới với model A5 fold S01 cũ ra đúng bản ghi vòng 5 (24 lượt, sai lệch xác suất 0).
- Giải mã nhanh = `RollingDecoder` thật: 1.106/1.106 lượt và 774/774 lượt với cấu hình chọn trên cả 11 người.
- Chấm lại A5: số UNKNOWN thành từ trùng `v12_round5/result.json`.

## Kết quả lồng nhau, cột: dọc cắt 15 | 30 ; xoay dọc 15 | 30
| Tiêu chí | A5 học lại | **A6** | Mốc |
|---|---|---|---|
| 1. Đúng 259 clip cũ > V11 | 237 \| 232 ; 236 \| 236 ✓ | **241 \| 241 ; 240 \| 243 ✓** | V11 181 \| 172 ; 186 \| 175 |
| 2. UNKNOWN → từ ≤ 10/210 | 10 \| **12** ; **13** \| **12** ✗ | **10 \| 9 ; 9 \| 10 ✓** | A5 5 \| 5 ; 6 \| 6 |
| 3. Nhầm cũ ≤ 15 / mới ≤ 25 | 7/12 \| 9/13 ; 7/10 \| 7/10 ✓ | 5/17 \| 3/19 ; 3/12 \| 2/11 ✓ | |
| 4. Biến thể ≥ V11 (16 ô) | ✓ | ✓ | |
| 5. Đúng 460 clip 11 từ cũ > A5 | 430 \| 423 ; 430 \| 430 ✓ | **435 \| 434 ; 435 \| 439 ✓** | A5 391 \| 395 ; 399 \| 398 |
| 6. Khó thở ≥ A5 (66 clip) | 60 \| 59 ; 61 \| 61 ✓ | 60 \| 58 ; 61 \| 61 ✓ | A5 51 \| 53 ; 56 \| 53 |
| 7. K13–K17 ≥ 80% (238/297), mỗi từ ≥ 60% | 261 \| 257 ; 265 \| 264 ✓ | **271 \| 270 ; 272 \| 276 ✓** | A5: 0 (không có từ này) |

**Nhánh 1 không ĐẠT** vì tiêu chí 2: video cử động thường bị nhận thành từ 12–13/210 ở 3 điều kiện. **A6 ĐẠT cả 7 tiêu chí ở cả 4 điều kiện**, nên được chọn theo mục 6 (chỉ xét nhánh ĐẠT).

Nếu nhánh 1 cũng ĐẠT, A6 sẽ không thắng theo mục 6: A6 hơn 72/3.028 lượt (cần ≥ 31) nhưng một cặp nhầm tăng 16 (cần ≤ 2).

## Đọc kết quả
- **Lợi ích chính nằm ở người mới.** Trên 201 clip từ cũ của S06–S09: A6 đúng 193–196, A5 hiện tại 148–158.
- **Trên 5 người cũ, A6 ngang A5 hiện tại**, không hơn: 241 | 241 ; 240 | 243 so với A5 243 | 241 ; 241 | 241.
- **Cử động thường bị nhận thành từ tăng:** A6 9–10/210, sát trần 10; A5 hiện tại 5–6.
- **5 từ mới:** A6 đúng 270–276/297 (91–93%). Theo từ, cộng 4 điều kiện: Tiêu chảy 239/240, Mệt mỏi 225/236, Sổ mũi 214/236, Nôn ói 211/240, Ho 200/236.
- **Lỗi "Ho/Nôn ói ra thành từ khác" của A5 hết:** A5 hiện tại ra Nôn ói → Chữ viết 218 lượt, Ho → Đau mắt 57 lượt.
- **Cặp nhầm lớn nhất của A6** (cộng 4 điều kiện):

  | Ký thật → model ra | Số lượt |
  |---|---|
  | Khó thở → Mệt mỏi | 23 |
  | Nôn ói → Ho | 16 |
  | Mệt mỏi → Khó thở | 11 |
  | Giúp đỡ → Nguy hiểm | 8 |
- **Theo từ, A6 so với nhánh 1 (cộng 4 điều kiện):**
  - Tôi 200/200 (nhánh 1: 187).
  - Nguy hiểm 98/104 (85).
  - Kiểm tra (K11) 69/96 (77), yếu nhất.
  - Đau bụng 84/100 (90).
- **Ngưỡng chọn trên cả 11 người (A6):** K01 0,5; K02 0,4; K03 0,7; K04 0,8; K05 0,6; K06 0,5; K07 0,7; K09 0,4; K10 0,7; K11 0,4; K12 0,5; K13 0,5; K14 0,4; K15 0,6; K16 0,4; K17 0,7.

## Giới hạn
- Đánh giá offline trên video quay sẵn, cùng 11 người, không có tập kiểm tra độc lập.
- 6 từ chỉ có 5 người (S01–S05).
- 128 video UNKNOWN cũ chỉ chấm ở fold S01–S05. Chưa có video cử động thường của người mới.
- Đã train FINAL và xuất ONNX (11-12). Chưa đo Jetson (A6 thêm ~120 số/cửa sổ), chưa ký thật.
- Server chạy được A6 nhưng A5 vẫn là bản chính thức (mặc định).
