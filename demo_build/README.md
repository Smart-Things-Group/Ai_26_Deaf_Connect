# Đóng gói exe Windows: DeafConnectFull và DeafConnectDemo

Trạng thái: **EVIDENCE** (24-12-2026). Nguồn: `docs/project/decisions.md`, quyết định 23-12 và 24-12-2026. Không phải nghiệm thu hay phát hành; gate không đổi.

## Hai bản
| | Full (dùng nội bộ) | Demo (đưa người khác) |
|---|---|---|
| Nhận diện | A6 `k16_a6`, 16 từ | `k5_demo`, 5 từ (Khó thở là lớp ẩn) |
| Avatar | 86 ký hiệu | 5 ký hiệu (`signs.bin` 88 KB) |
| Mô tả triệu chứng | 25 vùng, 199 thẻ | 4 vùng, 34 thẻ |
| Câu khám của bác sĩ | 60 | 23 (Tiêu hóa + tiếp nhận + sau khám) |
| Câu nhanh | 5 bối cảnh | 2 bối cảnh |
| Phiên khám, Lịch sử, Mic, giọng offline | có | có |
| Gemini/NOVA | nếu có `.env` cạnh exe | không (module không có trong gói) |

Cách chạy (hỏi khi mở): 1 hội thoại trên máy này; 2 phiên khám một máy (cửa sổ `/doctor/` + `/patient/`); 3 phiên khám với máy tính bảng (HTTPS trên IP WiFi, chứng chỉ tự ký tạo tại chỗ trong `%LOCALAPPDATA%`; máy bác sĩ dùng `http://127.0.0.1` qua `--local-port`).

## Build
`.venv/Scripts/python.exe demo_build/build_apps.py --edition full|demo` (trong `jetson/`). Nuitka (Python → C → mã máy, MinGW64 tự tải), một file; JS của dự án nén bằng terser. Script chép theo danh sách cho phép rồi tự kiểm tra: không `.env`, `config.local.json`, khóa/chứng chỉ, `/tools/`, dataset, `.pt`, `.pyc`, model ngoài danh sách, chuỗi giống khóa API; bản Demo không có `gemini`/`nova`. Danh sách file + SHA256: `dist/<bản>/manifest.json`.

## Đã kiểm (laptop phát triển, 24-12)
- Demo 222 MB, Full 225 MB. Khởi động ~10 s, preflight PASS, giọng đọc và nghe offline sẵn sàng.
- Phiên khám qua API: Demo cách 3 (bác sĩ HTTP nội bộ, bệnh nhân HTTPS trên IP WiFi, kiểm chứng chỉ bằng chính file chứng chỉ), Full cách 2: mở phiên, ghép mã 4 số, câu bác sĩ tới bệnh nhân kèm ký hiệu, kết thúc. Số câu khám 23 / 60.
- Nhận diện qua exe (phát lại clip): Demo Đau bụng, Cấp cứu, Tiêu chảy đúng; Full Nguy hiểm, Ho đúng, Đau bụng S04 không ra.
- Full đọc `.env` cạnh exe (khóa giả: log "Gemini: ON"; đã xóa file).
- Thư mục giải nén lúc chạy: 0 file `.py`, 0 `.pyc`.
- Chrome headless: trang chủ, `/doctor/`, triệu chứng hiện nội dung do JS đã nén tạo ra; `/patient/` không dump được ở chế độ headless (cả bản mã nguồn chưa nén), chưa kiểm.

## Chưa kiểm (NOT_RUN)
Giao diện thật với webcam và người ký; máy tính bảng thật (cách 3); máy Windows sạch (không Python, không VC++); exe chưa ký số nên SmartScreen cảnh báo. Model ONNX và giao diện web vẫn trích ra được từ exe.
