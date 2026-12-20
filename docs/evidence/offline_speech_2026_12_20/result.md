# Giọng đọc và nhận lời nói offline: số đo trên laptop

**Ngày:** 20-12-2026 · **Máy:** laptop Windows, Python 3.13, 2 luồng CPU. **Jetson, micro thật, người nói thật tại chỗ: NOT_RUN.**

## Chọn model

300 câu FLEURS tiếng Việt (người thật đọc, trung bình 12,9 s), tỉ lệ từ sai (WER), thấp hơn là tốt:

| Model (int8) | Tải về | WER | WER khi thêm ồn 10 dB |
|---|---:|---:|---:|
| Zipformer 30M (chọn) | 25 MB | 9,0% | 10,3% |
| Zipformer 2025-04-20 | 57 MB | 10,7% | 11,3% |

FLEURS có trong danh sách dữ liệu train của model 30M, nên số thật với người lạ có thể kém hơn. PhoWhisper chưa đo.

## Chặn chữ giả từ tiếng ồn

200 tiếng ồn thật (ESC-50, 50 loại) và 276 câu FLEURS dài tối đa 10 s:

| Cách | Tiếng ồn ra chữ | WER | Câu bị bỏ |
|---|---:|---:|---:|
| Không lọc | 189/200 | 6,1% | 0 |
| VAD 0,7 | 30/200 | 11,4% | 7 |
| **Chỉnh âm lượng rồi VAD 0,7 (đang dùng)** | 27–28/200 | 5,9–6,0% | 0 |
| Chỉnh âm lượng rồi VAD 0,5 | 42/200 | 5,9% | 0 |

Với cấu hình đang dùng và ồn 10 dB: WER 7,9%. Tiếng còn lọt chủ yếu là ho, hắt hơi, cười, thở và tiếng con vật.

## Giới hạn

- Câu một hoặc hai âm tiết hay sai: giọng Piper đọc 20 từ/câu ngắn × 3 lần, sai 19/60 ("Có" thành "con", "Dạ" thành "sạc", "Hôm qua" thành "thông qua"). "Có sốt không" ra "có suất không".
- Chữ không có dấu câu, tên riêng viết thường.

## Tải máy

- RAM thêm: Piper khoảng 215 MB, nhận lời nói khoảng 100–240 MB (câu tối đa 10 s). Với câu tới 15 s là 330 MB.
- Thời gian nhận một câu: trung bình 0,20 s (laptop); trên trình duyệt chữ hiện 0,2–0,5 s sau khi chốt câu.
- Nhận diện ký hiệu A5 khi đọc và nghe chạy **liên tục không nghỉ** (xấu nhất; laptop đang chạy pin nên chậm; Windows không có mức ưu tiên thấp như Linux):

| CPU cho phép | Một mình | Có giọng nói chạy cùng | Chậm đi |
|---|---:|---:|---:|
| Mọi nhân | 10,0 ảnh/s | 8,5 ảnh/s | 15% |
| 4 luồng | 9,5 ảnh/s | 6,2 ảnh/s | 35% |

  Cả bốn lượt vẫn ra đúng 4 lần K01. Dùng thật thì mỗi câu chỉ bận dưới một giây.

## Trình duyệt

Chrome, micro giả phát 3 câu FLEURS thật: bản cuối đúng 2/3 câu trọn vẹn, câu còn lại sai một từ ("đô vật" thành "lô vật"); bấm nhanh, dừng giữa chừng, chuyển sang Nhập chữ đều chạy; không gọi ra ngoài. 362 test Python và `tests/mic_segments.test.js` đạt.
