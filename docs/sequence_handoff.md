# Bàn giao: nhận chuỗi ký liên tục (29–30/11/2026)

**Trạng thái:** đã sửa code và kiểm thử logic. **Chưa thử với người ký, camera hay robot.** Các bài kiểm tra PASS **không** chứng minh hệ thống đã nhận đúng chuỗi ký thật.

**Không đổi:** model K12 V9b, tiền xử lý, luật tay, ngưỡng confidence 0,6, ngưỡng chuyển động 0,014/0,007, luật nghỉ 250/120 ms, mất tay 750 ms, mất ảnh 500 ms, tối đa 8 giây. Không sửa gate, tiêu chí, `DeafConnect` hay bằng chứng kiểm toán `logs/sequence_audit_2026_11_29/`.

## Xác minh trước khi sửa

SHA-256 của 6 file nguồn trùng với bản kiểm toán. Cả 4 phát hiện đều được tái hiện bằng cách gọi trực tiếp các hàm của `tests/audit_sequence_mechanism.py`. Không chạy `main()` vì lệnh đó ghi đè `logic_replay.json`.
`Server_Yanshe` không có `AGENTS.md`. `DeafConnect/AGENTS.md` áp dụng cho code trong `DeafConnect`; đợt này chỉ đọc dữ liệu ở đó.

## Vấn đề, cách sửa và kết quả

| Vấn đề | Nguyên nhân | File sửa | Lệnh đã chạy | Kết quả | Giới hạn |
|---|---|---|---|---|---|
| **1. Mở đoạn phụ thuộc FPS** | `motion()` so hai ảnh liền nhau nhưng dùng ngưỡng cố định. Trên Android, các mẫu cách nhau trung vị khoảng 150 ms (chỉ 10 khoảng đo); server xử lý ảnh cách khoảng 33–50 ms | `server/recognition/horizon_segmenter.py` (mới), `recognizer.py` | `python -m unittest tests.test_horizon`; `python -m tests.replay_segmentation [--select] --output logs/sequence_fix_2026_11_29` | Quỹ đạo kiểm toán: 0/0/0/0/1/1 lần gọi model ở 25/33/50/66/100/140 ms → **1 lần ở cả 6 mức**. Xem chi tiết bên dưới | Chọn tham số trên 3 người đã có trong tập train. Nhiều clip không có đoạn nghỉ sau ký hiệu, nên vẫn không được chốt |
| **2. Cụm thiếu ký hiệu vẫn gửi Gemini** | UNKNOWN và đoạn bị hủy không được báo cho bộ ghép câu | `horizon_segmenter.py`, `recognizer.py`, `hub.py`, `language/composer.py`, `server/__main__.py` | `python -m unittest tests.test_sequence` | Giữ các từ đã nhận. Cụm thiếu có `incomplete`, lý do và mã đoạn; **không gọi Gemini**. Màn hình báo thiếu và loa đọc thêm "Chưa nhận đủ." | **Không phát hiện được ký hiệu không tạo ra đoạn nào.** Xem bên dưới |
| **3. Từ đã nhận biến mất** | Client chỉ giữ một cụm nháp | `yanshee_client/state.py`, `ui.py`, `net.py`, `server/recognition/hub.py` | `python -m unittest tests.test_sequence tests.test_client tests.test_tools_ui` | Mỗi cụm được quản lý theo `(phiên, phraseId)`. Cụm trước vẫn hiện khi cụm mới bắt đầu. Mỗi cụm chỉ nhận một câu. Khi mở phiên mới, các từ chưa thành câu được giữ lại | Chưa kiểm tra trên màn hình HDMI của robot |
| **4. Dùng kết quả Gemini quá hạn** | `tick()` chỉ xem tác vụ đã xong chưa, không xem xong lúc nào | `language/gemini.py`, `composer.py` | `python -m unittest tests.test_sequence` | Xong ở 8,01 s với hạn 8 s, kiểm tra ở 8,5 s: **dùng các từ gốc**. Xong đúng 8,0 s nhưng kiểm tra ở 9,5 s: vẫn dùng câu Gemini. Mỗi cụm chỉ xuất một câu | Gemini được giả lập. **Chưa gọi Gemini thật trong đợt này** |
| **5. Không truy nguyên được** | Thiếu mã ảnh, đoạn và lý do | `server/trace.py` (mới), `hub.py`, `composer.py`, `gemini.py`, `api/http_api.py`, `classifier.py`, `yanshee_client/main.py` | `python -m unittest tests.test_sequence`; thử HTTP và phần mạng thật của client | `logs/trace.jsonl` nối `ảnh → đoạn → từ → cụm → event_id → câu`. Robot ghi lúc nhận và lúc hiển thị vào `logs/ui_trace.csv` | Không trừ đồng hồ robot với đồng hồ laptop. Cần video để đo mốc kết thúc ký thật |

Trong quá trình làm, kiểm thử phát hiện thêm ba lỗi trong code mới; **cả ba đã được sửa**:
- Trace gặp kiểu `numpy.bool` làm dừng nhận diện. Giờ lỗi trace không ảnh hưởng tới nhận diện.
- Cảnh báo lỗi trace bị ghi vào `trace.jsonl`. Giờ nó được ghi vào `server.log`.
- Thời gian nghỉ được cộng sẵn 50 ms, làm nới luật 120/250 ms và có thể cắt đoạn khi tay đổi chiều. Giờ chỉ tính từ mẫu yên đầu tiên.

## Cách đo chuyển động mới

- **Chuyển động:** so tư thế hiện tại với tư thế **100 ms trước**. Tư thế này được nội suy giữa hai mẫu thật, nên không phụ thuộc số ảnh.
- **Đứng yên:** mọi tư thế trong **50 ms** gần nhất phải lệch không quá 0,007 so với hiện tại. Không chỉ so hai đầu.
- **Bốn trạng thái:** `moving`, `drift` (lưng chừng), `still` và `insufficient` (không đủ bằng chứng). `insufficient` không bao giờ được tính là thời gian nghỉ.
- **Mất tay:** nếu một tay vừa mất (không quá 150 ms), tay còn lại đứng yên chưa đủ để kết luận cả người đã nghỉ. Lịch sử của tay bị xóa khi mất quá 150 ms, hoặc khi hai ảnh cùng thấy tay cách nhau quá 250 ms. Vì vậy, chuyển động không được nối qua khoảng dài.
- **Nhiễu:** một ảnh lệch rồi trở lại, hoặc tay nhảy một lần rồi đứng yên, không mở đoạn. Cần ít nhất 2 mẫu liên tiếp, tay phải rời tư thế cũ **và** tiếp tục di chuyển.
- **Ký nối tiếp:** sau khi nghỉ ít nhất 120 ms, trạng thái `drift` không quá 100 ms không hủy lần nghỉ. Nếu không, ở FPS cao luật này hầu như không hoạt động, vì lúc tăng tốc luôn đi qua `drift`.

Bộ tách đoạn cũ (`segmenter.py`) vẫn được giữ nguyên thuật toán để so trước/sau và đối chiếu với Java. **Bộ mới không còn giống Java từng bit.**

### Chọn tham số

Chỉ dùng 179 clip S01–S03 và mốc V9b đã duyệt; **không dùng kết quả model để chọn**. U-A, S04, S05, U-B và U-C không được dùng để chọn. Không đọc bộ G01/G02, nơi có clip P03. **Không có tài liệu xác nhận S01–S03 không phải là P03**; tài liệu chỉ ghi P04 = S04.

**Quy tắc đặt trước:** chọn phương án có tỉ lệ clip cao nhất với đúng một đoạn khớp mốc (IoU ≥ 0,5). Tỉ lệ được lấy trung bình trên 3 người, 6 luồng ảnh và 2 khung hình. Nếu bằng nhau (làm tròn tới 0,1%), chọn phương án có ít đoạn thừa và đoạn bị chia hơn.

| Vòng | Thay đổi | Được chọn (chuyển động/yên) | Tỉ lệ khớp | Lưu tại |
|---|---|---|---:|---|
| 1 | Một khoảng thời gian cho cả hai | 100/100 ms, ở mép dải thử | 12,6% | `segmentation_selection_round1_single_horizon.json` |
| 2 | Tách hai khoảng thời gian. Khoảng yên phải bằng ít nhất một nửa khoảng chuyển động | 100/50 ms | 16,4% | `..._round2_credited_rest.json` |
| 3 | Sửa lỗi cộng sẵn thời gian nghỉ | 75/38 ms, ở mép dải thử | 13,7% | `..._round3_with_75ms.json` |
| **Cuối** | Khoảng chuyển động ít nhất 100 ms | **100/50 ms** | **13,2%** | `segmentation_selection.json` |

Bộ tách đoạn cũ đạt 8,8%. **Giới hạn 100 ms ở vòng cuối được thêm sau khi xem kết quả vòng 3**, vì khoảng ngắn hơn một khoảng ảnh ở 10 FPS và việc rút ngắn tiếp gần như là nới ngưỡng đứng yên. 50 ms đúng bằng giới hạn nhỏ nhất cho phép, nên đây chưa phải giá trị tối ưu đã được chứng minh. Quy trình gồm nhiều vòng trên cùng dữ liệu nên kết quả có thể lạc quan.

## So sánh trước/sau (V9b thật, landmark train đã lưu)

**V9b đã học các clip này, nên đây không phải độ chính xác.** Khung 4:3 chỉ là phép đổi tọa độ, không phải ảnh robot. Video gốc có khoảng 30 FPS, nên chỉ quỹ đạo tổng hợp được kiểm tra ở 40 FPS.

**Từng clip** (179 clip ký hiệu; số lần gọi model gồm cả 47 clip U-A). Mỗi ô: trước → sau.

| Khung, FPS | Đoạn | Lần gọi model | Clip không có đoạn | Clip chỉ ra đúng từ | Clip có từ sai | Trung vị lệch start/end của đoạn khớp (ms) |
|---|---|---|---|---|---|---|
| 9:16, 10 | 61 → 96 | 85 → 136 | 126 → 99 | 6 → 15 | 1 → 1 | −133/767 → −167/701 |
| 9:16, 15 | 112 → 112 | 156 → 155 | 90 → 89 | 17 → 16 | 1 → 0 | −167/334 → −333/602 |
| 9:16, 20 | 104 → 127 | 141 → 171 | 99 → 84 | 14 → 18 | 1 → 1 | −250/619 → −367/−33 |
| 9:16, 30 | 147 → 132 | 188 → 183 | 71 → **78** | 15 → 18 | 2 → 0 | −350/700 → −367/0 |
| 4:3, 10 | 96 → 143 | 132 → 177 | 100 → 63 | 10 → 14 | 0 → 0 | −117/650 → −100/534 |
| 4:3, 15 | 156 → 165 | 198 → 204 | 63 → 56 | 14 → 18 | 1 → **2** | −167/333 → −366/234 |
| 4:3, 20 | 125 → 192 | 155 → 229 | 81 → 42 | 13 → 15 | 0 → **2** | −233/600 → −250/534 |
| 4:3, 30 | 137 → 212 | 170 → 258 | 74 → 36 | 10 → 15 | 0 → **2** | −300/67 → −333/500 |

Lệch start/end chỉ tính trên các đoạn khớp, và số đoạn khớp trước và sau khác nhau. Vì vậy, đây không phải phép so trên cùng các clip. Kết quả ảnh không đều, số đoạn chia đôi và số đoạn ngoài ký hiệu nằm trong `segmentation_before_after.json`. Ở 4:3, 30 FPS, số **đoạn ngoài ký hiệu tăng từ 43 lên 59** và số clip có ký hiệu bị chia tăng từ 9 lên 22. Không có đoạn U-A nào bị nhận thành ký hiệu trước hoặc sau khi sửa, nhưng V9b đã học U-A.

**Chuỗi hai ký hiệu** (175 cặp mỗi loại, ghép nhân tạo, giữ yên 0,4 giây, thêm nhiễu). Số cặp nhận đúng cả hai từ, đúng thứ tự, không thừa. Mỗi ô: trước → sau.

| Loại, khung | 10 FPS | 15 FPS | 20 FPS | 30 FPS |
|---|---|---|---|---|
| Hai ký hiệu khác nhau, 9:16 | 71 → **67** | 66 → 75 | 45 → 81 | 38 → 80 |
| Hai ký hiệu khác nhau, 4:3 | 22 → 27 | 22 → 29 | 9 → 29 | 8 → 31 |
| Cùng ký hiệu, hai lần quay, 9:16 | 69 → 76 | 74 → 93 | 60 → 104 | 50 → 100 |
| Cùng ký hiệu, hai lần quay, 4:3 | 37 → **36** | 31 → 36 | 21 → 44 | 22 → 42 |

Kết quả giữa các mức FPS gần nhau hơn, nhưng **đa số chuỗi ở khung 4:3 vẫn sai hoặc thiếu**. Với hai ký hiệu khác nhau ở 4:3, 30 FPS:
- số chuỗi có từ ngoài hai từ mong đợi tăng từ 14 lên **20**;
- số chuỗi có từ bị lặp thừa tăng từ 6 lên 7.

## Phân biệt đoạn thiếu ký hiệu

| Trường hợp | Cách xử lý |
|---|---|
| Đoạn `accepted` | Thêm từ |
| Đoạn UNKNOWN hoặc quá ít dữ liệu tay, có ít nhất 350 ms bằng chứng đang ký | Đánh dấu cụm thiếu, kèm `unknown` hoặc `insufficient_landmarks` và mã đoạn |
| Đoạn bị hủy (mất tay, dữ liệu cũ, quá dài, quá ngắn), có ít nhất 350 ms bằng chứng | Đánh dấu thiếu, kèm lý do hủy và mã đoạn |
| Kết quả model quá 1,5 giây (`stale_result`) | Luôn đánh dấu thiếu |
| UNKNOWN ngắn, hạ tay, cử động khi tay đã thấp | Chỉ ghi trace, không đánh dấu |
| Tay đứng yên hoặc nghỉ bình thường | Không tạo đoạn |
| Luồng ảnh bị gián đoạn | Cụm là `interrupted`, không gọi Gemini |

**Bằng chứng đang ký** là tổng thời gian tay ở trạng thái `moving` hoặc `drift` **và** cổ tay cao hơn y = 0,80, tính sau khi đoạn đã mở. Hai mức 350 ms và 0,80 đã có sẵn trong hệ thống. Quy tắc này không dùng kết quả hay confidence của model. Hai mức này được kiểm tra trên cùng S01–S03 và U-A, ở cả hai khung, 30 FPS:

| Nhóm đoạn | Đạt ≥ 350 ms |
|---|---:|
| Chứa phần lớn ký hiệu, kết thúc do mất tay | 111/112 |
| Chứa phần lớn ký hiệu, đoạn hoàn chỉnh | 129/164 |
| Bắt đầu sau ký hiệu (hạ tay) | 8/164 |
| U-A, không ký hiệu | 13/119 |

Phép đo này được chạy trước khi đưa quy tắc vào code. Video được nối thêm khoảng mất tay. Mỗi clip được tính ở cả hai khung, nên các đoạn không độc lập. Trạng thái của cụm chỉ dựa vào các đoạn trên. Nếu ký hiệu bị bỏ lỡ trước từ đầu tiên, chỗ thiếu chỉ thuộc cụm đó khi từ đầu tiên bắt đầu không quá `phrase_pause_s` sau đoạn bị bỏ lỡ. **Nếu người ký làm lại một ký hiệu UNKNOWN và lần sau được nhận, cụm vẫn bị đánh dấu thiếu**, vì hệ thống không biết đó là lần ký lại.

**Giới hạn quan trọng:** với chuỗi ghép gồm hai ký hiệu khác nhau, khi đã có từ nhưng kết quả chưa đúng hoàn toàn, chỉ **5–20%** số cụm bị đánh dấu thiếu. Ở 20 và 30 FPS, khoảng **60–73% ký hiệu bị mất không tạo ra đoạn nào**, nên không có gì để đánh dấu. Với ký hiệu tạo ra đoạn UNKNOWN, 13/15 và 15/19 (9:16), 38/63 và 45/62 (4:3) có đủ bằng chứng. **Gemini vẫn có thể nhận một cụm thiếu từ mà hệ thống không phát hiện được.** Màn hình luôn hiện từ gốc cùng câu Gemini; loa chỉ đọc câu Gemini.

## Danh sách kiểm thử

Các bài dưới đây kiểm tra **logic**. Tracker, model và Gemini được giả lập ở phần lớn bài; phân đoạn, hub và ghép câu là code thật.

| Tình huống | Kết quả |
|---|---|
| Cùng quỹ đạo ở 10/15/20/30/40 FPS; 60 luồng ảnh không đều mỗi quỹ đạo | PASS: cùng số đoạn. Với FPS đều, start/end lệch tối đa 100 ms. Với ảnh không đều, lệch tối đa 2 lần khoảng ảnh lớn nhất của luồng đó |
| Hai ký hiệu khác nhau; hai lần cùng ký hiệu | PASS |
| UNKNOWN ngắn; UNKNOWN kéo dài giữa hai ký hiệu | PASS: UNKNOWN ngắn không bị đánh dấu; UNKNOWN kéo dài bị đánh dấu và không gọi Gemini |
| Ký thiếu do mất tay; tay đứng yên; hạ tay; cử động khi tay thấp | PASS |
| Mất tay ngắn rồi trở lại; mất tay kéo dài | PASS |
| Ảnh lặp hoặc cũ; sự kiện lặp; câu thứ hai cho cùng cụm; mở phiên mới | PASS |
| Cụm mới khi Gemini chậm; hết hạn; kết quả muộn | PASS: không thay câu, không đọc lại |
| Lỗi khi ghi trace | PASS: không làm dừng nhận diện |
| Cố ý tạo 15 lỗi khác nhau trong code (17 lần thử) | 14 lần đầu: phát hiện 12. Sau khi thêm 2 bài kiểm tra, cả 2 lỗi còn lại và lỗi thứ 15 (bỏ cả hai lớp chống nối chuyển động) đều bị phát hiện |
| Toàn bộ kiểm tra tự động | Xem dòng cuối cùng của phần này |
| Kịch bản kiểm toán trên code mới | FPS: 1 lần gọi model ở cả 6 mức. Thiếu ký hiệu: không gửi Gemini. Kết quả muộn: không dùng (tác vụ giả này không ghi lúc hoàn thành; bài kiểm tra 8,01 giây là bằng chứng chính) |
| HTTP thật, client thật, trace thật; tracker và model giả lập | PASS: nối được trace tới `event_id`; không có token trong trace; client không nhận confidence |
| Phát lại 4 video train qua MediaPipe thật | `stretch`: trước đây 0/4 có đoạn được chốt; sau khi sửa, ít nhất 2 video có đoạn được chốt nhưng **vẫn 0/4 ra từ**. `pad`: 1/4 ra "Cấp cứu", khớp nhãn; không có kết quả trước để so |
| Thời gian xử lý mỗi ảnh | Phân đoạn: 17 → 51 µs; ghi trace: 137 µs (trung vị), khoảng 270 byte mỗi ảnh |

Kết quả toàn bộ kiểm tra tự động: **210/210 PASS (30-11-2026)**

## NOT_RUN

- Người ký thật với camera hoặc robot; chưa có video/log đồng bộ và mốc kết thúc ký do người xem gán.
- Tỉ lệ nhận đúng, bỏ sót, thêm sai, thêm trùng; p50/p95 từ lúc **ký xong** tới lúc hiện trên màn hình.
- Client mới trên Python 3.5.3/ARM, HDMI và loa robot. Kiểm tra cú pháp Python 3.5 không thay được việc chạy thật.
- Gemini và edge-tts thật với cơ chế mới; chất lượng câu Gemini.
- Người ký mới, ngoài dữ liệu train. Hiện chưa có tập kiểm thử độc lập.

## Cách chạy và thử trên camera

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
.\.venv\Scripts\python.exe -m tests.replay_segmentation --select --output logs\sequence_fix_2026_11_29
.\.venv\Scripts\python.exe -m tests.replay_segmentation --output logs\sequence_fix_2026_11_29
.\.venv\Scripts\python.exe -m tests.replay_sequences --output logs\sequence_fix_2026_11_29
```

Ba lệnh phát lại ghi đè kết quả cùng tên, nên hãy dùng thư mục khác nếu cần giữ kết quả này.

1. Khởi động lại server và cài client mới lên robot. Client cũ vẫn nhận được từ và câu, nhưng **có thể không báo cụm thiếu ký hiệu**.
2. Quay video 60 FPS thấy cả người ký và màn hình, và cả giờ trên laptop. Trong `trace.jsonl`, `wall_ms` là giờ laptop. Người xem video gán mốc kết thúc từng ký hiệu.
3. Ghép video với `trace.jsonl` theo `wall_ms`. Ghép `trace.jsonl` với `ui_trace.csv` của robot theo `event_id`. **Không trừ đồng hồ robot (`source_*`, `robot_ms`) với đồng hồ laptop (`mono_ms`, `wall_ms`).**
4. Để so trước và sau một cách công bằng, hãy dùng cùng người ký, cùng danh sách ký hiệu và cùng cách đặt camera.

`trace.jsonl` ghi mã từ và thời gian, không ghi ảnh, landmark, nội dung câu hay token. Tối đa khoảng 50 MB. Mã từ có thể liên quan đến sức khỏe, nên không chia sẻ file này công khai. Mỗi lúc chỉ chạy một server, vì hai server dùng chung file log.
