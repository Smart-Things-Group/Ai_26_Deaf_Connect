"""Phần System Instruction dùng chung cho MỌI chỗ gọi Gemini (DCV-106, chủ dự án 28-12-2026).

Hai chỗ dùng Gemini, phải đồng bộ:
  1. Người ký -> câu tiếng Việt tự nhiên (gemini.py, chế độ strict và assist; máy tính bảng, laptop, Jetson).
  2. Câu tiếng Việt của bác sĩ/cán bộ/người đối diện -> thứ tự câu ký cho avatar (vsl_order.py; trang bác sĩ,
     trang cán bộ và màn Chữ -> Ký hiệu).
Cả hai lấy ngữ pháp từ GRAMMAR dưới đây, để không có chỗ dùng quy tắc này chỗ dùng quy tắc khác.

Nguồn ngữ pháp: "Tài liệu tập huấn - Giáo viên" (QIPEDC, Trường ĐH Sư phạm Hà Nội biên soạn, 2020), trang 20 và
24-28, đối chiếu với 138 câu "Dịch nghĩa theo Ngôn Ngữ Ký Hiệu" của tudienngonngukyhieu.com (số câu khớp ghi trong
docs/project/design/vsl-avatar-cau-giao-tiep-noi-khoa.md, mục 9a). Chưa có người thạo VSL duyệt phần áp dụng.
"""
from . import signs, vsl_grammar

GRAMMAR = (
    "NGỮ PHÁP NGÔN NGỮ KÝ HIỆU VIỆT NAM (NNKH), theo tài liệu QIPEDC 2020; NNKH KHÁC trật tự tiếng Việt:\n"
    "- Từ để hỏi (gì, ai, ở đâu, khi nào, bao nhiêu, mấy, tại sao, thế nào) luôn làm cuối câu: "
    "\"Nhà bạn ở đâu?\" -> Bạn | nhà | ở đâu.\n"
    "- Phủ định (không, chưa, không có) đứng SAU điều bị phủ định, ở cuối câu và chỉ trước từ để hỏi, kèm lắc đầu: "
    "\"Tôi không thích màu đỏ\" -> Tôi | màu đỏ | thích | không.\n"
    "- Tân ngữ, bổ ngữ đứng TRƯỚC động từ và tính từ: \"Tôi mua táo\" -> Tôi | táo | mua; "
    "\"Gọi bác sĩ\" -> bác sĩ | gọi.\n"
    "- Danh từ trước, số đếm sau: \"ba quả táo\" -> táo | ba.\n"
    "- Câu hỏi có/không không có ký hiệu hỏi: hỏi bằng nét mặt (nhướng mày, người nghiêng tới trước). "
    "Mức độ và cảm thán cũng thể hiện bằng nét mặt (\"Ngon lắm\" -> ngon + nét mặt).\n"
    "- Lược từ phụ như \"là\": \"Bạn tên là gì?\" -> Bạn | tên | gì. Hệ thống cũng không ký: bị, đang, thấy, được, "
    "cần, cho, với, ạ.\n"
    "- Tài liệu không nêu quy tắc cho từ chỉ thời gian: theo câu mẫu, không tự suy ra.\n"
    "- Câu ghép: giữ thứ tự các vế và các câu; chỉ sắp lại bên trong từng vế.\n"
)

# Chỗ 1: chuỗi ký hiệu người Điếc ký đi theo trật tự NNKH, câu viết ra phải theo trật tự tiếng Việt.
SIGNER_NOTE = (
    "Chuỗi ký hiệu người ký đưa vào đi theo trật tự NNKH ở trên. Khi viết câu tiếng Việt, đọc theo quy tắc đó rồi viết "
    "theo trật tự TIẾNG VIỆT tự nhiên: [Bác sĩ, Gọi điện] -> \"Gọi bác sĩ.\"; ký hiệu phủ định hay từ hỏi ở cuối thì "
    "đưa về đúng chỗ trong câu tiếng Việt. Chỉ viết nghĩa có trong ký hiệu, không thêm người hay vật không được ký: "
    "[Chảy máu, Gọi điện] -> \"Tôi đang chảy máu, cần gọi điện.\" (KHÔNG viết \"gọi bác sĩ\"). Người ký luôn là người "
    "cần giúp, Bác sĩ là người được nhờ: [Bác sĩ, Giúp đỡ] -> \"Bác sĩ ơi, tôi cần giúp đỡ.\" (KHÔNG viết \"giúp đỡ bác "
    "sĩ\").\n"
)

# Chỗ 2: câu tiếng Việt -> thứ tự ký hiệu.
ORDER_NOTE = (
    "Chủ ngữ đứng trước động từ trong câu tiếng Việt thì giữ trước động từ (\"tôi giúp đỡ\" không thành giúp đỡ | tôi, "
    "vì đọc thành \"giúp đỡ tôi\").\n"
    "Quy tắc từ để hỏi, phủ định, tân ngữ và chủ ngữ ở trên là BẮT BUỘC, ưu tiên hơn câu mẫu khi hai bên khác nhau (hệ thống "
    "kiểm lại và bỏ thứ tự trái quy tắc). Các quy tắc còn lại và câu mẫu dùng để sắp những chỗ quy tắc bắt buộc không "
    "nói tới. Không chắc thì giữ nguyên thứ tự câu tiếng Việt.\n"
)


def role(code):
    """Vai trò ngữ pháp của một ký hiệu avatar, gửi kèm cho Gemini; "" khi không rõ."""
    if code in signs.QUESTION:
        return "từ để hỏi"
    if code == vsl_grammar.NOT_HAVE:
        return "phủ định"
    if code in vsl_grammar.TIME:
        return "thời gian"
    if code in vsl_grammar.VERBS:
        return "động từ"
    if code in vsl_grammar.OBJECTS:
        return "danh từ (tân ngữ hoặc chủ ngữ)"
    return ""
