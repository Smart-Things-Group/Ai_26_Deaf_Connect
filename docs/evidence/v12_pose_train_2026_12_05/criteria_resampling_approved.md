# Quy tắc lấy mẫu Pose được chủ dự án duyệt

**SOURCE — 05-12-2026.** Nguồn: chủ dự án xác nhận trong phiên: “Đoạn sign tính từ video phân thành 30frame để đưa vào xử lý để train, tôi duyệt phần pose ngoài vai”. Ghi trước khi tiền xử lý/train A0–A3. Không sửa criteria.md hoặc addendum đã chốt.

Mỗi đoạn SIGN được lấy thành 30 mốc theo sampler V11, không phải chọn 30 frame liên tiếp. Tay và Pose dùng cùng timestamp, kể cả clock tăng cường. Đối với Pose ngoài vai: nội suy tuyến tính xy khi hai frame kẹp đều có visibility ≥0,5 và khoảng cách ≤150 ms; không ngoại suy, không nối gap dài; trường hợp còn lại là zero và không thấy. Vai giữ quy tắc riêng mục 2.6 của criteria.md. Chỉ dùng Pose Lite cho train. Bản nới tối đa 0,15 s vẫn chỉ dành cho train theo tiêu chí V11.
