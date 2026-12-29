"""Hình minh hoạ động cho các ý triệu chứng chưa tìm được ký hiệu trong từ điển (29-12) -> jetson/web/hinh_<mã>.svg.

    python jetson/server/tools/build_symptom_drawings.py
Khung 3:5 như clip ký hiệu. Chuyển động bằng SMIL nên chạy được trong thẻ <img>. Hình là gợi ý bằng tranh, không phải ký hiệu.
"""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "web"
INK, RED, WATER = "#17524b", "#d6503f", "#4a9fd0"


def anim(attr, values, dur=2.4, extra=""):
    return '<animate attributeName="%s" values="%s" dur="%ss" repeatCount="indefinite" %s/>' % (attr, values, dur, extra)


def move(values, dur=2.4, kind="translate"):
    return '<animateTransform attributeName="transform" type="%s" values="%s" dur="%ss" repeatCount="indefinite"/>' % (kind, values, dur)


# Thân người nhìn thẳng, vùng bụng ở (150, 330).
BODY = ('<circle cx="150" cy="96" r="50" fill="#f3cfae"/><path d="M100 92c0-70 100-70 100 0-16-28-84-28-100 0z" fill="#38302c"/>'
        '<path d="M132 138h36v26h-36z" fill="#f3cfae"/><path d="M62 210c0-34 34-50 88-50s88 16 88 50v34H62z" fill="#8fc4cf"/>'
        '<path d="M84 236h132l-6 190H90z" fill="#f3cfae"/><path d="M62 206l-14 190h30l16-160zM238 206l14 190h-30l-16-160z" fill="#f3cfae"/>'
        '<path d="M88 412h124l6 88H82z" fill="#4d6a86"/><path d="M150 372v12" stroke="#b98560" stroke-width="5" stroke-linecap="round"/>')
FACE = ('<path d="M124 92h14M162 92h14" stroke="#5b4034" stroke-width="6" stroke-linecap="round"/>'
        '<path d="M134 122q16-12 32 0" stroke="#5b4034" stroke-width="5" fill="none" stroke-linecap="round"/>')
GLASS = '<path d="M95 190h110l-14 190q-1 12-14 12h-54q-13 0-14-12z" fill="#fff" stroke="%s" stroke-width="8" stroke-linejoin="round"/>' % INK
TOILET = ('<path d="M196 150h52v150h-52z" fill="#fff" stroke="{0}" stroke-width="7" stroke-linejoin="round"/>'
          '<path d="M56 300h192q0 78-66 92v44h-72v-44q-54-16-54-92z" fill="#fff" stroke="{0}" stroke-width="7" stroke-linejoin="round"/>').format(INK)


def drop(x, y, color, r=20):
    return '<path d="M%d %dc-%d %d-%d %d-%d %da%d %d 0 0 0 %d 0c0-%d-%d-%d-%d-%dz" fill="%s"/>' % (
        x, y, r * .5, r, r, r * 1.3, r, r * 2, r, r, r * 2, r * .7, r * .5, r, r, r * 2, color)


PICTURES = {
    # Đau nhẹ nhưng kéo dài: vùng bụng đỏ nhạt lên xuống chậm, đồng hồ quay.
    "am_i": BODY + FACE + '<ellipse cx="150" cy="330" rx="46" ry="38" fill="%s" opacity=".3">%s</ellipse>' % (RED, anim("opacity", ".22;.5;.22", 4))
    + '<circle cx="246" cy="52" r="36" fill="#fff" stroke="%s" stroke-width="6"/><path d="M246 52h16" stroke="%s" stroke-width="6" stroke-linecap="round"/>' % (INK, INK)
    + '<g transform="translate(246 52)"><path d="M0 0v-24" stroke="%s" stroke-width="6" stroke-linecap="round">%s</path></g>' % (INK, move("0;360", 4, "rotate")),
    # Tức, nặng: khối nặng đè lên bụng.
    "tuc_nang": BODY + FACE + '<ellipse cx="150" cy="352" rx="52" ry="24" fill="%s" opacity=".45">%s</ellipse>' % (RED, anim("ry", "18;30;30;18"))
    + '<g>%s<path d="M108 262h84l18 66H90z" fill="#5c6b70" stroke="#33464a" stroke-width="6" stroke-linejoin="round"/><path d="M134 262v-10a16 16 0 0 1 32 0v10" fill="none" stroke="#33464a" stroke-width="9"/></g>' % move("0 -26;0 10;0 10;0 -26"),
    # Không ăn được: bát cơm bị gạch chéo.
    "khong_an": '<path d="M60 250h180q-6 100-70 108h-40q-64-8-70-108z" fill="#fff" stroke="%s" stroke-width="8" stroke-linejoin="round"/>' % INK
    + '<path d="M76 246c8-60 140-60 148 0z" fill="#fdf6e3" stroke="%s" stroke-width="7"/><path d="M150 210L250 96M172 214L268 114" stroke="#a9743f" stroke-width="9" stroke-linecap="round"/>' % INK
    + '<g opacity="0">%s<path d="M70 150l160 230M230 150L70 380" stroke="%s" stroke-width="20" stroke-linecap="round"/></g>' % (anim("opacity", "0;0;1;1;1;0", 3), RED),
    "nuoc": GLASS + '<path d="M103 262h94l-9 116q-1 8-8 8h-60q-7 0-8-8z" fill="%s"/><path d="M103 262q24-14 47 0t47 0" fill="none" stroke="#fff" stroke-width="6">%s</path>' % (
        WATER, anim("d", "M103 262q24-14 47 0t47 0;M103 262q24 14 47 0t47 0;M103 262q24-14 47 0t47 0", 2)),
    # Dịch màu vàng hoặc xanh: hai giọt hai màu, sáng lần lượt.
    "vang_xanh": '<g>%s%s</g><g>%s%s</g>' % (drop(100, 170, "#e8b820", 46), anim("opacity", "1;1;.25;.25;1", 3), drop(204, 230, "#5a9e3a", 46), anim("opacity", ".25;.25;1;1;.25", 3)),
    # Uống nước: cốc nghiêng vào miệng.
    "uong_nuoc": BODY.replace('cy="96"', 'cy="116"').replace("M100 92c0-70 100-70 100 0-16-28-84-28-100 0z", "M100 112c0-70 100-70 100 0-16-28-84-28-100 0z")
    + '<path d="M124 108h14M162 108h14" stroke="#5b4034" stroke-width="6" stroke-linecap="round"/><ellipse cx="150" cy="142" rx="11" ry="8" fill="#a34b40"/>'
    + '<g transform="translate(166 142)"><g>%s<path d="M0 0l58-26 24 52-58 28z" fill="#fff" stroke="%s" stroke-width="6" stroke-linejoin="round"/><path d="M12 12l50-22 12 28-46 22z" fill="%s"/></g></g>' % (move("20;-14;-14;20", 2.6, "rotate"), INK, WATER),
    # Lỏng như nước: nước rơi xuống bồn cầu.
    "long_nuoc": TOILET + "".join('<g>%s%s</g>' % (drop(x, 120, "#a9822f", 13), '<animateTransform attributeName="transform" type="translate" values="0 0;0 170" dur="1.1s" begin="%ss" repeatCount="indefinite"/>' % b)
                                  for x, b in ((92, 0), (124, .35), (156, .7))) + '<path d="M66 306h172q-4 30-20 46H86q-16-16-20-46z" fill="#c9a45a"/>',
    # Phân cứng: các viên rời, rơi chậm.
    "phan_cung": TOILET + "".join('<g><ellipse cx="%d" cy="120" rx="18" ry="15" fill="#6b4a2b"/><animateTransform attributeName="transform" type="translate" values="0 0;0 190;0 190" dur="2.4s" begin="%ss" repeatCount="indefinite"/></g>' % (x, b)
                                  for x, b in ((96, 0), (128, .8), (160, 1.6))) + '<path d="M56 300h192q0 78-66 92h-72q-54-16-54-92z" fill="#fff" stroke="%s" stroke-width="7"/>' % INK,
    # Nhiều ngày: tờ lịch, các ngày bị gạch lần lượt.
    "nhieu_ngay": '<rect x="44" y="140" width="212" height="220" rx="18" fill="#fff" stroke="%s" stroke-width="8"/><path d="M44 188h212" stroke="%s" stroke-width="8"/><path d="M96 122v36M204 122v36" stroke="%s" stroke-width="12" stroke-linecap="round"/>' % (INK, INK, INK)
    + "".join('<g transform="translate(%d %d)"><rect width="40" height="40" rx="6" fill="#dcebe5"/><path d="M8 8l24 24M32 8L8 32" stroke="%s" stroke-width="7" stroke-linecap="round" opacity="0"><animate attributeName="opacity" values="0;1;1" keyTimes="0;%.2f;1" calcMode="discrete" dur="3.6s" repeatCount="indefinite"/></path></g>'
              % (66 + 64 * (n % 3), 206 + 72 * (n // 3), RED, .12 + .13 * n) for n in range(6)),
}

if __name__ == "__main__":
    for name, body in PICTURES.items():
        (WEB / ("hinh_%s.svg" % name)).write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 500"><rect width="300" height="500" fill="#e6f2ec"/>%s</svg>\n' % body,
            encoding="utf-8", newline="\n")
    print(len(PICTURES), "hình")
