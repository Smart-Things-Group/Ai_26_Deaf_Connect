# Bàn giao: model K12 V12 có khung xương thân trên (hướng 1, chủ dự án duyệt 05-12-2026)

Tài liệu này đủ để một AI khác tiếp tục mà không cần đọc lịch sử trò chuyện. Viết ngày 05-12-2026.
Chủ dự án nói tiếng Việt; trả lời, tài liệu và giao diện bằng tiếng Việt.

## 0. Việc cần làm, một câu

Thêm MediaPipe Pose (vai, khuỷu, cổ tay, mặt) vào đầu vào của model nhận diện 12 ký hiệu, tính toạ độ tay **theo cơ thể**
thay vì theo khung ảnh, train lại thành V12, đo theo đúng quy trình lồng nhau với tiêu chí ghi TRƯỚC khi đo, và chỉ đưa
vào server khi đạt. Không đạt thì V11 giữ nguyên.

## 1. Vì sao (giả thuyết, chưa chứng minh)

- Model V11 chỉ thấy **126 số/ảnh** = 2 bàn tay × 21 điểm × (x, y, z) của MediaPipe HandLandmarker, toạ độ **theo khung ảnh**.
  Không có vai, khuỷu, thân, mặt. Nhiều ký hiệu giống hình tay, khác **vị trí trên cơ thể**: Tôi (ngực) và Đau bụng (bụng),
  Gọi điện (gần tai), Đau mắt (gần mắt).
- Video cắt sẵn: model đúng 279/299 (~93%) vì 5 người train ngồi gần như cùng chỗ, nên vị trí trong ảnh trùng vị trí trên cơ thể.
  Camera liên tục, người mới (mô phỏng khung dọc, giữ người, 15 ảnh/s): 204/299. Lỗi chủ yếu là **bỏ lỡ** (85), ít **nhầm** (10).
  Bỏ lỡ nhiều nhất: K05 Gọi điện 16/25, K01 Tôi 13/25, K10 Đau bụng 12/25, K11 Ốm 11/25. Nhầm: K02→K04 7, K07↔K05 4, K01→K10 3.
- Khi ký thật trước webcam Jetson: "Cấp cứu" ra "Tôi", "Đau bụng" không ra. Mô phỏng ngồi gần camera làm Cấp cứu bị bỏ lỡ.
- Hai lần chỉnh bộ quét (không đổi model) đều KHÔNG ĐẠT trần 5%: phương án A (237|230 đúng nhưng UNKNOWN 17|18/210) và
  ngưỡng theo lớp (248|245 nhưng UNKNOWN 13|13/210). Nghĩa là còn dư địa, nhưng phải sửa ở đầu vào/model chứ không ở ngưỡng.

## 2. Ràng buộc của chủ dự án (không được tự đổi)

1. **Trần 5%:** động tác thường (UNKNOWN) bị nhận thành từ ≤ 10/210 ở CẢ 15 và 30 ảnh/s. Không hạ tiêu chí để cho đạt
   (AGENTS.md: "Never lower acceptance criteria merely to pass").
2. **Ghi tiêu chí trước khi đo** vào `docs/evidence/<tên>_<ngày>/criteria.md`, rồi mới chạy. Kết quả vào `result.md` cùng thư mục.
3. **Đánh giá lồng nhau theo người:** chọn (cấu hình, epoch, ngưỡng…) trên 4 người, chấm người thứ 5, cộng 5 lượt.
   Model dùng để chấm một người không được thấy người đó khi train (fold giữ người S01..S05).
4. Giữ đủ **12 ký hiệu** (không bỏ lớp nào). Đây là demo, không phải sản phẩm.
5. **App Android giữ nguyên.** Mọi việc trong `jetson/`. Server mặc định chỉ đổi sang V12 khi ĐẠT; V11 luôn còn để quay lại.
6. Không đạt: báo lại bằng số, hỏi chủ dự án (như hai lần trước: chọn "giữ V11, thêm ứng viên thử").
7. Giao diện web **không** được ghi "AI sửa", "AI phiên dịch", "AI can thiệp", "Có thể:"; chỗ sửa chỉ ở `logs/recognized.csv`.
8. Quy định tài liệu: đọc `DeafConnect/docs/project/README.md` và `DOCS_POLICY.md` trước khi sửa tài liệu dự án; ghi quyết định
   vào `DeafConnect/docs/project/decisions.md`. Harness: `DeafConnect/AGENTS.md` (gate đang chờ; không đổi tiêu chí/gate).

## 3. Máy và dữ liệu

- Làm trên **laptop Windows của chủ dự án** (`D:\Projects\deaf_connnect_viet_nam\main\DeafConnect`). Video gốc chỉ có ở đây:
  `AI_edge/dataset/VSL_2011_12g_5p` (7,3 GB, 1795 video, không nằm trong git) và `AI_edge/dataset/DeafContact_UNKNOWN_dataset`.
  Chỉ thư mục `jetson/` là git (https://github.com/Smart-Things-Group/Ai_26_Deaf_Connect.git, nhánh main).
- Laptop: Python 3.13 hệ thống có mediapipe **0.10.31**, numpy, torch (đã dùng để train V11). Jetson Orin Nano 8GB chạy
  mediapipe **0.10.18** (không có 0.10.31 cho ARM64; chủ dự án chấp nhận lệch 6/854 lượt chấm, xem decisions.md 02-12).
- Model nhận diện tay: `jetson/server/models/mediapipe/hand_landmarker_float16_v1.task`. Pose: cần tải
  `pose_landmarker_lite|full.task` của Google, ghi SHA256, đặt cạnh file trên, thêm vào `SHA256SUMS.txt`.

## 4. Pipeline hiện có (đọc trước khi sửa)

Train (trong `DeafConnect/AI_edge/vsl/`, chuỗi kế thừa v11 → v10 → v9b → … → k12_candidate):
- `k12_candidate.py`: đường dẫn (BASE, UNK, TASK), `CLASSES` (K01..K12, UNKNOWN), `extract_one()` trích landmark tay từ video
  (VIDEO mode, 2 tay, conf .5) vào `outputs/k12_candidate_2026_11_29/landmarks/<id>.npz` (t, p[n,2,21,3], s[n,2]);
  `sample()` lấy 30 mốc; `new_model()` = `AI_edge/model.py: VSLBiLSTM(input_size=126, hidden=128, layers=2, classes=13, dropout=.3)`;
  `fit()` AdamW lr 1e-3, class weight.
- `k12_v8_all_five.py: dense(id)` đọc landmark dày; `k12_v4.mirror`, `k12_v5.canonical`, `k12_v6.two_handed`: luật tay.
- `k12_v11_demo.py`: V11 = v9b + bản SIGN nới tối đa 0,15 s mỗi đầu (chỉ khi train), arm `loose`, seed 41,
  OUT = `outputs/k12_demo_v11_loose_2026_11_30` (checkpoints `loose__41__S0x.pt` là model fold giữ người; `source_manifest.csv`).
- `k12_demo_replay.py`: bộ quét cửa sổ (bước 0,15 s; cửa sổ .4/.6/.8/1.1/1.5/2.0 s; mean ≥ 0,7; stable 1, settle 5, release 3;
  luật ghép K12 không hiện K01/K10 ở đuôi). `export_k12_demo.py`: xuất ONNX + metadata + parity.

Server (`jetson/server/`, Python 3.12, `.venv`):
- `recognition/landmarks.py`: `features()` ảnh → 126 số; `HandTracker`; `FRAME_SHAPES` (480x640, 640x480, 640x360).
- `recognition/hand_policy.py`: `canonical()` (lật khi tay trái giơ, tay phải buông), `mirror()` (đổi 2 tay, x → 1-x),
  `two_handed()`; chấm 2 chiều cho ký hiệu 2 tay. Chạy ngoài ONNX.
- `recognition/rolling_decoder.py`: `to_training_view()` đổi toạ độ khung camera sang khung 9:16 như video train
  (hệ số = (rộng/cao)/(9/16); khung xoay dọc 360x640 → 1); `resample()`; `RollingDecoder` + `DecoderConfig`
  (`SCANNERS`: v11 mặc định, v11_hands80, v11_class: hai ứng viên thử KHÔNG ĐẠT).
- `recognition/classifier.py`: `MODELS` (ONNX + SHA256 khoá, metadata, parity), input cố định `(1, 30, 126)`.
- `recognition/rolling_recognizer.py`, `hub.py`, `language/` (ghép câu, Gemini), `api/http_api.py`, web ở `jetson/web/`.
- Client camera `jetson/yanshee_client/` (Python 3.8 trên Jetson): `FRAME=rotated` (webcam dựng dọc, xoay về 9:16, gửi 360x640).

Đo (tái dùng):
- `jetson/docs/evidence/portrait_crop_2026_12_04/extract_portrait.py`: phát video qua khung webcam mô phỏng + đúng hàm cắt
  của client + `HandTracker` thật → landmark; `score.py` chấm qua toàn bộ đường server.
- `jetson/docs/evidence/scanner_reselect_2026_12_04/record.py`: chạy video phát triển (mỗi tốc độ chấm 299 video ký + 210 video
  UNKNOWN) qua `RollingRecognizer` thật với model fold giữ người, 15 và 30 ảnh/s, 0,5 s không tay trước, 2 s sau.
  `select_scanner.py`, `class_threshold_2026_12_05/select_thresholds.py`: chọn lồng nhau theo người.
- Mốc so sánh (V11, khung dọc, mô phỏng, MediaPipe 0.10.18): **đúng 204 | 197 /299, nhầm 10 | 10, UNKNOWN thành từ 7 | 7 /210**.

## 5. Kế hoạch đề xuất (mỗi bước có điểm dừng)

**Bước 1: khả thi (không train).** Trích Pose cho toàn bộ video (cùng khung mô phỏng như `extract_portrait.py`).
Báo: tỉ lệ ảnh thấy đủ 2 vai; thấy khuỷu; thấy mũi/tai; theo từng người S01..S05 và theo khung (ngang, dọc cắt, xoay dọc);
thời gian Pose/ảnh trên laptop và trên Jetson (CPU). Dừng và hỏi chủ dự án nếu vai thấy < ~90% ảnh ký hoặc Jetson
tụt dưới ~12 ảnh/s khi chạy cả tay + pose.

**Bước 2: thiết kế đặc trưng (ghi vào criteria.md trước khi train).** Gợi ý, không bắt buộc:
- Gốc = giữa hai vai; đơn vị = bề rộng vai (ổn định khi ngồi gần/xa, lệch trái/phải). Tay 2×21×3 tính lại theo gốc đó.
- Thêm điểm Pose thân trên: mũi, 2 mắt, 2 tai, 2 vai, 2 khuỷu, 2 cổ tay (≈ 11 điểm × 3), cũng theo gốc vai.
- Mất vai ở một ảnh: nội suy từ ảnh gần (vai ít chuyển động) hoặc đánh dấu; quy tắc ghi trước.
- **Luật tay phải sửa cùng:** `mirror()` phải đổi cả điểm Pose trái/phải; `canonical()`, `two_handed()` dùng ngưỡng y theo
  khung ảnh (`REST_Y = .80`) → phải đổi sang hệ toạ độ mới hoặc giữ tính trên toạ độ ảnh gốc, ghi rõ.
- `to_training_view()` hiện chỉ đổi toạ độ tay; nếu đặc trưng tính theo vai thì phép đổi khung gần như không còn cần,
  nhưng Pose cũng phải qua cùng phép đổi nếu vẫn dùng toạ độ ảnh.

**Bước 3: train V12.** Giữ đúng công thức V11 (dữ liệu, bản nới 0,15 s, seed, class weight, 5 fold giữ người + FINAL),
chỉ đổi đầu vào. Một biến số mỗi lần: so V11 và V12 cùng điều kiện.

**Bước 4: đo.** Tiêu chí chốt trước, ví dụ (chủ dự án duyệt): trên kết quả lồng nhau, mô phỏng khung dọc/xoay dọc,
15 và 30 ảnh/s: (1) đúng > V11 (204 | 197); (2) UNKNOWN thành từ ≤ 10/210; (3) nhầm sang từ khác ≤ 15; (4) đề xuất thêm:
mô phỏng người ngồi gần/xa (thu phóng 0,8× và 1,2×) và lệch trái/phải, V12 không kém V11 ở mọi biến thể (đây là mục đích chính).
Cộng thêm kiểm tra ký thật trên Jetson bằng `python -m server.tools.sign_session run/score` (K01, K03, K05, K10 trước).

**Bước 5: đưa vào server** (chỉ khi ĐẠT hoặc chủ dự án chấp nhận làm ứng viên thử):
- `landmarks.py`: thêm PoseLandmarker (VIDEO mode, cùng timestamp), `features()` trả vector mới; kiểm tra tốc độ Jetson.
- `classifier.py`: `ModelSpec` mới `k12_v12` (input shape mới, SHA256, metadata, parity.npz); `check_labels.py`, `verify_models`.
- `hand_policy.py`, `rolling_decoder.py` (`resample`, `to_training_view`, `hand_present` cho cửa sổ) theo thiết kế bước 2.
- Cờ chọn model (`--model k12_v12`), `install_autostart.sh`/`start_demo.sh` có biến `MODEL=`, mặc định chỉ đổi khi ĐẠT.
- Test: `python -m unittest discover -s tests` trong `jetson/` (hiện 290 test đạt); thêm test cho đặc trưng mới và parity ONNX.
- README `jetson/README.md`, `decisions.md`, `luong_xu_ly.html` (tab báo cáo) nếu có số đo mới.

## 6. Cạm bẫy đã gặp

- Windows: in tiếng Việt cần `PYTHONIOENCODING=utf-8`; `python -I` bỏ qua biến này → ghi ra file.
- **Ghi file tiếng Việt luôn bằng UTF-8** (Python `open(..., "w", encoding="utf-8")`; PowerShell `Set-Content`/`Out-File -Encoding utf8`).
  PowerShell 5.1 mặc định ghi ANSI và biến chữ có dấu thành "?" vĩnh viễn (đã xảy ra với result.md bước 1). Đọc lại file sau khi ghi.
- Không đưa vào git: `frames/` landmark (hàng chục MB) và file `.task` tải về; chỉ ghi SHA256 và lệnh tạo lại.
- Viết script bằng heredoc: không dùng `EOF` nếu nội dung có chữ EOF (dùng `PYEOF`); `\n` trong chuỗi Python sinh từ shell dễ thành
  xuống dòng thật.
- Git autocrlf làm sai SHA256 file có kiểm tra → `.gitattributes` đặt `-text` cho model/fixture; thêm file model mới vào đó.
- Script `.sh` phải LF và có quyền chạy: `git update-index --chmod=+x`.
- Pickle chỉ mở file do chính script tạo trong scratchpad (ghi chú lý do trong code).
- Chỉ commit/push khi test đạt: `if python -m unittest discover -s tests; then git commit … && git push; fi`.
- MediaPipe trên Jetson là 0.10.18: số đo cuối phải ghi rõ phiên bản; laptop 0.10.31 cho kết quả hơi khác.

## 7. Trạng thái khác đang mở (không thuộc V12 nhưng cần biết)

- Chưa có trace của lần ký thật "Cấp cứu → Tôi" và "Đau bụng không ra": cần `sign_session run --signs K10,K01,K03,K05 --repeat 3`,
  `sign_session score`, `trace_report`, `tail logs/recognized.csv` từ Jetson.
- Đề xuất chưa làm (chờ chủ dự án): chặn Gemini sửa một ký hiệu thành K01 "Tôi" (thêm người vào câu); ghi cặp hay nhầm theo
  chiều quan sát được (`CONFUSIONS` trong `server/language/gemini.py` đang ghi K01/K10 hai chiều).
- Loa HDMI Jetson chưa có tiếng (chủ dự án xử lý sau).
- Lệnh vận hành Jetson: `jetson/README.md` mục "Cài một lần, bật máy là chạy"; log: `journalctl -u deafconnect-server -f`.

## 8. Tiến độ

**Vòng 2 (chủ dự án duyệt 06-12-2026):** vòng 1 trên khung cơ bản: A0 = V11 (204|196); A1 tay theo vai đúng 229–236 nhưng
cử động thường thành từ 15–21/210, nhầm 22–27; A2 đúng 199–201, cử động thường 13–15, nhầm 16–21 → **A2 KHÔNG ĐẠT, server giữ V11**.
Hướng duyệt "A1 làm nền + tối ưu chung": chọn CÙNG LÚC {A1, A2, A3, gộp A1+A2, A1+A3, A1+A2+A3} × {ngưỡng chung, ngưỡng từng lớp}
bằng đánh giá lồng nhau theo người (trần chặt 3,5% khi chọn); tiêu chí ĐẠT giữ nguyên. Thứ tự: hoàn tất biến thể vị trí và A3,
`result.md` vòng 1; làm rõ cửa sổ bị bỏ vì không có vai có nằm trong lúc ký không; ghi điểm cửa sổ (như `record.py`); ghi
`docs/evidence/v12_round2_<ngày>/criteria.md` TRƯỚC khi giải mã lại; giải mã, `result.md` vòng 2, DỪNG. Song song: chủ dự án quay
thêm UNKNOWN dễ gây nhầm và 1–2 người ký mới làm bộ kiểm tra độc lập.

**Sau addendum 05-12:** chủ dự án đã chấp nhận kiểm tra Pose bằng mắt, cho thêm A3 chỉ báo cáo và Full chỉ ghi lại. Đã đo Full/Lite trên đúng 120 ảnh: cả hai còn 2/60 frame nguồn lệch khuỷu; Lite p50/p95 12,71/14,87 ms, Full 17,16/22,77 ms. Hiện dừng để làm rõ cách resample Pose ngoài vai (198/299 đoạn SIGN dưới 30 frame), theo yêu cầu không tự quyết khi tiêu chí chưa rõ. Chưa tiền xử lý/train. Xem [báo cáo cập nhật](evidence/v12_pose_train_2026_12_05/result.md) và [addendum](evidence/v12_pose_train_2026_12_05/criteria_addendum_2026_12_05.md). Các đoạn dưới đây giữ lịch sử.

**Kiểm tra bằng mắt sau bàn giao:** đã viết lại báo cáo khả thi UTF-8; xem 60 frame nguồn ở hai khung. S01–S05 không thấy lệch rõ trong 50 frame mẫu, nhưng UNKNOWN có hai frame cùng U-A bị lệch khuỷu. Đã dừng trước tiền xử lý/train để báo theo mục 0.1; xem [kết quả và ảnh minh chứng](evidence/v12_pose_train_2026_12_05/result.md). `criteria.md` giữ nguyên hash; A0/A1/A2 chưa chạy.

**Bước 1 (05-12-2026), khả thi:** trích 427/427 video (299 SIGN + 128 UNKNOWN; mỗi tốc độ chấm 210 lượt UNKNOWN vì một video
UNKNOWN nằm ở nhiều fold). Vai thấy 100% frame SIGN ở 5 người × 3 khung; khuỷu 96,9–100%; mũi, tai 100%. Laptop tay + Pose Lite
p50 29,9 ms (~32 lượt/s). Jetson NOT_RUN (SSH không phản hồi). Bằng chứng: [pose_feasibility](evidence/pose_feasibility_2026_12_05/).
**`result.md` ở đó bị mất dấu tiếng Việt (ký tự đã thành "?" thật, không khôi phục được): viết lại từ `report.json`, `benchmark.json`.**

**Chủ dự án duyệt (05-12-2026): đủ điều kiện train.** Tiền xử lý, ba nhánh A0/A1/A2, cách chấm và tiêu chí ĐẠT đã chốt trước trong
[v12_pose_train_2026_12_05/criteria.md](evidence/v12_pose_train_2026_12_05/criteria.md). Làm theo thứ tự: kiểm tra Pose bằng mắt
(mục 0.1) → tiền xử lý → train A0, kiểm tra A0 khớp V11 → train A1, A2 → chấm → `result.md` → dừng báo cáo.
Song song: đo tốc độ Jetson khi chủ dự án bật máy và gửi IP. Không bước nào ở trên được đổi tiêu chí.
