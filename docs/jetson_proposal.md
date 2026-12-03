# Chuyển từ Yanshee sang Jetson Orin Nano: ghi nhận và kế hoạch

**Cập nhật:** 02-12-2026. **Trạng thái:** ĐỀ XUẤT. Cấu trúc chưa duyệt, chưa viết code, chưa chạy hệ thống trên Jetson (NOT_RUN).
File này là nơi ghi duy nhất cho việc chuyển sang Jetson. Kết quả nhận diện của V11 nằm trong [k12_v11.md](k12_v11.md).

## 1. Đã chốt

| Nội dung | Nguồn |
|---|---|
| Jetson thay **toàn bộ** Yanshee: camera, màn hình, loa và phần nhận diện đều chạy trên Jetson | Chủ dự án, 02-12-2026 |
| Dùng máy đã có, không mua thêm | Chủ dự án, 02-12-2026 |
| Máy là **Jetson Orin Nano 8GB Developer Kit** | Kết quả lệnh trên máy, mục 2 |

## 2. Kết quả kiểm tra máy (người dùng chạy, 02-12-2026)

| Mục | Kết quả | Ghi chú |
|---|---|---|
| Tên máy | `NVIDIA Orin Nano Developer Kit` | |
| Mã | `nvidia,p3768-0000+p3767-0005`, cùng `p3767-0003` | Bo mạch phát triển `p3768`, module Orin Nano 8GB có khe thẻ SD (`0005`) |
| Phần mềm | **L4T R35.5.0, tức JetPack 5.1.3** (20-02-2024). `nvidia-jetpack` không có trong `dpkg` | |
| Hệ điều hành | Ubuntu 20.04.6, **Python 3.8.10** | |
| RAM | 7,3 GiB tổng, **6,5 GiB đang dùng, chỉ 421 MiB khả dụng** | Chưa rõ chương trình nào dùng |
| Màn hình | Desktop X11, `DISPLAY=:0`. Có màn hình ở cổng `eld#0.0` | `tkinter` của Python 3.8 import được |
| Camera | Lần 1: không có. Lần 2: `/dev/video0`, `/dev/video1` | Chưa rõ loại camera |
| Loa | Chỉ có âm thanh qua HDMI (`card 1`) và cổng âm thanh trong (`card 2`, cần phần cứng thêm). Không có loa USB | Chưa thử phát tiếng |
| Phần mềm khác | Chưa cài `mpg123`. Có Bluetooth và hub USB 2.0/3.0 | |

Tên card âm thanh "Jetson Orin NX HDA" **không** cho biết module là NX; mã `p3767-0005` mới xác định đúng loại máy.

## 3. Hệ quả

| Việc | Kết luận |
|---|---|
| **Server** | **Python 3.8 không chạy được.** Code dùng cú pháp `X \| None` (cần Python 3.10 trở lên), còn `onnxruntime` 1.32 cần Python 3.11 trở lên |
| **Client** | Chạy được bằng Python 3.8 có sẵn: client được viết cho Python 3.5 trở lên, đã có `tkinter` và desktop. Cần cài `mpg123` |
| **MediaPipe** | Bản đang khóa (0.10.31) không có gói ARM64. Bản 1.2.3 có, nhưng phải so landmark trước (mục 5, bước 1) |
| **RAM** | 421 MiB trống là không đủ. Phải tìm chương trình đang chiếm RAM trước khi chạy MediaPipe |
| **Tốc độ** | JetPack 5 không có chế độ Super; Nano tối đa 15 W. Chưa đo được MediaPipe trên máy này |
| **Loa** | Nếu màn hình không có loa thì cần loa USB. Không đề xuất Bluetooth vì dễ trễ và mất kết nối |

Model K12 nhỏ (743.565 tham số) và chạy trên CPU; phần nặng nhất là MediaPipe, cũng chạy trên CPU. Vì vậy, số cần đo là **thời gian MediaPipe xử lý mỗi ảnh**, không phải TOPS.

## 4. Đề xuất

### Phần mềm: giữ JetPack 5.1.3, cài Python 3.12 riêng cho server

| Cách | Ưu điểm | Rủi ro |
|---|---|---|
| **A. Giữ JetPack 5.1.3, Python 3.12 riêng (đề xuất làm trước)** | Không cài lại máy, không mất dữ liệu, không thay Python của hệ thống; gỡ được | Phải kiểm tra glibc và cài được từng gói. Không có chế độ Super |
| B. Cài lại lên JetPack 6.2.x (Ubuntu 22.04, Python 3.10) | Có chế độ Super (25 W, MAXN SUPER) | **Xóa thẻ hoặc ổ đĩa**. Python 3.10 không đủ cho `onnxruntime` 1.32 |
| C. Cài lại lên JetPack 7.2.1 (Ubuntu 24.04, Python 3.12) | Python giống server; có chế độ Super | **Xóa thẻ hoặc ổ đĩa**. Không còn ảnh thẻ SD, phải cài bằng USB. Hỗ trợ Orin mới có |

Chỉ chuyển sang B hoặc C nếu cách A không cài được, hoặc số đo tốc độ không đạt. Phải sao lưu trước, và chủ dự án duyệt.

Cách A dự kiến, **chưa chạy**:
- Server: Python 3.12 trong thư mục người dùng (ví dụ bằng `uv`), `requirements-jetson.txt` riêng có khóa phiên bản. Gói ARM64 cho Python 3.12 thường cần glibc 2.27–2.28 trở lên; Ubuntu 20.04 thường có 2.31, nhưng cần xác nhận (mục 6).
- Client: Python 3.8 của hệ thống, kèm `mpg123`.

### Cấu trúc

```
Jetson Orin Nano
├── dịch vụ 1: server/            Python 3.12 riêng, nghe ở 127.0.0.1:8000
│   ├── recognition/              MediaPipe, bộ quét V11, ONNX
│   ├── language/, speech/        ghép câu, Gemini, tiếng
│   └── models/                   khóa SHA256, dùng chung với laptop
└── dịch vụ 2: device_client/     Python 3.8 hệ thống: camera, giao diện, loa
    ├── core/                     mạng, trạng thái, chống trùng sự kiện (tách từ yanshee_client/)
    ├── devices/jetson.py         camera USB, loa, màn hình
    └── devices/yanshee.py        phần riêng của robot cũ, giữ để quay lại
```

| Phần | Thay đổi |
|---|---|
| `server/` | Giữ logic. Cho phép cỡ khung hình khác qua cấu hình (hiện cố định 640×480). Đặt `"host": "127.0.0.1"`, vẫn giữ token |
| `yanshee_client/` | Giữ nguyên. Chỉ tách `core/` sau khi bản Jetson chạy được |
| Khởi động | Hai dịch vụ `systemd`, tự chạy lại khi lỗi. Giao diện chỉ mở sau khi desktop sẵn sàng |

- **Vì sao tách hai chương trình:** server và client cần hai bản Python khác nhau. Khi giao diện hoặc loa lỗi, nhận diện vẫn chạy. Giao thức và các bài kiểm tra hiện có dùng lại được, và vẫn quay về laptop được. Cái giá là phải nén rồi giải nén JPEG; chỉ bỏ bước này nếu số đo cho thấy nó đáng kể.
- **Mạng:** không cần laptop hay Wi-Fi để gửi ảnh. Chỉ Gemini và tiếng cho câu mới cần Internet; câu thông dụng đã có MP3.
- **Camera:** nên gắn **dọc**. V11 đổi tọa độ về khung 9:16, nên khung ngang 4:3 chỉ dùng khoảng 42% chiều rộng ở giữa. Việc này cần sửa code cỡ khung hình và kiểm tra lại.

## 5. Các bước và điều kiện đi tiếp

| Bước | Việc làm | Điều kiện đi tiếp (đề xuất, duyệt trước khi đo) |
|---|---|---|
| 1. Laptop | So MediaPipe 1.2.3 với 0.10.31 trên cùng video, trong môi trường riêng | Đặt giới hạn lệch landmark và số video đổi kết quả **trước khi xem kết quả** |
| 2. Jetson: chuẩn bị | Tìm chương trình chiếm RAM; kiểm tra glibc, camera, loa, Internet (mục 6) | Đủ RAM trống; camera và loa hoạt động |
| 3. Jetson: cài đặt | Python 3.12 riêng cho server; `mpg123` cho client. Chạy `verify_models` và toàn bộ bài kiểm tra | Tất cả PASS, ONNX trên ARM64 khớp dữ liệu đối chiếu |
| 4. Đo tải | Chạy liên tục 30 phút với camera thật, ghi nhiệt độ và mức điện | Xử lý ≥ 15 ảnh/giây, p95 ≤ 100 ms/ảnh, không giảm xung vì nóng |
| 5. Chạy thật | Camera, màn hình, loa; rút mạng, rút camera, tắt rồi mở lại | Tự hồi phục; không tự tạo ra từ khi bị gián đoạn |
| 6. Người ký | Ghi nhãn từng lần ký, cùng kịch bản trên laptop và Jetson | Kết quả Jetson không kém laptop quá mức đã đặt trước |
| 7. Chuyển đổi | Dùng Jetson, vẫn giữ laptop và Yanshee để quay lại | Chủ dự án duyệt |

Nếu bước 4 không đạt, thử theo thứ tự: tản nhiệt tốt hơn; chạy MediaPipe trên GPU (bản Linux dùng OpenGL, không phải CUDA, và phải so landmark lại); cài lại JetPack mới để có chế độ Super (cách B hoặc C). **Không giảm ngưỡng hay bỏ bước kiểm tra để đạt tốc độ.**

Không bỏ bước kiểm tra phiên bản MediaPipe trong `classifier.py` chỉ để server chạy được. Đổi phiên bản phải qua bước 1.

## 6. Lệnh kiểm tra tiếp theo (chưa có kết quả)

Chỉ đọc thông tin, không cài gì. Lệnh cuối **phát một câu thử qua loa của màn hình**, nên hãy để âm lượng vừa phải:

```sh
echo "== RAM DANG DUNG"; ps -eo pid,comm,%mem,rss --sort=-rss | head -8
echo "== O DIA"; df -h / | tail -1
echo "== CHE DO DIEN"; nvpmodel -q 2>/dev/null | head -2
echo "== GLIBC"; ldd --version | head -1
echo "== CAMERA"; for d in /sys/class/video4linux/video*; do echo "$(basename $d): $(cat $d/name)"; done
echo "== INTERNET"; curl -sI -m 10 https://pypi.org | head -1 || echo "khong ket noi"
echo "== THU LOA HDMI"; aplay -D plughw:1,3 /usr/share/sounds/alsa/Front_Center.wav
```

Ghi lại thêm: có nghe thấy "Front center" không, và Jetson có đang chạy việc gì khác cần giữ lại không.

## 7. Đang chờ chủ dự án

| Câu hỏi | Đề xuất |
|---|---|
| Có so MediaPipe 1.2.3 với 0.10.31 trên laptop không? | **Có.** Đây là bước bắt buộc trước khi cài server lên Jetson. Làm trong môi trường riêng, server hiện tại không bị ảnh hưởng |
| Có chọn lại cấu hình bộ quét V11 thành bản mới không? Nếu có, chấp nhận tối đa bao nhiêu phần trăm động tác thường ngày bị nhận thành từ? | **Có, tối đa 5%.** V11 hiện tại giữ nguyên. Xem [k12_v11.md](k12_v11.md) |
| Màn hình có loa không, hay cần mua loa USB? | Chờ kết quả thử loa ở mục 6 |
| Có giữ JetPack 5.1.3 (cách A) không? | **Có**, cho tới khi cách A không cài được hoặc số đo không đạt |

## 8. Thông tin tham khảo

| | Orin Nano 8GB (máy đang có) | Orin NX 8GB |
|---|---|---|
| CPU | 6 nhân Cortex-A78AE | 6 nhân Cortex-A78AE¹ |
| AI tối đa (INT8, sparse, chế độ Super) | 67 TOPS | 117 TOPS¹ |
| Chế độ điện trong JetPack 6.2 | 15 W, 25 W, MAXN SUPER | 10, 15, 20, 40 W, MAXN SUPER |

¹ Bảng của NVIDIA không hiện rõ tên cột, nên các giá trị này được suy ra. Không đọc được datasheet riêng (lỗi 403).

| Thư viện đang khóa | Gói ARM64 trên PyPI |
|---|---|
| `onnxruntime` 1.32.0, `numpy` 2.5.5 | Có cho Python 3.12 |
| `opencv-python-headless` 4.14.0.94, `edge-tts` 7.3.1 | Có (không phụ thuộc phiên bản Python) |
| **`mediapipe` 0.10.31** | **Không có.** Có 0.10.18 trở về trước (0.10.9 có cho Python 3.8), rồi 1.0.0 đến 1.2.3 |

Nguồn, xem ngày 02-12-2026:
- [NVIDIA Jetson Orin](https://www.nvidia.com/en-us/autonomous-machines/embedded-systems/jetson-orin/), [danh sách module](https://developer.nvidia.com/embedded/jetson-modules).
- [JetPack 6.2](https://docs.nvidia.com/jetson/jetpack/6.2/release-notes/index.html): các chế độ điện. [JetPack 7.2.1](https://developer.nvidia.com/embedded/jetpack/downloads/archive-7.2.1.md): Ubuntu 24.04, cách cài.
- Mã module: hướng dẫn Jetson Linux [r39.2](https://docs.nvidia.com/jetson/archives/r39.2/DeveloperGuide/), [r38.2](https://docs.nvidia.com/jetson/archives/r38.2/DeveloperGuide/), [r36.5.2](https://docs.nvidia.com/jetson/archives/r36.5.2/DeveloperGuide/index.html).
- PyPI: [mediapipe](https://pypi.org/project/mediapipe/), [onnxruntime](https://pypi.org/project/onnxruntime/), lấy trực tiếp từ API của PyPI.
