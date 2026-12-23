# Phiên khám Bác sĩ / Bệnh nhân: kết quả kiểm tra (22-12-2026)

Kế hoạch: [doctor-patient-split-plan.md](../../../../docs/project/design/doctor-patient-split-plan.md). Nhánh `feat/doctor-patient` của `jetson/`, chưa commit.

## Laptop (Windows 11, Python 3.12 venv, Node 22.14)

| Kiểm tra | Kết quả |
|---|---|
| `python -m unittest discover -s tests -t .` | Lần chạy cuối (sau khi thêm mã ghép đôi): 412 test **OK** (1 bỏ qua). Ở các lần chạy trước, ba test phụ thuộc thời gian đã có từ trước (`test_client.NetworkTest`, `test_hub ... too_late`, `test_sequence ... long_unknown`) thỉnh thoảng hỏng khi máy bận; chạy riêng thì đạt. Các file đó không bị sửa. Test mới: `test_consult_gloss` 7, `test_consult_room` 20 (gồm mã ghép đôi, khóa sau 5 lần sai, quyền xem nhật ký), `test_consult_http` 10. |
| Node: `consult_client`, `doctor_page`, `web_patient_role`, `symptom_send` (mới); `web_sign_reset`, `web_mic_target`, `mic_segments`, `skeleton`, `test_sign_review.cjs` (cũ) | 9/9 đạt |
| Chrome headless, server tối giản có phiên khám dựng sẵn: `/doctor/` 1366×800 | Hiện dòng thời gian (câu bác sĩ + tiến độ avatar + "BN: Đã hiểu", câu ký đã/chưa xác nhận, triệu chứng), ô soạn, câu khám nhanh; không có lỗi JS. Ảnh: [doctor_1366x800.png](doctor_1366x800.png) |
| `/patient/` 800×1232 (cỡ dọc của Galaxy Tab S11 trong Chrome, ước tính), phiên có câu bác sĩ | Vừa một màn, không cuộn: camera 3:4 cạnh avatar (avatar tải và hiện được), chữ bác sĩ, chip ký hiệu, 3 nút phản hồi, nút triệu chứng. Ảnh: [patient_tab_s11_portrait_800x1232.png](patient_tab_s11_portrait_800x1232.png) (không có camera/model nên báo chưa kết nối) |
| `/patient/` 820×1180 khi ghế máy tính bảng đã có máy khác | Màn chờ, báo "Một máy tính bảng khác đang ở trong phiên khám". Ảnh: [patient_taken_820x1180.png](patient_taken_820x1180.png) | (chụp trước khi đổi chữ iPad → máy tính bảng)
| Mã ghép đôi 22-12: `/patient/` 800×1232 khi bác sĩ đã mở phiên; `/doctor/` 1366×800 khi ghế máy tính bảng trống | Máy tính bảng hiện "Nhập mã của bác sĩ" với ô nhập 4 số; trang bác sĩ hiện "Mã ghép đôi" kèm 4 số ở đầu trang, mọi mục đầu trang nằm trên một hàng. Ảnh: [patient_pair_code_800x1232.png](patient_pair_code_800x1232.png), [doctor_pair_code_1366x800.png](doctor_pair_code_1366x800.png) |
| Chỉnh giao diện 23-12 (theo yêu cầu chủ dự án, trừ avatar): `/doctor/` 1366×800, `/patient/` 800×1232 và 412×892 (cỡ điện thoại) | Bác sĩ: đầu trang chia nhóm (thương hiệu + nhãn thử nghiệm · trạng thái có chấm màu + giờ bắt đầu · mã ghép đôi · nút); diễn biến bên trái có giờ từng mục, chữ cho bác sĩ ("Ký hiệu: …", "Đã ký xong trên máy tính bảng", "Bệnh nhân: Đã hiểu"), nút "Đọc lại" có chữ; bên phải ô soạn ở trên, câu khám nhanh hai cột lấp phần còn lại (hết khoảng trống). Bệnh nhân: không hiện FPS (đo thì mở `/patient/?fps=1`), ẩn chân trang lỗi trùng, thêm một dòng "Bản thử nghiệm · Chưa thẩm định · Không dùng cho cấp cứu"; màn hẹp < 600 px thu nhỏ chữ và nút, vừa một màn. Test: `doctor_page` thêm `timelineReadsLikeAClinicRecord`, `web_patient_role` thêm `patientHidesFpsAndShowsOneFootLine` (hỏng trước khi sửa, đạt sau khi sửa); Node 9/9 đạt. Ảnh: [doctor_1366x800_v2_2026_12_23.png](doctor_1366x800_v2_2026_12_23.png), [patient_tab_s11_800x1232_v2_2026_12_23.png](patient_tab_s11_800x1232_v2_2026_12_23.png), [patient_phone_412x892_v2_2026_12_23.png](patient_phone_412x892_v2_2026_12_23.png). Ảnh bệnh nhân chụp trên server tối giản không có camera/model và không có máy bác sĩ, nên vẫn hiện "Chưa kết nối" và "Bác sĩ đang mất kết nối". |

Rà soát bảo mật tự động 23-12: `client_id` của máy tính bảng (chìa khóa vào lại phiên không cần mã ghép đôi) trước tạo bằng `Math.random` + giờ, đoán được. Nay là 128 bit từ `crypto.getRandomValues`; test `clientIdUsesSecureRandom` hỏng trước khi sửa, đạt sau khi sửa.

Lỗi tìm được nhờ chạy trong trình duyệt và đã sửa: trình duyệt không gửi `Origin` với GET cùng nguồn, nên `GET /v1/consult/events` và `/phrases` bị 403. Đã sửa bằng `_consult_page()`; test `test_browser_get_without_origin_header` hỏng trước khi sửa và đạt sau khi sửa.

## Thiết bị thật: NOT_RUN (chủ dự án chạy, ghi PASS/FAIL vào bảng)

| # | Kịch bản | Kết quả |
|---|---|---|
| 1 | Galaxy Tab S11 (Chrome) mở `/patient/`, máy tính mở `/doctor/` qua WiFi DeafConnect; qua được cảnh báo chứng chỉ (Nâng cao → Tiếp tục, hoặc đã cài `ca.crt`); máy tính bảng nhập mã 4 số trên màn bác sĩ và vào được phiên; nhập sai 5 lần thì khóa 30 giây và bác sĩ thấy mã mới; camera máy tính bảng và Mic máy tính được cấp quyền | NOT_RUN |
| 2 | Nhận diện bằng camera Tab S11 **đặt dọc** (≥ 20 lần ký, cùng bộ câu): `camera_fps`, `processed_fps` (cần ≥ 12; màn bệnh nhân chỉ hiện số này khi mở `/patient/?fps=1`), số câu đúng; vị trí camera trước khi đặt dọc và người ký có nằm giữa khung không | NOT_RUN |
| 3 | Avatar phát khi camera chạy: không giật rõ, máy tính bảng không nóng tới mức tự giảm tốc trong 15 phút | NOT_RUN |
| 4 | Mic bác sĩ: 10 câu khám mẫu, số câu ra đúng chữ, thời gian từ lúc ngừng nói tới lúc chữ hiện | NOT_RUN |
| 5 | Tải lại máy tính bảng; tải lại máy tính; tắt WiFi máy tính 30 s; bác sĩ kết thúc khi máy tính bảng đang ở màn triệu chứng; mở `/doctor/` ở cửa sổ thứ hai (phải hỏi Tiếp quản) | NOT_RUN |
| 6 | Buổi khám thử 30 phút liền, WiFi không rớt; 8090 và camera USB đã tắt (`sudo systemctl stop deafconnect-server deafconnect-camera`) | NOT_RUN |
