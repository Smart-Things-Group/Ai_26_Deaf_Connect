# Đóng gói exe Windows: DeafConnectFull và DeafConnectDemo

Trạng thái: **EVIDENCE** (24-12-2026, cập nhật 27-12-2026). Nguồn: `docs/project/decisions.md`, quyết định 23-12 và 24-12-2026. Không phải nghiệm thu hay phát hành; gate không đổi.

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

Cách chạy (hỏi khi mở, từ 29-12): laptop là máy của 1 Người Điếc (mở Trang chủ, người nghe quét mã QR) hoặc 2 Người nghe (mở `/tro-chuyen`, máy người Điếc mở địa chỉ in ra, laptop nhập mã 4 số). Cả hai đều mở HTTPS trên IP WiFi (chứng chỉ tự ký tạo tại chỗ trong `%LOCALAPPDATA%`), laptop tự dùng `http://127.0.0.1` qua `--local-port`. Biến `DEAFCONNECT_MODE=1|2` để bỏ câu hỏi khi thử tự động. Các mục kiểm tra cũ bên dưới ghi "cách 1/2/3" là cách chạy trước 29-12.

## Build
`.venv/Scripts/python.exe demo_build/build_apps.py --edition full|demo` (trong `jetson/`). Nuitka (Python → C → mã máy, MinGW64 tự tải), một file; JS của dự án nén bằng terser. Script chép theo danh sách cho phép rồi tự kiểm tra: không `.env`, `config.local.json`, khóa/chứng chỉ, `/tools/`, dataset, `.pt`, `.pyc`, model ngoài danh sách, chuỗi giống khóa API; bản Demo không có `gemini`/`nova`. Danh sách file + SHA256: `dist/<bản>/manifest.json`. Ổ dự án đầy: thêm `--work <thư mục ổ khác>` để stage và build nằm ở đó, exe vẫn ra `dist/<bản>/`.

## Đã kiểm (laptop phát triển, 24-12)
- Demo 222 MB, Full 225 MB. Khởi động ~10 s, preflight PASS, giọng đọc và nghe offline sẵn sàng.
- Phiên khám qua API: Demo cách 3 (bác sĩ HTTP nội bộ, bệnh nhân HTTPS trên IP WiFi, kiểm chứng chỉ bằng chính file chứng chỉ), Full cách 2: mở phiên, ghép mã 4 số, câu bác sĩ tới bệnh nhân kèm ký hiệu, kết thúc. Số câu khám 23 / 60.
- Nhận diện qua exe (phát lại clip): Demo Đau bụng, Cấp cứu, Tiêu chảy đúng; Full Nguy hiểm, Ho đúng, Đau bụng S04 không ra.
- Full đọc `.env` cạnh exe (khóa giả: log "Gemini: ON"; đã xóa file).
- Thư mục giải nén lúc chạy: 0 file `.py`, 0 `.pyc`.
- Chrome headless: trang chủ, `/doctor/`, triệu chứng hiện nội dung do JS đã nén tạo ra; `/patient/` không dump được ở chế độ headless (cả bản mã nguồn chưa nén), chưa kiểm.

## Lỗi 26-12: avatar không hiện trong exe (đã sửa)
- Trang Bệnh nhân báo "Máy này chưa hiện được avatar": `--include-data-dir` của Nuitka bỏ tệp `.bin`, nên `web/signs.bin` (động tác avatar) không có trong exe và server trả 404. Cả hai exe 24-12 bị; kiểm tra 24-12 chỉ qua API nên không thấy.
- Sửa: `build_apps.py` ghi rõ từng tệp `.bin` bằng `--include-data-files`. Đã đối chiếu thư mục giải nén với stage: chỉ thiếu `signs.bin` (ngoài `.py` đã biên dịch).
- Build lại 26-12: Demo 222.355.456 byte (sha256 07314a25…), Full 229.398.528 byte (sha256 ae23241b…). Chạy cách 2 từng exe: `signs.bin` 200 (Demo 88 KB, Full 6,3 MB); Chrome headless trên `/patient/` tải `signs.js`, tạo avatar (WebGL) và ký K01, K03, K07, K10, K15 không lỗi. Chưa xem bằng mắt trên màn hình thật.

## Bản 27-12: chỉ còn exe Full
- Chủ dự án 27-12: "chỉ cần đóng gói full, xoá demo đi". Đã xóa `dist/demo/` (exe Demo 26-12). Mã build Demo (`--edition demo`, model `k5_demo`) vẫn giữ.
- Full đóng gói 08:20 (229.445.120 byte, sha256 71888625…), gồm thứ tự NNKH cho câu bác sĩ (Gemini, xem [thiết kế mục 9a](../../docs/project/design/vsl-avatar-cau-giao-tiep-noi-khoa.md)) và phần sửa camera máy tính bảng ở `web/app.js`, `app.css`, `patient.js`, `skeleton.js` (sửa 07:57–07:58 ở phiên làm việc khác). Đã đối chiếu: 4 tệp đó do exe phục vụ trùng bản stage.
- Chạy cách 2: preflight PASS; avatar tải và ký; phiên khám Chrome tự động (camera giả) gửi "Tôi là bác sĩ." thì bệnh nhân thấy Tôi, Bác sĩ, không báo lỗi avatar. Có `.env` (chép tạm rồi xóa): log "NNKH word order … 130 example sentences", khung NNKH hiện và gửi đúng thứ tự. Camera máy tính bảng thật chưa thử.

### Bản 27-12 19:48: bật sẵn chế độ ngược sáng
- 289.417.728 byte, sha256 cb7e38b7… (thêm hai model tìm lại tay, 62 MB). Tắt để so sánh: `DEAFCONNECT_LOW_LIGHT=0`. Exe trước đó giữ ở `dist/full/DeafConnectFull_truoc_nguoc_sang.exe`.
- Cách 2 và 3: preflight PASS, log "Low-light mode on", `/patient/`, `/doctor/`, `exposure.js`, `signs.bin` 200; giọng offline sẵn sàng.
- Phát 8 clip ngược sáng mô phỏng theo thời gian thực qua từng exe, model mặc định (đã train trên những người này, nên chỉ là thử chức năng). Vừa: cũ 7/8, mới 7/8. Mạnh: cũ 1/8 (clip đúng này có thêm một từ sai), mới 3/8, không từ sai. Bản mới không ra Cấp cứu ở cả hai mức, bản cũ có ra. Tốc độ khi ngược sáng mạnh: 15,5 → 12,2 ảnh/s. S11 thật: NOT_RUN.

### Bản 27-12 tối: thêm `--live-signing` (thay bản 19:48)
- 289.590.784 byte, sha256 b148678f…. Tắt để so sánh: `DEAFCONNECT_LIVE_SIGNING=0`.
- Cách 2 và 3 chạy: preflight PASS, log "Live signing on" và "Low-light mode on", các trang 200, giọng offline sẵn sàng.
- 8 clip lật thành người ký tay trái, che tay nghỉ (S03, S04; Gọi điện, Đau mắt, Đau bụng, Khó thở): bật 7/8 đúng, không từ sai; tắt 0/8, hai lần ra Tiêu chảy. Model trong exe đã train trên hai người này nên chỉ là thử chức năng. S11 thật: NOT_RUN.

### Bản 28-12 03:45: ba model bỏ phiếu, đoán tay bị che, mô hình bàn tay cho ảnh tối
- 298.418.176 byte, sha256 14e691f8…. Bản trước (27-12 tối) giữ ở `dist/full/DeafConnectFull_27_12_toi.exe`. Tắt để so sánh: `DEAFCONNECT_LIVE_SIGNING=0`, `DEAFCONNECT_LOW_LIGHT=0`.
- Cách 2 và 3: preflight PASS, log "2 voting models, sentence after 1.3 s", các trang và `signs.bin` 200; giọng và nghe offline sẵn sàng. 64 dòng `tts_failed … ModuleNotFoundError` lúc mở có ở cả bản trước: giọng Edge cố ý không đóng gói.
- Phát 21 clip theo thời gian thực qua exe (model đã train trên những người này, nên chỉ là thử chức năng). Mỗi ô: clip đúng / clip có từ sai.

| | Bản 27-12 tối | Bản 28-12 |
|---|---|---|
| Từ hai tay, video lật gương (6) | 1 / 4 | **4 / 0** |
| Vật che vẽ lên ảnh khoảng 0,5 s (7) | 5 / 1 | 5 / 1 |
| Ngược sáng mạnh mô phỏng (8) | 5 / 0 | 5 / 1 |

- Còn sai trong bản mới: Sổ mũi (che tay) và Ho (ngược sáng) của S09/S08 ra Khó thở. Giúp đỡ của S04 khi ngược sáng: bản trước ra, bản mới không ra.
- S11 thật: NOT_RUN.

### Bản 29-12 22:45 (ký hiệu cho từng ý triệu chứng, gửi một nút)

- 304.909.312 byte, sha256 9e6a9817…, code `ac273e0`. Thay bản 29-12 20:53 (bea85d5a…), giữ ở `dist/full/DeafConnectFull_29_12_20h53.exe`.
- Chạm ý nào ở bước Mô tả thêm (vùng bụng) thì chiếu ký hiệu hoặc hình minh hoạ; xác nhận là gửi luôn cho bác sĩ; ký hiệu "bạn" và sửa thứ tự ký; camera và avatar giữ nguyên cỡ; sửa lỗi hai cửa sổ mở cùng lúc.
- Kiểm: 521 test Python, 12 bộ test JS. Exe chạy cả hai lựa chọn. Tab S11, điện thoại, người ký thật: NOT_RUN.

### Bản 29-12 20:53 (kết nối bằng mã QR)

- 301.592.576 byte, sha256 bea85d5a…, code `1b325bc`. Thay bản 29-12 02:13 (fdb62e18…), giữ ở `dist/full/DeafConnectFull_29_12_02h13.exe`.
- Hai lựa chọn khi mở (Người Điếc, Người nghe); trang `/ky-hieu`, `/tro-chuyen`; camera của người nghe; giới hạn đoán mã.
- Kiểm: 518 test Python, 12 bộ test JS. Exe chạy cả hai lựa chọn: tạo mã QR, vào phiên qua WiFi bằng mã, câu qua camera người nghe, giọng nội bộ, kết thúc. Tab S11, điện thoại, người ký thật: NOT_RUN.

### Bản 29-12 02:13 (vào Trang chủ trước)

- 301.676.032 byte, sha256 fdb62e18…, code `6d63a87`. Thay bản 29-12 01:34 (e8da2cec…).
- Cách 2 và 3: máy người ký vào Trang chủ theo lĩnh vực trước; bỏ thẻ "Sắp có"; avatar lấy gần hơn ở khung dọc.
- Kiểm: 516 test Python, 11 bộ test JS. Exe mở được theo cách 2, đúng bản web `2026-12-29-home-first`, sắp thứ tự NNKH đúng 3 câu mẫu khi không có `.env`. Tab S11 thật: NOT_RUN.

### Bản 29-12 01:34 (DCV-109, 104, 105)

- 301.685.248 byte, sha256 e8da2cec…, code `ffebbee`. Thay bản 29-12 01:09 (916a0f9f…).
- Thêm Xem lại, Gõ chữ, nhãn avatar, hình động triệu chứng vùng bụng, biểu tượng cho nút của người ký; ba model bỏ phiếu chạy cùng lúc.
- Kiểm: 516 test Python, 11 bộ test JS. Exe mở được, sắp thứ tự NNKH đúng 3 câu mẫu khi không có `.env`. Tab S11 thật: NOT_RUN.

### Bản 29-12 01:09 (DCV-107: khu vực y tế và công an)

- 300.890.112 byte, sha256 916a0f9f…, code `189d550`. Thay bản 29-12 00:42 (09bfb339…).
- Thêm trang chủ theo khu vực, luồng trình báo công an, báo nguy hiểm; kèm các bản vá sau rà soát.
- Chạy thử: exe mở được, sắp thứ tự NNKH đúng 3 câu mẫu khi không có `.env`. Chưa chạy trên Tab S11 thật.

### Bản 29-12 00:42 (vá bảo mật)
- 298.500.096 byte, sha256 09bfb339…. Thay bản 29-12 00:25 (0d8a4bf3…).
- Sắp thứ tự NNKH bằng Gemini: tối đa 20 lượt/phút mỗi địa chỉ, 2 lượt cùng lúc; vượt thì dùng quy tắc. Máy tính bảng: phòng đóng trong lúc đang giải mã âm thanh thì câu cũ không phát.
- Kiểm: 503 test Python (1 bỏ qua), 9 bộ test JS; exe chạy, không có `.env`, 3 câu thử sắp theo quy tắc đúng. Gemini thật chưa chạy lại qua exe này.

### Bản 29-12 00:25 (DCV-106)
- 298.607.616 byte, sha256 0d8a4bf3…. Thay bản 28-12 18:59 (5f22918c…).
- Đồng bộ mọi chỗ gọi Gemini: một khối ngữ pháp NNKH chung (`server/language/vsl_prompt.py`) cho người ký (assist, strict) và câu bác sĩ/cán bộ; màn Chữ → Ký hiệu (`/v1/signs/gloss`) sắp thứ tự NNKH như trang bác sĩ. Kiểm tra mới: "bác sĩ" không được ký thì loại câu AI; chủ ngữ phải đứng trước động từ.
- Kiểm: 500 test Python (1 bỏ qua), 9 bộ test JS; exe chạy, không có `.env`: "Gọi điện cho bác sĩ." → Bác sĩ | Gọi điện (theo quy tắc). Gemini thật chạy trên mã nguồn (không qua exe): [kết quả](../../docs/project/ai-and-providers/llm-kiem-soat-dau-ra.md).

## Bản 28-12 18:59
- 298.481.664 byte, sha256 5f22918c…. Thay bản 18:28 (6f3c9260…), bỏ nút "Chạm để nghe" của bản đó theo yêu cầu chủ dự án: câu ký xong phải tự phát cho người đối diện nghe.
- Máy tính bảng: lần chạm "Vào phiên khám" mở một AudioContext; mọi câu về sau (câu ký, câu nhanh, phản hồi) phát qua đó, không cần chạm thêm. Thẻ audio chỉ là dự phòng. Nếu trang tự tải lại và trình duyệt chặn tiếng, câu được giữ và tự phát ở lần chạm kế tiếp bất kỳ trên màn hình (Đúng/Sửa/Bỏ, Câu nhanh…), không có nút riêng.
- Kiểm: 9 bộ test JS qua (có test mới cho trường hợp bị chặn); exe thật + Chrome camera giả, chế độ 3 qua WiFi https: mỗi câu "Tôi đang chảy máu." phát qua AudioContext đến hết. Chưa thử trên Tab S11 thật.

## Bản 28-12 18:28
- 298.482.688 byte, sha256 6f3c9260…. Thay bản 17:58 (4f58ed03…). Chỉ đổi web.
- Máy tính bảng (người đang ký): câu ký xong vẫn tự đọc như trước. Nếu trình duyệt chặn tự phát tiếng (thường gặp khi trang tự tải lại mà chưa được chạm) và máy không có giọng tiếng Việt thì hiện nút cam "🔊 Chạm để nghe câu vừa gửi"; chạm thì đọc lại đúng câu đó và các câu sau tự đọc được. Lần chạm "Vào phiên khám" cũng mở khóa âm thanh. Nút ẩn khi phiên kết thúc.
- Kiểm bằng Chrome với camera giả phát clip ký thật (K06), exe thật, ở chế độ 2 (cùng laptop), chế độ 3 (máy tính bảng qua WiFi https) và trang Ký hiệu chế độ 1: câu nào cũng gọi /v1/voice/offline (hoặc /v1/voice/say) trả 200 và phát đến hết, kể cả sau khi tải lại trang. Lỗi mất tiếng chưa tái hiện được trên laptop; chưa thử trên Tab S11 thật.

## Bản 28-12 17:58
- 298.481.664 byte, sha256 4f58ed03…. Thay bản 17:30 (25d99465…). Chỉ đổi phần web, server và mô hình giữ nguyên.
- Trang bác sĩ: bỏ khung "Ký theo thứ tự NNKH" (ô tick, quy luật, câu mẫu, ghi chú). Thứ tự NNKH tự gửi kèm khi bấm Gửi ký hiệu. Dòng "Sẽ ký" và "Ký hiệu:" hiện đúng thứ tự avatar ký, mỗi từ viết hoa chữ đầu.
- Tiếng: play() bị chặn thì chuyển sang giọng của máy. Trên trang bệnh nhân, giọng bận (429/503) thì thử lại một lần sau 1,5 giây. Ở lần chạm đầu, trang bác sĩ phát một đoạn im lặng để mở khóa âm thanh. Máy bác sĩ vẫn tắt tiếng sẵn.
- Kiểm: 9 bộ test JS qua; exe khởi động sau 7 giây và phục vụ đúng các trang mới. Chưa nghe thử trên Tab S11 thật.

## Bản 28-12 17:30: báo cáo .env trong log, câu nhanh đọc chậm hơn, ngữ pháp NNKH theo quy tắc, hết lặp cảnh báo giọng
- 298.481.664 byte, sha256 25d99465…. Thay bản 16:31 (3184c4d7…) và một bản 17:14 (04565d9d…) bị hỏng, không dùng. Bản 03:45 giữ ở `dist/full/DeafConnectFull_28_12_03h45.exe` (sha256 14e691f8…).
- **Bản 17:14 không chạy được** (thoát ngay, mã 0xC000007B, chưa in dòng nào, không tạo thư mục giải nén), dù build báo thành công; nguyên nhân chưa xác định (lúc đó ổ C còn dưới 6 GB và đang đầy dần). Build lại với `--work` trên ổ D thì chạy bình thường. Nên thử mở exe sau mỗi lần build, không chỉ tin dòng "Successfully created".
- **Lỗi lặp cảnh báo giọng (đã sửa):** exe không đóng gói giọng Edge nên cứ mỗi phút ghi lại 64 dòng `tts_failed … ModuleNotFoundError`, làm log đầy (1 MB là xoay file) và đẩy mất các dòng khởi động như `.env`. Nay chỉ ghi một dòng `tts_unavailable: module edge_tts is not installed…` rồi thôi. Chạy 85 giây: 0 dòng `tts_failed`, 1 dòng `tts_unavailable`.
- **Đã kiểm lại trên bản này** (tình huống A, B): `.env` FOUND / NOT FOUND, Gemini trả kết quả thật (nguồn `gemini`, 1,4 s), không có `.env` thì dùng quy tắc (20 ms), quét lộ khóa: không thấy; đọc câu nhanh 5,39 → 4,31 âm tiết/giây (×1,26). Bảng A–E bên dưới đo trên bản 16:31, cùng mã `.env`.
- **Giám sát yêu cầu: log cho biết đã tìm thấy `.env` hay chưa, không ghi khóa.** Mã: `server/envcheck.py`; log và cửa sổ đen. Chạy exe thật (chép sang thư mục tạm, mỗi tình huống một lần mở):

| Tình huống | Cửa sổ đen và log | Gọi `/v1/consult/order` |
|---|---|---|
| A. `.env` đủ, chạy từ thư mục khác exe | "TÌM THẤY tại <đường dẫn>"; "Gemini config: complete"; "Gemini: ON" | HTTP 200, nguồn `gemini`, 1,0–1,3 s, log `nnkh_order_ok` |
| B. không có `.env` | "NOT FOUND at <đường dẫn>… Gemini and NOVA are OFF"; "Gemini: OFF" | nguồn `rules`, 15 ms |
| C. chỉ có `.env.txt` | như B, thêm "rename it to '.env' (Windows hides the .txt extension)" | nguồn `rules` |
| D. có khóa và model, thiếu dòng `..._APPROVED=true` | "FOUND"; "Gemini config: INCOMPLETE (GEMINI_DATA_PROCESSING_APPROVED is not true)"; "Gemini: OFF" | nguồn `rules` |
| E. khóa giả, đủ cấu hình | "Gemini config: complete"; "Gemini: ON" | nguồn `rules` sau `nnkh_order_rejected reason=http_400` |

- Quét cửa sổ đen và mọi file `server.log*` (khóa thật và khóa giả): không thấy giá trị khóa nào. Log chỉ ghi tên biến đã biết, số biến khác, và đường dẫn.
- Giới hạn: kiểm tra cấu hình không biết khóa có đúng không; khóa sai vẫn hiện "Gemini: ON" và chỉ lộ ra ở cuộc gọi đầu tiên (`nnkh_order_rejected reason=http_4xx`). Câu bác sĩ chạy tiếp bằng quy tắc nên không hỏng. Giọng NOVA: `.env` hiện có không có khóa OpenAI nên log báo "NOVA voice config: INCOMPLETE" (đúng thực tế).
- **Câu nhanh của bệnh nhân đọc chậm hơn:** trang `/patient/` gửi `pace: "slow"`, server đổi `length_scale` của Piper (mặc định 1,5; đổi bằng biến môi trường `DEAFCONNECT_SLOW_LENGTH_SCALE` từ 1,0 đến 2,0 trước khi mở exe). 13 câu nhanh qua exe: tốc độ gốc 5,29–5,38 âm tiết/giây (4,57–6,29); chậm 4,23–4,27 (3,52–5,21); thời lượng nói tăng ×1,25–1,28. Tạo tiếng xong sau 70–90 ms (chậm nhất 137 ms), nên không thêm độ trễ đáng kể. Mức 1,5 do AI chọn từ số đo, chưa ai nghe thử.
- Chỉ đổi câu nhanh trên `/patient/`. Câu nhanh ở trang Hội thoại, phản hồi Đã hiểu/Chưa hiểu và câu bệnh nhân ký giữ tốc độ gốc.

## Chưa kiểm (NOT_RUN)
Giao diện thật với webcam và người ký; máy tính bảng thật (cách 3); máy Windows sạch (không Python, không VC++); exe chưa ký số nên SmartScreen cảnh báo. Model ONNX và giao diện web vẫn trích ra được từ exe.
