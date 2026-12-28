# V12 Pose — kết quả kiểm tra trước train

## Cập nhật sau addendum: Pose Full đã chạy; chờ làm rõ lấy mẫu Pose

**EVIDENCE — 05-12-2026.** Chủ dự án đã chấp nhận hai lỗi UNKNOWN ở mục 0.1 và cho đi tiếp. Điểm dừng cũ ở phần lịch sử bên dưới không còn áp dụng. A2 vẫn là ứng viên duy nhất; A3 chỉ báo cáo; A0–A3 vẫn dùng Pose Lite.

Đã chạy `python jetson/docs/evidence/v12_pose_train_2026_12_05/compare_pose_full.py` bằng subprocess ghi log UTF-8 và mã thoát riêng (`pose_full_execution.json`). Script phát lại lịch sử VIDEO từ đầu clip tới đúng 60 frame nguồn × hai khung = 120 ảnh; đo cả Lite và Full tuần tự trên laptop, MediaPipe 0.10.31. Đo thời gian inference tại 120 ảnh đích, không tính tải model, đọc video hoặc tiền xử lý ảnh; không phải tốc độ Jetson.

| Model Pose | Ảnh đích đo | Khuỷu lệch: frame nguồn /60 | Ảnh lệch /120 | p50 ms | p95 ms |
|---|---:|---:|---:|---:|---:|
| Lite | 120 | 2 | 4 | 12,71 | 14,87 |
| Full | 120 | 2 | 4 | 17,16 | 22,77 |

Cả hai vẫn lệch khuỷu ở A_UNKNOWN_IMG_7578 (1,768 s) và A_UNKNOWN_IMG_7592 (1,702 s), cả hai khung. S01–S05 không thấy khuỷu lệch rõ trong 50 frame nguồn đã chọn. Đây là đánh giá trực quan của AI, chưa có tọa độ ground truth hay người chấm độc lập. Full chưa cải thiện số lỗi trong mẫu nhỏ này. Lite chạy lại khớp hoàn toàn cache trước: max absolute error = 0. Các ảnh `full_check_*.jpg` chỉ lưu cục bộ, không đưa git.

Số liệu, tọa độ, hash hai model và thời gian từng ảnh: `pose_full_measurement.json`. Script ghi nguồn tải và SHA256, không đổi model Pose dùng train.

### Chỗ cần làm rõ trước tiền xử lý

Kiểm kê timestamp landmark gốc: **198/299 đoạn SIGN có dưới 30 frame**, ít nhất 5 frame. Theo người: S01 33, S02 35, S03 34, S04 53, S05 43. Chi tiết `resampling_inventory.json`.

`criteria.md` mục 1 giữ luật lấy 30 mốc và nội suy tay của V11; mục 2.6 quy định nội suy vai. Chưa ghi rõ cách lấy mẫu **các điểm Pose ngoài vai** và visibility khi timestamp đích nằm giữa hai frame hoặc một đầu mút bị mất điểm. Hàm sampler V11 chỉ xử lý hai bàn tay, không có quy tắc Pose này. Chọn nearest-frame hay nội suy xy sẽ tạo tensor A2/A3 khác nhau trên nhiều đoạn và các bản augment clock. Vì yêu cầu hiện tại nói gặp tiêu chí chưa rõ thì dừng, chưa tự chọn một cách.

**Đề xuất chờ duyệt:** ở cùng 30 timestamp của tay, nội suy tuyến tính xy riêng từng điểm Pose nếu hai frame kẹp đều có visibility ≥0,5 và gap ≤150 ms; không ngoại suy, không nối qua gap dài, trường hợp còn lại giữ zero/mask không thấy. Vai vẫn theo ngoại lệ mục 2.6 đã chốt. Đây mới là đề xuất, chưa áp dụng và chưa sửa criteria/addendum.

| Bước/tiêu chí | Trạng thái hiện tại |
|---|---|
| Đối chứng Pose Full, kiểm tra ảnh và thời gian | ĐÃ CHẠY; số liệu ở trên |
| Kiểm kê đoạn dưới 30 frame | PASS: 299 đoạn, 198 dưới 30 |
| Tiền xử lý và test shape/mirror/tay thiếu | NOT_RUN — chờ quy tắc Pose |
| Train A0 + FINAL, đối chiếu V11 ±10/299 | NOT_RUN |
| Train A1/A2/A3 + FINAL | NOT_RUN |
| A2 tiêu chí 1: đúng cao hơn V11 | NOT_RUN |
| A2 tiêu chí 2: UNKNOWN ≤10/210 | NOT_RUN |
| A2 tiêu chí 3: nhầm ≤15 | NOT_RUN |
| A2 tiêu chí 4: không kém V11 ở biến thể vị trí | NOT_RUN |
| UNKNOWN U-A ra từ: A2 so V11 | NOT_RUN |
| Tốc độ Jetson, ký thật | NOT_RUN |

Chưa có tensor train, checkpoint hoặc kết quả chấm model mới. Không đổi criteria/addendum, V11 mặc định, Android hay giao diện web. Không commit/push. Đã thêm ignore cục bộ trong hai thư mục bằng chứng cho ảnh, landmark và model tải về. Lệnh kiểm kê được chạy qua Python trên manifest V11 và các NPZ landmark gốc; không chạy train.

## Lịch sử trước addendum (giữ để truy vết)

**EVIDENCE — 05-12-2026.** Nguồn: mục 8 của `handoff_v12_pose.md` và `criteria.md` trong thư mục này. Phụ trách: Codex/chủ dự án. Phạm vi: sửa báo cáo UTF-8 và kiểm tra Pose bằng mắt; chưa có kết quả model mới.

## Kết quả và điểm dừng

Đã viết lại `../pose_feasibility_2026_12_05/result.md` bằng UTF-8 từ `report.json` và `benchmark.json`. Sửa cả lỗi bảng Markdown: dấu phân cách trong tên nhóm cũ tạo thêm cột. Đọc lại nội dung sau ghi bằng UTF-8 và so khớp chuỗi nguồn.

Đã xem 60 frame nguồn, mỗi frame ở hai khung dọc cắt và xoay dọc: tổng 120 ảnh. Mỗi người S01–S05 có 10 frame gồm K01, K05, K09, K10; thêm 10 frame UNKNOWN. Danh sách ID, nhãn theo manifest, timestamp, chỉ số frame và hash tiêu chí nằm trong `visual_samples.json`. ID lịch sử S01_K07 của ba mẫu Gọi điện được giữ nguyên; nhãn thực là K05 trong manifest.

| Nhóm | Frame nguồn đã xem | Frame có vai/khuỷu lệch rõ khỏi người |
|---|---:|---:|
| S01 | 10 | 0 |
| S02 | 10 | 0 |
| S03 | 10 | 0 |
| S04 | 10 | 0 |
| S05 | 10 | 0 |
| UNKNOWN | 10 | 2 |

Hai frame UNKNOWN có điểm khuỷu trái (Pose 13, bên phải ảnh) nằm ngoài cánh tay:

- `A_UNKNOWN_IMG_7578`, **1,768 s**: điểm khuỷu ở nền cạnh cánh tay, trong cả hai khung.
- `A_UNKNOWN_IMG_7592`, **1,702 s**: điểm khuỷu ở nền phía ngoài cánh tay đang gập, trong cả hai khung.

Hai frame thuộc cùng người U-A. Có 4 frame U-A trong 10 frame UNKNOWN được chọn; không gọi đây là 2/10 frame của riêng U-A. Số 2/10 là trên nhóm UNKNOWN chung. Không nhân đôi lỗi vì mỗi frame có hai kiểu khung. Đây là đánh giá trực quan của AI, chưa có người duyệt độc lập hoặc ground truth tọa độ.

**DỪNG TRƯỚC TRAIN:** mục 0.1 quy định dừng khi vai/khuỷu lệch rõ hơn một frame của một người. Hai lỗi cùng U-A đã xuất hiện trong mẫu UNKNOWN. Cần chủ dự án xem bằng chứng trước khi tiếp tục; không tự loại UNKNOWN, thay Pose, đổi ngưỡng visibility hoặc coi confidence cao là điểm bám đúng. Tiêu chí nguyên văn dùng mẫu 10 frame/người S01–S05, còn UNKNOWN là 10 frame tổng; báo rõ khác biệt mẫu số này thay vì khẳng định đã đo đầy đủ 10 frame của U-A.

Ảnh: [bảng đầy đủ](pose_check.jpg), [UNKNOWN](pose_check_UNKNOWN.jpg), [hai trường hợp phóng to](pose_check_unknown_detail.jpg). Các bảng S01–S05 lưu riêng trong cùng thư mục để xem ở độ phân giải lớn.

## Thực thi

| Bước | Lệnh/đầu vào | Đầu ra | Trạng thái |
|---|---|---|---|
| Khôi phục báo cáo UTF-8 | `python jetson/docs/evidence/v12_pose_train_2026_12_05/prepare_visual_check.py` | Báo cáo khả thi và bảng hợp lệ | PASS |
| Tạo ảnh kiểm tra | Cùng lệnh; video gốc + landmark đã trích + manifest V11 | 60 frame nguồn, 120 ảnh; `pose_check.jpg`, 6 bảng riêng, `visual_samples.json` | PASS xuất ảnh |
| Kiểm tra bằng mắt | Xem 6 bảng và phóng to hai trường hợp UNKNOWN | S01–S05: 0/50 frame lệch rõ; UNKNOWN: 2/10 | STOP — cần xem hai lỗi U-A |
| Tiền xử lý train gốc | Chưa chạy | — | NOT_RUN |
| Train A0, đối chiếu V11 | Chưa chạy | — | NOT_RUN |
| Train A1/A2 | Chưa chạy | — | NOT_RUN |
| Chấm 15/30 FPS, các biến thể | Chưa chạy | — | NOT_RUN |
| Jetson tay + Pose + ONNX | Chưa có thiết bị kết nối trong lượt này | — | NOT_RUN |

Không đổi `criteria.md`, model V11, runtime, Android hoặc gate. Không tạo checkpoint hay tuyên bố A2 đạt. Điểm kiểm tra này chỉ đánh giá landmark trên ảnh mẫu; không thay thế đánh giá ký liên tục.


## Dọn dữ liệu trung gian 26-12-2026
Theo yêu cầu chủ dự án, đã xóa `tensors/`, `tensors_a4/`, `tensors_a5/` và `archive_bug_shoulder_clock_2026_12_06/` (~3 GB). Phép `check_a5` trong `round6_2026_12_10/build_tensors.py` (so tensor vòng 6 với `tensors_a5` từng bit) không chạy lại được nữa; tensor vòng 6 trong `AI_edge/dataset/VSL_2011_12g_5p/outputs/round6_2026_12_10/` vẫn giữ.
