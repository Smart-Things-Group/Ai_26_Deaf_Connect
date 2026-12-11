# Mẫu câu K12 (thiết kế đã duyệt 30-11-2026)

**Mục tiêu:** câu tự nhiên hơn. Chủ dự án đã chọn phương án 1: "Giúp đỡ" → "Cần giúp đỡ."

**Cập nhật 08-12-2026 (chủ dự án):** câu có triệu chứng hoặc nhu cầu luôn ở ngôi "Tôi", kể cả khi không ký "Tôi", vì người ký nói về chính mình và từ "Tôi" còn hay bị nhận sai. Ví dụ kịch bản 19: Chảy máu → Cấp cứu (có hoặc không có Tôi) → "Tôi đang chảy máu, cần được cấp cứu." Ghi tại [decisions.md](../../docs/project/decisions.md).
**Cập nhật 11-12-2026 (chủ dự án):** thêm 5 triệu chứng của model `k16_a6`: Nôn ói → bị nôn ói, Ho → bị ho, Tiêu chảy → bị tiêu chảy, Sổ mũi → bị sổ mũi, Mệt mỏi → **thấy mệt**. Ví dụ: Ho, Sổ mũi → "Tôi bị ho và sổ mũi."; Tiêu chảy, Mệt mỏi → "Tôi bị tiêu chảy và thấy mệt." Các câu này chỉ xuất hiện khi server chạy `k16_a6`; A5 không nhận được 5 từ này.
**Chưa được người biết ngôn ngữ ký hiệu Việt Nam duyệt.** Nghĩa của 12 từ vẫn là bản tạm. Không dùng cho cấp cứu hay khám chữa bệnh.

**Không đổi:** model, nhãn, metadata, ngưỡng, tách đoạn. Từ nhận được vẫn được giữ và hiện riêng với câu.

## Các cách đã xem xét

| Cách | Lý do chọn hoặc không chọn |
|---|---|
| Chỉ sửa prompt Gemini | Không chọn: một từ không gửi Gemini; cần mạng và câu có thể khác nhau mỗi lần |
| **Mẫu câu trên laptop, Gemini cho phần còn lại** | **Đã chọn:** câu cố định, kiểm tra được; câu ngắn thông dụng có tiếng tạo sẵn |
| Đổi nghĩa từ trong file của model | Không chọn: làm sai hash đã khóa và lẫn từ nhận được với câu diễn đạt |

## Mẫu

Thứ tự phải đúng: **[Tôi] → các triệu chứng → [một nhu cầu]**, và phải có ít nhất một triệu chứng hoặc nhu cầu.

| Nhóm | Từ → cách nói |
|---|---|
| Triệu chứng | Ốm đau → bị ốm; Đau bụng → bị đau bụng; Đau mắt → bị đau mắt; Chảy máu → đang chảy máu; Khó thở → bị khó thở; chỉ `k16_a6`: Nôn ói → bị nôn ói; Ho → bị ho; Tiêu chảy → bị tiêu chảy; Sổ mũi → bị sổ mũi; Mệt mỏi → thấy mệt |
| Nhu cầu | Giúp đỡ → cần giúp đỡ; Cấp cứu → cần được cấp cứu |

| Ký | Câu |
|---|---|
| Giúp đỡ hoặc Tôi, Giúp đỡ | Tôi cần giúp đỡ. |
| Ốm đau | Tôi bị ốm. |
| Đau bụng, Khó thở | Tôi bị đau bụng và khó thở. |
| Chảy máu, Cấp cứu (kịch bản 19) | Tôi đang chảy máu, cần được cấp cứu. |
| Tôi, Đau bụng, Giúp đỡ | Tôi bị đau bụng, cần giúp đỡ. |

Nguy hiểm, Gọi điện, Bác sĩ, Chữ viết và Tôi đứng một mình không có mẫu. Cụm có Nguy hiểm, Gọi điện, Bác sĩ hoặc Chữ viết cũng không khớp mẫu, trừ trường hợp chỉ lặp một từ ở mục 2.

## Quy tắc

1. Cụm thiếu ký hiệu hoặc bị gián đoạn: giữ nguyên các từ, không dùng mẫu hay Gemini.
2. Một từ lặp **liền nhau** chỉ được nói một lần trong mẫu và khi gửi Gemini. Nếu cả cụm chỉ lặp một từ không có mẫu, câu là từ đó, nói một lần, không gọi Gemini (nguồn `template`). Màn hình và sự kiện vẫn giữ đủ các lần nhận. Việc lặp có thể có nghĩa riêng, nên cần người biết ngôn ngữ ký hiệu kiểm tra.
3. Không đảo thứ tự và không bỏ từ khác nhau để cố khớp. "Giúp đỡ, Tôi" hoặc "Đau bụng, Khó thở, Đau bụng" không khớp mẫu.
4. Nếu không khớp mẫu và cụm có từ 2 từ trở lên sau khi gộp các lần lặp liền nhau: gửi Gemini. Một từ không có mẫu được giữ nguyên. Nếu Gemini lỗi, quá hạn hoặc trả về `incomplete`, giữ nguyên **mọi** từ đã nhận, kể cả từ lặp.
5. Laptop loại câu Gemini có đại từ chỉ người trong danh sách (như tôi, mình, bạn, anh, chị, họ, mẹ, bố, con) mà người ký không ký. "tôi" được dùng khi có từ "Tôi" hoặc có triệu chứng/nhu cầu (từ 08-12-2026); không có cả hai thì không được dùng. Danh sách cố định này không phát hiện được mọi cách thêm người, ví dụ "bác sĩ đã đến" hay "bệnh nhân".
6. Laptop cũng loại câu Gemini nếu thiếu từ đã ký hoặc sai thứ tự (`changed_order`), hoặc biến "Bác sĩ" thành người bị bệnh hay cần giúp (`changed_role`). Khi kiểm tra đủ từ, có thể dùng cách nói ngắn: "giúp", "gọi", "chữ", "ốm". Sau khi câu qua các kiểm tra, laptop chỉ viết hoa chữ đầu và thêm dấu chấm nếu thiếu; không đổi từ. Các quy tắc cố định này **không bảo đảm mọi câu Gemini đúng nghĩa**.
7. Nguồn của câu theo mẫu là `template`. Màn hình hiện các từ gốc và "Câu theo mẫu, có thể sai".
8. Câu một từ và câu "một triệu chứng + một nhu cầu" có mẫu được tạo sẵn tiếng, chỉ cho các từ của model đang chạy (17 câu với A5, 32 câu với `k16_a6`). Câu dài hơn cần edge-tts khi cần đọc và vẫn có thể không có tiếng.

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
