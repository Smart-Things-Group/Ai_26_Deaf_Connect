# Thử nghiệm khả thi: nhiều phiên website/WebView IP

- **Trạng thái:** EVIDENCE — spike ban đầu và mã opt-in sau khi chủ dự án duyệt; chưa bật trên Jetson.
- **Nguồn:** yêu cầu chủ dự án ngày 06-12-2026 cho DCV-67/68/69/70/71; `server/recognition/hub.py`, `server/api/http_api.py`, `web/`, `android_webview/`.
- **Người phụ trách:** Codex.
- **Ngày cập nhật:** 07-12-2026.
- **Mục đích:** kiểm chứng trạng thái nhận diện của hai camera có thể tách độc lập mà không chạm server/model đang chạy; xem trước khung giao diện theo luồng Android.
- **Giới hạn bằng chứng:** tracker/classifier trong kiểm thử là giả lập; không có điện thoại qua ADB, không đo tải Jetson, không mở camera thật, không kiểm tra bảo mật phiên qua HTTP. Bản HTML là mockup không gọi server.

## Kết quả

| Kiểm tra | Kết quả | Diễn giải |
|---|---:|---|
| Gate khi bắt đầu | FAIL, exit 1, 0/100 | Trước khi chủ dự án duyệt bổ sung, chỉ thực hiện spike và mockup. Quyết định duyệt sau đó được ghi riêng ở cuối tài liệu; gate giữ nguyên. |
| Server hiện hành, máy thứ hai mở phiên | PASS cho phép thử xác định hiện trạng | `tests.test_hub.HubTest.test_second_robot_cannot_steal_a_live_session_but_can_after_timeout`: máy thứ hai nhận `SessionBusy` khi máy đầu còn hoạt động. API ánh xạ lỗi này thành HTTP 423. |
| Nhiều máy xem chung | PASS cho phép thử hiện trạng | Hai test `tests.test_web` về public view và viewer không chiếm phiên đạt; đây vẫn là **cùng một phiên/ảnh/kết quả**. |
| Hai camera xử lý độc lập trong spike | PASS, 2/2 test | Hai `Hub` chạy đồng thời với cùng mốc nguồn và dãy frame, trả G01 cho A, G02 cho B. Event ID chứa đúng session ID; đóng A không mất event B; giới hạn 2 phiên trả `SessionBusy` cho máy thứ ba. |
| Website/WebView IP trên nhiều điện thoại thật | NOT_RUN | `adb devices` không có thiết bị. HTTPS/cấp quyền camera, tải Jetson, TTS và cách ly dữ liệu trên API chưa được kiểm chứng. |
| Bản xem trước giao diện cũ | SUPERSEDED sau đối chiếu ảnh Android do chủ dự án gửi | `frontend_preview.html` và các ảnh `preview_*` từng đặt camera trong thẻ Hội thoại và hiển thị cả nút chưa có chức năng web. Không dùng chúng làm chuẩn cho giao diện hiện hành; xem cập nhật giao diện chạy thật dưới đây. |

## Cách chạy lại

Sau khi chủ dự án gửi năm ảnh Android, giao diện chạy thật trong `jetson/web/` được sửa theo trục Trang chủ → Hội thoại → màn nhận diện ký hiệu riêng → Về hội thoại. Màn camera riêng đối chiếu với `android_app/app/src/main/java/vn/deafconnect/pilot/AutoSignActivity.java`; Trang chủ và Hội thoại đối chiếu với `ProductActivity.java`. Ở lần sửa đầu, web chỉ có xử lý ký hiệu, nên chưa hiển thị Nhập chữ, Mic, Câu nhanh. Lần cập nhật 07-12 đã thêm các chức năng này; xem bảng bổ sung bên dưới. Các sự kiện và trạng thái camera vẫn lấy từ đường server cũ. `web_home_current.png`, `web_conversation_current.png`, `web_sign_current.png` là ảnh render Chrome headless ở viewport 420 × 900; camera và server thật chưa chạy trong phép xem này.

Từ `jetson/`:

```powershell
python -m unittest tests.test_hub.HubTest.test_second_robot_cannot_steal_a_live_session_but_can_after_timeout -v
python -m unittest tests.test_web.WebTest.test_public_view_needs_no_token_but_camera_api_still_does tests.test_web.WebTest.test_viewer_does_not_keep_the_session_alive_or_block_a_new_client -v
python -m unittest discover -s docs/evidence/web_multi_session_spike_2026_12_06 -p test_session_pool_spike.py -v
```

Lệnh thứ ba đạt `Ran 2 tests ... OK` sau khi sửa bài test so `event_id`: trường `age_ms` thay đổi theo thời gian nên không được so nguyên JSON giữa hai lần poll. Lần gọi trực tiếp file Python trước đó lỗi `ModuleNotFoundError` do đường dẫn import; dùng `unittest discover` từ `jetson/` như trên.

## Điều kiện trước tích hợp

1. Thiết kế định danh và quyền truy cập từng phiên. Hiện API dùng một bearer token chung; biết token và session ID có thể truy cập dữ liệu phiên khác. Không được chỉ nhân bản `Hub` rồi công bố đã cách ly người dùng.
2. Giữ camera USB Jetson là một nguồn riêng. Camera mỗi điện thoại gửi vào phiên riêng; xử lý quyền camera trên IP HTTP bằng HTTPS hoặc bridge native Android.
3. Đo CPU/RAM/độ trễ và số frame thực trên Jetson khi ít nhất hai điện thoại cùng ký. Đặt giới hạn tải theo bằng chứng, đóng/khôi phục một phiên không ảnh hưởng phiên khác.
4. Kiểm thử nhiều điện thoại thật: ảnh, nhãn, câu, TTS và lịch sử không lẫn; kiểm tra mất mạng, tải lại trang, phiên hết hạn và người dùng truy cập trái phiên.

## Cập nhật sau khi chủ dự án duyệt mở rộng ngoại lệ

Chủ dự án đã duyệt sửa server, website và WebView trước gate trong hội thoại ngày 06-12; `docs/project/decisions.md` ghi phạm vi. Gate vẫn 0/100, không sửa tiêu chí/trạng thái. Chế độ sản phẩm mới là **opt-in** (`--multi-session`), chưa bật trên Jetson đang phục vụ. Demo HTTP một phiên vẫn là mặc định.

| Bước | File | Lệnh thực chạy / dữ liệu | Kết quả | Giới hạn |
|---|---|---|---|---|
| Server đa phiên | `server/recognition/session_pool.py`, `server/api/http_api.py`, `server/__main__.py`, `tests/test_multi_session.py` | `python -m unittest tests.test_multi_session -q`: hai camera giả lập cùng frame/mốc, token A/B, USB reconnect, khóa lời gọi model, thu hồi phiên ngắt | PASS 6 test, gồm HTTPS client | MediaPipe/ONNX đồng thời và tải Jetson NOT_RUN |
| Camera điện thoại | `web/app.js`, `web/index.html`, `web/app.css` | `node --check web/app.js` | PASS cú pháp | Trình duyệt/camera điện thoại thật NOT_RUN |
| HTTPS camera USB | `yanshee_client/net.py`, `yanshee_client/config.py`, `server/tools/create_client_config.py`, `server/tools/create_local_tls.py` | `python -m server.tools.create_local_tls --server-ip 192.168.50.1`; unit test TLS xác minh CA và SAN `127.0.0.1` | PASS trên laptop | Chứng chỉ chưa cài trên Jetson/điện thoại; `ca.key` không được chép lên Jetson |
| WebView IP | `android_webview/app/src/main/AndroidManifest.xml`, `MainActivity.java`, `res/xml/network_security_config.xml` | `.\android_webview\build.ps1` | PASS, APK SHA256 `B3BF04B6E237A3562E1C51BCCA6F65664EF429380AB92E78F9A5D2D9837FCCB2` | Không có thiết bị ADB; cấp quyền camera và HTTPS trên máy thật NOT_RUN |
| Regression | Toàn `jetson/tests` | `python -m unittest discover -s tests -q` | PASS 295 test, exit 0 trước khi thêm hai bài test khóa model/thu hồi phiên; sau thay đổi cuối, `python -m unittest tests.test_multi_session tests.test_web -q` PASS 19 test | Không thay cho tải/camera thật |
| Giao diện website theo Android | `web/index.html`, `web/app.css`, `web/app.js`; `web_home_current.png`, `web_conversation_current.png`, `web_sign_current.png` | `node --check web/app.js`; `python -m unittest tests.test_web tests.test_multi_session -q`; Chrome CDP bấm Trang chủ → Hội thoại → Ký hiệu → Về hội thoại | PASS cú pháp, 19 test và điều hướng render | Camera, nhận diện, lịch sử và nhiều máy thật chưa được thử trong lần sửa giao diện này |

Chứng chỉ pilot hiện tạo trong `dist/private/tls/`, không thuộc Git: SHA256 `ca.crt` = `da51cde22c9f461058dd318775aa64e1b6bb2e7b9a47615307df0ffc7ff4a725`, `server.crt` = `cb689e48108cd66d06a75337c81333685c8e74b525b82e3aadf95a4349374b02`. Bộ chứng chỉ đầu tiên bị kiểm tra TLS từ chối vì thiếu Authority Key Identifier; đã sửa script, thay bộ chứng chỉ trong thư mục riêng và kiểm tra TLS PASS. Không commit khóa riêng.

**Còn thiếu trước khi công bố đa phiên sử dụng được:** tin cậy CA trên điện thoại/WebView; hai điện thoại cùng ký qua website HTTPS; USB + hai điện thoại cùng nhận diện trên Jetson; tải CPU/RAM/FPS/độ trễ; TTS riêng phiên điện thoại; phục hồi phiên/lịch sử sau tải lại; hoàn thiện chức năng DCV-69/70/71 và duyệt giao diện. Không suy từ 4 test giả lập rằng các mục này đạt.

## Bổ sung giao diện và chức năng Hội thoại 07-12-2026

Theo yêu cầu sau năm ảnh Android, `web/index.html`, `web/app.css`, `web/app.js` đã có Trang chủ, Hội thoại, màn ký hiệu riêng, Nhập chữ, Mic, Câu nhanh, Lịch sử và màn Đối diện. Luồng ký giờ hiện bản nháp để Dùng/Sửa/Bỏ; danh sách từ ký của server cho phép bỏ từ cuối trước khi chốt. Lịch sử phiên, bản nháp nhập chữ và câu nhanh cá nhân lưu bằng `localStorage` của từng thiết bị, không đồng bộ server. Website dùng Web Speech API nếu trình duyệt hỗ trợ; `android_webview/WebViewSpeechBridge.java` dùng Android SpeechRecognizer và chuyển sự kiện tạm/cuối vào trang. Route `/v1/voice/nova` chỉ bật nếu `OPENAI_API_KEY` và `NOVA_TTS_DATA_PROCESSING_APPROVED=true` trên server; chưa có key/duyệt để gọi NOVA thật.

| Bước | Lệnh hoặc thao tác thực chạy | Kết quả | Giới hạn |
|---|---|---|---|
| Cú pháp JS/Python | `node --check web/app.js`; `python -m py_compile server/speech/nova.py server/api/http_api.py server/__main__.py` | PASS | Không kiểm tra camera/mic thật |
| Unit test voice, HTTP và phiên | `python -m unittest tests.test_nova_voice tests.test_http_tts tests.test_web tests.test_multi_session -q` | PASS 41 test | OpenAI được mock; không kiểm tra NOVA thật |
| Regression Jetson | `python -m unittest discover -s tests -q` | PASS 300 test | Server/MediaPipe/Jetson thật NOT_RUN |
| Xem giao diện | Chrome CDP 420 × 900: Trang chủ, bản nháp Nhập chữ, chốt, Câu nhanh, Mic giả lập interim/final, callback bridge giả lập, kết thúc và xem Lịch sử; ảnh `web_conversation_features.png` | PASS cho render và trạng thái mô phỏng | Trình duyệt/điện thoại thu âm thật NOT_RUN |
| Build WebView | `.\android_webview\build.ps1` | PASS; APK SHA256 `A3D16E6B85FF95FBC75CFABFCB8283A82237A57D37C43E357BD802B5C30CF88B` | Cài APK, cấp mic/camera, WebView HTTPS, ký thật NOT_RUN |
| Dùng NOVA | Không chạy gọi API vì server chưa có key và chấp thuận gửi câu | NOT_RUN | `gpt-4o-mini-tts` có lịch ngừng 06-01-2027; cần thay và kiểm tra lại trước dùng dài hạn |

Bảng bổ sung là tình trạng mã và phép đo đến ngày 07-12, không thay các PASS/NOT_RUN lịch sử ở trên. Giao diện và build chưa chứng minh người dùng trên hai điện thoại nhận diện, nghe và lưu lịch sử độc lập. Gate harness giữ nguyên.

## Tiếp tục kiểm tra 07-12-2026: bỏ ký hiệu cuối và APK trên SM-G986B

- **Trạng thái:** EVIDENCE; chưa nghiệm thu hoặc phát hành. **Nguồn:** yêu cầu chủ dự án trong hội thoại tiếp tục website/WebView, cùng mã và quyết định 06-12. **Phụ trách:** Codex. **Giới hạn:** chỉ một điện thoại qua ADB và HTTPS laptop; chưa thu âm/ký thật.
- Đã rà `git status` trong repository `jetson/` trước khi sửa: các file V12 đang thay đổi độc lập. Lượt này chỉ sửa `web/app.js`, `web/index.html`, thêm `web/sign_review.js`, `tests/test_sign_review.cjs`, sửa `tests/test_web.py`, và sửa xử lý lỗi TLS trong `android_webview/.../MainActivity.java`. Không sửa model production hay app Android chính.
- Lỗi tìm thấy: khi kết quả có nhiều sự kiện và chỉ một số có `words`, nút “Bỏ ký hiệu cuối” gom mọi `words` thành một phần, làm mất văn bản của sự kiện không có `words`. Mã mới chỉ thay đổi sự kiện cuối: bỏ từ cuối khi có `words`, hoặc bỏ cả đoạn cuối khi không có `words`. Các đoạn trước giữ nguyên thứ tự, văn bản và ID. Khi một sự kiện chỉ còn một từ, bỏ sự kiện đó; không sửa các đoạn khác.

| Phép kiểm tra thực chạy | Kết quả | Giới hạn |
|---|---|---|
| `python .harness/harness.py --root . status` rồi `gate` từ gốc | `gate` exit 1, 0/100 | Không thay gate. Lần gọi `status`/`gate` đồng thời đầu tiên vướng khóa harness, đã chạy `gate` riêng thành công. |
| `node --check web/app.js`; `node --check web/sign_review.js`; `node --test tests/test_sign_review.cjs` | PASS cú pháp, 3/3 bài test hành vi với `words`, không `words`, và trường hợp trộn | Chưa phải thao tác camera thật. |
| `python -m unittest tests.test_web tests.test_multi_session tests.test_nova_voice tests.test_http_tts -q`; `python -m unittest discover -s tests -q` | PASS 41/41 và 300/300 | Voice/OpenAI và đa phiên dùng giả lập trong test. |
| `python -m server --host 127.0.0.1 --port 8443 --multi-session --max-sessions 3 --tls-cert dist/private/tls/server.crt --tls-key dist/private/tls/server.key --public-view --no-tts --no-gemini` trên laptop; `requests.get(..., verify='dist/private/tls/ca.crt')` | Preflight V11 PASS; `/v1/health` và `/web/sign_review.js` trả 200 qua HTTPS xác thực CA | Không đo Jetson hoặc camera; NOVA tắt. |
| `.\android_webview\build.ps1`; `adb install -r ...apk`; `adb shell pm path`; `adb pull .../base.apk`; `Get-FileHash` | PASS build/cài; SHA-256 APK build và APK kéo lại cùng bằng `B8C44C311F957DFE222E5B0456ECC99E217CEE1943133ABA97CBE75A65FB9346` | Gói thử riêng `vn.deafconnect.jetsonview`. |
| `adb reverse tcp:8443 tcp:8443`, WebView mở `https://127.0.0.1:8443/` | **FAIL tải trang trên máy:** log `Trust anchor for certification path not found`, `net_error -202`; sau sửa, WebView hiển thị thông báo chứng chỉ chưa tin cậy và không bỏ qua TLS | CA pilot chưa cài làm CA tin cậy trên điện thoại; chỉ sao chép `ca.crt` vào Downloads rồi xóa sau thử, không cài CA/khóa riêng. URL WebView đã trả về mặc định, ADB reverse và server thử đã dừng. |
| Quyền camera/mic, STT tạm/cuối, dừng/nghe tiếp, bản nháp, lịch sử, câu nhanh trên APK; hai điện thoại cùng ký; độ trễ/tiếng vọng TTS; NOVA thật | **NOT_RUN** | Trang chưa tải qua HTTPS tin cậy; chỉ có một điện thoại, không có key/duyệt NOVA. |

WebView là gói IP riêng kết nối Jetson, không phải app Android chính. `server/.env` và khóa riêng không được đưa vào web/Git. File ảnh CDP cũ chỉ là kiểm tra giao diện giả lập; không đổi thành kết quả thiết bị. Để chạy phép thử còn thiếu, cần CA được thiết bị tin cậy, server HTTPS trên Jetson hoặc laptop thí nghiệm, và điện thoại thứ hai cho kiểm tra cô lập. Đã đối chiếu [lịch ngừng API chính thức của OpenAI](https://developers.openai.com/api/docs/deprecations) ngày 07-12: `gpt-4o-mini-tts` dự kiến ngừng **06-01-2027**, nhà cung cấp nêu `gpt-realtime-2.1-mini` để thay thế. Cần thiết kế/chạy thử đường thay thế trước khi dùng lâu dài; lần này chưa đổi route NOVA đang tắt vì chưa có key và chấp thuận xử lý dữ liệu.
