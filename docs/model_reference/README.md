# Gói bàn giao model VSL G01/G02/UNKNOWN cho Server_Yanshe

**Trạng thái:** EVIDENCE / bản sao để tích hợp server. **Nguồn:** sao chép từ `DeafConnect` ngày 27-11-2026 (bản gốc không đổi, đường dẫn gốc trong `SOURCES.json`, hash trong `SHA256SUMS.txt`).
**Giới hạn:** cả hai model đều là bản **thử nghiệm**, chưa được nghiệm thu phát hành. Model chỉ nhận 2 câu pilot G01, G02 và UNKNOWN, chưa nhận gloss thành phần. Chất lượng ký liên tục trên camera thật và độ trễ thật chưa được chứng minh.

## Thư mục

| Mục | Nội dung |
|---|---|
| `1_models/mobile_g01_g02_unknown/` | **Bản mobile.** ONNX `f4aeeb…` (giống `candidate.onnx`), dùng cho luồng S02 trong `ProductActivity` (asset prefix `vsl`). |
| `1_models/sign_candidate/` | **Candidate SIGN.** ONNX `740ef7…`, ghép trung bình xác suất của 3 fold SIGN đã khóa. Dùng cho ký tự động S02 chính (`AutoSignActivity`, prefix `sign_candidate`). Kèm `packaging_report.json` và script đóng gói. |
| `2_labels/labels.json` | Thứ tự đầu ra: **0 = G01, 1 = G02, 2 = UNKNOWN** (giống nhau ở cả hai model), tên input/output và luật quyết định. |
| `3_preprocessing/` | Landmark → tensor. Python: `pilot_g01_g02.py` (`extract_video`), `g01_g02_sign_sampler.py` (lấy mẫu vùng SIGN), `model.py` (kiến trúc VSLBiLSTM). Android: `VslTrialEngine.java` (hàm `features`, chạy ONNX), `SignRegionResampler.java`. |
| `4_landmark_config/` | `hand_landmarker_float16_v1.task`, `landmark_config.json` (phiên bản, tùy chọn, xoay/lật, tay trái/phải) và `VslCameraCapture.java`. |
| `5_parity_fixtures/` | Tensor đầu vào kèm đầu ra mong đợi, dùng để kiểm tra server. `sign_folds/` có 3 ONNX fold riêng và 9 mẫu. |
| `6_continuous/` | Ký liên tục: Android Java (tìm vùng ký, chấp nhận, chống trùng, ghép câu), Python replay, cùng handoff mới nhất. |

## Hợp đồng model

- Input `input`: float32 `[1, 30, 126]`. Output `logits`: `[1, 3]`.
- Mỗi frame có 126 số: `[tay trái 21 điểm × (x,y,z), tay phải 21 điểm × (x,y,z)]`. Đây là tọa độ chuẩn hóa thô của MediaPipe, không chuẩn hóa thêm theo cổ tay hay tỉ lệ.
- Tay trái/phải lấy theo `handedness.categoryName` của MediaPipe trên ảnh **không lật**. Nếu hai tay cùng nhãn, giữ tay có score cao hơn. Thiếu tay nào thì 63 số của tay đó bằng 0.
- **Mobile:** output là logits thô. Lấy softmax; nếu `max(P[G01], P[G02]) < 0.34` thì UNKNOWN, ngược lại lấy argmax.
- **SIGN candidate:** output là log của xác suất trung bình 3 fold, nên `exp(output)` chính là xác suất. Quyết định bằng argmax (ngưỡng 0.0).

## Lấy 30 mẫu: hai model khác nhau

- **Mobile, lúc train:** 30 frame chia đều trên **toàn clip** (`np.linspace(0, frame_count-1, 30)`). Trên Android, luồng cũ lấy 30 mẫu camera gần nhất. Đây là điểm lệch đã biết: cửa sổ trên Android dài khoảng 4,7–5,4 s.
- **SIGN candidate:** 30 mốc thời gian chia đều trong **vùng SIGN** (từ đầu đến cuối cử chỉ).
  - Nếu vùng có ≥ 30 mẫu: chọn 30 mẫu nguồn khác nhau, gần mốc nhất.
  - Nếu ít hơn 30 mẫu: nội suy từng tay. Hai mẫu liền kề đều thấy tay thì nối được khoảng trống ≤ 250 ms. Khoảng có mẫu mất tay xen giữa chỉ nối ≤ 150 ms. Khoảng dài hơn để 0.
  - Code: `SignRegionResampler.java`. Bản Python dùng khi train là `interpolate_short_sequence` (ngưỡng truyền qua `max_gap_ms`).

## MediaPipe

- Python `mediapipe 0.10.31`, Android `tasks-vision 0.10.32`, chế độ VIDEO.
- Tùy chọn: `num_hands=2`, ba ngưỡng confidence đều bằng 0.5.
- Video train: OpenCV tự xoay theo metadata, **không lật gương**. Android: xoay ảnh JPEG cho thẳng, camera trước giữ **không lật**.
- Đối chiếu 21-11-2026 trên cùng 358 ảnh: phát hiện tay 100% / 99,72%, RMSE landmark 0,000639, nhãn ONNX trùng 135/135.

## Đã kiểm tra trong thư mục này (27-11-2026)

Chạy bằng onnxruntime CPU trên các file trong gói:

| Mẫu | Kết quả |
|---|---|
| `mobile_vsl_parity_vectors.json` (3 mẫu) với model mobile | sai số logit tối đa 0 |
| `sign_candidate_vectors.json` (3 mẫu) với SIGN candidate, so `exp(output)` | sai số xác suất tối đa 6e-8 |
| `sign_folds/vectors.json` (9 mẫu) với 3 ONNX fold | sai số logit tối đa 0 |

Hash model trong fixture mobile trùng hash ONNX mobile. Các kiểm tra này chỉ chứng minh server tái tạo đúng đầu ra model trên tensor cho trước. Chưa chứng minh độ chính xác, cũng chưa chứng minh tiền xử lý camera → tensor khớp hoàn toàn.

## Ký liên tục (`6_continuous/`)

- `VslOnlineSignSegmenter`: tìm vùng chuyển động/nghỉ theo thời gian.
- `AutoSignActivity`: nối camera → vùng → resample → model.
- `VslStreamingStabilizer`, `VslSequenceController`, `VslPendingCompletionScheduler`, `VslClassDecision`: chấp nhận kết quả và chống trùng.
- `VslPhraseComposer`, `VslSentenceTranslator`, `VslTranslationRevisionGate`: ghép câu.
- `VslBoundarySegmenter`, `VslInferenceRequestScheduler`: luồng cửa sổ trượt cũ.

Python: `replay_relaxed_sign.py` phát lại log camera; `experimental_motion_segmenter.py` là bản thử phân đoạn offline. Tất cả đều là **thử nghiệm**: phát hiện thừa/trùng và độ trễ p95 tới lúc kết thúc ký chưa được xác nhận (xem `relaxed_sign_handoff.md`).

Lưu ý: các file `.py` vẫn import module theo vị trí trong repo DeafConnect (`AI_edge...`, `pilot_g01_g02`...), nên muốn chạy được phải đặt lại đúng cấu trúc đó hoặc sửa import. Các file `.java` chỉ để tham chiếu, gói này không biên dịch chúng.
