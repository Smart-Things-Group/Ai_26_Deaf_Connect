# EVIDENCE — tiêu chí đo khả thi V12, 05-12-2026
Nguồn: handoff_v12_pose.md mục 5 bước 1; phụ trách Codex/chủ dự án.
Chỉ trích landmark, không train/đổi runtime. Pose Lite CPU VIDEO, confidence .5.
Một điểm thấy khi visibility >= .5, presence >= .5 và x,y trong [0,1]. Báo hai vai, hai khuỷu, mũi, hai tai riêng; mẫu số gồm cả frame không phát hiện pose. Đây là confidence tracker, không phải kiểm chứng mắt người.
Toàn bộ video trong manifest V11, xử lý frame theo cadence <= khoảng30fps như extract_portrait.py. Tỷ lệ chính trong SIGN đã duyệt; UNKNOWN báo toàn clip riêng. Ba khung: ngang640x480 từ canvas1280x720; crop480x640 bằng crop_portrait; xoay dọc360x640 từ canvas720x1280 (mô phỏng cảm biến dựng dọc, rotate_upright).
Cảnh báo nếu hai vai <90% frame SIGN trong bất kỳ người/khung. Jetson cần >=12fps tay+pose CPU; không suy từ laptop. Không đặt tiêu chí train; dừng sau báo số liệu. Không thay thế kiểm thử camera thật.
