# Mẫu câu K12 (thiết kế đã duyệt 30-11-2026)

**Mục tiêu:** câu tự nhiên hơn. Chủ dự án đã chọn phương án 1: "Giúp đỡ" → "Cần giúp đỡ."

**Cập nhật 08-12-2026 (chủ dự án):** câu có triệu chứng hoặc nhu cầu luôn ở ngôi "Tôi", kể cả khi không ký "Tôi", vì người ký nói về chính mình và từ "Tôi" còn hay bị nhận sai. Ví dụ kịch bản 19: Chảy máu → Cấp cứu (có hoặc không có Tôi) → "Tôi đang chảy máu, cần được cấp cứu." Ghi tại [decisions.md](../../docs/project/decisions.md).
**Cập nhật 11-12-2026 (chủ dự án):** thêm 5 triệu chứng của model `k16_a6`: Nôn ói → bị nôn ói, Ho → bị ho, Tiêu chảy → bị tiêu chảy, Sổ mũi → bị sổ mũi, Mệt mỏi → **thấy mệt**. Ví dụ: Ho, Sổ mũi → "Tôi bị ho và sổ mũi."; Tiêu chảy, Mệt mỏi → "Tôi bị tiêu chảy và thấy mệt." Các câu này chỉ xuất hiện khi server chạy `k16_a6`; A5 không nhận được 5 từ này.
**Cập nhật 30-12-2026 (chủ dự án yêu cầu):** mẫu câu phủ mọi cụm từ của `k16_a6`, để ký nhiều từ hoặc hết lượt Gemini vẫn ra câu. Trật tự theo tài liệu NNKH (QIPEDC 2020, trang 25–28).
**Chưa được người biết ngôn ngữ ký hiệu Việt Nam duyệt.** Nghĩa của 12 từ vẫn là bản tạm. Không dùng cho cấp cứu hay khám chữa bệnh.

**Không đổi:** model, nhãn, metadata, ngưỡng, tách đoạn. Từ nhận được vẫn được giữ và hiện riêng với câu.

## Các cách đã xem xét

| Cách | Lý do chọn hoặc không chọn |
|---|---|
| Chỉ sửa prompt Gemini | Không chọn: một từ không gửi Gemini; cần mạng và câu có thể khác nhau mỗi lần |
| **Mẫu câu trên laptop, Gemini cho phần còn lại** | **Đã chọn:** câu cố định, kiểm tra được; câu ngắn thông dụng có tiếng tạo sẵn |
| Đổi nghĩa từ trong file của model | Không chọn: làm sai hash đã khóa và lẫn từ nhận được với câu diễn đạt |

## Mẫu

Câu nói gồm: **[lời báo động hoặc gọi bác sĩ] → các triệu chứng theo thứ tự ký → nguy hiểm → các việc cần**. Người ký ký theo trật tự NNKH, máy nói lại bằng trật tự tiếng Việt.

| Nhóm | Từ → cách nói |
|---|---|
| Triệu chứng | Ốm đau → bị ốm; Đau bụng → bị đau bụng; Đau mắt → bị đau mắt; Chảy máu → đang chảy máu; Khó thở → bị khó thở; chỉ `k16_a6`: Nôn ói → bị nôn ói; Ho → bị ho; Tiêu chảy → bị tiêu chảy; Sổ mũi → bị sổ mũi; Mệt mỏi → thấy mệt |
| Việc cần | Giúp đỡ → cần giúp đỡ; Cấp cứu → cần được cấp cứu; Bác sĩ → cần bác sĩ; Gọi điện → cần gọi điện |
| Nguy hiểm | Sau "Tôi" hoặc triệu chứng → đang gặp nguy hiểm; còn lại → "Nguy hiểm, …" đứng đầu câu |

| Quy tắc trong tài liệu | Ký | Câu |
|---|---|---|
| Tân ngữ đứng trước động từ ("táo + mua") | Tôi, Bác sĩ, Gọi điện | Tôi cần gọi điện cho bác sĩ. |
| | Cấp cứu, Gọi điện | Tôi cần gọi điện cấp cứu. |
| Người làm + người nhận + động từ ("bác sĩ + bạn + giúp đỡ") | Bác sĩ, Tôi, Giúp đỡ | Tôi cần bác sĩ giúp đỡ. |
| | Bác sĩ, Tôi, Gọi điện | Tôi cần bác sĩ gọi điện cho tôi. |

| Ký | Câu (quy ước của dự án, tài liệu không nêu) |
|---|---|
| Giúp đỡ; Tôi, Giúp đỡ; Giúp đỡ, Tôi | Tôi cần giúp đỡ. |
| Đau bụng, Khó thở | Tôi bị đau bụng và khó thở. |
| Chảy máu, Cấp cứu (kịch bản 19) | Tôi đang chảy máu, cần được cấp cứu. |
| Đau bụng, Bác sĩ | Tôi bị đau bụng, cần bác sĩ. |
| Bác sĩ, Tôi, Đau bụng | Bác sĩ ơi, tôi bị đau bụng. |
| Nguy hiểm, Giúp đỡ | Nguy hiểm, tôi cần giúp đỡ. |
| Khó thở, Nguy hiểm, Cấp cứu | Tôi bị khó thở, đang gặp nguy hiểm, cần được cấp cứu. |
| Tôi, Đau bụng, Nôn ói, Tiêu chảy, Mệt mỏi, Bác sĩ, Giúp đỡ | Tôi bị đau bụng, nôn ói, tiêu chảy và thấy mệt, cần bác sĩ giúp đỡ. |

Không có mẫu: "Tôi" đứng một mình, và cụm có Chữ viết (chỉ A5 nhận được từ này, nghĩa chưa rõ là viết hay đọc).

## Quy tắc

1. Cụm thiếu ký hiệu hoặc bị gián đoạn: giữ nguyên các từ, không dùng mẫu hay Gemini.
2. Một từ lặp lại, liền nhau hay cách quãng, chỉ được nói một lần. Màn hình và sự kiện vẫn giữ đủ các lần nhận. Việc lặp có thể có nghĩa riêng, nên cần người biết ngôn ngữ ký hiệu kiểm tra.
3. Không bỏ từ đã ký, không thêm phủ định hay người khác, bác sĩ không bao giờ là người bệnh. Bài kiểm tra chạy qua mọi cụm 1–4 từ của `k16_a6`.
4. Chế độ `strict`: chỉ cụm có hai cách hiểu mới gửi Gemini (Bác sĩ + Tôi + Gọi điện; Gọi điện cùng Giúp đỡ). Chế độ `assist` (exe và Jetson đang dùng): mọi cụm đều hỏi Gemini. Ở cả hai chế độ, khi Gemini hết lượt, lỗi, quá hạn hoặc bị loại thì dùng câu theo mẫu; chỉ cụm không có mẫu mới đọc nguyên các từ.
5. Laptop loại câu Gemini có đại từ chỉ người trong danh sách (như tôi, mình, bạn, anh, chị, họ, mẹ, bố, con) mà người ký không ký. "tôi" được dùng khi có từ "Tôi" hoặc có triệu chứng/nhu cầu (từ 08-12-2026); không có cả hai thì không được dùng. Danh sách cố định này không phát hiện được mọi cách thêm người, ví dụ "bác sĩ đã đến" hay "bệnh nhân".
6. Laptop cũng loại câu Gemini nếu thiếu từ đã ký hoặc sai thứ tự (`changed_order`), hoặc biến "Bác sĩ" thành người bị bệnh hay cần giúp (`changed_role`). Khi kiểm tra đủ từ, có thể dùng cách nói ngắn: "giúp", "gọi", "chữ", "ốm". Sau khi câu qua các kiểm tra, laptop chỉ viết hoa chữ đầu và thêm dấu chấm nếu thiếu; không đổi từ. Các quy tắc cố định này **không bảo đảm mọi câu Gemini đúng nghĩa**.
7. Nguồn của câu theo mẫu là `template`. Màn hình hiện các từ gốc và "Câu theo mẫu, có thể sai".
8. Các câu ngắn hay gặp được tạo sẵn tiếng, chỉ cho các từ của model đang chạy (32 câu với A5, 52 câu với `k16_a6`). Câu dài hơn cần edge-tts khi cần đọc và vẫn có thể không có tiếng.

## Thử Gemini thật, 30-11-2026

Gọi trực tiếp từ laptop, không qua camera hay robot. Mỗi lần thử có 6 cụm, mỗi cụm gọi một lần. Câu chưa được người biết ngôn ngữ ký hiệu đánh giá.

| Ký | Trước khi thêm kiểm tra thứ tự và vai trò | Sau khi thêm |
|---|---|---|
| Bác sĩ, Giúp đỡ | **"bác sĩ cần giúp đỡ" (sai vai trò)** | `incomplete`, giữ nguyên từ |
| Giúp đỡ, Tôi | **"Tôi cần giúp đỡ" (đổi thứ tự)** | `incomplete`, giữ nguyên từ |
| Nguy hiểm, Cấp cứu | "Nguy hiểm cần cấp cứu" | "nguy hiểm, cần cấp cứu" |
| Tôi, Gọi điện, Bác sĩ | "Tôi gọi điện bác sĩ" | "tôi gọi điện bác sĩ" |
| Ốm đau, Bác sĩ | `incomplete`, giữ nguyên từ | `incomplete`, giữ nguyên từ |
| Tôi, Bác sĩ | `incomplete`, giữ nguyên từ | Không thử lại |
| Gọi điện, Bác sĩ, Khó thở | Không thử | `incomplete`, giữ nguyên từ |

Prompt cũng được sửa trước lần thử thứ hai. Trong lần đó, Gemini tự trả về `incomplete` cho hai cụm từng sai, nên các bước kiểm tra mới **chưa phải chặn câu Gemini thật nào**. Hai câu sai ban đầu được thêm vào bài kiểm tra tự động và đều bị chặn. Việc viết hoa và thêm dấu chấm được làm sau lần thử thứ hai.

Code: `server/language/templates.py`, `composer.py`, `gemini.py`. Kiểm tra: `tests/test_templates.py`.
