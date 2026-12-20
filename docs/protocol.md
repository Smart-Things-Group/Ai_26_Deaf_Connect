# Giao thức robot ↔ laptop (phiên bản 2)

HTTP/1.1 trong mạng LAN, giữ kết nối giữa các yêu cầu. Nội dung JSON dùng UTF-8.
Trừ `/v1/health`, mọi yêu cầu phải có `Authorization: Bearer <token>`.

**Chế độ đa phiên opt-in (`--multi-session`):** quy tắc token chung ở trên vẫn áp dụng cho camera USB và API quản trị. Website điện thoại gọi `POST /v1/phone-sessions` từ đúng origin HTTPS của server IP, nhận `session_id` và `session_token` ngẫu nhiên. Các yêu cầu `/v1/sessions/{id}/frames`, `/events` và `DELETE` của điện thoại dùng token riêng đó; token phiên A không truy cập được phiên B. Server chỉ chấp nhận cấp phiên từ địa chỉ mạng riêng/loopback với Host là IP hoặc localhost; mạng riêng cần TLS thật. Camera điện thoại không nhận MP3 từ server trong bản pilot này. `/web/state` và `/web/preview.mjpg` chỉ phản ánh phiên camera USB, không hiển thị phiên điện thoại. Chế độ cũ giữ nguyên khi không bật `--multi-session`.

| Yêu cầu | Kết quả |
|---|---|
| `GET /v1/health` | 200 `{"status":"ok","protocol":2}` |
| `POST /v1/sessions` với `{"client_id":"..."}` (1–64 ký tự) | 201 `{"session_id":"..."}` |
| `POST /v1/phone-sessions` (chỉ khi bật đa phiên), cùng body, từ website cùng origin HTTPS | 201 `{"session_id":"...","session_token":"..."}`; token chỉ trả một lần, không ghi log |
| `POST /v1/sessions/{id}/frames?after=N` với JPEG | 200, trạng thái và sự kiện |
| `GET /v1/sessions/{id}/events?after=N` | 200, trạng thái và sự kiện. Client gọi khi không có ảnh mới |
| `DELETE /v1/sessions/{id}` | 200, giải phóng phiên khi client thoát |
| `GET /v1/audio/{id}.mp3`, lấy đường dẫn từ sự kiện | 200 `audio/mpeg`; 503 nếu đang tạo; 404 nếu không có hoặc không tạo được |
| `GET /web/features.json` | 200 `{"extras":bool,"offline_voice":bool,"offline_stt":bool}`; website dùng để hiện hoặc ẩn hai thẻ và chọn cách nghe Mic |
| `POST /v1/signs/gloss` (chỉ khi `--extras`) | 200, danh sách ký hiệu hoặc lý do từ chối và từ gây lỗi |
| `POST /v1/voice/offline` (chỉ khi `--extras`) | 200, âm thanh tạo tại server; không ghi nội dung vào log, không bao giờ dùng giọng cloud |
| `POST /v1/voice/say` | 200, `X-Voice: offline` (WAV, khi `--extras` và đã nạp giọng), nếu không thì `nova` hoặc `edge` (MP3, cần Internet) |
| `POST /v1/speech/recognize` (chỉ khi `--extras`) | Thân: PCM int16 một kênh, tối đa 12 s, header `X-Sample-Rate` 8000–48000. 200 `{"text":...}` (rỗng nếu không có giọng người); 429 bận; 503 chưa nạp. Không lưu, không ghi log |

## Khung xương xem trước (17-12-2026)

Trạng thái `/web/state` và phản hồi `/events`/`frames` có thêm `skeleton`: `null` khi chưa có dữ liệu hoặc ảnh đã quá 500 ms, còn lại là `{width, height, frame_seq, age_ms, hands, pose}`. `width/height` là kích thước ảnh gửi vào server; tọa độ chuẩn hóa `[x,y]` chưa lật gương, chưa đổi sang khung train. `hands` chứa tối đa hai danh sách 21 điểm; `pose` chứa 33 điểm hoặc `null` ở điểm không đủ visibility/presence 0,5, hoặc `[]` nếu model không có Pose/không có Pose mới trong 250 ms. Pose tái sử dụng nhịp lấy mẫu nhận diện; không thêm lần suy luận. `age_ms` tính từ lúc server nhận ảnh, client trừ thêm thời gian truyền trước khi đặt hạn xóa. `frame_seq` xác định ảnh được xử lý, không phải số thứ tự MJPEG; hai luồng không bảo đảm đồng bộ từng ảnh.

Khung xương tách theo phiên và tuân theo quyền truy cập sẵn có của trạng thái/ảnh xem trước; `/web/state` vẫn chỉ xem phiên USB. Không lưu điểm ra đĩa hoặc trace. Client cũ có thể bỏ qua trường mới.

## Gửi ảnh

JPEG 640×480 từ webcam ngang hoặc 480×640 từ điện thoại dọc, tối đa 1.000.000 byte, không lật gương.

| Header | Ý nghĩa |
|---|---|
| `X-Frame-Seq` | Số thứ tự ảnh, tăng dần, kể cả khi camera mở lại |
| `X-Capture-Ms` | `time.monotonic()` của robot ngay sau khi đọc ảnh, tính bằng ms |
| `X-Frame-Age-Ms` | Tuổi ảnh khi bắt đầu gửi, robot tự tính bằng đồng hồ của mình |

Trường `frame` trong kết quả:

| Giá trị | Ý nghĩa |
|---|---|
| `queued` | Đã đưa vào ô chờ. Ảnh này vẫn có thể bị ảnh mới hơn thay thế |
| `skipped` | Đến sớm hơn `sample_interval_ms` (mặc định 25) |
| `duplicate` | Số thứ tự hoặc timestamp trùng hoặc cũ; không xử lý lại |
| `stale` | Tuổi ảnh cộng thời gian nhận trên server vượt quá 500 ms |

## Trạng thái và sự kiện

```json
{
  "frame": "queued",
  "phase": "in_motion",
  "hands_visible": true,
  "phrases": [{"phrase": 1, "state": "pending", "incomplete": false}],
  "events": [{
    "event_id": "<session_id>:3",
    "cursor": 3,
    "kind": "sentence",
    "phrase": 1,
    "text": "Tôi bị đau bụng.",
    "words": ["Tôi", "Đau bụng"],
    "source": "gemini",
    "incomplete": false, "gaps": [], "segments": [3, 4],
    "audio": "/v1/audio/<id>.mp3",
    "start_ms": 120500, "boundary_ms": 121300, "ready_ms": 121560,
    "age_ms": 12
  }]
}
```

- **`frame`** chỉ có khi gửi ảnh. Kết quả không chứa độ tin cậy của model.
- **`kind`**: `word` hiện ngay và có `audio: null`; `sentence` được hiện và đọc.
- **`phrase`**: số của cụm từ. Câu thay thế các từ đang hiện của **cùng** cụm; với SIGN candidate, giá trị này là `null`. Số bắt đầu lại từ 1 ở mỗi phiên, nên client quản lý theo `(phiên, phrase)`. Khi mở phiên mới, client chuyển các từ chưa thành câu vào lịch sử, báo có thể thiếu từ và không đọc chúng.
- **`words`**: các từ gốc, kể cả từ lặp. Client luôn hiện chúng bên dưới câu Gemini và câu mẫu. Client cũ không biết `template` nên **không hiện từ gốc** cho câu mẫu.
- **`source`**: `model` (từ hoặc câu trực tiếp từ model), `word` (cụm một từ không có mẫu hoặc bị thiếu), `template` (câu theo mẫu trên laptop), `gemini`, `words` (nguyên các từ), hoặc `interrupted` (nguyên các từ của cụm bị gián đoạn).
- **`phrases`**: các cụm **chưa thành câu**: `receiving` (đang nhận) hoặc `pending` (đã đóng, đang chờ). Client chỉ dùng để cập nhật cụm đang có, không tạo hay mở lại cụm.
- **`incomplete`**, **`gaps`**: cụm có thể thiếu ký hiệu, kèm `segment` và `reason` của từng chỗ thiếu. `gaps` có thể rỗng khi cả luồng ảnh bị gián đoạn. Cụm thiếu luôn giữ các từ gốc, không gọi Gemini; phần đọc có thêm "Chưa nhận đủ."
- **V11:** `reason` có thể là `no_word` (có chuyển động ký nhưng không ra từ). Mã đoạn trong `segments` là đoạn chuyển động trùng thời gian với từ; hai từ có thể cùng mã, và `0` nghĩa là không tìm thấy đoạn. `boundary_ms` là lúc cuối cùng còn thấy nhãn trước khi từ hiện, **không phải lúc ký xong**.
- **`segments`**: mã đoạn của từng từ, dùng để tra trong trace. Mã có thể bắt đầu lại từ 1 trong cùng phiên nếu server phải tạo lại bộ nhận diện sau lỗi.
- Mỗi cặp `(phiên, phrase)` chỉ có một câu. Client bỏ qua câu thứ hai hoặc từ đến sau câu, kể cả khi `event_id` mới.
- Các trường này được thêm vào phiên bản 2; client cũ bỏ qua chúng nên **có thể không báo cụm thiếu ký hiệu**.
- **`audio`** có thể là `null` khi chạy server với `--no-tts`.
- **`after`** là `cursor` lớn nhất client đã nhận. Server gửi lại mọi sự kiện mới hơn `after`, nên mất phản hồi không làm mất câu. Server chỉ giữ 50 sự kiện gần nhất.
- **`event_id`** không trùng, kể cả sau khi server khởi động lại. Client bỏ qua ID đã nhận, nên việc gửi lại không làm lặp chữ hay tiếng. Ký lại cùng câu sẽ tạo ID mới và vẫn hiện.
- Với câu, `start_ms` lấy từ từ đầu tiên; `boundary_ms` và `ready_ms` lấy từ từ cuối cùng.
- **`start_ms`, `boundary_ms`, `ready_ms`** dùng **đồng hồ robot**, vì lấy từ `X-Capture-Ms`. `boundary_ms` là mốc tay bắt đầu nghỉ; `ready_ms` là mốc có đủ bằng chứng để chốt vùng ký.
- **`age_ms`** là tuổi sự kiện theo **đồng hồ laptop**. Client cộng thêm thời gian một vòng gửi–nhận. Vì vậy, client có thể bỏ câu đã quá cũ mà không phải trừ timestamp của hai máy cho nhau.

## Lỗi

| Mã | Ý nghĩa | Client làm gì |
|---|---|---|
| 400, 413 | Yêu cầu sai hoặc quá lớn | Báo mất kết nối, bỏ ảnh đó rồi thử lại |
| 401 | Sai token | Báo lỗi token, tiếp tục thử lại |
| 404 | Sai đường dẫn | Báo mất kết nối, thử lại |
| 409 | Phiên đã hết hiệu lực, ví dụ server khởi động lại | Mở phiên mới. Vùng ký dở không được nối tiếp |
| 423 | Robot khác đang kết nối; phiên được nhường lại sau 5 giây không hoạt động | Tự thử lại |
| 500 | Lỗi server | Báo mất kết nối, thử lại |
| 503 | Âm thanh chưa sẵn sàng | Thử lại cho tới khi lượt đọc hết hạn |

Client không gửi lại ảnh bị lỗi; nó đợi rồi gửi ảnh mới nhất. Thời gian chờ giữa các lần thử tăng từ 0,2 đến 3 giây.
Nếu ảnh không giải mã được hoặc sai kích thước, server bỏ ảnh đó và ghi `bad_frame` vào log, vì ảnh được giải mã ở luồng nhận diện sau khi đã trả lời client.
Server nhận tối đa 16 kết nối cùng lúc và đóng kết nối không hoạt động sau 10 giây.
