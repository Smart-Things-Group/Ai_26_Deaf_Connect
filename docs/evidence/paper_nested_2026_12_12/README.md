# Chạy lại hiệu chỉnh lồng nhau cho bài báo

- **Trạng thái:** ACTIVE — nghiên cứu offline, chưa có kết quả tổng hợp thay thế vòng 6.
- **Nguồn:** `../round6_2026_12_10/`; [manifest chia dữ liệu](../../../../docs/project/evidence/vsl-paper/nested-split-proposal.json); yêu cầu tiếp tục của chủ dự án ngày 12-12-2026.
- **Phụ trách:** nhóm dự án; Codex triển khai phép kiểm tra và runner nghiên cứu.
- **Cập nhật:** 12-12-2026.
- **Mục đích:** loại phụ thuộc người outer-test khỏi các model tạo dữ liệu hiệu chỉnh ngưỡng, rồi báo cáo cả A5 và A6.
- **Giới hạn:** dữ liệu đã được xem trong quá trình phát triển; chạy lại không tạo ra tập kiểm tra mù. Không đổi server, model mặc định, tiêu chí lịch sử hoặc gate.

## Đường chạy

`run.py` tái sử dụng công thức huấn luyện, trích đặc trưng và giải mã vòng 6. Với mỗi cặp người bị giữ lại, tạo tensor chỉ từ nguồn train hợp lệ; A5 dùng 197 chiều đầu và A6 dùng đủ 317 chiều của cùng tensor. Huấn luyện seed 41, 40 epoch, giữ chặn độ đúng train 97%. Dùng chung model cho hai hướng outer/inner của cùng cặp: 55 cặp × 2 nhánh = 110 model vòng trong. Toàn bộ artifact mới ghi trong thư mục này.

Ngưỡng được tìm riêng cho từng outer fold bằng dự đoán của 10 inner fold đã loại người outer-test khỏi huấn luyện. Tập UNKNOWN của outer-test cũng bị loại khỏi dữ liệu train và hiệu chỉnh vòng trong. Giữ nguyên miền tìm kiếm, giới hạn lỗi và cách fallback 0,7 của bộ chấm vòng 6; báo rõ nếu không có cấu hình hợp lệ. Model outer dùng lại checkpoint vòng 6 đã đối chiếu tách người và hash.

`protocol_lock.json` khóa code, manifest, checkpoint outer và các đầu vào trước khi tạo tensor mới. Đây là khóa tái phân tích, không phải tiền đăng ký nghiên cứu độc lập. Nếu code hoặc đầu vào khóa thay đổi, runner dừng. Không sửa khóa để bỏ qua lỗi khi một job đang chạy.

## Kiểm tra trước chạy

### Tái sử dụng đặc trưng trong bước ghi xác suất

`cached_record.py` bổ sung bộ nhớ đệm đặc trưng cho nghiên cứu. Mỗi khóa gồm toàn bộ giá trị, kiểu dữ liệu và kích thước các đầu vào của hàm đặc trưng; thư mục cache gắn với hash giao thức gốc. Các cửa sổ, phép lấy mẫu Pose, model, xác suất và bộ giải mã vẫn đi qua code gốc. Cache chỉ lưu kết quả tính toán, không lưu nhãn dự đoán dùng chung giữa model. Huấn luyện vẫn dùng đường chạy gốc.

Trước khi sử dụng, `cache_validation.json` phải PASS và khớp hash code. Phép đối chiếu gồm một clip ký hiệu và một clip UNKNOWN, hai góc nhìn, hai tốc độ, hai model của cặp S01–S02; so sánh chính xác từng phần tử của mọi trường bản ghi, gồm xác suất và từ được hiện. Phạm vi này không thay thế kiểm chứng trên toàn bộ dữ liệu. `cache_addendum.json` khóa phần mở rộng riêng; không sửa `run.py` hoặc `protocol_lock.json` đã khóa.

`continue_cached.py` có thể chờ các worker cũ hoàn tất rồi tiếp tục với hai job song song, tái sử dụng checkpoint và bản ghi hoàn chỉnh. Theo dõi `execution_status.json` để biết runner thực sự đang hoạt động; không khởi chạy thêm batch trùng. Khi chuyển runner, giữ các worker cũ đang ghi dữ liệu, chỉ thay bộ điều phối sau khi đối chiếu đạt.

**Đã đối chiếu và chuyển bộ điều phối:** 4 trường hợp × 2 tốc độ, tổng 1.094 cửa sổ của hai clip và hai model, mọi trường bản ghi khớp chính xác. Tổng thời gian đường gốc 113,67 giây; dùng cache đã có 40,25 giây trên cùng các mẫu kiểm tra. Đây là thời gian bước ghi trên CPU đang chạy các job khác, không phải độ trễ thiết bị hoặc dự báo toàn bộ batch. Lần gặp đầu tiên vẫn phải tính đặc trưng. Bằng chứng: [kết quả đối chiếu](cache_validation.json), [khóa bổ sung](cache_addendum.json), [bàn giao tiến trình](cache_handover.json). Hai worker S01–S05 và S01–S06 được giữ nguyên để hoàn tất; bộ điều phối mới chờ chúng rồi tiếp tục các cặp chưa xong.

`preflight.json`: PASS 110 cách chia; mẫu đầu tiên S01 được chạy lại qua bộ ghi ở 15/30 ảnh mỗi giây, xác suất hai nhánh khớp bản cũ với sai lệch tối đa 0. Đây là đối chiếu đường ghi trên một mẫu, không phải kiểm chứng tất cả video hay chất lượng nhận diện.

## Lệnh từ thư mục gốc dự án

**Cập nhật xử lý lỗi ghi cache:** batch đã hoàn tất 12 model và 5 cặp trước khi dừng do Windows từ chối thay tệp cache đang được worker khác đọc (`WinError 5`). Runner hiện tại là `continue_cached_safe.py`, dùng `cache_io_fix.py` để bỏ qua lần ghi cache tùy chọn khi gặp lỗi quyền truy cập; dữ liệu đặc trưng đang tính trong bộ nhớ và bản cache hoàn chỉnh trước đó được giữ nguyên. Không bỏ qua lỗi ghi checkpoint hoặc kết quả đánh giá. [Kiểm tra lỗi I/O thực trên Windows](cache_io_validation.json) đã đạt: mô phỏng bằng tệp đang mở, kiểm tra dữ liệu cũ và dữ liệu bộ nhớ được giữ, rồi xác nhận ghi thành công sau khi đóng tệp. Code và bằng chứng đối chiếu số học trước đó không bị sửa. Đã khởi động lại hai job S01–S06 và S01–S08; trạng thái trực tiếp ở `execution_status.json`.

**Tiến trình nền đã được khởi chạy ngày 12-12.** Pilot và bộ điều phối ban đầu dùng `supervise.py`; sau đối chiếu cache, bộ điều phối hiện tại là `continue_cached.py supervise`. Nếu worker không hoàn tất hoặc batch lỗi, tiến trình ghi trạng thái dừng, không tự bỏ qua. Xem [trạng thái hiện tại](execution_status.json), `supervisor-cached.log`, `supervisor-cached-error.log` và `batch-cached.log` khi batch mới bắt đầu. Log cũ được giữ nguyên. Khi tiến trình này đang hoạt động, chỉ dùng lệnh `status`; không khởi chạy thêm `pair` hoặc `all` vào cùng thư mục.

```powershell
python -X utf8 jetson/docs/evidence/paper_nested_2026_12_12/run.py lock
python -X utf8 jetson/docs/evidence/paper_nested_2026_12_12/run.py preflight
python -X utf8 jetson/docs/evidence/paper_nested_2026_12_12/run.py pair S01 S02
python -X utf8 jetson/docs/evidence/paper_nested_2026_12_12/run.py all --workers 2
python -X utf8 jetson/docs/evidence/paper_nested_2026_12_12/run.py status
```

`all` tự gọi chấm khi hoàn thành 55 cặp. Kết quả cuối là `nested_result.json`. Checkpoint và báo cáo train có hash để tiếp tục sau gián đoạn; job không được coi hoàn tất chỉ vì đã xuất model, mà phải có đủ bản ghi hiệu chỉnh. Job không qua chặn train sẽ được giữ kết quả lỗi và dừng, không tự hạ ngưỡng.

Supervisor cập nhật `execution_status.json` mỗi 30 giây. Khi tính xong, nó cập nhật phụ lục trạng thái và bản HTML, nhưng giữ bảng kết quả chính để rà soát trước khi thay bằng số mới. Trạng thái `COMPUTE_FINISHED_REVIEW_REQUIRED` nghĩa là tính xong, chưa phải bài báo đã được duyệt.

Trước khi ghi số mới vào [bản thảo](../../../../docs/project/vsl-research-paper.md), cần đủ 110 model qua chặn, 220 file ghi, 11 bộ ngưỡng cho mỗi nhánh và bảng điểm outer hoàn chỉnh. Kết quả pilot hoặc độ đúng trên train không thay thế kết quả này.


## Dọn dữ liệu trung gian 26-12-2026
Theo yêu cầu chủ dự án (giải phóng ổ D), đã xóa `tensors/` (13 GB), `feature_cache/` (8,9 GB) và `cache_io_test_*`. Giữ `nested_result.json`, `records/`, `checkpoints/`, `thresholds/`, `calibration/`, `training_results/`, log và khóa giao thức. Muốn chạy lại hoặc đối chiếu toàn bộ phải tạo lại tensor bằng `run.py` (nhiều giờ).
