# Thử nghiệm đặc trưng ngón tay B+ (09-12-2026)

- **Trạng thái:** EVIDENCE (nghiên cứu, không train model, không đổi server)
- **Người phụ trách:** AI theo yêu cầu chủ dự án; quyết định ở `docs/project/decisions.md` (09-12-2026)
- **Mục đích:** xem việc thêm vị trí/khoảng cách 5 đầu ngón so với mắt, mũi, miệng, tai, ngực, bụng có giúp phân biệt ký hiệu không.
- **Giới hạn của bằng chứng:** bộ phân loại hồi quy logistic theo clip (trung bình + nhỏ nhất trên vùng ký), không phải BiLSTM quét cửa sổ của A5. Ngực/bụng là điểm ước lượng từ vai. Thử K13–K17 dùng cùng người S06 để học và chấm.

## Tệp
- `feat.py`: đặc trưng A (kiểu A5), B (thêm toạ độ 5 đầu ngón), B+ (thêm khoảng cách 5 đầu ngón tới 6 mốc + dấu chạm < 0,25 bề rộng vai).
- `eval.py`: giấu từng người S01–S05 trên 299 clip.
- `batch_pose.py`, `s06.py`: Pose Lite trên video proxy đợt 8_12_2026; đo khoảng cách Đau mắt/Ho/Nôn ói.
- `k09_onset.py`: quy tắc mốc bắt đầu K09 ("tay rời tư thế nghỉ + 2 frame").

## Kết quả
| Đặc trưng | Đúng /299 |
|---|---|
| A (kiểu A5) | 272 |
| B (toạ độ thô 5 đầu ngón) | 266 |
| B+ (khoảng cách + chạm) | 277 (Đau bụng 21→25) |

- S06, học trên S01–S05: Ho → Đau mắt 10/10 với cả A và B+. Thêm K13–K17 làm "không phải từ" (giấu từng clip): Ho → không phải từ 10/10, Đau mắt vẫn 10/10, nhưng K01 S06 tụt (4–5/10 chắc chắn).
- Khoảng cách trung vị (bề rộng vai), S06: Đau mắt ngón trỏ→mắt 0,12, lòng bàn tay→miệng 0,43; Ho ngón trỏ→miệng 0,05, lòng bàn tay→miệng 0,14.
- K01 chỉ S01/S04: giấu từng người 0/10.
- Mốc mắt so với vai khi ký Đau mắt: xê dịch trung vị 0,04 (tay che mắt không làm hỏng mốc). Pose Lite báo "visibility" gần 1,0 cả khi bị che.
