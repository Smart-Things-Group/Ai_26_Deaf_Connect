// Trang chủ theo lĩnh vực và hai màn lĩnh vực đã dùng được: Y tế, Trình báo công an (DCV-107, 29-12-2026).
// Theo bản thiết kế Báo cáo/OutPuts/Hinh_giao_dien_linh_vuc. Các lĩnh vực khác chỉ hiện ô "Sắp có".
(function () {
"use strict";
var pages = window.DeafConnectPages;
if (!pages || !document.body || document.body.classList.contains("role-patient")) return;
function $(id) { return document.getElementById(id); }
// Hình vẽ riêng cho từng ô, khung 120 x 100.
var ART = {
 yte:'<rect x="22" y="30" width="76" height="60" rx="6" fill="#fff"/><rect x="42" y="12" width="36" height="78" rx="6" fill="#dff3ee"/><path d="M55 20h10v8h8v10h-8v8H55v-8h-8V28h8z" fill="#d5372a"/><rect x="53" y="66" width="14" height="24" rx="2" fill="#006368"/><g fill="#7cc0b5"><rect x="28" y="42" width="9" height="10" rx="2"/><rect x="28" y="60" width="9" height="10" rx="2"/><rect x="83" y="42" width="9" height="10" rx="2"/><rect x="83" y="60" width="9" height="10" rx="2"/></g><path d="M10 90h100" stroke="#fff" stroke-width="4" stroke-linecap="round"/>',
 congan:'<path d="M60 8L98 20V48Q96 78 60 94 24 78 22 48V20Z" fill="#fff"/><path d="M60 17L89 26V48Q87 71 60 84 33 71 31 48V26Z" fill="#c9d8f2"/><rect x="42" y="42" width="36" height="26" rx="5" fill="#8a5a33"/><path d="M52 42v-5a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v5" fill="none" stroke="#8a5a33" stroke-width="4"/><path d="M42 53h36" stroke="#5f3c20" stroke-width="2.500"/><circle cx="82" cy="70" r="15" fill="#fff" stroke="#f0a42c" stroke-width="5"/><path d="M93 81l12 12" stroke="#f0a42c" stroke-width="8" stroke-linecap="round"/><path d="M78 66a4.500 4.500 0 1 1 6 4.500q-2 1-2 3M82 78v.5" fill="none" stroke="#24447e" stroke-width="3" stroke-linecap="round"/>',
 mua:'<path d="M24 38H96L90 88H30Z" fill="#fff"/><path d="M42 44V28a18 18 0 0 1 36 0v16" fill="none" stroke="#8a3b12" stroke-width="5" stroke-linecap="round"/><path d="M46 58a14 14 0 0 0 28 0" fill="none" stroke="#e4762f" stroke-width="5" stroke-linecap="round"/>',
 ve:'<g transform="rotate(-10 60 52)"><path d="M12 28H108V44a8 8 0 0 0 0 16V76H12V60a8 8 0 0 0 0-16Z" fill="#fff"/><path d="M80 32v40" stroke="#9a78c9" stroke-width="3" stroke-dasharray="5 5"/><rect x="26" y="38" width="42" height="22" rx="6" fill="#7a4fb5"/><path d="M31 43h9v8h-9zM43 43h9v8h-9zM55 43h9v8h-9z" fill="#e6dbf5"/><circle cx="36" cy="62" r="5" fill="#3d2466"/><circle cx="58" cy="62" r="5" fill="#3d2466"/></g>',
 hanhchinh:'<path d="M30 8H74L92 26V92H30Z" fill="#fff"/><path d="M74 8V26H92Z" fill="#e8d9a8"/><circle cx="47" cy="34" r="8" fill="#c99a1b"/><path d="M62 32h18M40 52h42M40 63h42M40 74h20" stroke="#c9b678" stroke-width="4" stroke-linecap="round"/><circle cx="78" cy="78" r="12" fill="none" stroke="#d5372a" stroke-width="4"/><path d="M72 78l4 4 8-8" fill="none" stroke="#d5372a" stroke-width="3.500" stroke-linecap="round"/>',
 congcong:'<path d="M60 10L106 36H14Z" fill="#fff"/><path d="M20 42H100V50H20zM14 82H106V92H14z" fill="#fff"/><path d="M27 52h10v28H27zM47 52h10v28H47zM64 52h10v28H64zM84 52h10v28H84z" fill="#cfe6c7"/><circle cx="60" cy="27" r="5" fill="#4d8b3b"/>',
 nganhang:'<rect x="12" y="24" width="84" height="54" rx="8" fill="#fff"/><path d="M12 36h84v11H12z" fill="#1f5d73"/><path d="M22 62h22" stroke="#9cc3d1" stroke-width="5" stroke-linecap="round"/><circle cx="90" cy="76" r="17" fill="#f5c542" stroke="#fff" stroke-width="3"/><path d="M95 69h-10M92 65v18M92 74a5.500 5.500 0 1 0 0 7" fill="none" stroke="#7c5a00" stroke-width="3" stroke-linecap="round"/>',
 truong:'<path d="M60 18L112 40 60 62 8 40Z" fill="#fff"/><path d="M30 52V72Q60 90 90 72V52L60 65Z" fill="#f6c9d6"/><path d="M104 44v26" stroke="#fff" stroke-width="4" stroke-linecap="round"/><circle cx="104" cy="74" r="5" fill="#fff"/>'};
// mã, tên, mô tả, màu, dùng được
var AREAS = [
  ["yte", "Y tế", "Khám bệnh, chỉ chỗ đau", "#00747a", "health"],
  ["congan", "Trình báo công an", "Mất đồ, bị trộm, bị cướp", "#24447e", "police"],
  ["mua", "Mua sắm", "Hỏi giá, trả tiền, đổi hàng", "#c2561a"],
  ["ve", "Mua vé", "Xe, tàu, máy bay, xem phim", "#6b43a3"],
  ["hanhchinh", "Thủ tục hành chính", "Căn cước, khai sinh, cư trú", "#8f6a08"],
  ["congcong", "Dịch vụ công", "Điện, nước, bưu điện, bảo hiểm", "#3f7a30"],
  ["nganhang", "Ngân hàng", "Mở thẻ, chuyển tiền, mất thẻ", "#1f6c88"],
  ["truong", "Trường học", "Gặp thầy cô, đăng ký học", "#ad3a62"]
];
$("home-areas").innerHTML = AREAS.map(function (a) {
  var ready = !!a[4];
  return '<button type="button" class="area' + (ready ? " big" : "") + '" style="background:' + a[3] + '"'
    + (ready ? ' data-area="' + a[4] + '"' : " disabled") + ">" + (ready ? "" : "<em>Sắp có</em>")
    + '<svg viewBox="0 0 120 100" aria-hidden="true">' + ART[a[0]] + "</svg><span><strong>" + a[1] + "</strong>" + a[2] + "</span></button>";
}).join("");

// hình động ký hiệu, tên, mô tả, nơi mở
var HUBS = {
  health: { name: "Y tế", title: "Bạn cần gì về sức khỏe?", cards: [
      ["kham_benh", "Khám với bác sĩ", "Ký hiệu, xem nhân vật 3D ký lại lời bác sĩ. Dùng hai máy.", "/patient/"],
      ["dau_bung", "Mô tả triệu chứng", "Chạm vào chỗ đau rồi chọn hình. Không cần ký hay gõ chữ.", "/web/symptom.html"]],
    phrases: [["Tôi bị đau bụng.", "frown"], ["Tôi bị khó thở.", "wind"], ["Tôi cần đi vệ sinh.", "toilet"], ["Xin gọi người nhà giúp tôi.", "phone"]] },
  police: { name: "Trình báo công an", title: "Bạn cần báo chuyện gì?", cards: [
      ["cong_an", "Trình báo với cán bộ", "Ký hiệu, chọn câu nhanh hoặc chọn hình. Dùng hai máy.", "/patient/?area=police"],
      ["trom_cap", "Kể lại bằng hình", "Chọn sự việc, đồ bị mất, nơi và lúc mất.", "/web/report.html"]],
    phrases: [["Tôi bị mất đồ.", "package-search"], ["Tôi là người Điếc.", "ear-off"], ["Tôi không nói được.", "mic-off"], ["Xin gọi người nhà giúp tôi.", "phone"]], danger: true }
};
function hub(id) {
  var h = HUBS[id], page = $(id + "-page");
  page.innerHTML = '<header class="area-bar"><button type="button" class="area-back" data-home data-ic="house">Trang chủ</button><b>EAR CONNEX<small>' + h.name + "</small></b></header>"
    + '<div class="hub-body"><h1>' + h.title + "</h1>"
    + h.cards.map(function (c) {
        return '<button type="button" class="hub-card" data-go="' + c[3] + '"><img src="/web/clip_' + c[0] + '.webp" alt="">'
          + "<span><strong>" + c[1] + "</strong>" + c[2] + '</span><i aria-hidden="true" data-ic="arrow-right"></i></button>';
      }).join("")
    + '<h2>Câu nhanh</h2><div class="hub-phrases">' + h.phrases.map(function (p) { return '<button type="button" data-say data-ic="' + p[1] + '">' + p[0] + "</button>"; }).join("") + "</div>"
    + (h.danger ? '<button type="button" class="danger-button" data-ic="siren" data-go="/web/report.html#danger">Tôi đang gặp nguy hiểm. Cần giúp ngay</button>' : "") + "</div>";
  page.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-home")) pages.show("home");
    else if (b.hasAttribute("data-say")) pages.present(b.textContent, id);
    else if (b.dataset.go) go(b.dataset.go, id);
  });
}
// Sang trang riêng: nhớ địa chỉ Trang chủ (?camera=…, #token=…) để quay lại đúng chế độ của máy này.
function go(url, area) {
  try {
    sessionStorage.setItem("dcv_home", "/" + location.search + location.hash);
    sessionStorage.setItem("dcv_area", area);          // quay lại thì mở đúng màn lĩnh vực vừa rời
    sessionStorage.setItem("dcv_returning", "1");      // hội thoại đang mở không bị đẩy vào Lịch sử
    sessionStorage.removeItem("dcv_role");             // không phải mở từ phiên khám
  } catch (e) { /* bị chặn lưu */ }
  location.href = url.indexOf("symptom") >= 0 ? url + location.search + location.hash : url;
}
hub("health"); hub("police");
$("home-areas").addEventListener("click", function (e) {
  var b = e.target.closest("[data-area]");
  if (b) pages.show(b.dataset.area);
});
try {
  var last = sessionStorage.getItem("dcv_area");
  sessionStorage.removeItem("dcv_area");
  if (last && HUBS[last]) pages.show(last);
} catch (e) { /* bị chặn lưu: về Trang chủ */ }
})();
