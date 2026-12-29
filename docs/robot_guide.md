# Hướng dẫn chạy và kiểm thử trên robot

Yêu cầu: Python 3.5.3 với `cv2` và `numpy`, `mpg123`. Để hiện giao diện cần thêm desktop, Tkinter và font có dấu tiếng Việt.
Không cài MediaPipe hay ONNX Runtime lên robot. Không nâng OS, không thay Python và không tự đặt `DISPLAY=:0`.

## 1. Chuẩn bị

1. Kết nối laptop và robot vào **cùng một mạng Wi-Fi**. Ngày 29-11-2026, laptop ở `192.168.1.6`, còn robot lần trước ở `192.168.100.183`, và laptop không kết nối được tới robot.
2. Đóng notebook đang dùng camera.
3. Trên laptop, làm các bước 3–6 trong README. Mỗi khi IP laptop thay đổi, chạy lại `server.tools.create_client_config` và chép `config.json` mới.

## 2. Kiểm tra HDMI (chỉ xem, không thay đổi gì)

Chạy trong terminal JupyterLab. Nếu thiếu một lệnh, ghi lại lỗi và chạy lệnh tiếp theo.

```sh
tvservice -s
systemctl get-default
ps aux | grep -E '[X]org|[l]xsession|[l]ightdm'
python3 -c "import tkinter; print(tkinter.TkVersion)"
fc-list | grep -iE "dejavu|noto|liberation|freesans" | head
free -m
```

Terminal trong JupyterLab thường không gắn với desktop, nên việc Tkinter báo thiếu display ở đó **chưa** chứng minh HDMI bị lỗi.
Nếu có desktop, cắm màn hình và chuột rồi mở terminal ngay trên màn hình HDMI. Nếu không có desktop, gửi lại kết quả các lệnh trên trước khi thay đổi cấu hình robot.

## 3. Cài đặt

Tải `dist\yanshee_client.zip` và `dist\private\config.json` vào `/home/pi/jupyter/deaf_connect/` qua JupyterLab, rồi chạy:

```sh
cd /home/pi/jupyter/deaf_connect
# Nếu đã có bản cũ, sao lưu trước:
[ -d yanshee_client ] && cp -r yanshee_client "yanshee_client.backup.$(date +%Y%m%d_%H%M%S)"
python3 -m zipfile -e yanshee_client.zip .
mv config.json yanshee_client/config.json
chmod 600 yanshee_client/config.json
```

Bản sao lưu cũng chứa token, nên không chia sẻ nó.

## 4. Kiểm tra rồi chạy

Chạy theo thứ tự sau. Các lệnh có giao diện phải chạy trên desktop HDMI.

```sh
cd /home/pi/jupyter/deaf_connect
python3 -m yanshee_client.check_env --camera --server
sh yanshee_client/start.sh --demo      # kiểm tra chữ, dấu tiếng Việt, các nút
sh yanshee_client/start.sh --no-ui     # kiểm tra camera, mạng, loa; Ctrl+C để dừng
sh yanshee_client/start.sh             # chạy đầy đủ
```

- `check_env` in PASS, FAIL hoặc NOT_RUN cho từng mục. Mục `server` chỉ kiểm tra có kết nối được không. Nếu token sai, lỗi sẽ hiện khi chạy client.
- **Ghi lại dòng `METRICS sent_fps=... rtt_avg_ms=... camera_fps=... encode_avg_ms=...`**, in khoảng 10 giây một lần. `camera_fps` là tốc độ đọc camera, `encode_avg_ms` là thời gian nén một ảnh. Thử trên video cho thấy ở mức 10 FPS trở xuống, hệ thống bỏ lỡ hầu hết ký hiệu. Nếu FPS dưới khoảng 15, cải thiện tốc độ trước khi đánh giá nhận diện.
- Khi đang chạy, mở terminal khác để xem bộ nhớ bằng `free -m`. Theo dõi ít nhất 15 phút.
- Sau khi thoát, chạy `pgrep -fa 'yanshee_client|mpg123'`. Nếu không còn tiến trình nào thì chương trình đã thoát hết.

## 5. Kiểm thử ký thật

Cần người ký và người ghi kết quả. Quay video **cả người ký lẫn màn hình HDMI trong cùng khung hình, có thu tiếng**, tốt nhất ở 60 FPS.
Ghi cả lần đúng và lần sai. Không đổi ngưỡng giữa các lượt.

Cách ký: giữ tay trong khung và đứng yên một nhịp, ký trọn câu, rồi **giữ yên tay trong khung khoảng nửa giây** trước khi hạ tay.

| # | Tình huống | Số lượt | Kết quả cần có |
|---|---|---|---|
| 1 | Từng từ K01–K12, mỗi lần chỉ ký một từ | 10 mỗi từ | Từ đúng hiện ngay. Sau khoảng 2 giây, từ đó được đọc một lần và không gọi Gemini |
| 2 | "Tôi" rồi "Đau bụng", nghỉ ngắn giữa hai từ | 10 | Hiện hai từ, sau đó là một câu, kèm hai từ gốc bên dưới |
| 3 | Ký một từ hai lần, có nghỉ ngắn | 10 cặp | Từ đó xuất hiện đúng hai lần trong cụm |
| 4 | Ký một cụm, đợi 3 giây rồi ký cụm khác | 10 cặp | Hai kết quả riêng, đúng thứ tự |
| 5 | Chạm tóc, chỉnh áo, duỗi tay, đứng yên | 20 mỗi loại | Không hiện chữ, không phát tiếng |
| 6 | Đưa tay ra khỏi khung khi đang ký, đợi 1 giây rồi đưa tay vào lại | 10 | Không nhận đoạn bị ngắt. Nghỉ một nhịp rồi ký lại thì nhận được |
| 7 | Sau khi hiện hai từ, tắt ngay Wi-Fi robot trong 3 giây, dùng giao diện hoặc bàn phím trên desktop HDMI | 5 | Nếu cụm chưa chốt trước khi mất mạng: không có câu từ Gemini, nhưng các từ vẫn hiện và có thể được đọc. Tự kết nối lại. Ghi riêng các lượt đã chốt trước khi mất mạng |
| 8 | Dừng rồi chạy lại server khi đang ký | 5 | Kết nối lại, không ghép đoạn cũ, không lặp câu cũ |
| 9 | Tắt đọc tiếng khi đang phát, sau đó bật lại | 5 | Tiếng dừng ngay, câu cũ không được đọc lại |
| 10 | Ngắt Internet của laptop nhưng giữ LAN, rồi ký hai từ | 3 | Nguyên các từ vẫn hiện. Nếu âm thanh chưa có sẵn thì có thể không phát tiếng |

Với mỗi câu của Gemini, người biết VSL cần ghi câu đó **có đúng nghĩa các từ gốc không**, và có thêm, bớt hay đổi ý không.
Không dùng kết quả để hỗ trợ cấp cứu hay khám chữa bệnh.

Với tình huống 7, không chạy thao tác tắt Wi-Fi qua JupyterLab, vì mất Wi-Fi là mất luôn terminal.

Mỗi lượt ghi: người ký, khoảng cách, ánh sáng, nhãn đúng, từ hoặc câu hiện ra, nguồn câu (`source` trong terminal), số lần hiện và số lần đọc.
Báo riêng **bỏ lỡ, sai nhãn, thêm câu và lặp câu**, kèm số lượt. Không gộp thành một tỉ lệ chung.

## 6. Đo độ trễ

**Cách 1: từ video. Dùng cách này để báo cáo thời gian thật sau khi ký xong.** Trên cùng video, tìm ba mốc:
- `t0`: ảnh đầu tiên mà người biết ký xác nhận là đã ký xong.
- `t1`: ảnh đầu tiên thấy chữ.
- `t2`: thời điểm bắt đầu nghe thấy tiếng.

Tính `t1 − t0` và `t2 − t0`, rồi báo số lượt, trung vị và p95. Với video 60 FPS, mỗi mốc có sai số khoảng ±17 ms.

**Cách 2: từ log, để tìm bước bị chậm.** Robot ghi vào `yanshee_client/logs/ui_trace.csv`, chỉ dùng đồng hồ robot (`robot_ms`). Nối với `logs/trace.jsonl` trên laptop theo `event_id`:
- Dòng `received`: thời gian tới khi client nhận được sự kiện.
- Dòng `word`: thời gian tới khi Tkinter vẽ xong một từ.
- Dòng `text`: thời gian tới khi Tkinter vẽ xong chữ, chưa tính độ trễ của màn hình.
- Dòng `audio`: thời gian tới khi khởi động `mpg123`, chưa tính lúc loa thật sự phát tiếng.
- `ms_after_boundary`: tính từ mốc hệ thống **ước lượng** tay bắt đầu nghỉ, không phải mốc người ký xác nhận.
- Với câu ghép từ K12, thời gian của `text` và `audio` gồm cả lúc chờ chốt cụm (2 giây) và Gemini (tối đa 3,5 giây).
- `ms_after_ready`: tính từ ảnh cuối cùng cần để chốt vùng ký. Khi chốt nhờ tay nghỉ, khoảng từ `boundary` đến `ready` luôn ≥ 250 ms.
