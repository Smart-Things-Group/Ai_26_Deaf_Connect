# V12 vòng 4 (train lại với cửa sổ cắt dở). Kết quả 07-12-2026: KHÔNG ĐẠT, kém hơn vòng 3

Tiêu chí: `criteria.md` (commit ea48566, chốt trước khi tạo tensor/train/đo). Số liệu: `result.json`, `extra_report.json`,
`training_results/`. Script: `build_extra.py`, `train_round4.py`, `../v12_round2_2026_12_06/record.py --checkpoints`,
`choose_config.py` (V12_RECORDS, V12_RESULT, V12_NO_REF).

## Kiểm tra cài đặt
- Mẫu thêm mỗi fold 2.011–2.029 (UNKNOWN 1.308–1.319, ký hiệu 703–710), chỉ từ 4 người train; tạo lại ra cùng sha256.
  Tensor cũ nạp nguyên, sha256 ghi trong `training_results/`.
- 20/20 model qua chặn 97% train (98,6–99,1%).
- Bộ ghi: online A1 = offline A1 mọi lớp 0,7, 8.144/8.144. Cấu hình chọn trên cả 5 người qua `_label` thật: 2.036/2.036.

## Cấu hình chọn
S01, S03, S04, S05: A3 + A4; S02: A4; cả 5 người: A3. Ngưỡng gần như mọi lớp hạ xuống 0,4 (thấp nhất được phép),
K01 Tôi nâng lên 0,9–0,97 ở 4/5 lượt.

## Lồng nhau, khung cơ bản (15 | 30 ảnh/s)
| | 15 dọc cắt | 30 dọc cắt | 15 xoay | 30 xoay |
|---|---|---|---|---|
| Đúng /299 (V11; vòng 3 V12-B) | 201 (204; 253) ✗ | 212 (196; 251) | 206 (208; 255) ✗ | 211 (200; 257) |
| Nhầm từ khác (≤ 15) | 16 ✗ | 14 | 15 | 14 |
| UNKNOWN → từ /210 (≤ 10) | 14 ✗ | 10 | 11 ✗ | 10 |
| Biến thể ≥ V11 | ✗ (phóng to 120%: 111–114 / 128–130) | ✗ | ✗ | ✗ |
**KHÔNG ĐẠT** tiêu chí 1, 2, 3 (ở 15 ảnh/s) và 4 (mọi điều kiện).

## Đúng theo ký hiệu (cộng 4 điều kiện): vòng 4 / vòng 3 V12-B / V11
K01 35/77/40, K02 76/76/53, K03 52/100/98, K04 75/95/86, K05 75/78/34, K06 69/82/89, K07 94/97/82, K08 82/94/69,
K09 75/87/59, K10 78/96/53, K11 35/54/49, K12 84/80/96.

## Nhận xét
Mẫu "cửa sổ phủ < 50% ký hiệu = UNKNOWN" làm model mất tự tin trên cả cửa sổ đúng: bộ chọn phải hạ gần hết ngưỡng xuống
0,4 mà vẫn bỏ lỡ nhiều (K03 100 → 52, K01 77 → 35). Nhầm và UNKNOWN chỉ giảm nhẹ so với vòng 3. K02 Giúp đỡ không đổi (76).
Nhiều ký hiệu có phần lặp/giữ tay, nên một nửa ký hiệu vẫn trông giống ký hiệu đó; dạy nó là UNKNOWN mâu thuẫn với nhãn.

## Giới hạn
Vòng thứ 4 trên cùng 5 người. Không thử lại với ngưỡng độ phủ khác trên cùng dữ liệu (sẽ là chọn thêm trên 5 người này).
Server giữ V11.
