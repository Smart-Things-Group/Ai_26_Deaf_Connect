# Kết quả kiểm thử: 29-11-2026

## Tích hợp K12 V11, 02-12-2026

Kết quả, giới hạn và đề xuất: [k12_v11.md](k12_v11.md). **Chưa chạy với người ký, robot hay Jetson (NOT_RUN).**

---

## Mẫu câu K12, 30-11-2026

Thiết kế, kết quả gọi Gemini thật và giới hạn: [phrase_templates.md](phrase_templates.md). Kiểm tra gồm mọi chuỗi 1–3 từ: câu mẫu không thêm hay bỏ "Tôi" và không mất từ.
**Chưa chạy trên robot và chưa được người biết ngôn ngữ ký hiệu duyệt.**

---

## Nhận chuỗi ký liên tục (29–30/11/2026)

Chi tiết, so sánh trước/sau, giới hạn và mục NOT_RUN: [sequence_handoff.md](sequence_handoff.md). Phần tách đoạn mới thay cho các mô tả cũ bên dưới.
Các số đo V4/V9b ở những phần sau đều dùng **bộ tách đoạn cũ**. **Chưa thử với người ký, camera hay robot.**

---

## Tích hợp K12 V9b, 29-11-2026 (sau 23:31)

**V9b là model mặc định; V4 được giữ để quay lại. Chưa thử V9b với camera hoặc robot (NOT_RUN).** Sau khi xem đánh đổi bên dưới, chủ dự án đã chấp nhận dùng V9b trong hệ thống này. **Đây không phải kết quả nghiệm thu độ chính xác**, và không thay đổi trạng thái `RESEARCH_CANDIDATE_NOT_FOR_RELEASE` của model. Không dùng V6 (bàn giao ghi KHÔNG DÙNG), V8 hay V9 (dừng giữa chừng).

| Kiểm tra | Kết quả |
|---|---|
| Gói V9b | Hash ONNX, checkpoint, chuỗi khóa, nhãn và bản chụp mốc ký đều khớp; mã nguồn khớp `config_lock.json`. Nghĩa 12 từ giống V4; cách lấy mẫu không đổi |
| Chỉ thay ONNX, không có luật tay | **FAIL như mong đợi:** K02 thành K04, K11 thành UNKNOWN; xác suất lệch tới 0,99. Phép so với dữ liệu đối chiếu, cũng được chạy lúc khởi động, phát hiện được |
| Luật tay (`hand_policy.py`) | Khớp từng giá trị với hàm gốc trên 99 đầu vào, gồm các mức sát ngưỡng |
| Quyết định so với PyTorch và `policy()` gốc | 1.210 tensor (S01–S03, U-A và bản lật gương của chúng): 0 quyết định khác, sai số xác suất tối đa 2,4e-07 |
| `verify_models` | 16/16 hash; cả 5 model khớp dữ liệu đối chiếu |
| Server thật trên cổng riêng, tắt TTS và Gemini | Khởi động và trả lời `/v1/health` |
| Landmark đã lưu → Hub → V9b → từ và câu | 4/4 clip. Các clip này được chọn vì V9b nhận đúng, nên chỉ xác nhận các phần nối đúng, không dùng để so model |
| Phát lại 4 clip đó qua MediaPipe thật (`stretch`) | **0/4 ra từ.** Không có đoạn nào được chốt nên V9b chưa được gọi; chưa kiểm tra được V9b theo cách này |
| Thời gian chạy model | Trung vị 1,3 ms mỗi đoạn (V4: 0,9 ms) |

**So V4 và V9b (S01–S03, 179 clip ký hiệu; U-A, 47 clip không có ký hiệu). Cả hai model đều đã học dữ liệu này, nên đây không phải độ chính xác.** Các phép mô phỏng không phải số đo robot. Khung 4:3 dùng cách đổi tọa độ như phần phân tích khung hình bên dưới.

Server tự cắt đoạn. "Có từ sai" gồm cả clip có thêm từ đúng:

| Hình học, khoảng cách ảnh | V4: chỉ đúng / có từ sai / chỉ UNKNOWN | V9b: chỉ đúng / có từ sai / chỉ UNKNOWN | Không có đoạn (cả hai) |
|---|---|---|---:|
| Gốc 9:16, khoảng 33 ms | 37 / 2 / 69 | 15 / 2 / 91 | 71 |
| Gốc 9:16, khoảng 50 ms | 25 / 1 / 54 | 14 / 1 / 65 | 99 |
| Gốc 9:16, khoảng 66 ms | 34 / 6 / 44 | 16 / 2 / 66 | 95 |
| Mô phỏng 4:3, khoảng 33 ms | 23 / 15 / 67 | 10 / **0** / 95 | 74 |
| **Mô phỏng 4:3, khoảng 50 ms** | 18 / 18 / 62 | 13 / **0** / 85 | 81 |
| Mô phỏng 4:3, khoảng 66 ms | 31 / 23 / 60 | 15 / **1** / 98 | 65 |

Khoảng 50 và 66 ms lấy khung gần nhất của video, nên khoảng cách thật có thể không đều. Trên U-A, V4 nhận nhầm 1 đoạn (4:3, khoảng 33 ms), còn V9b không nhận nhầm đoạn nào. Vì cả hai đã học U-A, điều này không cho biết nguy cơ nhận nhầm ở người mới.

Với đoạn cắt theo mốc đã duyệt (mốc mới của V9b):

| Hình học | V4: đúng / UNKNOWN / nhầm | V9b: đúng / UNKNOWN / nhầm |
|---|---|---|
| Gốc 9:16 | 179 / 0 / 0 | 179 / 0 / 0 |
| Mô phỏng 4:3 | 132 / 17 / 30 | 155 / 21 / 3 |

- **Với mốc đã duyệt, V9b có nhiều từ đúng hơn và ít từ sai hơn V4 ở khung 4:3 mô phỏng.** Với đoạn tự cắt ở khung này, V9b ít từ sai hơn hẳn nhưng cũng ít từ đúng hơn và ra UNKNOWN nhiều hơn.
- V9b được train với mốc chặt hơn. Trên 179 clip này, trung vị giảm từ 1,00 xuống 0,87 giây. Bộ tách đoạn còn giữ phần đầu và cuối. **Có thể** đây là lý do V9b bỏ sót nhiều hơn, nhưng chưa được kiểm chứng.
- Trong mốc mới của 179 clip này, 5 ký hiệu ngắn hơn 0,35 giây, mức tối thiểu của bộ tách đoạn. Đoạn tự cắt có thể dài hơn mốc, nên chưa thể kết luận là sẽ bỏ sót 5 ký hiệu đó.
- Ngưỡng lật tay (y = 0,80) phụ thuộc cách đặt khung hình và **chưa được thử trên camera robot**.
- Kết quả 290/299 trong bàn giao là của 5 model riêng và đã dùng để chọn cấu hình. Bản cuối được train với cả 5 người, nên **không có kết quả kiểm thử độc lập**. Chỉ dùng một seed.

Không đổi trọng số, ngưỡng của model hay bộ tách đoạn.

---

## Tách luồng nén ảnh và đo hai ký hiệu liên tiếp, 29-11-2026 (sau 21:06)

**Client:** luồng nén chuẩn bị sẵn tối đa một ảnh trong lúc gửi ảnh trước. Nhịp gửi được tính theo lịch, nên mỗi lần thức dậy trễ không còn làm giảm FPS. Tối đa vẫn là 30 FPS.
`METRICS` có thêm `camera_fps` và `encode_avg_ms`. **Chưa chạy trên robot (NOT_RUN).**

Mô phỏng trên laptop, không phải số đo robot (camera giả 30 FPS; nén 17–20 ms, gồm 12 ms trễ thêm; RTT khoảng 31 ms; CPU đang train V6):

| Bản client | FPS gửi | Tuổi ảnh lúc gửi |
|---|---:|---:|
| Cũ | 20,5 | 36 ms |
| Chỉ tách luồng | 21,5–21,7 | 61–65 ms |
| Chỉ sửa nhịp gửi | 17,9–20,2 | 36–39 ms |
| **Cả hai (bản đang dùng)** | **29,2–29,6** | **26–33 ms** |

**Người dùng thử trên laptop, V4, webcam, từ 21:02:40 tới khi đóng, trong lúc CPU 100%:** không có ghi chép từng lần ký, nên không phải độ chính xác.
- "Nguy hiểm" (p=1,00) rồi "Cấp cứu" (p=1,00) thành hai câu riêng. Cụm đầu chốt lúc 21:04:27,614; chuyển động sau được phát hiện lúc 27,842, tức muộn khoảng 0,23 giây. **Vì vậy không giảm `phrase_pause_s` xuống dưới 2 giây.**
- Từ khi tay dừng tới khi chữ hiện: 406–547 ms (4 từ; `latency.csv`). Client đã mở trình phát cho cả 4 câu, 2,5–5,2 giây sau khi tay dừng; người dùng chưa xác nhận có nghe tiếng.
- Có 9 lần hủy: 6 lần `reject_incomplete_deadline` (quá 8 giây mà không thấy tay dừng đủ lâu) và 3 lần mất tay. Ảnh được xử lý cách nhau 67–122 ms, thưa hơn lúc chạy robot (43–53 ms). Điều này có thể làm mỗi bước chuyển động lớn hơn, nhưng chưa xác định được nguyên nhân.

**Đo offline, V4, chỉ dùng dữ liệu train (S01–S03, U-A). Không phải độ chính xác; không dùng U-B, U-C, S04 hay S05.**
- 47 clip U-A (3,1 phút, không có ký hiệu), ảnh cách khoảng 33 và 66 ms: cả ba mức dừng 250, 200 và 150 ms đều không nhận nhầm ký hiệu nào. V4 đã train trên U-A, nên kết quả này gần như không cho biết nguy cơ nhận nhầm ở người mới.
- 172 cặp hai ký hiệu khác nhau của cùng người, **ghép nhân tạo**: giữ yên tư thế cuối, nối sang ký hiệu sau trong khoảng 0,2 giây, khoảng 33 ms/ảnh. Số cặp nhận đúng hai từ, đúng thứ tự và không thừa từ:

| Giữ yên giữa hai ký hiệu | 250 ms (hiện tại) | 200 ms | 150 ms |
|---|---:|---:|---:|
| 0 ms | 16 | 25 | 26 |
| 150 ms | 17 | 25 | 26 |
| 200 ms | 54 | 52 | 53 |
| **300 ms** | **57** | 51 | 49 |
| 400 ms | 53 | 42 | 40 |
| 500 ms | 45 | 41 | 40 |

Ở 300 ms, số cặp có từ bị lặp lại tăng từ 21 (250 ms) lên 30 (200 và 150 ms). Số cặp có từ thứ ba tăng từ 5 lên 10.
Phép ghép này không có rung tay tự nhiên hay cách chuyển tay thật, nên chỉ dùng để so sánh các mức với nhau. **Quyết định: giữ 250 ms.** Phép đo không cho thấy giảm ngưỡng giúp ích khi người ký dừng từ 0,3 giây.

---

## Chạy client trên laptop và đo thời gian, 29-11-2026 (khoảng 21:00)

- Client chạy trên laptop với webcam 640×480: kết nối được, khoảng 28 ảnh/giây, giao diện hiện đủ dấu. **Chưa có ký hiệu nào được ký thử; đây không phải kết quả trên robot.**
- `server/tools/play_mp3.py` phát hết `test_vi.mp3` qua Windows MCI. Chưa thử âm thanh từ một câu nhận được trong client.
- Sửa lỗi chữ bị cắt khi chạy `--windowed`: cỡ chữ nay theo kích thước cửa sổ. Bản sửa chưa được cài lên robot.
- Log robot từ 17:49: khoảng cách giữa các ảnh được xử lý 43–53 ms, trung vị 47 ms (khoảng 21 FPS). Với 11 từ được nhận, từ lúc tay dừng tới lúc chốt là 265–313 ms (trung vị 267). Từ lúc bắt đầu vùng ký tới lúc chốt là 0,53–2,17 s (trung vị 1,03); vùng ký có thể gồm tối đa 250 ms trước khi tay chuyển động.

**Phép đo offline, V4, 179 clip train S01–S03. Không phải độ chính xác và không đổi ngưỡng của server.** Số clip chỉ ra đúng từ / không tìm được đoạn:

| Thời gian tay phải dừng | Khoảng 33 ms/ảnh | Mô phỏng 50 ms | Mô phỏng 66 ms |
|---|---|---|---|
| 250 ms (hiện tại) | 37 / 71 | 27 / 91 | 34 / 95 |
| 200 ms | 51 / 48 | 42 / 71 | 42 / 85 |
| 150 ms | 59 / 43 | 49 / 61 | 42 / 85 |

Mức 50 ms chọn khung gần nhất trong video 30 FPS, nên khoảng cách thật xen kẽ 33 và 67 ms, không giống camera 20 FPS đều. Clip có thể kết thúc ngay sau ký hiệu, nên phép đo có thể thiên vị cho thời gian dừng ngắn.
Phép đo không có cử động ngoài ký hiệu hay hai ký hiệu liên tiếp, nên **chưa đủ cơ sở để giảm 250 ms**. Chuyển động được tính theo từng cặp ảnh, không chia cho thời gian, nên đổi FPS cũng làm đổi tác dụng của các ngưỡng.

---

## Chạy trên robot thật, 29-11-2026 (17:20–18:06)

Phần này mới nhất và thay cho các mục NOT_RUN tương ứng bên dưới. **Đây không phải phép đo độ chính xác:** không có ghi chép giờ từng lần ký. Sau phiên 17:55:56–17:59:49, người thử cho biết **chỉ cố ký "Đau bụng"**. Theo lời kể này, cả 5 từ đã hiện đều sai và không lần nào ra "Đau bụng". Chưa biết trong 12 đoạn UNKNOWN có bao nhiêu đoạn là lần ký thật.

| Mục | Kết quả |
|---|---|
| Client trên Python 3.5.3, armv7l | PASS: chạy liên tục khoảng 10 phút (17:55:57–18:06:32 theo log người dùng gửi), không có dòng `NETWORK lost`, `CAMERA` hay `AUDIO` |
| `check_env` | Python, bộ nhớ (216 MiB khả dụng), OpenCV 3.3.1, camera 640×480, `mpg123`, Tkinter 1920×1080 với font DejaVu Sans: PASS. **Chưa xem giao diện của client trên màn hình HDMI** |
| Hướng ảnh camera | PASS: chữ trong ảnh đọc xuôi, ảnh đúng chiều |
| Wi-Fi | Lúc đầu chập chờn: laptop chỉ nhận được 6/15 gói ping từ robot, kiểm tra server đạt 2/3 lần. Sau đó robot ping router đủ 20/20 gói và kiểm tra server đạt 10/10. **Chưa biết thay đổi nào đã giúp** |
| Gửi ảnh | 18,3–23,0 FPS, RTT trung bình 24,9–35,1 ms (các dòng `METRICS` đã gửi) |
| Từ camera tới `EVENT` trên robot | PASS: robot nhận được `word` và `sentence` |
| Âm thanh | Phát riêng `test_vi.mp3` bằng `mpg123`: nghe được. Ở lần chạy đầu, người thử báo không nghe thấy tiếng. Ở lần ký sau 18:04, người thử cho biết **nghe robot phản hồi**. Chưa đếm từng lần có tiếng và chưa rõ vì sao lần đầu không nghe thấy |
| Gemini trên robot | NOT_RUN: chưa có cụm nào đủ hai từ |

**Lần ký 18:04–18:05, V4: người thử cho biết đã ký "Nguy hiểm" và "Cấp cứu".**
- Robot hiện **"Nguy hiểm" 3 lần và "Cấp cứu" 3 lần, không hiện từ nào khác**. Xác suất: Nguy hiểm 0,96, 0,90, 0,79; Cấp cứu 1,00, 0,95, 0,95.
  Đây là lần đầu các từ hiện ra đều nằm trong số các từ người thử nói đã ký. Tuy nhiên **không có giờ hay số lần ký của từng từ**, nên chưa ghép được từng kết quả và **chưa tính được tỉ lệ đúng hay bỏ lỡ**.
- Ngoài 6 từ trên còn có 5 đoạn UNKNOWN, 2 lần hủy do mất tay và 1 lần hủy do đoạn quá ngắn. Chưa biết trong đó có bao nhiêu là ký hiệu thật. Ở đoạn UNKNOWN lúc 18:04:21, UNKNOWN và "Giúp đỡ" đều khoảng 0,38, "Nguy hiểm" 0,23.
- **Thời gian giữ tay:** ở các đoạn được nhận, server cần 265–313 ms tay gần như đứng yên để chốt từ (quy tắc gốc: ít nhất 250 ms và ít nhất 2 mẫu). Câu được chốt 2,0 giây **sau đó** (`phrase_pause_s`), rồi robot mới tải và phát tiếng. Người thử giữ tay tới khi nghe tiếng, nhưng hệ thống không cần giữ lâu như vậy để nhận từ. Chế độ `--no-ui` không có giao diện trên HDMI để thấy từ ngay.
- **Nếu chờ nghe tiếng rồi mới ký từ tiếp theo, cụm từ đã bị chốt** và Gemini không được gọi. Cả 6 cụm đều chỉ có một từ.
- Server lúc này chưa được khởi động lại sau khi thêm `left`, `right` và `both`, nên lần thử này **chưa kiểm chứng được giả thuyết thiếu một tay**.

**Phiên 17:55:56–17:59:49, V4, log chẩn đoán mới:**
- Có 18 lần bắt đầu theo dõi: 17 lần tạo được đoạn và 1 lần bị hủy do mất tay. Vậy trong phiên này, hệ thống **có tìm được đoạn**. Log không cho biết các đoạn có khớp với ký hiệu thật không, cũng không cho biết có bao nhiêu ký hiệu không khởi động được bộ theo dõi.
- 17 đoạn gồm 12 UNKNOWN và 5 từ: Gọi điện (3), Chảy máu (1), Cấp cứu (1). Ngoài một UNKNOWN có xác suất 0,70, các UNKNOWN khác đều từ 0,95 trở lên.
- Khoảng cách giữa các ảnh được xử lý là 43–53 ms. Ở phần lớn các dòng `tracking`, MediaPipe thấy tay trong 72–100% số ảnh; hai dòng thấp (15% và 8%) có thể là lúc tay vào hoặc ra khỏi khung.
- Có lúc hệ thống thấy tay ở 100% số ảnh nhưng hầu như không chuyển động trong nhiều giây. Có thể người thử giữ yên tay, nhưng cũng có thể hệ thống bắt nhầm vật hoặc tay của người khác. Log không phân biệt được.

**Đoạn được nhận là từ có thể quá ngắn.** Vùng đưa vào model dài tối đa bằng thời gian tới lúc tay nghỉ cộng thêm 150 ms:

| Từ được nhận | Tối đa khoảng | Ngắn nhất trong mốc đã xác nhận của S01–S03 | Xác suất |
|---|---:|---:|---:|
| Chảy máu | **0,38 s** | 0,87 s | 0,98 |
| Gọi điện | 0,78 s | 0,54 s | 0,85 |
| Gọi điện | 0,55 s | 0,54 s | 1,00 |
| Gọi điện | **0,42 s** | 0,54 s | 0,96 |
| Cấp cứu | 2,02 s | 1,37 s | 0,76 |

Đoạn "Chảy máu" và một đoạn "Gọi điện" ngắn hơn mọi mẫu đã xác nhận của cùng từ ở S01–S03, dù xác suất rất cao. **Đây là dấu hiệu có thể nhận nhầm, chưa phải bằng chứng.**
Người mới có thể ký nhanh hơn, và đoạn tự tìm có thể chỉ chứa một phần ký hiệu. Cũng không thể dựa riêng vào xác suất để loại những trường hợp này.
Cần ghi lại từng ký hiệu đã ký, cùng các động tác không phải ký hiệu, trước khi thêm quy tắc về độ dài.

**Tìm nguyên nhân nhận nhầm (offline, V4, 179 mẫu train S01–S03 cắt theo mốc đã xác nhận; không phải độ chính xác).**
Các script này chạy một lần, chưa nằm trong bộ kiểm tra tự động. Landmark của video dọc 9:16 được đổi sang khung 4:3 có cùng chiều cao:
x quanh tâm ảnh và z được nhân với 0,422. Phép đổi z giả định z theo tỉ lệ chiều rộng ảnh. Đây không phải kết quả MediaPipe chạy trên ảnh của robot.

| Hình học | Đúng | UNKNOWN | Nhầm từ khác (từ 0,9 trở lên) |
|---|---:|---:|---:|
| Gốc 9:16 | 179 | 0 | 0 (0) |
| Khung 4:3, cùng cỡ người | 130 | 16 | **33 (11)** |
| Khung 4:3, cỡ người × 0,8 | 106 | 34 | **39 (17)** |
| Khung 4:3, cỡ người × 0,6 | 63 | 56 | **60 (28)** |
| Gốc 9:16, cỡ người × 0,8 | 175 | 4 | 0 (0) |
| Gốc 9:16, cỡ người × 0,6 | 156 | 8 | 15 (0) |

- **Khung 4:3 có thể khiến V4 nhận nhầm với điểm cao.** Khi tự tìm đoạn, số vùng nhầm từ khác tăng từ 2 lên 15. Đứng xa hơn (người nhỏ hơn trong ảnh) cũng làm kết quả kém đi.
- Đổi ngược hình học (chia x quanh tâm và z cho 0,422) trả về đúng kết quả của bản gốc. Điều này **đương nhiên đúng vì đó là phép đảo của phép đổi trên**, nên chưa chứng minh cách này hiệu quả trên ảnh thật của robot.
- **Khung hình và cỡ người chưa giải thích được lỗi trong phiên này:** "Đau bụng" vẫn đúng 15/15 ở mọi cấu hình trên, và các từ nhầm nhiều nhất không có "Gọi điện" hay "Chảy máu".
- **Cắt thiếu ký hiệu:** chỉ lấy nửa đầu hoặc nửa sau, "Đau bụng" vẫn đúng 15/15. Các phần ngắn hơn chưa được thử.
- **0,5 giây trước và sau ký hiệu:** với mẫu "Đau bụng", V4 chỉ trả về UNKNOWN hoặc "Đau bụng".
- **Tay ngược (giả lập: lật x và đổi chỗ hai tay):** "Đau bụng" đúng **0/15**. Ở 9:16 có 10 UNKNOWN và 5 "Tôi"; ở 4:3 có 14 "Tôi" và 1 UNKNOWN. Tay ngược có thể giải thích một số UNKNOWN, nhưng không giải thích được "Gọi điện" và "Chảy máu".

- **Thiếu một tay là giả thuyết mạnh nhất.** Trong vùng ký của mẫu train, trung bình mỗi tay xuất hiện ở 81–100% số ảnh ở cả 12 từ. Với "Đau bụng", cổ tay ở ô Left nằm thấp (y trung bình 0,85–0,90 theo từng người), gần mép dưới ảnh. Khi xóa một tay (hình học 9:16):
  - Bỏ ô Left: 0/179 đúng, tất cả là UNKNOWN. Bỏ ô Right: 3/179 đúng, 155 UNKNOWN và **24 "Gọi điện"** (11 lần nhầm có xác suất từ 0,85). "Đau bụng" là 0/15 trong cả hai trường hợp, đều là UNKNOWN.
  - Với khung 4:3: bỏ ô Left cho 0/179 đúng, tất cả UNKNOWN; bỏ ô Right cho 0/179 đúng, 172 UNKNOWN và 7 "Gọi điện" (không lần nào từ 0,85).
  - Giả lập người thấp hơn trong ảnh 9:16 và xóa tay khi cổ tay ra khỏi khung: "Đau bụng" đúng 12/15, 3/15 và 0/15 khi dịch xuống 0,10, 0,15 và 0,20 chiều cao ảnh.
- Giả thuyết này phù hợp với nhiều UNKNOWN và với "Gọi điện" trên robot, **nhưng không giải thích được "Chảy máu"**, và mẫu "Đau bụng" thiếu một tay chỉ ra UNKNOWN, không ra "Gọi điện". Log của phiên này chỉ ghi có ít nhất một tay, nên **chưa xác nhận được có thiếu tay hay không**.

**Kết luận: chưa xác nhận được nguyên nhân.** Log `tracking` giờ có thêm `left`, `right` và `both` để kiểm tra trên robot. Nếu đã thấy đủ hai tay mà vẫn sai, cần xem landmark của đúng đoạn bị nhầm.

Không thay đổi ngưỡng, model hay thuật toán sau phiên này. Server chỉ có thêm log chẩn đoán (`phase`, `tracking`), không ghi ảnh hay landmark.
Kiểm tra tự động sau khi thêm log (gồm `left`, `right`, `both`): 140/140 PASS.

---

## Cập nhật 29-11-2026 (sau 16:38): K12 V4

**Trạng thái:** V4 là model mặc định và dùng cùng phần Gemini. **Tự tìm đoạn ký vẫn là điểm nghẽn; chưa chạy trên robot.** Phần này thay thế lựa chọn V2 làm mặc định bên dưới.

| Kiểm tra | Kết quả |
|---|---|
| Kiểm tra tự động | 134/134 PASS |
| `python -m server.tools.verify_models` | 13/13 hash. V4 khớp đầu ra PyTorch trên 13 mẫu train, sai số xác suất tối đa 1,2e-07 |
| Hash V4 | ONNX, checkpoint, nhãn, `selection_lock.json` và `final_validation.json` khớp với các hash được ghi trong gói V4 |
| V4 → Gemini → client | 3/3 cụm. Landmark train đã lưu thay cho camera và MediaPipe; mỗi khung chỉ được gửi sau khi khung trước đã xử lý xong. Phân đoạn, V4, HTTP, Gemini và phần xử lý sự kiện của client là thật. Câu đến sau 3,5–4,8 giây kể từ khung ký cuối; Gemini mất 1,3–2,6 giây |
| Server thật với cấu hình hiện tại | `model=k12_v4`, Gemini bật, **đủ âm thanh 12/12 từ** (gồm "Đau mắt." từng bị lỗi). Không tìm thấy token và key Gemini trong log và gói client |
| **Âm thanh cho 3 câu đó** | **Chỉ 1/3 có MP3.** Với hai câu còn lại, edge-tts báo `NoAudioReceived` ở cả hai lần thử. Chữ vẫn hiện, nhưng robot không đọc |

Ba cụm này được chọn từ 24 clip train mà bộ phân đoạn và V4 nhận đúng khi chạy offline. Clip được cắt gần vùng ký để hai từ nằm trong một cụm.
Phép thử này **chỉ xác nhận các phần nối được với nhau, không đo chất lượng nhận diện**. Câu của Gemini chưa được người biết VSL đánh giá.

**Phân tích 179 clip train S01–S03 (không phải độ chính xác), số clip chỉ ra đúng từ:**

| Cách chọn đoạn | V2 | V3 | V4 |
|---|---|---|---|
| Mốc ký đã được xác nhận | 172 | 170 | **179** |
| Tự động, khoảng 33 ms/mẫu | 40 | 31 | 37 |
| Tự động, khoảng 66 ms/mẫu | 43 | 34 | 35 |
| Tự động, khoảng 99 ms/mẫu | 22 | 15 | 17 |

V4 được train thêm với S05 và U-B, và S01–S03 đều nằm trong dữ liệu train của cả ba bản. Bảng này chỉ cho thấy model hoạt động tốt hơn nhiều khi đoạn ký được cắt đúng.
Đổi sang V4 không giải quyết việc tự tìm đoạn.

**Phát lại theo thời gian thật: INCONCLUSIVE.** Với 12 clip S01, V4 đúng 0/12 ở cả `stretch` và `pad`. CPU ở mức 100% khi đo ngay sau đó.
`DeafConnect` bắt đầu train V5 lúc 16:48. Khi đo riêng sau đó:
- MediaPipe mất khoảng 63–91 ms/ảnh (lúc máy rảnh khoảng 16 ms). Khoảng cách giữa các ảnh có trung vị 63–94 ms và tối đa 391 ms.
- Phép đo này hết giờ sau K10, nên chưa có số liệu cho K11 và K12. Ở 9/10 clip, server và bộ phân đoạn thuần cho cùng kết quả trên cùng landmark. Ở K02, bộ phân đoạn thuần có thêm một UNKNOWN, và server không phát UNKNOWN. Không thấy dấu hiệu lỗi tích hợp.
- Khi xử lý **đủ mọi khung** của 10 clip này, `pad` không bắt đầu vùng ký ở 8/10 clip; landmark của video dọc gốc chỉ không bắt đầu ở 1/10. `pad` giữ tỉ lệ người trong khung ngang 4:3 nên chuyển động đã chuẩn hóa nhỏ hơn. Đây là dấu hiệu cho thấy khung ngang của robot có thể gây vấn đề; cần đo trên robot. Vì chạy MediaPipe lại trên ảnh `pad`, hai phía có thể khác nhau ở cả kích thước ảnh lẫn timestamp, nên không thể quy toàn bộ khác biệt cho khung hình.

**Cần dừng hoặc chờ train xong trước khi thử robot.** Nếu không, kết quả sẽ bị ảnh hưởng bởi CPU.

**Kết quả có sẵn của V4** (theo handoff V4, trên đoạn đã cắt):
- S04 và U-C: 55/59 ký hiệu đúng, 3 clip K06 thành UNKNOWN, 1 clip K06 thành K11; 40/530 đoạn UNKNOWN bị nhận nhầm. V3 trên cùng dữ liệu: 51/59 và 47/530. V2 chưa được chấm trên U-C.
- Khi giữ riêng từng người S01, S02, S03, S05 (gộp 3 seed): 574/720 ký hiệu đúng (79,7%), 597/4.812 đoạn UNKNOWN bị nhận nhầm (12,4%). Các nhóm này cũng được dùng để chọn cấu hình. Riêng S01: 119/180 (66,1%).
- Handoff kết luận V4 **phù hợp để thử tiếp nhưng chưa đạt để đưa vào app**, và không có tập kiểm thử độc lập.

---

## Cập nhật trước đó 29-11-2026: K12 và Gemini

**Trạng thái:** đã tích hợp và chạy trên laptop. **Nhận diện tự động còn kém; chưa chạy trên robot.** Phần này mới hơn phần pilot G01/G02 bên dưới.

| Kiểm tra | Kết quả |
|---|---|
| `python -m unittest discover -s tests -t .` | 134/134 PASS. Khi đóng cửa sổ thử, Tk in một cảnh báo `ThemeChanged`, nhưng không có kiểm tra nào lỗi |
| `python -m server.tools.verify_models` | 10/10 hash. Sai số xác suất tối đa: V2 1,8e-07; V3 3,5e-07; SIGN 2,6e-08. Đầu ra tham chiếu của K12 lấy từ checkpoint PyTorch, mỗi model 13 mẫu train |
| Hàm lấy mẫu K12 so với bản gốc | 120/120 trường hợp dữ liệu giả lập giống hệt |
| Gemini thật (`gemini-3.5-flash-lite`, qua đúng code server) | 6 cụm mẫu, mỗi cụm gửi một lần: 5 cụm có câu, 1 cụm bị trả `incomplete` và bị từ chối. Lần đầu mất 5,7 giây, các lần sau 1,2–1,6 giây. **Chưa có người biết VSL đánh giá nghĩa** |
| Server thật với `k12_v2` | Khởi động được, Gemini bật. Key và token không có trong log hay gói client. Key Gemini không có trong các file khác của `server/`, `tests/`, `docs/`, `yanshee_client/` |
| Âm thanh 12 từ | 11/12 đã tạo, nội dung khác nhau. **"Đau mắt." chưa tạo được:** edge-tts nhiều lần báo `NoAudioReceived`. Server tiếp tục thử lại mỗi 60 giây |

Kiểm tra tự động thay phần gọi Google và edge-tts bằng bản giả lập. Một lượt đầy đủ từ camera qua **Gemini** tới robot là **NOT_RUN**.

**Tìm đoạn ký là điểm nghẽn.** Phân tích offline trên 179 clip của S01–S03, dùng landmark đã lưu của mọi khung hình. Đây là **dữ liệu train,
không phải độ chính xác**. Số clip chỉ ra đúng từ, không kèm từ sai:

| Cách chọn đoạn | V2 | V3 |
|---|---|---|
| Mốc ký đã được xác nhận | 172/179 (6 UNKNOWN, 1 nhầm) | 170/179 (2 UNKNOWN, 7 nhầm) |
| Tự động, khoảng 33 ms/mẫu | 40/179 | 31/179 |
| Tự động, khoảng 66 ms/mẫu | 43/179 | 34/179 |
| Tự động, khoảng 99 ms/mẫu | 22/179 | 15/179 |

- Ở 33 ms, 71 clip không có vùng ký nào; trong đó 49 clip kết thúc khi vùng ký còn mở. V2 còn có 63 clip chỉ ra UNKNOWN.
- Một số clip hạ tay hoặc kết thúc sớm, nên có thể khác với người ký giữ tay yên trước camera. Vẫn cần đo với người ký thật.
- Mốc tự tìm khác mốc lúc train, nên điểm cao trên đoạn cắt sẵn **không dự báo được** chất lượng trên camera. Không chỉnh ngưỡng theo dữ liệu này.
- Phát lại 12 clip S01 (mỗi từ một clip) qua localhost với V2: `stretch` đúng 1/12 ("Nguy hiểm."), `pad` đúng 0/12, không có từ sai. Khi đo CPU ngay sau đó, máy đang tải 100% vì V4 đang train, nên kết quả này có thể bị ảnh hưởng.

**Chọn V2:** trên cùng 59 clip S04, V2 đúng 54, bỏ lỡ 5, nhầm 0; V3 đúng 51, bỏ lỡ 3, nhầm 5 (đều là "Đau bụng" thành "Tôi"). Các điểm này lấy từ
báo cáo có sẵn, trên đoạn cắt sẵn. Tỉ lệ nhận nhầm động tác thường ngày của V2 (14/323 đoạn) và V3 (47/530 đoạn) đo trên các tập khác nhau nên **không so trực tiếp được**.
S04 đã được dùng để chọn cấu hình. V1 không được cài vì handoff của nó ghi không đưa vào app. Khi viết phần này, V4 chưa train xong.

**Giới hạn khi dùng Gemini:** câu có thể đổi nghĩa; danh sách từ phủ định chỉ bắt được một số trường hợp. Từ bị bỏ lỡ hay nhận sai cũng làm câu sai.
`provider-register.md` của DeafConnect đang ghi Gemini **BLOCKED** cho pilot và phát hành. Theo tài liệu đó, gói miễn phí có thể dùng nội dung để cải thiện
sản phẩm và có người xem; điều khoản cũng giới hạn người dùng dưới 18 tuổi và việc dùng trong khám chữa bệnh. Gói đang dùng là miễn phí hay trả phí chưa được xác nhận.
Cần giải quyết các vấn đề này trước khi cho người thật dùng thử.

Trong lượt này, `DeafConnect` chỉ được đọc. Ba biến Gemini được chép từ `DeafConnect/server/.env` sang `server/.env`. Không chấm S05 hay U-C.

---

# Báo cáo trước đó: pilot G01/G02 (29-11-2026)

> **Cập nhật sau khi chuyển file:** `vsl_model_handoff/` không còn cần cho server và kiểm tra tự động. File cần dùng nằm ở `server/models/`
> và `tests/java_parity/original/`; tài liệu tham chiếu nằm ở `docs/model_reference/`. Lệnh kiểm tra model mới là `python -m server.tools.verify_models`
> (4 hash và 3 tensor SIGN). Kết quả 38 hash và 15 tensor bên dưới có **trước** khi chuyển. Model mobile và ba fold riêng
> không được server dùng nên không chuyển và không còn được kiểm tra tự động.

Máy chạy: laptop Windows 11, Python 3.12.0, JDK 17. **Robot không truy cập được:** `192.168.100.183` không phản hồi ping
và cổng 8888 không mở; laptop đang ở `192.168.1.6`. Mọi mục cần robot đều là NOT_RUN.

## Kết quả

Lệnh 1: `.\.venv\Scripts\python.exe -m server.verify_handoff`
Lệnh 2: `.\.venv\Scripts\python.exe -W default -m unittest discover -s tests -t .`, kết quả **96/96 PASS**, không bỏ qua mục nào, khoảng 27 giây

| # | Nội dung | Kết quả | Bằng chứng |
|---|---|---|---|
| 1 | SHA256 và tensor ONNX | PASS | 38/38 hash. Sai số lớn nhất: mobile 0 (3 tensor), SIGN 5,96e-08 (3), các fold 0 (9). File model bị sửa thì server từ chối |
| 2 | Thứ tự tay, thiếu landmark, 30 mẫu | PASS | Kiểm tra với giá trị viết tay. So **từng bit** với Java gốc: 400 trường hợp resample (kể cả đầu vào không hợp lệ) và 500 cặp tính chuyển động |
| 2b | So với log điện thoại thật | PASS | 2 vùng ký, tensor trùng từng bit, nhãn giống nhau. Sai số logit 2,4e-07; kiểm tra tự động cho phép tới 1e-5 |
| 3 | Ký ngắn, nghỉ, ký lặp, mất tay, timestamp cũ/trùng | PASS | Phân đoạn khớp Java ở 600 luồng × ít nhất 120 bước, gồm cả giá trị sát ngưỡng. Có thêm kiểm tra cho từng tình huống |
| 4 | UNKNOWN không tạo sự kiện | PASS | `test_hub` (model giả lập) |
| 5 | Gửi lại không lặp chữ và tiếng | PASS | Chủ động làm mất 2 phản hồi liên tiếp: chỉ có 1 câu và 1 yêu cầu đọc |
| 6 | Mất mạng, khởi động lại server | PASS (mô phỏng) | Khởi động lại server HTTP trên localhost khi đang ký, và cho server ngừng nhận ảnh quá 500 ms. Không ghép đoạn |
| 7 | Hàng đợi có giới hạn, TTS không chặn | PASS | Gửi 199 ảnh khi nhận diện bị chặn, chỉ giữ ảnh mới nhất. TTS bị treo nhưng nhận diện vẫn chạy |
| 8 | Cú pháp Python 3.5 của client | PASS, **chỉ kiểm tra tĩnh** | Kiểm tra cú pháp và một danh sách API mới hơn 3.5; danh sách này không đầy đủ |
| 9 | Server và giao thức thật trên localhost | PASS | Chạy `python -m server`: `/health` và MP3 edge-tts cho cả hai câu (11.232 byte mỗi file). Cổng bị chiếm thì báo đúng lỗi. Token không có trong log hay gói zip |
| 10 | Giao diện Tkinter | PASS trên Windows | Đã thử nút bấm, lịch sử, cỡ cửa sổ 800×480 và 1500×800, chế độ demo. Ảnh chụp demo 1024×600 hiện đúng dấu tiếng Việt |

Phần lớn kiểm tra cho phiên và client dùng tracker và model giả lập, nhưng dùng code thật cho phân đoạn, phiên, HTTP và client.
Đường chạy với MediaPipe và model thật được thử bằng cách phát lại video (phần dưới).

Không có kiểm tra tự động cho khởi động server, MP3 edge-tts thật và ảnh chụp giao diện; các mục này được chạy riêng một lần.
`check_env` cũng chạy thử trên Windows: Python, OpenCV và display PASS. `memory` (cần `/proc` của Linux) và `config`
(laptop không có `config.json` của client) FAIL, đúng như dự kiến. Các mục âm thanh, camera, server: NOT_RUN.

## Thử với video: tích hợp chạy được, nhận diện chưa ổn định

Dùng 8 clip quay chính diện trong tập **huấn luyện** P01 và P02 (4 clip G01, 4 clip G02). Không dùng P03 và P04 vì đây là dữ liệu đánh giá giữ riêng.
Model đã học từ dữ liệu huấn luyện, nên **các số dưới đây không phải độ chính xác** và không dùng để báo cáo chất lượng.

**Phân tích offline:** đếm số clip có ít nhất một vùng ký đúng nhãn, với bộ phân đoạn giống Java. Các vùng thừa không bị trừ.
Đây là script dùng một lần, chưa nằm trong bộ kiểm tra tự động.

| Khoảng cách mẫu | `stretch` | `pad` |
|---|---|---|
| khoảng 33 ms (30 FPS) | 6/8 | 7/8 |
| khoảng 67 ms (15 FPS) | 5/8 | 4/8 |
| khoảng 100 ms (10 FPS) | 2/8 | 1/8 |
| khoảng 133 ms | 0/8 | 2/8 |
| khoảng 170 ms | 1/8 | 0/8 |

- `stretch` kéo ảnh về 640×480, giữ tọa độ chuẩn hóa như khi huấn luyện. `pad` giữ đúng tỉ lệ người và thêm viền đen.
- Ở 67 ms trở xuống, một số clip có thêm vùng UNKNOWN, và cả hai cách đều có clip không tìm được vùng đúng.

**Chạy toàn bộ luồng trên localhost** (client → HTTP → MediaPipe → ONNX → client), theo tốc độ thật của video:

| Lượt | Số clip có câu đúng | Ghi chú |
|---|---|---|
| `stretch`, đặt 30 FPS | 3/8 | Thực gửi khoảng 21–22 FPS |
| `pad`, đặt 30 FPS, lượt 1 | 2/8 | **Một clip bị lặp câu: "Xin chào." hiện hai lần** |
| `pad`, đặt 30 FPS, lượt 2 (có ghi landmark) | 5/8 | Trung vị khoảng cách mẫu 47 ms, tối đa 94–110 ms |
| `pad`, đặt 12 FPS | 2/8 | Thực gửi khoảng 11–12 FPS |
| `pad`, đặt 30 FPS, 2 clip, sau khi sửa công cụ phát lại | 0/2 | Ở lượt 2, cả hai clip này đều đúng |
| 6 clip × 2 cách, cấu hình ban đầu 130 ms, 12 FPS | 0/12 | Dùng chung một phiên nên trạng thái của clip trước có thể ảnh hưởng clip sau. Cấu hình này đã bỏ |

- Các lượt này không phát hiện câu sai nhãn, nhưng có một câu bị lặp như trên. Có quá ít clip và đều là dữ liệu huấn luyện, nên không suy ra được tỉ lệ lỗi.
- Trong lượt 2, server đưa ra cùng quyết định với bộ phân đoạn thuần trên **cùng landmark** ở cả 8 clip. Bộ phân đoạn thuần có thêm một vùng UNKNOWN, và server không phát vùng này.
- Cùng clip và cấu hình cho kết quả khác nhau giữa các lượt. Nguyên nhân có khả năng nhất là **thời điểm lấy ảnh không đều**, nhưng chưa tách riêng để chứng minh. Một phần dao động có thể do bộ hẹn giờ của Windows.
- Từ `boundary_ms` tới lúc client nhận sự kiện: 343–359 ms khi đặt 30 FPS; 375 và 484 ms khi đặt 12 FPS. Có ít sự kiện, chỉ đo trên localhost, **không gồm** Wi-Fi robot, hiển thị hay loa.
- Với một clip (159 ảnh, sau khi bỏ 5 ảnh đầu), giải mã và MediaPipe có trung vị 15,7 ms, p95 27,9 ms. ONNX có trung vị 2,1 ms (50 lần chạy).

**Vì sao đổi cấu hình 130 ms:** ban đầu tôi chọn 130 ms để gần với nhịp 176 ms trong log điện thoại. Cơ sở là phép nội suy trên
hai vùng mà điện thoại **đã phát hiện được**, nên dữ liệu bị lệch. Thử với clip thật cho kết quả ngược lại. Cấu hình hiện tại
dùng giới hạn 25 ms như mã nguồn Android, và client được đặt gửi tối đa 30 FPS. Không thay đổi ngưỡng, nhãn hay trọng số.

## Giới hạn cần biết trước khi thử trên robot

1. **FPS có thể quá thấp.** Lần đo trước trên robot đạt 12,43 FPS, gần vùng bỏ lỡ nhiều ký hiệu. Client hiện mã hóa JPEG rồi gửi lần lượt; nếu robot không đạt khoảng 15 FPS, bước tiếp theo là tách hai việc này thành hai luồng. Cần đo `METRICS` trước.
2. **Khung hình khác lúc huấn luyện.** Clip huấn luyện quay dọc 9:16. Android yêu cầu ảnh phân tích 320×240 rồi xoay thẳng theo hướng máy. Robot dùng ảnh ngang 4:3. Landmark được chuẩn hóa theo chiều rộng và chiều cao ảnh, nên cùng một động tác sẽ cho giá trị khác. Tôi không tự cắt ảnh hay thêm chuẩn hóa. Nếu thử trên robot cho kết quả kém, cần quyết định riêng giữa việc cắt khung dọc và thu thêm dữ liệu từ robot.
3. **Cần giữ yên tay trong khung.** Nếu hạ tay ngay sau khi ký, vùng ký có thể bị hủy. Sau khi bị hủy, phải có một mẫu thấy tay đứng yên thì hệ thống mới nhận ký hiệu tiếp. Đây là cách hoạt động của bản Java.
4. **Có thể bỏ lỡ hoặc lặp câu.** Các kiểm tra chống trùng ngăn việc phát lại **cùng một sự kiện**. Nếu bộ phân đoạn tách một lần ký thành hai vùng, hệ thống tạo hai sự kiện khác nhau, như trường hợp lặp câu ở trên.
5. **Chưa xác minh camera robot có bị lật gương không.** Hãy giơ tay phải và xem ảnh gốc trong notebook. Nếu ảnh bị lật, tay trái và tay phải có thể bị đổi chỗ.
6. Âm thanh cần Internet ở lần tạo đầu tiên. Kết nối HTTP trong LAN không được mã hóa.
7. Khi đó chưa tích hợp LLM.

## NOT_RUN

| Mục | Lý do |
|---|---|
| Chạy client trên Python 3.5.3 và ARM thật | Không truy cập được robot. Đã định thử bằng Python 3.5.4 cho Windows từ NuGet, nhưng thao tác tải và chạy bị từ chối nên không làm |
| HDMI, desktop, Tkinter và font trên robot | Không truy cập được robot |
| Camera, FPS, Wi-Fi, RAM và CPU với client mới | Không truy cập được robot |
| Loa và `mpg123` với client mới | Không truy cập được robot. Trên laptop chỉ thử với trình phát giả lập |
| Nhận diện người ký thật qua camera robot | Cần robot và người ký |
| Độ trễ từ lúc thật sự ký xong tới chữ và tiếng | Cần robot và video |
| Mất Wi-Fi thật, chạy lâu | Cần robot |
| Quy tắc tường lửa Windows | Cần quyền admin; tôi không thay đổi tường lửa |

## Thay đổi trên laptop

- Đã cài `opencv-python-headless 4.14.0.94` vào `.venv` để giải mã JPEG. `pip check` sau khi cài không báo lỗi.
- edge-tts đã tạo hai file MP3 trong `audio/cache/`, nên nội dung hai câu đã được gửi tới dịch vụ TTS.
- **Token từng bị gửi nhầm:** một script thử dùng cổng 8766, lúc đó đang do một tiến trình Python khác trên laptop giữ. Script đã gửi token server tới tiến trình đó, chỉ trong localhost. Token này **đã được thay** và chưa từng chép lên robot. Tiến trình kia không bị can thiệp. Công cụ phát lại video giờ dùng cổng ngẫu nhiên và token tạm.
- Không sửa `vsl_model_handoff/`, `.cursor`, `.mcp.json`, `test_frame_server.py` hay `audio/test_vi.mp3`. Dữ liệu trong `DeafConnect` chỉ được đọc.

## Chạy lại phần thử video

```powershell
.\.venv\Scripts\python.exe -m tests.replay_clips --mode pad DUONG_DAN_1.mp4 DUONG_DAN_2.mp4
```

Công cụ in các câu nhận được, FPS và RTT, trạng thái cuối và các bước phân đoạn. Không dùng P03 hoặc P04 để điều chỉnh hệ thống.
