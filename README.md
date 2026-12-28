# Demo K12 trên Jetson / laptop: giao diện web (DeafConnect)

**Trạng thái:** ACTIVE, bản demo, không phải sản phẩm. **Nguồn:** [quyết định chủ dự án 02-12 và 06-12-2026](../docs/project/decisions.md). **Phụ trách:** chủ dự án / Claude / Codex. **Cập nhật:** 07-12-2026.
**Mục đích:** chạy nhận diện 12 ký hiệu (V11) trên Jetson Orin Nano hoặc laptop, hiển thị bằng trang web giống app Android. App Android giữ nguyên.
**Giới hạn bằng chứng:** chỉ đã chạy trên laptop Windows với clip video thay camera. **Chưa chạy trên Jetson, chưa ký thật trước webcam (NOT_RUN).** Gate harness chưa mở và không đổi.

Thư mục này được chép từ `../../Server_Yanshe` ngày 02-12-2026 (phần robot Yanshee bên dưới giữ nguyên để tham khảo). Thay đổi so với bản gốc:
`web/` (giao diện), route `/`, `/web/*` trong `server/api/http_api.py`, `Hub.watch()`/`latest_frame()` trong `server/recognition/hub.py`,
`--web` trong `server/tools/create_client_config.py`, `start_demo.sh`, `start_demo.ps1`, `tests/test_web.py`, và hai đường dẫn tới DeafConnect trong `tests/`.

**06-12 — nhiều phiên và giao diện mới:** [thử nghiệm khả thi tách hai phiên và bản xem trước giao diện](docs/evidence/web_multi_session_spike_2026_12_06/README.md). Trước khi chủ dự án duyệt mở rộng phạm vi, hai bài test spike PASS với tracker/model giả lập; mã chạy chưa đổi.

**Sau khi chủ dự án duyệt mở rộng ngoại lệ trước gate:** mã server/website/WebView đã có chế độ đa phiên **opt-in**, mặc định demo cũ không đổi. Hai phiên điện thoại được tách trong unit test HTTP; phiên USB được xem riêng trên kiosk. Chưa chạy trên Jetson/điện thoại thật, chưa đo tải, chưa bật trên hệ thống đang phục vụ. WebView nhận camera chỉ từ URL HTTPS tin cậy; bản HTTP IP cũ tiếp tục xem camera USB. Xem [giao thức](docs/protocol.md) và [bằng chứng triển khai](docs/evidence/web_multi_session_spike_2026_12_06/README.md).

### Chạy pilot đa phiên qua HTTPS (chỉ sau khi cấu hình máy thử)

**Khung xương camera 17-12-2026:** màn nhận diện web vẽ bàn tay và Pose từ kết quả MediaPipe sẵn có của đúng phiên, không chạy thêm model. Model chỉ có tay không vẽ thân người. Nét vẽ theo ảnh lật gương/camera sau và vùng cắt giữa của camera điện thoại; điểm Pose có visibility/presence dưới 0,5 không được vẽ. Dữ liệu khung xương hết hạn sau 500 ms tính từ lúc server nhận ảnh; mất kết nối hoặc rời màn nhận diện sẽ xóa lớp vẽ. Ảnh xem trước và điểm nhận diện đi qua hai luồng nên có thể lệch khi chuyển động nhanh, chưa đo độ lệch thực tế. Chỉ giữ điểm trong bộ nhớ phiên, không ghi thêm ảnh/landmark vào log. Chi tiết trường `skeleton` ở [giao thức](docs/protocol.md).

Kiểm tra thay đổi này: Python `tests.test_skeleton`, `tests.test_web`, `tests.test_hub`, `tests.test_multi_session`; Node `tests/skeleton.test.js`, `tests/web_sign_reset.test.js`; Chrome headless khổ 390×844 đã vẽ và xóa nét với dữ liệu giả lập, không có lỗi JavaScript. Chưa triển khai lên Jetson hoặc xác nhận camera/người ký thật; gate không đổi. Mã web có mã phiên bản `2026-12-17-skeleton`.

1. Trên máy điều hành có `cryptography`, tạo CA và chứng chỉ server IP bằng `python -m server.tools.create_local_tls --server-ip 192.168.50.1`. File riêng nằm trong `dist/private/tls/` (đã bị Git bỏ qua). Giữ `ca.key` **ngoài Jetson**; chỉ chép `server.crt`/`server.key` lên Jetson. Cài **chỉ** `ca.crt` làm CA tin cậy trên từng điện thoại thử nghiệm, kiểm tra SHA256 của `ca.crt` trước khi cài. Không bỏ qua cảnh báo chứng chỉ trong trình duyệt.
2. Trên Jetson, chạy `./start_https.sh` (chạy ngay, Ctrl+C để tắt) hoặc `sudo ./start_https.sh --install` (tự chạy mỗi khi bật máy; gỡ bằng `--remove`). Script chạy server 8443 đa phiên `--max-sessions 3`, `--public-view`, chứng chỉ trong `dist/private/tls/`; chọn model bằng `MODEL=k16_a6 ./start_https.sh`. `3` là giới hạn thử, chưa phải năng lực đã đo. Server 8090 (app WebView, màn Jetson) không bị đổi và chạy song song được; hai server cùng tranh CPU/GPU nên xem số FPS "xử lý" (cần ≥ 12) trên màn ký.
3. Tạo config camera USB HTTPS: `python -m server.tools.create_client_config --server-ip 127.0.0.1 --web --port 8443 --https --tls-ca-file /duong/dan/ca.crt --frame rotated`, rồi chạy `python -m yanshee_client --no-ui --config dist/private/config.web.json`. Chứng chỉ server được tạo cho cả `192.168.50.1` và `127.0.0.1`.
4. Kiosk USB mở `https://127.0.0.1:8443/` (máy kiosk cũng cần tin CA). Website trên từng điện thoại mở `https://192.168.50.1:8443/?camera=phone`; WebView riêng nhập URL tương tự bằng nhấn giữ nút Quay lại. Mỗi điện thoại phải cho phép camera. Nếu HTTPS/camera không sẵn sàng, giao diện báo lỗi và không gửi ảnh.

**Demo ký bằng camera điện thoại qua 8443 (tóm tắt 11-12):** (1) Jetson: `git pull`, rồi `./start_https.sh` (hoặc đã `--install`). (2) Điện thoại nối WiFi DeafConnect, mở `https://192.168.50.1:8443/?camera=phone`; cảnh báo chứng chỉ thì bỏ qua (Chrome: Nâng cao → Tiếp tục; Safari: Hiển thị chi tiết → truy cập) hoặc cài `ca.crt`. (3) Hội thoại → Ký hiệu → cho phép camera; chờ nhãn xanh "Sẵn sàng". (4) Ký; câu đã phiên dịch hiện ở Phiên dịch và **được đọc thành tiếng ngay** (mọi thiết bị và chế độ camera; app WebView dùng giọng Android, còn lại tiếng do server tạo, cần Internet trên Jetson; phải chạm nút Ký hiệu để trình duyệt cho phát tiếng). (5) "Về hội thoại" khi câu còn dở: camera chạy thêm tối đa 5 s để chốt câu. Lỗi: xem `journalctl -u deafconnect-https -f` hoặc cửa sổ chạy script.

Không đặt URL chứa token quản trị trong trình duyệt điện thoại. Màn Hội thoại nay có Nhập chữ, Mic, Câu nhanh, xem lại kết quả ký, lịch sử cục bộ và nút phát NOVA. NOVA chỉ hoạt động khi cấu hình riêng trên server như dưới đây; nhận diện giọng nói WebView dùng Android SpeechRecognizer, website dùng SpeechRecognition khi trình duyệt hỗ trợ. Chưa đo độ chính xác, độ trễ hoặc tiếng vọng trên điện thoại. Chỉ số FPS/độ trễ và hai điện thoại thật cùng ký: **NOT_RUN**.

### Hội thoại, Mic và giọng NOVA trên website/WebView

- Trang chủ → Hội thoại giữ ba nút Ký hiệu, Nhập chữ, Mic và lối vào Câu nhanh. Nhập chữ lưu bản nháp trên thiết bị; bấm Chốt mới thêm lượt. Mic hiện chữ tạm chưa lưu và lưu lượt sau kết quả cuối; WebView cần cấp `RECORD_AUDIO`. Câu nhanh hỗ trợ tìm, chọn, tạo/sửa/xóa câu cá nhân. Lịch sử phiên và câu riêng ở `localStorage` của từng trình duyệt/WebView, **không đồng bộ giữa thiết bị**.
- Kết quả ký từ server là bản nháp; Dùng câu này hoặc Bỏ kết quả quyết định việc đưa vào hội thoại; Xem lại cho avatar phát lại đúng các từ đã nhận (29-12, thay nút Sửa câu). Bỏ ký hiệu cuối dùng danh sách từ ký của sự kiện; sau khi bỏ, người dùng cần kiểm tra câu ở dạng từ ký trước khi xác nhận. Không tự phát hoặc lưu bản nháp ký thành lượt.
- Để bật NOVA trên máy thử, sao chép `server/.env.example` thành `server/.env`, điền `OPENAI_API_KEY` và đặt `NOVA_TTS_DATA_PROCESSING_APPROVED=true` sau khi được chấp thuận gửi nội dung câu tới OpenAI. Key chỉ ở server; thiếu một trong hai thì route trả 503. Nút Phát gửi câu đã chốt tới `/v1/voice/say` (`/v1/voice/nova` là tên cũ); tự phát mặc định tắt. Có NOVA thì giọng dùng `gpt-4o-mini-tts`/`nova` và hiện thông báo là giọng AI. Model API này đã có lịch ngừng 06-01-2027, cần chuyển API và kiểm tra lại trước sử dụng lâu dài. Âm thanh của đường nhận diện USB cũ giữ cơ chế Edge nếu không bật NOVA.
- **Sửa 07-12 (chủ dự án báo Nhập chữ, Phát, Mic không chạy trên trình duyệt điện thoại và app WebView):**
  Phát: không có NOVA thì `/v1/voice/say` dùng giọng Edge của server (như câu ký hiệu, cần Internet trên Jetson; `--no-tts`
  tắt); trong app WebView, nút Phát dùng giọng tiếng Việt của Android (TextToSpeech như `android_app`), Mic tạm dừng khi đọc;
  server lỗi thì trình duyệt thử giọng đọc tiếng Việt của máy. Mic: chủ dự án chọn chỉ dùng trong app WebView
  (SpeechRecognizer Android); app thiếu `<queries>` RecognitionService/TTS_SERVICE nên Android 11+ báo không có dịch vụ,
  nay đã khai báo. Trình duyệt mở `http://IP` báo Mic chỉ có trong app. Nhập chữ: bàn phím che ô nhập ở đáy trang;
  thêm `interactive-widget=resizes-content` (Chrome) và chừa đáy bằng chiều cao bàn phím trong WebView toàn màn hình.
  Kiểm tra: test HTTP `/v1/voice/say`, Chrome headless khổ 390 px (phát Edge xong, ô nhập còn thấy khi màn hình còn
  420 px). Trên điện thoại thật: NOT_RUN (không có máy qua ADB).
- Build WebView: trong `jetson/`, chạy `.\android_webview\build.ps1`. Trang và microphone/camera thật cần kiểm tra trên điện thoại với URL HTTPS tin cậy; build và mô phỏng callback không chứng minh thu âm hoặc nhận diện thật.

**Kiểm tra tiếp 07-12:** chức năng “Bỏ ký hiệu cuối” xử lý theo sự kiện cuối, giữ nguyên các đoạn trước dù server có hoặc không có `words`. Ba bài test Node và toàn bộ 300 test Python đạt. APK WebView riêng mới có SHA-256 `B8C44C311F957DFE222E5B0456ECC99E217CEE1943133ABA97CBE75A65FB9346`, đã cài và kéo lại từ SM-G986B để đối chiếu hash. Qua ADB reverse, WebView từ chối đúng chứng chỉ HTTPS pilot chưa tin cậy (`net_error -202`) và nay hiển thị hướng dẫn thay vì trang lỗi mặc định. Chưa cài CA lên điện thoại; mic, camera, hai điện thoại, độ trễ và tiếng vọng vẫn **NOT_RUN**. Xem [bằng chứng và lệnh](docs/evidence/web_multi_session_spike_2026_12_06/README.md).

## Cách chạy

```
Camera USB ──> yanshee_client --no-ui (đọc 30 ảnh/s, gửi JPEG) ──> server (MediaPipe → V11 → ghép câu → tiếng)
                                                                        │
Trình duyệt toàn màn hình  <── /web/state (từ, câu), /web/preview.mjpg (hình), /v1/audio (MP3)
```

| Máy | Lệnh | Ghi chú |
|---|---|---|
| Laptop Windows | `.\start_demo.ps1` (webcam khác: `-CameraIndex 1`, cổng khác: `-Port 8000`) | Dùng `.venv` ở đây hoặc `..\..\Server_Yanshe\.venv` (Python 3.12). Chạm vào trang một lần để trình duyệt cho phát tiếng |
| Jetson / Linux | `./start_demo.sh` (camera khác: `CAMERA_INDEX=1 ./start_demo.sh`) | Server cần Python 3.12 ở `.venv` (`SERVER_PY=...` để đổi); camera dùng `python3` có OpenCV (`CLIENT_PY=...`). Firefox mở `--kiosk`, hồ sơ riêng cho phép tự phát tiếng |

**Cổng mặc định 8090**, vì cổng 8000 trên Jetson đang có app "Trạm Kiosk Điểm Danh" (uvicorn) chạy.

Chạy tay: `python -m server --port 8090`, rồi `python -m server.tools.create_client_config --server-ip 127.0.0.1 --web --port 8090`, rồi
`python -m yanshee_client --no-ui --config dist/private/config.web.json`, rồi mở `http://127.0.0.1:8090/`.

- **Xem từ máy khác trong mạng:** `http://<IP>:8090/#token=<token trong server/config.local.json>`. Token chỉ được tự trao cho trình duyệt trên chính máy chạy server.
- **Chế độ trình duyệt tự mở camera** (`http://127.0.0.1:8090/?camera=browser`): chỉ dùng khi không chạy được client Python. Đo trên Chrome ẩn: gửi 15–22 ảnh/s không đều và nhận đúng ít hơn client Python trên cùng clip, nên **không** dùng cho demo.
- Màn hình ngang: camera bên trái, ký hiệu và câu bên phải. Màn hình dọc: xếp chồng như điện thoại. Màu theo `ProductActivity.java`.

## Kết quả kiểm tra (laptop, 02-12-2026)

| Kiểm tra | Kết quả |
|---|---|
| Test tự động (`python -m unittest discover -s tests -t .`) | 261/261 đạt, gồm 9 test mới của `test_web.py` (file tĩnh, token chỉ cho máy này, chặn đường dẫn lạ, xem phiên, MJPEG) |
| Clip qua client Python → server → trang web (Chrome ẩn), S02 K12, K02, K06 | Client gửi 29 ảnh/s. Trang hiện đúng "Bị khó thở.", "Cần giúp đỡ.", "Bị chảy máu." (câu mẫu), 3/3. Clip đã dùng để train: **chỉ là kiểm tra kết nối, không phải độ chính xác** |
| S02 K07 "Bác sĩ" qua client Python gốc | Không ra từ ở cả 2 lần. Lỗi của model/bộ quét, không phải giao diện |
| Webcam thật, Jetson, Firefox, loa | NOT_RUN |

## Mạng: Jetson phát WiFi "DeafConnect" (AP+STA)

Cùng một card RTL8822CE: `wlan0` bắt WiFi có Internet (cho Gemini), `ap0` phát WiFi `DeafConnect` với IP cố định **192.168.50.1**
(NetworkManager cấp IP 192.168.50.10–254 và chuyển tiếp Internet). Thiết bị vào bằng trình duyệt: `http://192.168.50.1:8090/`.

```sh
sudo apt install -y iw
sudo iw dev wlan0 interface add ap0 type __ap
sudo nmcli connection add type wifi ifname ap0 con-name DeafConnect-AP autoconnect no ssid DeafConnect \
  802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel <kênh của WiFi wlan0 đang bắt> \
  ipv4.method shared ipv4.addresses 192.168.50.1/24 wifi-sec.key-mgmt wpa-psk wifi-sec.psk "<mật khẩu>"
sudo nmcli connection up DeafConnect-AP
```

| Kiểm tra (02-12-2026) | Kết quả |
|---|---|
| Card hỗ trợ phát WiFi | `WIFI-PROPERTIES.AP: yes`, `5GHZ: yes` |
| Bật `DeafConnect-AP` trên `ap0` | Thành công, 2462 MHz (kênh 11, trùng kênh "LHU AI LAB"), WPA2, 802.11n |
| Tường lửa / chuyển tiếp | `ufw` tắt, `INPUT ACCEPT`, luật NAT của NetworkManager đứng trước luật Docker, `ip_forward=1` |
| Laptop qua cáp USB (192.168.55.1:8090, server tạm) | 200 trong 14–45 ms |
| Điện thoại nối "DeafConnect", mở trang trên 192.168.50.1 | Đạt (chủ dự án báo) |
| Ổn định 30 phút, Internet của điện thoại qua Jetson, tự bật khi khởi động | NOT_RUN |

**Tự theo kênh khi đổi nguồn Internet** (LHU AI LAB, hotspot điện thoại...): `cd network && sudo ./install_ap.sh`
(gỡ: `sudo ./install_ap.sh --remove`). Cài [`90-deafconnect-ap`](network/90-deafconnect-ap) vào dispatcher của NetworkManager:
mỗi khi `wlan0` nối WiFi, tạo `ap0` nếu chưa có, đặt DeafConnect cùng băng/kênh với `wlan0` rồi bật. Mất WiFi nguồn thì DeafConnect vẫn giữ.
Thêm `deafconnect-ap-boot.service`: khởi động 45 s mà `wlan0` chưa có WiFi nguồn thì vẫn bật DeafConnect ở kênh 6. Log: `journalctl -t deafconnect-ap`.
Logic đã thử 10 trường hợp với `iw`/`nmcli` giả lập trên laptop; **chưa chạy trên Jetson**.
Hotspot điện thoại làm nguồn: đặt 2,4 GHz, tắt "tự tắt hotspot khi không có thiết bị". Kênh 5 GHz DFS (52–144) thường không phát được.

Lưu ý: WiFi phát bị buộc theo kênh của WiFi `wlan0` đang bắt. Android có thể gửi yêu cầu qua 4G khi WiFi "không có Internet": tắt 4G khi thử.
Cổng 8000 trên Jetson thuộc app "Trạm Kiosk Điểm Danh" (02-12 có lúc treo), nên demo dùng 8090.

## Truy cập qua mạng (03-12-2026)

Không có website riêng trên Internet: server và website cùng chạy nội bộ trên Jetson (cổng 8090). Jetson phát WiFi "DeafConnect" với IP cố định
192.168.50.1; thiết bị nào vào được mạng thì gõ `http://192.168.50.1:8090/` trên trình duyệt (hoặc IP của Jetson trong mạng `wlan0`).
Server gọi Gemini qua Internet của `wlan0`.

- **Xem công khai** (mặc định trong `start_demo.sh`, cờ `--public-view`): không cần token để xem giao diện, câu, ảnh xem trước và nghe MP3.
  Gửi ảnh camera và mở phiên (`/v1/sessions…`) vẫn bắt buộc token, nên người xem không chiếm được phiên nhận diện. Tắt: `PUBLIC_VIEW=0`.
- **Bảo mật (04-12-2026, sau đánh giá bảo mật tự động):** token camera chỉ trao cho trình duyệt trên chính Jetson, và chỉ khi Host là
  localhost hoặc địa chỉ IP (chặn DNS rebinding). `--trust-web-network` (cho cả một dải tự nhận token) **mặc định tắt**, vì ai vào WiFi
  cũng sẽ gửi được ảnh giả. Tối đa 4 luồng ảnh xem trước cùng lúc (luồng thứ 5 nhận 503, trang tự thử lại sau 5 s), tổng 32 kết nối,
  để camera luôn còn chỗ. Test: `test_token_not_given_to_a_domain_name_pointing_here`, `test_preview_streams_are_capped_so_the_camera_keeps_a_connection`.
- Đã thử trên laptop với IP mạng (máy ngoài dải tin cậy): `config.json` 403 nhưng trang vẫn hiện đúng 2/2 câu, ảnh xem trước, tải 2 MP3 (200), không lỗi JS;
  thêm lần thử 2 màn hình cùng xem. Test `test_public_view_needs_no_token_but_camera_api_still_does`.
- Sửa trong đợt này: ảnh xem trước MJPEG chỉ mở sau khi trang tải xong; ô ký hiệu không còn bị dựng lại 10 lần/giây.
- **Laptop cắm cáp USB vào Jetson:** Windows tạo cổng RNDIS chỉ có IP 169.254.x, mạng "thay đổi" mỗi 6–14 s và Chrome báo `ERR_NETWORK_CHANGED`. Rút cáp khi demo bằng laptop.
- `android_webview/` (APK) làm thêm trước khi rõ yêu cầu; **không dùng** cho demo (thiết bị chỉ cần trình duyệt).

## Giao diện (03-12-2026)

Theo màn hình "Hội thoại" của app Android ở mọi khổ: một cột, nút vuông bo góc ở thanh trên, một thẻ trắng gồm "Camera đang mở",
"Đã thấy tay", "Ký hiệu" (danh sách đánh số), "Xem lịch sử", "Dự đoán tạm" màu cam, "Câu diễn đạt" chữ lớn kèm nguồn câu và ký hiệu gốc;
nút xanh đậm rộng hết khung ở dưới. Kích thước co theo cả chiều rộng và chiều cao, vừa một màn hình ở 412×915 và 1920×1080 (đã chụp kiểm tra).

## So MediaPipe cho Jetson (02–03-12-2026): KHÔNG ĐẠT, chủ dự án chấp nhận 0.10.18

Bản 0.10.31 đang khoá không có gói ARM64. Tiêu chí chốt trước khi đo ([criteria.md](docs/evidence/mediapipe_parity_2026_12_02/criteria.md)):
không video nào đổi kết quả nhận diện, và tỉ lệ thấy tay lệch ≤ 1 điểm %. 427 video, khung 640×480, model fold giữ người.

| | 0.10.31 chạy lại | 0.10.18 | 1.2.3 |
|---|---|---|---|
| Tỉ lệ thấy tay lệch gốc | 0 | −0,023 điểm % | +0,045 điểm % |
| Lệch toạ độ (trung vị) | 0 | 0,000047 | 0,00070 |
| Ảnh đổi tay trái/phải | 0 | 22 | 214 |
| Lượt chấm đổi kết quả /854 | **0** | **6** | **55** |
| Đúng /299 ở 15 \| 30 ảnh/s | 184 \| 173 | 184 \| 171 | 181 \| 177 |

Gốc chạy lại cho kết quả y hệt, nên tiêu chí "0 thay đổi" đo được; cả hai ứng viên không đạt. Số của gốc trùng `Server_Yanshe/logs/v11_2026_12_02/v11_pad.json`.
Bằng chứng, script và kết quả từng video: [docs/evidence/mediapipe_parity_2026_12_02/](docs/evidence/mediapipe_parity_2026_12_02/). **Quyết định 03-12-2026 (phương án A):** Jetson dùng 0.10.18 (`requirements-jetson.txt`, kèm numpy 1.26.4), server chấp nhận bản này và in cảnh báo
(`ACCEPTED_MEDIAPIPE` trong `server/recognition/classifier.py`). Laptop vẫn 0.10.31. Với bộ gói Jetson trên laptop: `verify_models` PASS,
preflight PASS (sai số ONNX 1,19e-7), test 261/262: `test_matches_original_python_sampler_exactly` lệch 6e-8 ở 43/3780 giá trị
(một bước làm tròn float32 do numpy 1.26), test giữ nguyên. Dự phòng: server chạy trên laptop, Jetson lo camera, WiFi và màn hình.

**Cài lên Jetson:** `./setup_jetson.sh` (không cần sudo: uv cài Python 3.12 riêng vào `.venv`, cài gói, kiểm tra `python3` có `cv2` cho camera,
chạy `verify_models` và test). Sau đó `./start_demo.sh`. NOT_RUN trên Jetson.

## Khung dọc cắt từ webcam (phương án B, 04-12-2026): ĐẠT, mặc định

Client lấy ảnh webcam 1280x720, cắt vùng dọc 3:4 ở giữa, đưa về 480x640 (`"frame": "portrait"`); server nhận cả 640x480 và 480x640,
đổi toạ độ theo đúng cỡ ảnh (dọc: hệ số 1,33 như Android). Model, ngưỡng, bộ quét V11 không đổi. **Người ký cần đứng giữa khung.**
`start_demo.sh`/`start_demo.ps1` mặc định dọc; quay lại khung ngang: `FRAME=landscape` / `-Frame landscape`.

Mô phỏng trên 427 video, model giữ người, MediaPipe 0.10.18, tiêu chí chốt trước ([evidence](docs/evidence/portrait_crop_2026_12_04/result.md)):
đúng **204/299** (15 ảnh/s) và **197/299** (30 ảnh/s) so với 184 và 171 của khung ngang; động tác thường bị nhận thành từ 7/210 (3,3%), trong trần 5%.
Vẫn thấp hơn 279/299 của video cắt sẵn: phần còn lại do camera chạy liên tục (bộ quét V11), chưa xử lý. Ký thật trước webcam: NOT_RUN.
Test: `tests/test_portrait.py` (cắt khung, client, cấu hình, server nhận ảnh dọc, hệ số đổi khung).

## Chọn lại bộ quét cho camera liên tục (phương án A, 04-12-2026): KHÔNG ĐẠT, giữ V11

Đánh giá lồng nhau theo người (chọn trên 4 người, chấm người thứ 5), khung dọc, tiêu chí chốt trước
([evidence](docs/evidence/scanner_reselect_2026_12_04/result.md)): đúng 204|197 → **237|230**/299 nhưng động tác thường bị nhận thành từ
**17|18/210 (8,1–8,6%)**, vượt trần 5%. Mặc định giữ `--scanner v11`.

Ứng viên thử, **chưa kiểm chứng độc lập** (rút ra sau khi xem kết quả): `SCANNER=v11_hands80 ./start_demo.sh` (V11 + bỏ cửa sổ dưới 80% mẫu thấy tay).
Qua toàn bộ đường server: đúng 225|228/299, nhận nhầm 10|9/210, nhầm từ khác 11|14 (V11: 10|10). Chỉ bật để so trực tiếp khi ký thật.
Bộ quét nay nhận cấu hình (`DecoderConfig` trong `server/recognition/rolling_decoder.py`); mặc định đúng V11 đã khoá.

## Ngưỡng riêng cho từng lớp (05-12-2026): KHÔNG ĐẠT, giữ V11, thêm ứng viên thử

Tiêu chí chốt trước, cùng bản ghi và cách chấm lồng nhau như phương án A
([evidence](docs/evidence/class_threshold_2026_12_05/result.md)): đúng 204|197 → **248|245**/299, nhưng động tác thường
thành từ **13|13/210 (6,2%)** vượt trần 5%, nhầm sang từ khác 14|**17** (giới hạn 15). Phần vượt gần như do video UNKNOWN của S04.
Chủ dự án chọn giữ V11 và thêm ứng viên thử `SCANNER=v11_class` (ngưỡng chọn trên cả 5 người: K01, K02, K09, K10 = 0,4;
K07, K08 = 0,5; K03, K04, K06 = 0,6; K05, K11, K12 = 0,7). Chỉ bật để so trực tiếp khi ký thật.

## Đưa lên git

Đưa **cả thư mục `jetson/`** (khoảng 185 file, 40 MB, file lớn nhất 8,6 MB, không cần Git LFS). `.gitignore` đã loại:
`server/.env` (khoá Gemini), `server/config.local.json` (token, tự tạo khi chạy lần đầu), `dist/` (cấu hình camera có token), `logs/`, `.venv/`, `android_webview/`.
`.gitattributes` giữ script ở LF và giữ nguyên từng byte các file có kiểm tra SHA256 (model, file Java đối chiếu).

```sh
git add -A
git update-index --chmod=+x setup_jetson.sh start_demo.sh kiosk.sh install_autostart.sh network/install_ap.sh network/90-deafconnect-ap yanshee_client/start.sh
git commit -m "Deaf Connect Jetson demo"
```
Trên Jetson sau khi clone: `cp server/.env.example server/.env` rồi điền khoá Gemini (không có thì vẫn chạy, chỉ thiếu Gemini).
Đã thử clone sạch trên Windows (04-12-2026): test đạt, `verify_models` PASS, server tự tạo token và trả `/v1/health`.

## Cài một lần, bật máy là chạy

```sh
bash setup_jetson.sh                 # Python 3.12 + gói (không cần sudo)
sudo bash install_autostart.sh       # WiFi DeafConnect, server, camera, màn hình tự chạy
```
- WiFi "DeafConnect" tự theo kênh của WiFi nguồn: nối WiFi như bình thường (giao diện desktop hoặc `nmcli`), không chạy lại gì.
  Canh chừng mỗi 30 giây (`deafconnect-ap-watch.timer`): sửa kênh nếu lệch; mất WiFi nguồn mà thấy WiFi đã lưu ở kênh khác
  thì tạm tắt DeafConnect vài giây để nối, thất bại thì bật lại và 5 phút sau mới thử lại; không có WiFi thì giữ DeafConnect.
- Server và camera là dịch vụ systemd (`deafconnect-server`, `deafconnect-camera`), tự chạy lại khi lỗi. Đổi WiFi không cần khởi động lại server.
- Màn hình Jetson: `kiosk.sh` mở Firefox toàn màn hình khi đăng nhập desktop, chờ server sẵn sàng, Firefox đóng thì mở lại.
- Tuỳ chọn khi cài: `SCANNER=v11_hands80` hoặc `SCANNER=v11_class`, `FRAME=landscape`, `CAMERA_INDEX=1`. Gỡ: `sudo bash install_autostart.sh --remove`.
- Đã cài tự chạy thì không dùng `start_demo.sh` (trùng cổng 8090); dừng tạm: `sudo systemctl stop deafconnect-server deafconnect-camera`.
- Logic WiFi đã thử bằng lệnh giả lập: 10 tình huống theo kênh + 7 tình huống canh chừng + gọi từ NetworkManager/khởi động. **Chưa chạy trên Jetson.**

## Cập nhật 04-12-2026: camera dọc, giao diện K12, AI phiên dịch mạnh hơn, nhật ký

- **Camera dựng dọc** (`FRAME=rotated`, mặc định trong `install_autostart.sh`/`start_demo.sh`): webcam xoay 90°, client xoay ảnh lại
  thành 9:16 như video train và gửi 360x640; server đổi khung với hệ số 1. Ảnh ngược đầu: `ROTATE=ccw`. Webcam còn để ngang: `FRAME=portrait`.
  Đã thử trên laptop bằng clip xoay nghiêng: client 26 ảnh/s, 3/3 từ đúng.
  **07-12:** chủ dự án báo webcam dựng đứng mà hình vẫn nằm nghiêng, tức ảnh không được xoay (sai chiều xoay thì hình
  ngược đầu, không nghiêng). `create_client_config --web` trước đây mặc định `landscape`, nên tạo config bằng tay mà
  quên `--frame` sẽ gây lỗi này; nay `--web` mặc định `rotated` (robot vẫn `landscape`), lệnh in ra `frame=...`.
  Sửa trên Jetson: tạo lại `dist/private/config.web.json` rồi `sudo systemctl restart deafconnect-camera`. Trên Jetson: NOT_RUN.
  Chủ dự án chạy lại `rotated cw` thì hình vẫn nằm ngang, nên hướng thật chưa rõ. Thêm `python3 -m yanshee_client.camera_snapshot`
  (dừng `deafconnect-camera` trước): ghi `logs/camera_options.jpg` gồm 4 ô A không xoay / B quay 180° / C xoay cw / D xoay ccw
  và in lệnh tạo config cho từng ô. Thêm `--upside-down` (`UPSIDE_DOWN=1` trong script) cho webcam lắp ngược.
- **Màn ký theo ảnh Android đã chốt (07-12):** tiêu đề xám mảnh, camera tràn ngang (không cắt ảnh, không bo góc), trạng thái
  và câu ngay trên nút xám viết hoa có bóng; ẩn nút tiếng/toàn màn hình. Giữ khối "Phiên dịch". Chụp Chrome 500 px; điện thoại thật: NOT_RUN.
- **Ngưỡng A5 = 0,7 cho cả 12 ký hiệu (chủ dự án, tối 07-12).** Thay cho ngưỡng riêng từng lớp, và thay cả lần đổi K12 0,7 → 0,6 trước đó trong ngày.
  Sửa trong `k12_a5/candidate_metadata.json`; hash mới ghi trong `SHA256SUMS.txt` và `classifier.py`.
  Chấm lại bản ghi đánh giá A5 (khung cơ bản, 4 điều kiện):
  - ký đúng 1125 → 1059/1196;
  - ra sai từ 31 → 21;
  - video cử động thường thành từ 23 → 1/840.

  Ở các biến thể vị trí (thu nhỏ, phóng to, lệch trái, lệch phải), số ký đúng giảm 2–13 và số sai từ giảm 3–13 mỗi điều kiện.
- **Giao diện** theo màn hình "Nhận diện ký hiệu" của app Android K12 (không có "Dự đoán tạm"): tiêu đề, hướng dẫn, camera lớn,
  trạng thái, dòng các từ đã nhận, khối "Phiên dịch" (chỉ câu đã dịch, không ghi AI sửa hay can thiệp), nút XOÁ.
- **AI phiên dịch `--llm assist`** (mặc định trong script): gửi kèm 3 ứng viên mỗi từ, các cặp hay nhầm, 3 câu trước. AI được sửa một ký
  hiệu sang ứng viên của chính vị trí đó (khai báo, có lý do), được đổi thứ tự câu cho tự nhiên; bị loại nếu thêm/bớt ký hiệu, dùng nhãn
  ngoài ứng viên, sửa ký hiệu model chắc ≥ 0,9, hoán đổi giả làm sửa, thêm người/phủ định, thiếu ký hiệu, hoặc coi bác sĩ là người bệnh.
  Câu hiện nguyên văn, giao diện không ghi AI sửa hay can thiệp (04-12); chỗ sửa và mức chắc chắn chỉ có trong logs/recognized.csv. Chờ tối đa 9 s, quá hạn dùng câu mẫu. Gemini thật 10 lượt: 5 dùng được (trước khi sửa
  kiểm tra vai trò bác sĩ), có lần 503 quá tải hoặc 8–10 s. Test: `tests/test_assist.py`. `--llm strict` giữ cách cũ.
- **Nhật ký trên Jetson:** `tail -f logs/recognized.csv` (giờ, từ, 3 ứng viên, câu, nguồn, mức chắc của AI, chỗ AI sửa).
- **Kiểm tra nhãn:** `.venv/bin/python -m server.tools.check_labels` (04-12 trên laptop: PASS, ONNX 17/17 tensor đối chiếu).
- **Ký thử có chấm điểm:** `python -m server.tools.sign_session run` rồi `score` (đúng/bỏ lỡ/nhầm, điểm ký hiệu cần ký, tỉ lệ thấy 2/1/0 tay).
- "Cấp cứu → Tôi" khi ký thật: nhãn đúng; mô phỏng ngồi gần camera chỉ làm Cấp cứu bị bỏ lỡ, không thành Tôi. Cần trace lần ký thật.

## Avatar và mô tả triệu chứng (20-12-2026)

Trang chủ có thêm hai thẻ khi server chạy với `--extras`. `start_https.sh` (8443) bật sẵn, tắt bằng `EXTRAS=0 ./start_https.sh`. Nếu Jetson đã cài tự chạy, phải chạy lại `sudo ./start_https.sh --install` để dịch vụ nhận tuỳ chọn mới. Server 8090 không bật nên không đổi.

- **Chữ → Ký hiệu:** nhập câu hoặc chọn câu mẫu, nhân vật 3D ký lại. Có 86 ký hiệu: 16 ký hiệu K (K01–K17, bỏ K08) và, từ 22-12-2026, 70 từ điển đã duyệt (xem mục dưới). Server chỉ đổi câu thành danh sách ký hiệu bằng luật (`server/language/signs.py`), không gọi Gemini; trình duyệt vẽ và phát chuyển động đã tính sẵn. Câu có từ ngoài danh sách hoặc phủ định thì bị từ chối cả câu và tô từ gây lỗi. Trong Hội thoại, nút "Xem ký hiệu" mở cùng chức năng.
  - Cách nói khác ("bụng tôi đau", "thở khó khăn") nằm trong [`sign_phrases.json`](server/language/sign_phrases.json): 61 dòng, **chờ chủ dự án duyệt**, chỉ dòng `"approved": true` được dùng. Nghe thử trước khi duyệt: thêm `--draft-phrases` (chỉ laptop). `tests/test_sign_phrases.py` bảo đảm thêm phủ định, câu hỏi, người khác, thời gian hay mức độ thì vẫn từ chối.
- **Mô tả triệu chứng:** chọn vị trí → triệu chứng → mô tả thêm → xác nhận → cho nhân viên xem và đọc. Không lưu lịch sử.
  - Hình người trước/sau bấm được cả trên hình lẫn trên chữ. Chạm đầu thì phóng to khuôn mặt, chạm bụng thì phóng to 9 ô. Bộ phận có hai bên cho chọn phải, trái hoặc cả hai.
  - 25 vùng, 199 thẻ (6–9 thẻ mỗi vùng). Mỗi thẻ có câu hỏi riêng, chọn được nhiều ý, bỏ qua được.
  - Sửa nội dung trong [`build_catalog.py`](../experiments/symptom_spike/build_catalog.py) rồi chạy lại; không sửa tay `symptom_catalog.json` và `symptom_icons.js`. Toàn bộ câu: [`tat-ca-cau.txt`](docs/evidence/symptom_map_2026_12_20/tat-ca-cau.txt); ảnh trong cùng thư mục.
  - Nguồn hình: đường viền cơ thể của react-native-body-highlighter (MIT, giấy phép ghi trong `symptom_shape.js`), biểu tượng Health Icons (CC0). Khuôn mặt và vùng bụng tự vẽ.
- **Giọng đọc và Mic offline** cần cài một lần khi có Internet: `.venv/bin/python -m pip install -r requirements-voice.txt` (nếu `.venv` do uv tạo: `uv pip install --python .venv/bin/python -r requirements-voice.txt`) rồi `.venv/bin/python -m server.tools.setup_voice` (khoảng 98 MB, kiểm SHA256). Xem mục dưới.
- **Cập nhật chuyển động hoặc avatar:** sửa trong `experiments/avatar_spike`, chạy `serve.py`, rồi chạy `export_jetson.py` từ thư mục DeafConnect. Script ghi lại `web/signs.json`, `signs.bin`, `avatar.vrm` và thư viện three.js.

Kiểm tra trên laptop, 20-12-2026: 351 test Python và 3 tệp test Node đạt. Chrome cỡ 390×844 và 1366×768: 5 câu mẫu ký đúng thứ tự, từ chối câu phủ định, luồng triệu chứng, giọng offline, quay lại hội thoại và nút Back đều chạy, không lỗi JS, không gọi ra ngoài. Mở avatar mất 0,6–1,6 s (bản thử trước 8,0–9,5 s). **iPad (20-12-2026):** iPad dọc dùng hết màn hình với chữ và nút lớn hơn (trước đó chỉ là thẻ 520 px giữa màn); iPad ngang dùng bố cục hai cột. 12 màn hình ở 12 cỡ từ iPad mini tới iPad Pro 13 inch, gồm cả khi Safari chiếm thanh địa chỉ, không tràn và không phải cuộn. Xoay máy giữa chừng và luồng tổng đạt; WebKit (nhân Safari, bản Windows) chạy được cả avatar. Ảnh: [`ipad_2026_12_20`](docs/evidence/ipad_2026_12_20/). Mở trên iPad bằng `https://192.168.50.1:8443/?camera=phone`. **NOT_RUN:** iPad thật (camera, mic, âm thanh, tốc độ), Jetson (cài Piper ARM64, FPS khi nhận diện chạy cùng), điện thoại thật, người dùng VSL và nhân viên y tế đánh giá.

### Mic cho bác sĩ, xoay avatar, kết thúc phiên (21-12-2026)

- **Mic ở Chữ → Ký hiệu:** bấm Mic và nói, chữ nối tiếp vào ô nhập (tối đa 300 ký tự). Phải dừng Mic, kiểm tra hoặc sửa rồi tự bấm **Ký**; máy không tự ký. Dùng chung đường nhận lời nói với Hội thoại, nhưng chữ không vào Hội thoại hay Lịch sử. Vẫn chỉ ký được câu nằm trong danh sách ký hiệu.
- **Xoay avatar:** kéo chuột hoặc một ngón; ngang 360°, dọc có giới hạn. Câu đang ký chạy tiếp. Nút **Góc mặc định** hiện khi đã xoay; rời màn hình cũng về mặc định.
- **Kết thúc phiên ở Mô tả triệu chứng:** xóa hết và về Bước 1. Đã đọc trọn danh sách thì kết thúc ngay, chưa đọc xong thì hỏi lại. Về Trang chủ bằng logo, hoặc Quay lại ở Bước 1 khi danh sách trống.

Kiểm tra trên laptop: `node tests/web_mic_target.test.js` và [78 kiểm tra trình duyệt ở 5 cỡ màn hình](docs/evidence/doctor_mic_2026_12_21/result.txt) đạt ([mã kiểm tra và ảnh](docs/evidence/doctor_mic_2026_12_21/)). Micro trong phép thử là tệp giọng máy. **NOT_RUN:** Jetson, iPad/điện thoại, micro và giọng người thật, người Điếc đánh giá góc xoay.

## Danh mục câu khám Nội trong Chữ → Ký hiệu (21-12-2026)

`server/language/clinic_phrases.json` có 60 câu bác sĩ khoa Nội hay dùng (tiêu hóa, hô hấp, cảm cúm), lấy từ [danh mục thiết kế](../docs/project/design/vsl-avatar-cau-giao-tiep-noi-khoa.md). `signs.parse` nhận ra câu (không phân biệt hoa thường, dấu câu, bỏ chú thích trong ngoặc; `[tên]`, `[số]` khớp 1–4 từ) và trả `status: reject` kèm `catalog` (mã câu) và lý do nêu các từ còn cần. Giao diện web hiển thị lý do này như các lần từ chối khác.

- **Chưa câu nào được ký:** câu chưa được bác sĩ Nội và người dịch VSL duyệt. Lý do từ chối nêu các từ còn thiếu ký hiệu, hoặc ghi «đã có đủ ký hiệu nhưng chưa được duyệt».
- **Cách bật một câu:** đặt `approved: true` và điền `signs` (mã trong `LEXICON`) sau khi có động tác và đã duyệt. Mặc định tất cả `false`.
- **Câu gốc:** 16 câu đã thay từ vẫn được nhận ra qua trường `was`.
- **Kiểm thử:** `python -m unittest tests.test_clinic_phrases tests.test_sign_phrases tests.test_language` trong `jetson/`. Chạy trên laptop; Jetson NOT_RUN.

## Model mặc định của 8443: A6, 16 từ (20-12-2026)

`start_https.sh` chạy `k16_a6` (K01–K17, bỏ K08). Quay lại A5: `MODEL=k12_a5 ./start_https.sh`. Đã cài tự chạy thì chạy lại `sudo ./start_https.sh --install` rồi `sudo systemctl restart deafconnect-https` (lệnh cài không tự khởi động lại dịch vụ đang chạy). Server 8090 và `python -m server` không tham số vẫn theo `server/config.local.json` (máy mới: A5). Tốc độ A6 trên Jetson 23-12: 10,3–11,6 ảnh/s camera USB, 12,3 ảnh/s iPhone; ký thật iPhone 26/32 đúng ([kết quả](docs/evidence/jetson_bench_2026_12_23/result.md)).

## Giọng đọc và nhận lời nói offline (20-12-2026)

Chỉ chạy với `--extras` (8443); 8090 không đổi.

- **Đọc (Piper):** Hội thoại và Nhận diện ký hiệu dùng giọng trên máy trước; chưa cài hoặc lỗi thì mới dùng NOVA/Edge qua Internet. Mô tả triệu chứng không bao giờ dùng giọng Internet. App WebView Android vẫn dùng giọng của điện thoại nếu máy có tiếng Việt.
- **Mic:** trang tách câu khi im 0,8 s (tối đa 10 s), gửi câu đó tới server, chữ hiện sau khi nói xong (không hiện chữ chạy theo lời nói). Cần HTTPS. App WebView Android chưa cho trang dùng Mic nên vẫn dùng nhận lời nói của điện thoại. Server chưa nạp được model thì Mic dùng dịch vụ của trình duyệt như trước.
- **Model:** Zipformer-30M-RNNT-6000h của hynt, bản int8 của sherpa-onnx, giấy phép **CC BY-NC-ND 4.0: phi thương mại, phải ghi nguồn**. Silero VAD (MIT) xác nhận có giọng người trước.
- **Bảo vệ Jetson:** đọc và nghe dùng chung một luồng ưu tiên thấp, mỗi lúc một việc, tối đa 2 nhân; còn dưới 800 MB RAM thì không nạp nhận lời nói. Tắt riêng Mic offline: `STT=0 ./start_https.sh`.
- **Đo trên Jetson (23-12-2026):** đã cài và đo trên Jetson Orin: đọc 0,57–0,60 s/câu, nghe 0,18–0,20 s/câu, RAM thêm khoảng 350 MB; ký kèm đọc/nghe liên tục không làm chậm nhận diện. Lệnh: `.venv/bin/python -m server.tools.bench_speech --video /dev/video0`. Micro và giọng người thật: chưa có kết quả. [Kết quả đo Jetson](docs/evidence/jetson_bench_2026_12_23/result.md).

Số đo trên laptop và giới hạn: [`offline_speech_2026_12_20`](docs/evidence/offline_speech_2026_12_20/result.md).

## Phiên khám Bác sĩ / Bệnh nhân (22-12-2026)

Hai thiết bị, một phiên khám, chỉ chạy trên server 8443 (`--extras`, `start_https.sh` bật sẵn). Phương án và quyết định: [proposal](../docs/project/design/doctor-patient-split-proposal.html), [kế hoạch](../docs/project/design/doctor-patient-split-plan.md), [decisions.md](../docs/project/decisions.md) 22-12-2026.

- **Máy tính bác sĩ** mở `https://192.168.50.1:8443/doctor/` → bấm **Mở phiên khám** (bác sĩ không cần mã). Khi chưa có máy tính bảng, đầu trang hiện **Mã ghép đôi** 4 số. Gõ chữ, chọn câu khám nhanh hoặc bấm Mic → **Gửi** (chữ lớn + avatar ký phần ký được) hoặc **Chỉ gửi chữ**. Dòng xem trước nói avatar ký được từ nào; ký dưới một nửa số từ thì nhắc dùng Chỉ gửi chữ; câu có phủ định, số hoặc từ chỉ mức độ thì không có avatar. Câu bệnh nhân ký hiện ngay với nhãn "chưa xác nhận" và được đọc thành tiếng ở máy này (Piper trên Jetson, bận thì giọng trình duyệt). **Kết thúc phiên** xóa nội dung ở cả hai máy.
- **Máy tính bảng bệnh nhân (Samsung Galaxy Tab S11, đặt dọc; chủ dự án đính chính 22-12)** mở `https://192.168.50.1:8443/patient/` bằng Chrome (luôn dùng camera của máy, không cần `?camera=phone`). Màn dọc không phải cuộn: camera (khung 3:4 dọc như ảnh gửi đi) cạnh avatar ở nửa trên; chữ bác sĩ, nút Đã hiểu / Chưa hiểu / Ký lại, câu vừa ký và nút triệu chứng ở nửa dưới. Chưa có phiên thì hiện màn chờ; bác sĩ mở phiên thì máy tính bảng hỏi **mã 4 số** trên màn bác sĩ, nhập đúng thì camera tự bật. Tải lại trang trên cùng máy tính bảng không phải nhập lại. Câu ký gửi bác sĩ ngay rồi bệnh nhân bấm Đúng / Sửa / Bỏ. Avatar ký thì camera tạm dừng (chạm khung camera để ký tiếp). Nút Chọn triệu chứng mở màn triệu chứng, có thêm **Gửi cho bác sĩ**, rồi quay về `/patient/`. Từ 29-12, mở thẳng địa chỉ này thì vào Trang chủ theo lĩnh vực trước; chọn Y tế → Khám với bác sĩ hoặc Trình báo công an → Trình báo với cán bộ rồi nhập mã. Đang trong phiên thì tải lại vẫn ở lại phiên.
- Mỗi lúc một phiên, mỗi vai trò một máy. Máy bác sĩ thứ hai phải bấm **Tiếp quản**; máy tính bảng thứ hai chỉ vào được khi bác sĩ bấm **Đổi máy tính bảng** rồi nhập mã mới. Mã đổi sau mỗi lần ghép đôi thành công, khi bấm Đổi máy tính bảng, và sau 5 lần nhập sai (khóa 30 giây). Máy tiếp quản và máy tính bảng vào sau chỉ thấy nội dung từ lúc vào, không đọc được phần khám trước đó. Phiên chỉ ở trong RAM, tự đóng sau 30 phút không ai dùng; phần phiên khám chỉ ghi log `consult_opened` / `consult_closed events=N`, không ghi chữ bác sĩ hay triệu chứng. **Nhưng** camera nhận diện của máy tính bảng dùng chung bộ nhận diện với mọi phiên camera, nên từ và câu ký nhận được vẫn ghi vào `logs/recognized.csv`, `logs/server.log` và `logs/trace.jsonl` trên Jetson như trước nay (rà soát bảo mật 23-12; chưa tắt riêng cho phiên khám). Câu bệnh nhân được đọc ở máy bác sĩ chỉ bằng giọng trên Jetson (`/v1/voice/offline`) hoặc giọng trình duyệt chạy trên máy, không gửi ra Internet. Mic bác sĩ: có nhận lời nói offline thì dùng; không có thì dùng nhận dạng của Chrome (gửi âm thanh tới Google).
- **Chuẩn bị:** không bắt buộc cài chứng chỉ. Như buổi demo 11-12, lần đầu mở trang trên mỗi máy, Chrome báo cảnh báo bảo mật → **Nâng cao → Tiếp tục**. Muốn hết cảnh báo thì có thể cài `ca.crt` làm chứng chỉ CA (tùy chọn). Cho phép camera (máy tính bảng) và Mic (máy tính). Máy tính bảng: tắt Tự động xoay và giữ dọc, bật Ghim ứng dụng cho Chrome, kéo dài thời gian tắt màn hình; đặt trên chân đế dọc cách bệnh nhân 1–1,5 m. Kiểm tra camera trước nằm ở cạnh nào khi đặt dọc: nếu ở cạnh bên thì người ký lệch khỏi giữa khung, xem hình camera trên màn trước khi khám. Đặt ngang vẫn chạy được (hai bên ảnh bị cắt bỏ, màn hình làm mờ phần đó).
- **Trong buổi khám nên tắt 8090 và camera USB** để Jetson dành CPU/GPU cho máy tính bảng: `sudo systemctl stop deafconnect-server deafconnect-camera`; bật lại: `sudo systemctl start deafconnect-server deafconnect-camera`. Đã cài tự chạy 8443 thì chạy lại `sudo ./start_https.sh --install` sau `git pull`.
- **Âm thanh (23-12, chủ dự án):** **máy tính bảng đọc to** những gì bệnh nhân gửi bác sĩ: câu ký (đọc ngay khi gửi), câu đã sửa, **Câu nhanh**, phản hồi Đã hiểu / Chưa hiểu / Xin ký lại, và danh sách triệu chứng khi bấm Gửi cho bác sĩ. Giọng là Piper trên Jetson (`/v1/voice/offline`); lỗi thì giọng trình duyệt chạy trên máy; không gửi nội dung ra Internet. Chrome chỉ cho phát tiếng sau lần chạm đầu tiên trên trang (nhập mã ghép đôi là đủ; tải lại trang thì cần chạm một lần). **Máy bác sĩ tắt âm thanh sẵn**; nút **Âm thanh: Tắt/Bật** ở đầu trang để bật khi cần, nút Đọc lại luôn dùng được. Máy tính bảng có nút **Câu nhanh** (Có / Không, xin viết lại, đi vệ sinh, uống nước, đang đau, dị ứng thuốc…): chạm là gửi ngay. Các câu này là câu mẫu giao tiếp chung, chưa được nhân viên y tế hay người Điếc duyệt. Câu khám nhanh của bác sĩ có chỗ cần điền ([tên], [số]) thì chỗ đó được chọn sẵn để gõ đè.
- Màn bệnh nhân không hiện thông số FPS; khi cần đo tốc độ nhận diện thì mở `/patient/?fps=1`. Trang bác sĩ ghi giờ từng mục và giờ bắt đầu phiên (theo đồng hồ máy bác sĩ).
- Kiểm tra trên laptop 22-12-2026: xem [`consult_2026_12_22`](docs/evidence/consult_2026_12_22/result.md). **NOT_RUN:** Galaxy Tab S11 thật, máy tính bác sĩ thật, Jetson, FPS khi đặt dọc, buổi khám thử 30 phút, nhập mã ghép đôi trên Tab S11.

### Thứ tự NNKH cho câu bác sĩ (27-12-2026)
Khi server có Gemini (`server/.env`, hoặc `.env` cạnh exe bản Full), trang Bác sĩ hiện thêm khung "Ký theo thứ tự NNKH": Gemini sắp lại các ký hiệu đã tìm được theo 130 câu mẫu "Dịch nghĩa theo NNKH" (`server/language/vsl_sentences.json`, cập nhật bằng `python -m server.tools.import_vsl_sentences`). Chỉ đổi thứ tự, không thêm/bớt ký hiệu; bác sĩ bỏ tick thì ký theo thứ tự câu tiếng Việt. Log khi chạy: `NNKH word order for doctor messages: Gemini, 130 example sentences`. Không có Gemini thì khung này không hiện. Chưa được người dịch VSL duyệt; xem [thiết kế mục 9a](../docs/project/design/vsl-avatar-cau-giao-tiep-noi-khoa.md).

## Lỗi và việc còn mở (cập nhật 07-12-2026)

Danh sách hiện hành; mục nào xong thì xoá ở đây và ghi kết quả vào phần tương ứng. NOT_RUN = chưa chạy, không phải lỗi đã loại trừ.
Bản đồ thành phần, luồng nhận diện, cách đọc điểm và bảng đối chiếu màn hình: [docs/architecture.md](docs/architecture.md).

**Đang lỗi, ảnh hưởng demo**

1. **Camera USB hiện nằm ngang trong WebView.** `rotated cw` (mặc định) và chạy lại `rotated cw` đều ra hình nằm ngang (ảnh chủ dự án
   gửi 07-12: cần xoay thêm 90° theo kim đồng hồ). Hướng đúng chưa xác định. Việc tiếp: `python3 -m yanshee_client.camera_snapshot`
   (dừng `deafconnect-camera` trước), chọn ô A–D, tạo lại config. Camera sai hướng thì model nhận sai tọa độ tay/vai.
2. **Tốc độ Jetson dưới tiêu chí khi có tay:** V11 11,8, A5 11,2 ảnh/s; A6 10,3–11,6 camera USB, 12,3 iPhone (đo 23-12, máy đã dọn) (tiêu chí ≥ 12). Không ký: ~20 ảnh/s. Giới hạn là MediaPipe
   Hands trên CPU (~80 ms/ảnh, ~90% thời gian), chung mọi model ([đo](docs/evidence/v12_round5_2026_12_07/result.md)). Chưa có cách sửa.
3. **Loa HDMI của Jetson không phát tiếng** (thử 02-12). Chủ dự án xử lý sau; chữ vẫn hiện, WebView/điện thoại vẫn phát được.
4. **Trong app WebView, Mic, Phát/tự phát, Lịch sử và Câu nhanh không chạy** (chủ dự án báo 07-12). Mã có đủ và chạy trong
   Chrome (thử tự động 07-12); nguyên nhân trên máy chưa biết. Bản web 2026-12-07b + app 0.2 hiện dòng chẩn đoán cuối Trang chủ
   (bản web/app, giọng Việt, nhận lời nói, quyền mic, lưu trữ, lỗi JS gần nhất) và bật gỡ lỗi qua `chrome://inspect`.
   Việc tiếp: Jetson `git pull` + `sudo systemctl restart deafconnect-server`, cài APK mới, gửi dòng chẩn đoán.
   Đã sửa một nguyên nhân chắc chắn: máy không có giọng Việt thì Phát dùng giọng server, trước đây bị server từ chối (403) qua HTTP.

**Giới hạn nhận diện đã biết (A5, đo offline trên video, chưa ký thật)**

5. Ký thật trước webcam Jetson, so A5 với V11 (`sign_session`): **NOT_RUN**. Mọi số độ chính xác hiện là video quay sẵn.
6. Nhầm hay gặp: **Tôi → Đau bụng** (23/42 lượt nhầm); Chảy máu → Chữ viết; Khó thở → Đau bụng; Giúp đỡ → Nguy hiểm.
7. Cử động thường thành từ 5–7/210 video UNKNOWN, chủ yếu thành **Nguy hiểm**.
8. Nhạy vị trí: người đứng gần (phóng to 120%) nhầm 33–40/299; lệch phải khi cắt khung dọc nhầm 52–54. **Người ký cần đứng giữa khung, đủ vai.**
   Không thấy hai vai thì A5 bỏ cửa sổ đó (không ra từ).
9. Ngưỡng 0,7 cho mọi ký hiệu (chủ dự án 07-12): offline ít từ sai hơn nhưng bỏ lỡ nhiều hơn (đúng 1125 → 1059/1196); ký thật NOT_RUN. Khi ký thật, xem điểm theo tên và các lần
   bị loại bằng `journalctl -u deafconnect-server -f` (dòng `NHẬN` / `LOẠI`) hoặc `logs/recognized.csv`.
10. MediaPipe 0.10.18 trên Jetson lệch bản laptop 6/854 lượt chấm (tiêu chí 0 lệch: KHÔNG ĐẠT, chủ dự án chấp nhận 03-12).

**Câu, giọng, giao diện**

11. Gemini có lúc 503 hoặc 8–10 s; quá 9 s thì dùng câu mẫu/ghép từ, nên câu "Phiên dịch" có thể đến chậm hoặc kém tự nhiên. Cần Internet qua `wlan0`.
12. Giọng NOVA dùng `gpt-4o-mini-tts`, API có lịch ngừng 06-01-2027; cần chuyển trước ngày đó nếu dùng NOVA.
13. Qua `http://192.168.50.1:8090` điện thoại **không dùng được camera của chính nó** (WebView chỉ cấp camera cho HTTPS tin cậy);
    mọi máy xem chung một luồng camera USB và cùng nhận các từ ký. Chế độ đa phiên HTTPS: chưa chạy trên Jetson/điện thoại.
14. Lịch sử và câu cá nhân chỉ lưu trên từng trình duyệt/WebView, không đồng bộ.
15. Qua 8090, Mic chỉ chạy trong app WebView (xem mục 4). Qua 8443, trình duyệt dùng được Mic offline (mục Giọng đọc và nhận lời nói offline).

**Vận hành**

16. `server/models/mediapipe/pose_landmarker_lite.task` không có trong git: phải chép tay lên Jetson, thiếu thì server không khởi động.
17. WiFi "DeafConnect": tự theo kênh đã thử bằng lệnh giả lập; ổn định 30 phút và tự bật khi khởi động trên Jetson: NOT_RUN.
18. Tiến trình `python` ~1 GB RAM trên Jetson (được phép dừng, không xoá): chưa kiểm tra lại sau 02-12.
19. Test: một lượt chạy toàn bộ khi máy laptop đang nặng (07-12) báo 2 hỏng, 3 lỗi; hai lượt chạy lại đạt 314/314. Chưa xác định
    test nào, có thể có test phụ thuộc thời gian.

---

# Yanshee: nhận diện ký hiệu qua camera (K12 + Gemini)

Robot gửi ảnh camera tới laptop. Laptop chạy MediaPipe rồi nhận diện từng từ: V11 quét liên tục, các model cũ tự tách vùng ký.
Từ hiện ngay trên màn hình HDMI. Khi người ký dừng lại, các từ được ghép thành câu và đọc qua loa robot.

**Trạng thái:** bản thử nghiệm. V9b đã chạy trên robot nhưng chưa đo độ chính xác. **V11 (mặc định) và mẫu câu chưa được thử trên robot.** Xem [docs/k12_v11.md](docs/k12_v11.md).
Xem kết quả và giới hạn trong [docs/test_report.md](docs/test_report.md) và [docs/sequence_handoff.md](docs/sequence_handoff.md).

> **Không dùng cho cấp cứu hay khám chữa bệnh.** Các model K12 đều là bản nghiên cứu, nhãn chưa được chuyên gia VSL duyệt,
> và hệ thống còn bỏ lỡ nhiều ký hiệu. Câu do Gemini viết có thể sai, nên màn hình luôn hiện các từ gốc.

- 12 từ: Tôi, Giúp đỡ, Cấp cứu, Nguy hiểm, Gọi điện, Chảy máu, Bác sĩ, Chữ viết, Đau mắt, Đau bụng, Ốm đau, Khó thở.
- UNKNOWN không hiện chữ, không phát tiếng và không được gửi tới Gemini.

## Chọn model

Đổi `"model"` trong `server\config.local.json`, hoặc thử một lần bằng `python -m server --model TÊN`:

| Tên | Nhận diện | Ghi chú |
|---|---|---|
| `k12_v11` (mặc định) | 12 từ | Bản demo, luôn chạy cùng bộ quét riêng. Báo cáo ghi 279–280/299, nhưng **trên luồng ảnh liên tục mô phỏng camera robot chỉ đúng 135–153/299** (V9b: 32–39). Xem [docs/k12_v11.md](docs/k12_v11.md) |
| `k12_v9b` | 12 từ | Khi lần lượt giữ từng người ngoài tập train (5 người): 290/299 ký hiệu đúng, 3 bỏ lỡ, 6 nhầm; 82/3.149 cửa sổ UNKNOWN bị nhận nhầm. Đây là kết quả của 5 model riêng và cũng được dùng để chọn cấu hình. Bản cuối đã học cả 5 người nên **không có kết quả kiểm thử độc lập** |
| `k12_v4` | 12 từ | Trên 59 clip S04: 55 đúng, 3 bỏ lỡ, 1 nhầm ("Chảy máu" thành "Ốm đau"). Cấu hình được khóa trước khi chấm S04 |
| `k12_v2` | 12 từ | Cùng 59 clip: 54 đúng, 5 bỏ lỡ, 0 nhầm từ khác |
| `k12_v3` | 12 từ | Cùng 59 clip: 51 đúng, 3 bỏ lỡ, 5 nhầm; cả 5 là "Đau bụng" thành "Tôi" |
| `sign_candidate` | 2 câu: "Xin chào." và "Bạn tên gì?" | Bản pilot trước, không dùng Gemini |

V9b và V11 bắt buộc có thêm luật tay ngoài ONNX (`server/recognition/hand_policy.py`); chỉ thay file ONNX sẽ cho kết quả sai. Luật này đổi tọa độ của đoạn ký, không lật ảnh camera.
Với đoạn do server tự cắt, phép đo offline cho thấy V9b hiện ít từ sai hơn V4 ở khung 4:3 mô phỏng, nhưng bỏ sót nhiều hơn. Xem `docs/test_report.md`.
Để quay lại V9b hoặc V4, đặt `"model": "k12_v9b"` hoặc `"k12_v4"` rồi khởi động lại server. Số liệu S04 của V4, V2 và V3 không so trực tiếp được với V9b.

V2 và V3 đã dùng S04 để chọn cấu hình. V4 thì không, nhưng S04 đã được dùng khi phát triển các bản trước. Vì vậy, các điểm trên không phải
kết quả kiểm thử độc lập và không so sánh hoàn toàn ngang nhau. Các điểm này cũng dùng
mốc ký đã được xác nhận, không dùng bước tự tìm đoạn ký.

## Gemini

Cấu hình nằm ở `server\.env` trên laptop: `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_DATA_PROCESSING_APPROVED`.
Key không được chép lên robot hay ghi vào log. Gemini chỉ chạy khi có key, có tên model và `GEMINI_DATA_PROCESSING_APPROVED=true`.

| Tình huống | Kết quả |
|---|---|
| Cụm khớp mẫu đã duyệt, ví dụ "Giúp đỡ" hoặc "Tôi", "Ốm đau" | Dùng câu mẫu: "Cần giúp đỡ.", "Tôi bị ốm." Không gọi Gemini và không thêm "Tôi" nếu người ký không ký. Xem [docs/phrase_templates.md](docs/phrase_templates.md) |
| Một từ không có mẫu | Đọc nguyên từ đó, không gọi Gemini |
| Từ 2 đến 8 từ không khớp mẫu, sau khoảng 2 giây không ký (`phrase_pause_s`) | Gemini viết câu. Đủ 8 từ thì chốt luôn |
| Gemini lỗi, bận, quá 6 giây, trả `incomplete`, thêm từ phủ định hoặc đại từ chỉ người trong danh sách, thiếu từ, sai thứ tự, hay biến "Bác sĩ" thành người cần giúp | Đọc nguyên các từ |
| Có đoạn mang bằng chứng đang ký nhưng ra UNKNOWN hoặc bị hủy | Giữ nguyên các từ, báo "Chưa nhận đủ", **không gọi Gemini**. Không phát hiện được ký hiệu không tạo ra đoạn |
| Bị mất hình, mất mạng hoặc lỗi xử lý giữa cụm | Không gửi cụm đó cho Gemini; nguyên các từ vẫn hiện và có thể được đọc |
| Lỗi 401, 403 hoặc 429 | Ngừng gọi Gemini 60 giây |

Thử riêng Gemini trên laptop, không cần robot. Bỏ các mã để xem danh sách từ:

```powershell
.\.venv\Scripts\python.exe -m server.tools.try_gemini K04 K03
```

Tắt Gemini bằng `python -m server --no-gemini`, hoặc đặt `GEMINI_DATA_PROCESSING_APPROVED=false`.
Phép kiểm tra từ phủ định chỉ là một danh sách cố định; nó **không** phát hiện được mọi trường hợp Gemini đổi nghĩa.

| Thư mục | Chạy ở đâu | Nội dung |
|---|---|---|
| `server/` | Laptop | `api/` (HTTP), `recognition/` (nhận diện), `language/` (ghép câu, Gemini), `speech/` (TTS), `tools/` (công cụ) |
| `yanshee_client/` | Robot | Camera, giao diện, loa (Python 3.5, không cần cài thêm gói) |
| `tests/` | Laptop | Kiểm tra tự động, công cụ phát lại video |
| `docs/` | | [Kiến trúc](docs/architecture.md), [giao thức](docs/protocol.md), [hướng dẫn robot](docs/robot_guide.md), [kết quả kiểm thử](docs/test_report.md), [K12 V11](docs/k12_v11.md), [đề xuất Jetson](docs/jetson_proposal.md) |
| `server/models/` | Laptop | Các model, metadata, file MediaPipe và dữ liệu đối chiếu; không sửa |
| `docs/model_reference/` | | Tài liệu gốc của gói model. Đường dẫn trong đó theo cấu trúc gói cũ |

`test_frame_server.py` chỉ dùng để đo mạng. Không chạy nó cùng server này vì cả hai đều dùng cổng 8000.

## Chạy trên LAPTOP

Mở PowerShell trong thư mục `Server_Yanshe`.

1. Cài thư viện. `.venv` hiện tại đã có đủ; bước này dành cho máy mới.

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
   ```

2. Kiểm tra model và chạy kiểm tra tự động. Phần đối chiếu Java cần JDK 17 trở lên; nếu không có, phần đó được bỏ qua.

   ```powershell
   .\.venv\Scripts\python.exe -m server.tools.verify_models
   .\.venv\Scripts\python.exe -m unittest discover -s tests -t .
   ```

3. Xem IP Wi-Fi hiện tại. Laptop và robot phải ở **cùng một mạng**.

   ```powershell
   Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias Wi-Fi
   ```

4. Tạo gói cho robot và file cấu hình riêng, thay `IP_LAPTOP` bằng IP vừa xem:

   ```powershell
   .\.venv\Scripts\python.exe -m server.tools.package_client
   .\.venv\Scripts\python.exe -m server.tools.create_client_config --server-ip IP_LAPTOP
   ```

   - `dist\yanshee_client.zip`: gói code, không chứa token, model hay `.venv`.
   - `dist\private\config.json`: **có token**, chỉ chép lên robot, không chia sẻ.

5. Cho phép robot kết nối vào cổng 8000. Chỉ cần làm một lần, trong PowerShell **Run as administrator**, và mạng Wi-Fi phải ở chế độ Private:

   ```powershell
   New-NetFirewallRule -DisplayName "Yanshee pilot 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress LocalSubnet -Profile Private -Action Allow
   ```

6. Chạy server và đợi dòng `READY`. Dừng bằng Ctrl+C.

   ```powershell
   .\.venv\Scripts\python.exe -m server
   ```

Laptop cần Internet khi dùng Gemini hoặc tạo âm thanh mới. **Dữ liệu được gửi ra ngoài:** Google nhận nhãn và chữ của các từ
trong cụm nhiều từ; dịch vụ edge-tts (Microsoft) nhận mọi nội dung cần đọc, gồm cả câu về sức khỏe. Ảnh, video và landmark không
được gửi ra Internet. Âm thanh của 12 từ được lưu trong `audio\cache\`; âm thanh của câu mới chỉ ở trong bộ nhớ.
Nội dung câu do Gemini viết không được ghi vào log của server, nhưng nhãn các từ và xác suất của model thì có.
Trên robot, client in nội dung câu ra terminal.
Dùng `--no-tts` để không gọi edge-tts; khi đó chữ vẫn hiện nhưng robot không phát tiếng.

Cấu hình laptop nằm ở `server\config.local.json`, được tự tạo và có token. Không chia sẻ file này hoặc `server\.env`. Log nằm ở `logs\server.log`.
Log có giới hạn dung lượng và không chứa ảnh, landmark hay token.

## Chạy trên ROBOT

Làm theo [docs/robot_guide.md](docs/robot_guide.md). Tóm tắt, sau khi tải hai file ở bước 4 lên `/home/pi/jupyter/deaf_connect/`:

```sh
cd /home/pi/jupyter/deaf_connect
python3 -m zipfile -e yanshee_client.zip .
mv config.json yanshee_client/config.json
chmod 600 yanshee_client/config.json
python3 -m yanshee_client.check_env --camera --server
sh yanshee_client/start.sh
```

Hai lệnh cuối phải chạy từ terminal **trên desktop HDMI**. Nếu chưa có desktop, có thể thử camera, mạng và loa
bằng `sh yanshee_client/start.sh --no-ui`.

| Tùy chọn của `start.sh` | Tác dụng |
|---|---|
| `--windowed` | Không mở toàn màn hình (F11 để bật/tắt, Esc để thu nhỏ) |
| `--demo` | Chỉ xem giao diện, có ghi rõ "MÔ PHỎNG" |
| `--no-ui` | Chạy không cần màn hình, kết quả ghi ra terminal (chữ có dấu hiện dạng `\x..`) |

Mạng LAN dùng HTTP không mã hóa, nên người cùng mạng có thể xem được ảnh camera và token. Chỉ dùng trong mạng tin cậy.

## Từ điển ký hiệu trong Chữ → Ký hiệu (22-12-2026)

Chủ dự án đã duyệt chuyển động của 70 từ lấy từ tudienngonngukyhieu.com, qua 3 vòng ([quyết định](../docs/project/decisions.md)). 70 từ này được đưa vào avatar cùng 16 ký hiệu K. Từ «bỏ», «cần quay lại», trùng, loại hay đã có trong K thì không đưa vào.

- **Dữ liệu:**
  - `web/signs.bin` (6,3 MB) và `web/signs.json` chứa 87 động tác và 7.743 đoạn nối tính sẵn.
  - `server/language/dict_signs.json` ghi mã và nghĩa.
  - Cả ba tệp do `experiments/avatar_spike/export_jetson.py` sinh ra. Script nạp trang `?set=all` của `serve.py`; trong venv cần có playwright, ví dụ `AI_edge/.venv-review`.
- **Cách nói:**
  - `signs.py` lấy cách nói từ nghĩa của từ: bỏ «?», tách «/».
  - Số viết bằng chữ: «số ba» ký số 3. Chữ số «3» vẫn chỉ gửi chữ.
  - Nhận cả hai cách bỏ dấu, ví dụ «tiêu hoá» và «tiêu hóa».
  - «mệt» nay ký bằng từ điển `met-khong-8415`; K17 giữ «mệt mỏi».
- **Câu hỏi:** câu có «?» chỉ được ký khi có ký hiệu hỏi (bao nhiêu, bao giờ, thế nào, lúc nào, đúng không, tên là gì). Câu khác vẫn bị từ chối với lý do «câu hỏi».
- **Kiểm tra trên laptop (22-12-2026):**
  - 413 test Python: tất cả test ký hiệu và dữ liệu đạt. Mỗi lần chạy toàn bộ có 1 test thời gian chập chờn (`test_speech`, `test_sequence` hoặc `test_http_tts`); chạy riêng thì đạt.
  - 8 tệp test Node đạt.
  - Chrome 1366×768: avatar mở trong 1,7 s; ký đúng 4 câu có từ điển; từ chối «Tôi bị buồn nôn» và «Tôi đau tai»; không có lỗi JS.
- **NOT_RUN:** Jetson (tải 6,3 MB qua WiFi, FPS), máy tính bảng thật, người Điếc và người dịch VSL đánh giá.

## Luật hai tay và ký nhanh: `--live-signing` (27-12-2026, mặc định tắt)

Chỉ dùng với `k16_a6`. Từ hai tay cần ít nhất 30% mẫu thấy đủ hai tay; "Tôi" được nhận bằng cửa sổ ngắn (điểm từ 0,9); chờ 3 bước thay vì 5 trước khi hiện từ; chỉ có một tay ở ô trái thì đưa về ô phải như lúc train. Exe Đầy đủ bật sẵn, tắt bằng `DEAFCONNECT_LIVE_SIGNING=0`.

Thêm 28-12-2026, cùng tùy chọn này:
- **Ba model cùng quyết định:** cần `server/models/k16_live/mot_tay.onnx` và `doi_vai.onnx` (SHA256 khóa trong `server/recognition/classifier.py`). `doi_vai` chọn từ, A6 và hai model kia bỏ phiếu có phải ký hiệu không. Ngưỡng 0,7 (K04 0,8) giữ nguyên.
- **Đoán tay bị che** (`server/recognition/hand_fill.py`): tối đa 0,8 s khi tay đã hiện lại, 0,3 s khi còn bị che; màn hình vẽ nét đứt màu cam.
- **Hết câu sau 1,3 s nghỉ tay** thay vì 2,0 s. Muốn lâu hơn: đặt `phrase_pause_s` và `live_pause_s` trong `server/config.local.json` (Jetson: cả hai 1,5). Bật sẵn cho mọi lần chạy: `"live_signing": true` cũng trong tệp đó.

Số đo: [backlight_spike](../experiments/backlight_spike/README.md).

## Ngược sáng: `--low-light` (27-12-2026, mặc định tắt)

`python -m server ... --model k16_a6 --low-light` lấy lại bàn tay khi người ký ngược sáng, lấy mẫu 50 ms và nối lúc mất tay tới 0,40 s. Cần `server/models/hand_rescue/mp_landmark_dark.onnx` (28-12: học lại trên ảnh tối, tạo bằng `experiments/backlight_spike/dark_hand.py`) và `rtmw_m.onnx` (SHA256 trong `server/recognition/hand_rescue.py`); thiếu hoặc sai file thì server dừng ngay lúc khởi động. Tải nhiều CPU hơn khi ngược sáng; chưa đo trên Jetson. Số đo và giới hạn: [backlight_spike](../experiments/backlight_spike/README.md).
