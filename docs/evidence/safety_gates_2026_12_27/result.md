# Thử tiêm lỗi các chốt chặn (27-12-2026)

- **Trạng thái:** EVIDENCE. **Phụ trách:** chủ dự án. **Cập nhật:** 27-12-2026.
- **Nguồn:** `server/language/gemini.py`, `signs.py`, `vsl_order.py`; chạy `python -X utf8 docs/evidence/safety_gates_2026_12_27/run.py` từ `jetson/`; số liệu ở `result.json`.
- **Mục đích:** số liệu cho phần "Năm chốt chặn" của `thuat-toan-va-toi-uu.html`. Không đổi mã server. Không gọi mạng.

| Lỗi tiêm vào câu AI (chế độ assist) | Kết quả |
|---|---|
| Câu mẫu đúng (đối chứng) | nhận 604/604 |
| Thêm phủ định | chặn 604/604 |
| Thêm người có trong danh sách ("mẹ") | chặn 604/604 |
| Bác sĩ thành người bệnh | chặn 604/604 |
| Bỏ một ký hiệu | chặn 580/580 |
| Đổi ký hiệu có điểm 0,95 | chặn 508/508 |
| Đổi ký hiệu mà không khai báo | chặn 508/508 |
| **Thêm người ngoài danh sách ("hàng xóm")** | **không chặn, lọt 604/604** |
| **Thêm triệu chứng không ký ("bị sốt cao")** | **không chặn, lọt 604/604** |

Trật tự ký hiệu (n = 2–5): nhận 152/152 hoán vị, loại 3.260/3.260 dãy không phải hoán vị.
Câu bác sĩ có phủ định, mức độ hoặc chữ số: 6/6 câu thử không cho avatar ký.

## Giới hạn
Lỗi do AI soạn theo từng loại, mỗi loại một cách viết; không phải lỗi Gemini thu từ thực tế. Tên "năm chốt chặn" là cách gom nhóm khi viết tài liệu, không có trong mã.
