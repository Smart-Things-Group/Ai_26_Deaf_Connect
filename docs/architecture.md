# Kiến trúc

## Hệ thống đang chạy (cập nhật 07-12-2026)

Mô tả theo mã nguồn ngày 07-12. Chưa kiểm tra lại trên Jetson trong lượt này. "NOT_RUN" nghĩa là chưa thử trên thiết bị thật.

```mermaid
flowchart LR
  subgraph J["Jetson Orin Nano"]
    CAMC["deafconnect-camera<br/>yanshee_client --no-ui<br/>webcam USB → xoay/cắt → JPEG 30 ảnh/s"]
    subgraph S["deafconnect-server (python -m server, cổng 8090)"]
      API["http_api.py"] --> HUB["hub.py<br/>1 ô chờ ảnh, 1 luồng nhận diện"]
      HUB --> REC["MediaPipe Hands (mọi ảnh)<br/>+ Pose Lite (mẫu 100 ms)<br/>→ RollingDecoder A5"]
      REC --> COMP["composer.py<br/>ghép câu: Gemini assist → câu mẫu → nối từ"]
      COMP --> TTS["Giọng đọc NOVA hoặc Edge"]
      HUB --> LOG["logs/: server.log, trace.jsonl,<br/>recognized.csv"]
    end
    CAMC -->|"POST /v1/sessions/{id}/frames"| API
  end
  subgraph P["Điện thoại (WiFi DeafConnect)"]
    WV["App android_webview<br/>DeafSpeech: Mic + giọng Android"] --> WEB["Trang web (web/)<br/>poll /web/state 100 ms<br/>xem /web/preview.mjpg"]
  end
  WEB <-->|"HTTP 192.168.50.1:8090"| API
```

### Thành phần

| Phần | Vai trò | Trạng thái |
|---|---|---|
| `server/` | API, nhận diện, ghép câu, giọng đọc, phục vụ web. Chạy bằng systemd `deafconnect-server` (`install_autostart.sh`) | Chạy được |
| `yanshee_client/` (`--no-ui`) | Đọc webcam USB, xoay/cắt khung (`config.web.json`: `frame`, `rotate`, `upside_down`), gửi ảnh lên server | Chạy được; **hướng xoay webcam chưa đúng** (chọn bằng `camera_snapshot`) |
| `web/` | Giao diện theo các màn S01–S11 của Android (bảng dưới). Dữ liệu hội thoại lưu trong trình duyệt (`localStorage`) | Chạy trong Chrome; trên điện thoại **chưa xác nhận** |
| `android_webview/` | App mở `http://192.168.50.1:8090`, có cầu `DeafSpeech` (Mic bằng SpeechRecognizer, Phát bằng giọng Android). Bản 0.2 thêm `status()`/`canSpeak()` và bật gỡ lỗi WebView ở bản debug | Mic, Phát, Lịch sử và Câu nhanh **chưa chạy trên máy thật** (đang chẩn đoán) |
| `network/` | WiFi AP "DeafConnect" | Ổn định 30 phút: NOT_RUN |

### Nhận diện (model `k12_a5`, mặc định)

1. MediaPipe Hands chạy trên mọi ảnh. Bộ quét lấy một mẫu mỗi 100 ms, và Pose Lite chỉ chạy ở các mẫu này.
2. `RollingDecoder` chạy mỗi 0,15 s:
   - chấm các cửa sổ 0,4 / 0,6 / 0,8 / 1,1 / 1,5 / 2,0 s, chỉ những cửa sổ có ít nhất 3 mẫu, thấy tay và thấy hai vai;
   - lấy trung bình điểm 12 ký hiệu (UNKNOWN bị bỏ);
   - so ký hiệu có điểm cao nhất với ngưỡng của nó, lấy từ metadata đã khóa hash: **0,7 cho cả 12 ký hiệu** (chủ dự án, tối 07-12).

   - Luật riêng của K12: nhận ngay nếu một cửa sổ ≥ 1,1 s đạt ≥ 0,9.
   - `--scanner` không có tác dụng với A5.
3. Một từ chỉ hiện sau 5 bước ổn định (khoảng 0,75 s). Sau K12, K01 và K10 bị chặn cho tới khi có 2 bước trống.
4. Composer đóng cụm khi nghỉ 2 s, đủ 8 từ hoặc bị gián đoạn, rồi tạo câu:
   - **Gemini assist** nhận top-3 ứng viên của mỗi từ và chờ tối đa 9 s. Không được đổi từ có điểm ≥ 0,9.
   - Nếu không dùng được Gemini: dùng câu mẫu; nếu không có câu mẫu: nối nguyên các từ.
5. Web nhận sự kiện `word` và `sentence`, chỉ có chữ tiếng Việt. Giao diện không hiện điểm.

### Model `k16_a6` (16 từ, chỉ chạy khi chọn)

Từ 11-12-2026 (chủ dự án duyệt), chạy bằng `python -m server --model k16_a6`. **A5 vẫn là mặc định.**

- 16 từ: K01–K17 trừ K08 (không có "Chữ viết"). 5 từ mới: Nôn ói, Ho, Tiêu chảy, Sổ mũi, Mệt mỏi.
- Đặc trưng: 197 số của A5 cộng 120 số đầu ngón (`server/recognition/pose_a6.py`, trùng từng số với code lúc train).
- Ngưỡng: Nguy hiểm (K04) 0,8, 15 từ còn lại 0,7 (chủ dự án 11-12), khoá trong `k16_a6/candidate_metadata.json`.
- Bộ quét, luật K12 và composer giống A5. Câu mẫu, Gemini và chân trang web chỉ dùng các từ của model đang chạy.
- Kết quả và giới hạn: [round6_2026_12_10/result.md](evidence/round6_2026_12_10/result.md). Chưa đo Jetson, chưa ký thật.

### Đọc điểm nhận diện trên Jetson

Từ 07-12, log ghi **tên ký hiệu** kèm điểm, có cả những lần **bị loại**: ký hiệu có điểm cao nhất nhưng dưới ngưỡng, điểm ≥ 0,3. Chỉ ghi thêm, không đổi từ hiện ra.

- Xem trực tiếp: `journalctl -u deafconnect-server -f`
  - `NHẬN Khó thở 0.72 (ngưỡng 0.60) | Khó thở 0.72; Đau bụng 0.18; Tôi 0.05`
  - `LOẠI Tôi 0.44 < ngưỡng 0.50 trong 0.9 s (6 bước) | Đau bụng 0.31; Chữ viết 0.12`
- Mở bằng bảng tính: `logs/recognized.csv`
  - `kind=word`: từ hiện ra.
  - `kind=rejected`: lần bị loại; `confidence` là điểm cao nhất của lần đó.
  - Cột `candidates_named` (top-3 theo tên) và `threshold`.
  - File có tiêu đề cũ được đổi tên thành `recognized.old.csv`.
- Chi tiết từng bước 0,15 s: `logs/trace.jsonl`, các sự kiện `step` và `near_miss`.

### Giao diện web so với bảng màn hình Android

| Màn | Có trong web | Còn thiếu / chưa xác nhận |
|---|---|---|
| S01 Trang chủ | Hội thoại, Câu nhanh, Lịch sử; dòng chẩn đoán cuối trang (bản web/app, giọng đọc, Mic, lưu trữ, lỗi gần nhất) | — |
| S02 Hội thoại | Lượt mới nhất và các lượt trước; Ký hiệu, Nhập chữ (≤ 500 ký tự, chỉ Chốt mới lưu), Mic, Câu nhanh; menu: tự phát, kết thúc phiên | Mic và Phát trên máy thật |
| Nhận diện ký hiệu | Thứ tự như Android: tiêu đề, hướng dẫn, camera, trạng thái, dòng từ, khối Phiên dịch (khi có câu), VỀ HỘI THOẠI. Từ 08-12 (bản web 2026-12-08a): cùng màu với các màn khác; nhãn sẵn sàng trên camera (đỏ: lỗi/chưa kết nối, cam: chưa ký được, xanh lá: bắt đầu ký, xanh: đang ghi nhận, xanh dương: đã nhận) theo `phase`/`hands_visible`; FPS camera và FPS xử lý (`camera_fps`, `processed_fps` của `/web/state`, cam khi xử lý < 12); nút đổi camera trước/sau. Màn ngang ≥ 960 px: camera trái, chữ phải; Full HD phóng 1,35 lần. Mỗi lần mở màn bắt đầu trống | Camera là webcam USB của Jetson qua HTTP: nút đổi camera chỉ báo không đổi được. Đổi camera thật chỉ ở `?camera=phone` (HTTPS) hoặc `?camera=browser`; chưa thử trên điện thoại |
| Duyệt kết quả ký | Câu dự đoán, "Ký hiệu đã nhận: …"; Dùng câu này / Xem lại (avatar, thay hộp Sửa câu 29-12) / Bỏ kết quả / Bỏ ký hiệu cuối | Không có "Xem tất cả" (chủ dự án 07-12: không cần) |
| S09 Câu nhanh | Tìm, 5 bối cảnh, câu mẫu (2 câu mỗi bối cảnh), câu cá nhân | — |
| S10 Câu cá nhân | Ô nhập, đếm ký tự /300, Lưu, Hủy (xác nhận khi bỏ thay đổi), Sửa/Xóa dưới mỗi câu | — |
| S11 Đối diện | Chữ xoay 180°, Phát lại | — |
| S04 → S05 Lịch sử | Thời gian, trạng thái, số lượt, câu cuối; mở phiên đang mở; xem từng lượt (người nói, nguồn, giờ); xóa có xác nhận | Chỉ lưu trên từng máy |

**Phát:** dùng giọng Android nếu máy có tiếng Việt. Nếu không, dùng giọng server qua `/v1/voice/say`. Từ 07-12, endpoint này nhận yêu cầu HTTP từ mạng `--trust-web-network`; trước đó nó trả 403 cho mọi máy khác ngoài Jetson. Phiên camera điện thoại vẫn bắt buộc HTTPS.

## Kiến trúc gốc (robot Yanshee + laptop, trước khi chuyển sang Jetson)

```mermaid
flowchart LR
  subgraph R["Yanshee (Python 3.5)"]
    CAM["Luồng camera"] -->|"ảnh mới thay ảnh cũ"| SLOT["Ô chứa 1 ảnh"]
    SLOT --> NET["Luồng mạng<br/>JPEG, tự kết nối lại"]
    NET --> STATE["AppState<br/>chống trùng event_id"]
    STATE -->|"đọc mỗi 100 ms"| UI["Tkinter (main thread)<br/>HDMI"]
    NET --> AQ["Hàng đợi 3 câu"] --> AUD["Luồng âm thanh<br/>mpg123"]
  end
  subgraph L["Laptop (Python 3.12)"]
    API["Luồng HTTP"] --> BOX["Ô chứa 1 ảnh"]
    BOX --> REC["Luồng nhận diện duy nhất<br/>MediaPipe → phân đoạn → 30 mẫu → ONNX → gom từ"]
    REC -->|"cụm ≥ 2 từ, không chờ"| GEM["Luồng Gemini"] -->|"câu, hoặc bị từ chối"| REC
    REC --> EV["Tối đa 50 sự kiện gần nhất"] --> API
    TTS["Luồng TTS<br/>edge-tts + cache"] --> API
  end
  NET <-->|"HTTP trong LAN"| API
  AUD -->|"tải MP3"| API
```

Khi một phần bị chậm:
- **Nhận diện chậm:** ảnh cũ đang chờ bị ảnh mới thay thế; yêu cầu HTTP không phải chờ MediaPipe.
- **TTS chậm hoặc lỗi:** chữ vẫn hiện. Âm thanh của từ cố định được thử lại sau 60 giây; câu mới được thử tối đa 2 lần và được tạo trước từ cố định; robot thử tải lại cho đến khi lượt đọc hết hạn (mặc định 8 giây).
- **Gemini chậm hoặc lỗi:** nhận diện vẫn chạy. Quá 6 giây thì dùng nguyên các từ, và câu trả lời đến muộn bị bỏ. Các câu luôn được gửi theo thứ tự ký.
- **Mạng chậm:** luồng camera vẫn chạy, và ảnh quá 500 ms bị bỏ.

## Module

| Server | Việc |
|---|---|
| `recognition/landmarks.py` | JPEG → RGB → MediaPipe → 126 giá trị; tính chuyển động |
| `recognition/horizon_segmenter.py` | Phân đoạn đang dùng: đo chuyển động trong khoảng thời gian cố định, có mã đoạn và bằng chứng đang ký |
| `recognition/segmenter.py` | Các giới hạn thời gian dùng chung. Bản port từ `VslOnlineSignSegmenter.java`, giữ để đối chiếu và so trước/sau |
| `trace.py` | Trace JSON để truy nguyên; lỗi trace không ảnh hưởng tới nhận diện |
| `recognition/resampler.py` | Lấy mẫu cho `sign_candidate`, port từ `SignRegionResampler.java` |
| `recognition/k12_sampler.py` | Lấy mẫu cho K12, port từ hàm `sample()` trong `k12_candidate.py` |
| `recognition/classifier.py` | Kiểm tra hash, metadata và tensor mẫu; chạy ONNX; luật quyết định riêng của từng model |
| `recognition/rolling_decoder.py` | Bộ quét cửa sổ bắt buộc của V11, port từ `k12_demo_replay.py` và `K12RollingRecognizer.java` |
| `recognition/rolling_recognizer.py` | Luồng camera của V11: đổi khung, lấy khoảng 10 mẫu/giây, báo chuyển động ký không ra từ. Xem [k12_v11.md](k12_v11.md) |
| `recognition/hand_policy.py` | Luật tay bắt buộc của V9b và V11, port từ `k12_v4.py`, `k12_v5.py`, `k12_v6.py` |
| `language/composer.py` | Gom từ thành cụm, giữ đúng thứ tự, xử lý quá hạn và gián đoạn |
| `language/templates.py` | Mẫu câu đã duyệt, gộp từ lặp liền nhau |
| `language/gemini.py` | Gọi Gemini cho cụm không khớp mẫu và kiểm tra câu trả về |
| `recognition/recognizer.py` | Nối các bước cho một luồng camera, xử lý gián đoạn |
| `recognition/hub.py` | Phiên kết nối, ô chứa ảnh, sự kiện |
| `api/http_api.py`, `speech/tts.py` | API và âm thanh |
| `config.py` | Cấu hình laptop |
| `tools/` | Kiểm tra model, đóng gói client, tạo cấu hình cho robot |
| `models/` | Model SIGN, file MediaPipe và danh sách hash |

| Client | Việc |
|---|---|
| `camera.py`, `net.py`, `audio.py` | Bốn luồng riêng: camera, nén ảnh, mạng, âm thanh. Trong lúc gửi một ảnh, luồng nén chuẩn bị sẵn tối đa một ảnh tiếp theo |
| `state.py`, `ui.py` | Trạng thái chung và giao diện |
| `main.py`, `check_env.py`, `config.py`, `log.py` | Khởi động, kiểm tra môi trường, cấu hình, log an toàn với terminal ASCII |

## Khi nào một vùng ký được chấp nhận

**Phần này áp dụng cho các model trước V11.** V11 quyết định từ bằng bộ quét cửa sổ; bộ tách đoạn chỉ dùng để cảnh báo thiếu ký hiệu. Xem [k12_v11.md](k12_v11.md).

Chuyển động được đo so với tư thế **100 ms trước**. Tay chỉ được coi là yên khi không lệch quá 0,007 trong cả **50 ms** gần nhất. Nếu không đủ bằng chứng, trạng thái là `insufficient`, không phải đứng yên. Xem [sequence_handoff.md](sequence_handoff.md).

1. Bắt đầu khi có ít nhất 2 mẫu liên tiếp với chuyển động ≥ 0,014, tay đã rời tư thế cũ và vẫn tiếp tục di chuyển. Vùng ký bắt đầu khoảng 100 ms trước mẫu chuyển động đầu tiên, ở một ảnh thật.
2. Kết thúc khi xảy ra **một** trong hai trường hợp, và tay phải nhìn thấy được:
   - Tay yên ít nhất 250 ms với ít nhất 2 mẫu, tính từ mẫu yên đầu tiên.
   - Tay nghỉ ngắn ít nhất 120 ms với ít nhất 2 mẫu, sau đó có 2 mẫu chuyển động mới (ký liên tiếp).
3. Vùng ký phải dài ít nhất 350 ms, có ít nhất 3 mẫu thấy tay và ít nhất 5 trong 30 mẫu đưa vào model có tay.
4. Riêng V9b, trước khi quyết định: lật tọa độ nếu tay Left giơ lên còn tay Right buông nghỉ. Nếu sau đó cả hai tay đều giơ, chấm thêm bản lật gương và giữ chiều có xác suất ký hiệu cao hơn.
5. Nhãn là argmax. Với K12, ký hiệu dưới ngưỡng đã khóa (V2, V4 và V9b: 0,6; V3: 0,5) trở thành UNKNOWN. UNKNOWN và kết quả trễ quá 1,5 giây không tạo sự kiện.

Các tình huống sau chỉ **hủy** vùng ký, không bao giờ hoàn tất nó: mất tay từ 750 ms, mất ảnh quá 500 ms
(tính theo timestamp robot hoặc theo thời gian server không nhận ảnh), vùng dài quá 8 giây, lỗi xử lý, phiên mới.

**Khác Java:** cách đo chuyển động và điều kiện bắt đầu nêu trên. Ngoài ra, sau mỗi lần gián đoạn hoặc khi mở phiên mới, nếu ảnh đầu tiên đã thấy tay thì server chờ một nhịp nghỉ rồi mới nhận ký hiệu.
Nhờ vậy, đoạn cuối của một ký hiệu bị cắt ngang không được nhận thành một ký hiệu đầy đủ.
Java chỉ yêu cầu nhịp nghỉ này khi đã có vùng ký dở dang. Quy tắc này nằm trong `recognition/recognizer.py`.

## K12 khác SIGN candidate ở đâu

| | SIGN candidate | K12 |
|---|---|---|
| Đầu ra | Log xác suất, 3 lớp | Logit, 13 lớp |
| Quyết định | Argmax | Argmax, kèm ngưỡng đã khóa |
| Vùng có từ 30 ảnh | 30 ảnh khác nhau | Ảnh thật gần mốc nhất, có thể lặp ảnh |
| Nội suy | 250 ms giữa hai ảnh liền kề, 150 ms nếu có mẫu mất tay | Luôn tối đa 150 ms |
| Kết quả | Câu hoàn chỉnh | Từ, cần ghép câu |

Vùng ký lúc train K12 được con người xác nhận. Server vẫn dùng `VslOnlineSignSegmenter` để tự tìm vùng ký. Hai cách này **không khớp nhau**;
kết quả so sánh nằm trong `test_report.md`. Metadata ghi MediaPipe chạy trên mọi ảnh của video; server chỉ xử lý các ảnh nhận kịp.

## Chỗ tài liệu và mã nguồn bàn giao khác nhau (SIGN candidate)

| Nội dung | Khác nhau thế nào | Cách xử lý và lý do |
|---|---|---|
| Tay trái/phải | Metadata và chú thích Python gọi là tay trái/phải **của người ký**. Java, Python và `landmark_config.json` đều dùng thẳng `categoryName` | Dùng thẳng `categoryName`, không đổi bên. Chưa xác minh tên này có đúng là tay của người ký không |
| Nội suy | `g01_g02_sign_sampler.py` mặc định 150 ms. Java và metadata dùng 250 ms (hai mẫu liền kề) hoặc 150 ms (có mẫu mất tay ở giữa) | Theo Java và metadata, vì đây là bản đi cùng SIGN candidate |
| Vùng có từ 30 mẫu | Python chọn theo chỉ số ảnh; Java chọn mẫu khác nhau gần mốc thời gian nhất | Theo Java, vì ảnh camera không đều nhau |
| Làm tròn | Python `np.rint`; Java `Math.round` | Theo Java |
| Tay không đủ 21 điểm | Java bỏ qua; Python không kiểm tra | Theo Java |
| So sánh ngưỡng | Java so sánh số float32; bản v0.1 so sánh bằng double | Dùng float32. Khi thử dùng double, kiểm tra đối chiếu với Java thất bại |
| UNKNOWN | Metadata ghi `NO_CONVERSATION_TURN`; Java dùng chuỗi rỗng | Không tạo sự kiện nên không dùng chuỗi nào |
| Xác suất | README dùng `exp(output)`; Java dùng softmax | Dùng softmax như Java. Output là log xác suất nên hai cách tương đương |
| Model mobile | Dùng logit thô và ngưỡng 0,34 | Không dùng cho server; chỉ kiểm tra tensor mẫu |
| Nhịp lấy mẫu | Android đặt giới hạn 25 ms, nhưng log thiết bị có trung vị 176 ms | Dùng 25 ms như mã nguồn. Ảnh hưởng của nhịp ảnh nằm trong `test_report.md` |

Một số script Python bàn giao import module ngoài gói (`AI_edge...`, `controlled_sign_ablation`, `verify_sign_pilot_capture`),
nên không chạy độc lập được. Server không import các script này.

## So với gói v0.1

Gói v0.1 được dùng để tham khảo. Các lỗi sau không còn trong bản mới:
- Server chỉ có một luồng: một kết nối treo, hoặc việc tạo phiên, có thể chặn mọi yêu cầu khác.
- Nhận diện chạy ngay trong yêu cầu HTTP, nên mạng phải chờ MediaPipe.
- Ngưỡng được so sánh bằng double thay vì float32.
- Vùng ký dở không bị hủy cho đến khi có ảnh tiếp theo.
- Nếu tạo MP3 lỗi, server không thử lại cho tới lần khởi động sau.
- Camera bị ngắt thì phải mở lại ứng dụng.
- Token nằm trong `config.json` của gói zip.
