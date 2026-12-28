// Trình báo công an bằng hình: sự việc -> đồ bị mất -> nơi, lúc -> xác nhận (DCV-107, 29-12-2026).
// Mở từ phiên trình báo (/patient/) thì gửi cho máy cán bộ; mở từ Trang chủ thì hiện chữ lớn và đọc thành tiếng.
// Câu ghép theo mẫu cố định, không dùng AI. Không lưu, không gửi ra Internet (giọng đọc trên máy chủ).
(function (root) {
"use strict";
// mã hình, tên trên thẻ, mô tả, cụm từ trong câu
var EVENTS = [
  ["roi", "Đánh rơi", "Rơi mất lúc nào không biết", "Tôi làm rơi"],
  ["quen", "Để quên", "Quên không mang theo", "Tôi để quên"],
  ["trom_cap", "Bị lấy trộm", "Bị lấy lúc không để ý", "Tôi bị lấy trộm"],
  ["cuop_giat", "Bị cướp giật", "Có người giật lấy rồi chạy", "Tôi bị cướp giật"]
];
var ITEMS = [
  ["dien_thoai", "Điện thoại"], ["tien", "Tiền"], ["vi", "Ví"], ["giay_to", "Giấy tờ"], ["xe_may", "Xe máy"], ["xe_dap", "Xe đạp"],
  ["may_tinh", "Máy tính"], ["cap_sach", "Cặp sách"], ["chia_khoa", "Chìa khóa"], ["day_chuyen", "Dây chuyền"]
];
var PLACES = [
  ["con_duong", "Trên đường", "trên đường"], ["ben_xe", "Bến xe", "ở bến xe"], ["cua_hang", "Cửa hàng", "ở cửa hàng"],
  ["sieu_thi", "Siêu thị", "ở siêu thị"], ["nha_hang", "Nhà hàng", "ở nhà hàng"], ["nha_cua", "Ở nhà", "ở nhà"]
];
var DAYS = [["today", "Hôm nay", "calendar-check"], ["yesterday", "Hôm qua", "calendar-minus"], ["other", "Ngày khác", "calendar-search"], ["forgot", "Không nhớ", "circle-question-mark"]];
var PARTS = [["sáng", "Sáng", "sunrise"], ["trưa", "Trưa", "sun"], ["chiều", "Chiều", "sunset"], ["tối", "Tối, đêm", "moon"]];
var DANGERS = [
  ["hurt", "vet_thuong", "Tôi bị thương", "Tôi bị thương."], ["here", "nguoi_xau", "Kẻ xấu còn ở đây", "Kẻ xấu còn ở đây."],
  ["follow", "theo_doi", "Có người theo dõi tôi", "Có người theo dõi tôi."], ["aid", "cap_cuu", "Tôi cần cấp cứu", "Tôi cần cấp cứu."]
];
var DANGER_NOW = "Tôi đang gặp nguy hiểm. Cần giúp ngay.";
function find(list, id) { return list.filter(function (x) { return x[0] === id; })[0]; }
function lowerFirst(s) { return s.charAt(0).toLowerCase() + s.slice(1); }
function itemNames(d) {
  return d.items.map(function (id) { return find(ITEMS, id)[1]; }).concat(d.itemText ? [d.itemText] : []);
}
function labels(d) {
  var day = d.day && find(DAYS, d.day)[1], part = d.part && "buổi " + d.part;
  if (d.day === "forgot") day = "Không nhớ ngày";
  return {
    event: d.event === "text" ? d.eventText : d.event ? find(EVENTS, d.event)[1] : "",
    items: itemNames(d).join(", "),
    place: d.place === "text" ? d.placeText : d.place ? find(PLACES, d.place)[1] : "",
    time: [day, part].filter(Boolean).join(", ").replace(/^b/, "B")
  };
}
function listOf(names) {
  return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " và " + names[names.length - 1];
}
// "Tôi bị lấy trộm điện thoại ở bến xe vào buổi sáng hôm nay."
function sentence(d) {
  var lead = d.event === "text" ? "Tôi bị mất" : find(EVENTS, d.event)[3];
  var what = listOf(itemNames(d).map(function (n, i) { return i < d.items.length ? lowerFirst(n) : n; }));
  var where = d.place === "text" ? "ở " + d.placeText.replace(/^ở\s+/i, "") : d.place ? find(PLACES, d.place)[2] : "";
  var part = d.part ? "buổi " + d.part : "", when = "", tail = "";
  if (d.day === "today" || d.day === "yesterday") when = (part ? "vào " + part + " " : "") + lowerFirst(find(DAYS, d.day)[1]);
  else if (d.day === "other") when = part ? "vào " + part + " của một ngày trước đó" : "vào một ngày trước đó";
  else if (part) when = "vào " + part;
  if (d.day === "forgot") tail = part ? " Tôi không nhớ ngày nào." : " Tôi không nhớ mất lúc nào.";
  var first = d.event === "text" ? d.eventText.replace(/[.!?\s]*$/, "") + ". " : "";
  return first + [lead, what, where, when].filter(Boolean).join(" ") + "." + tail;
}
root.DcvReport = { sentence: sentence, labels: labels };
if (typeof document === "undefined") return;

var app = document.getElementById("report-app"), toastBox = document.getElementById("report-toast");
var C = root.DcvConsult;
function emptyDraft() { return { event: "", eventText: "", items: [], itemText: "", place: "", placeText: "", day: "", part: "" }; }
var draft = emptyDraft();
var epoch = 0, ackedSeq = 0;   // epoch tăng khi phiên đóng: kết quả gửi về muộn không được dựng lại nội dung cũ
var page = "event", textFor = "", changing = false, danger = null, sent = false, busy = false, toastTimer = null;
var client = C.createClient({ role: "patient", storage: sessionStorage, passive: true,
  fetch: function (u, o) { return fetch(u, o); }, onEvents: onEvents, onState: onState });
function inRoom() { return client.hasRoom() && client.area() === "police"; }
function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function toast(text) {
  toastBox.textContent = text; toastBox.hidden = !text;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function () { toastBox.hidden = true; }, 7000);
}

// ---------- phiên trình báo ----------
function onEvents(events, info) {
  events.forEach(function (e) {
    if (e.seq <= info.handled) return;
    if (e.kind === "message" && e.from === "doctor") toast("Cán bộ vừa gửi: “" + e.text + "”. Về phiên để xem nhân vật ký.");
    if (e.kind === "danger_ack") { ackedSeq = Math.max(ackedSeq, e.danger); if (markSeen()) render(); }
  });
}
// "Cán bộ đã nhận" chỉ khi xác nhận đúng báo động đang hiện (xác nhận có thể về trước câu trả lời của lệnh gửi).
function markSeen() {
  if (!danger || danger.state !== "sent" || !(ackedSeq >= danger.seq)) return false;
  danger.state = "seen";
  return page === "danger";
}
// Phiên đóng: xóa nội dung để người dùng máy tiếp theo không thấy hay nghe. Riêng màn báo nguy hiểm được giữ lại.
function onState(state) {
  if (state !== "closed") return;
  epoch++; ackedSeq = 0;
  draft = emptyDraft(); textFor = ""; changing = busy = sent = false;
  if (danger && danger.value !== "safe" && page === "danger") danger.state = "alone";
  else { stopVoice(); danger = null; page = "event"; }
  toast("Phiên trình báo đã kết thúc.");
  render();
}
function leave() {
  stopVoice();
  var home = "/?camera=browser";
  try { home = sessionStorage.getItem("dcv_home") || home; if (!inRoom()) sessionStorage.setItem("dcv_area", "police"); } catch (e) { /* bỏ qua */ }
  location.href = inRoom() ? "/patient/?area=police" : home;
}

// ---------- đọc thành tiếng (giọng trên máy chủ) ----------
var audio = null, voiceTurn = 0;
function stopVoice() { voiceTurn++; if (audio) { audio.pause(); audio = null; } }
function say(text) {
  stopVoice();
  var turn = voiceTurn;
  return fetch("/v1/voice/offline", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" },
                                      body: JSON.stringify({ text: text.slice(0, 800) }) })
    .then(function (r) { if (!r.ok) throw new Error("voice"); return r.blob(); })
    .then(function (blob) {
      if (turn !== voiceTurn) return null;
      var url = URL.createObjectURL(blob);
      audio = new Audio(url);
      audio.onended = function () { URL.revokeObjectURL(url); };
      return audio.play();
    }).catch(function () { if (turn === voiceTurn) toast("Chưa phát được tiếng. Hãy đưa màn hình cho người đối diện đọc."); });
}

// ---------- báo nguy hiểm: không tự gọi 113; chỉ nói "đã báo" khi máy chủ đã nhận ----------
function raise(value) {
  var say_ = value === "now" ? DANGER_NOW : value === "safe" ? "Tôi đã an toàn." : find(DANGERS, value)[3];
  var my = epoch, mine = danger = { value: value, text: say_, state: inRoom() ? "sending" : "alone" };
  page = "danger"; render(); say(say_);
  if (mine.state === "alone") return;
  setTimeout(function () { if (danger === mine && mine.state === "sending") { mine.state = "failed"; render(); } }, 4000);
  client.send("danger", { value: value }).then(function (seq) { if (my === epoch) { mine.seq = seq; mine.state = "sent"; } },
    function () { mine.state = inRoom() ? "failed" : "alone"; })
    .then(function () {
      if (danger !== mine || my !== epoch) return;
      markSeen();
      if (value === "safe" && mine.state === "sent") { danger = null; leave(); return; }
      render();
    });
}

// ---------- gửi trình báo ----------
function submit() {
  if (busy) return;
  var text = sentence(draft), l = labels(draft);
  if (!inRoom()) { page = "show"; render(); say(text); return; }
  var my = epoch;
  busy = true; render();
  client.send("report", { event: l.event, items: l.items, place: l.place, time: l.time, text: text }).then(function () {
    if (my !== epoch) return;
    busy = false; sent = true; page = "show"; render(); say(text);
  }, function () { if (my !== epoch) return; busy = false; render(); toast("Chưa gửi được cho cán bộ. Hãy thử lại."); });
}

// ---------- màn hình ----------
var STEPS = [["event", "Sự việc"], ["items", "Đồ bị mất"], ["where", "Ở đâu, khi nào"], ["review", "Xác nhận"]];
// Mỗi nút có một biểu tượng (DCV-105, icons.css); nút đi tới thì mũi tên ở cuối.
var ICONS = { next: "arrow-right", back: "arrow-left", leave: "arrow-left", "text-cancel": "arrow-left", submit: "send", review: "pencil", say: "volume-2",
              "say-danger": "volume-2", safe: "shield-check", "text-save": "check", danger: "siren", "text-event": "keyboard",
              "change-event": "pencil", "change-items": "pencil", "change-where": "pencil" };
function button(text, action, cls, off) {
  var icon = text === "Xong" ? "check" : action === "leave" && cls ? "messages-square" : ICONS[action];
  return '<button type="button" class="' + (cls || "btn") + '" data-do="' + action + '" data-ic="' + icon + '"' + (icon === "arrow-right" ? " data-ic-end" : "") + (off ? " disabled" : "") + ">" + text + "</button>";
}
function steps(now) {
  var l = labels(draft), done = [l.event, l.items, [l.place, l.time].filter(Boolean).join(", ")];
  return '<ol class="steps">' + STEPS.map(function (s, i) {
    return '<li class="' + (i < now ? "ok" : i === now ? "on" : "") + '"' + (i === now ? ' aria-current="step"' : "") + ">" + (i + 1) + ". " + s[1]
      + "<b>" + (i < now && done[i] ? "✓ " + esc(done[i]) : "") + "</b></li>";
  }).join("") + "</ol>";
}
function clip(id) { return '<img src="/web/clip_' + id + '.webp" alt="">'; }
function card(kind, x, on) {
  return '<button type="button" class="card" data-' + kind + '="' + x[0] + '" aria-pressed="' + on + '">' + clip(x[0]) + "<strong>" + x[1] + "</strong>"
    + (kind === "event" ? "<span>" + x[2] + "</span>" : "") + "</button>";
}
function other(kind, title, note, value) {
  return '<button type="button" class="card other" data-do="text-' + kind + '" data-ic="keyboard" aria-pressed="' + !!value + '"><strong>' + (value ? esc(value) : title) + "</strong><span>" + note + "</span></button>";
}
function chips(kind, list, now) {
  return '<div class="chips">' + list.map(function (x) {
    return '<button type="button" data-ic="' + x[2] + '" data-' + kind + '="' + x[0] + '" aria-pressed="' + (now === x[0]) + '">' + x[1] + "</button>";
  }).join("") + "</div>";
}
function dock(back, next) { return '<div class="dock">' + back + next + "</div>"; }
var RED = button("Tôi đang gặp nguy hiểm. Cần giúp ngay", "danger", "danger-button");
var screens = {
  event: function () {
    return steps(0) + "<h1>Chuyện gì đã xảy ra?</h1><div class=\"grid two\">" + EVENTS.map(function (x) { return card("event", x, draft.event === x[0]); }).join("") + "</div>"
      + RED + button(draft.event === "text" ? "✓ " + esc(draft.eventText) : "Chuyện khác", "text-event", "wide")
      + dock(button("Quay lại", "leave"), button(changing ? "Xong" : "Tiếp tục", "next", "btn p", !draft.event));
  },
  items: function () {
    var n = draft.items.length + (draft.itemText ? 1 : 0);
    return steps(1) + "<div><h1>Bạn mất đồ gì?</h1><p class=\"sub\">Chọn được nhiều món.</p></div><div class=\"grid\">"
      + ITEMS.map(function (x) { return card("item", x, draft.items.indexOf(x[0]) >= 0); }).join("") + other("item", "Đồ khác", "Gõ chữ", draft.itemText) + "</div>"
      + dock(button("Quay lại", "back"), button(changing ? "Xong" : "Tiếp tục" + (n ? " (" + n + " món)" : ""), "next", "btn p", !n));
  },
  where: function () {
    return steps(2) + "<h1>Mất ở đâu?</h1><div class=\"grid four\">" + PLACES.map(function (x) { return card("place", x, draft.place === x[0]); }).join("")
      + other("place", "Nơi khác", "Gõ chữ", draft.place === "text" ? draft.placeText : "") + "</div>"
      + "<h2>Mất ngày nào?</h2>" + chips("day", DAYS, draft.day) + "<h2>Lúc nào trong ngày?</h2>" + chips("part", PARTS, draft.part)
      + dock(button("Quay lại", "back"), button("Xem lại", "next", "btn p", !draft.place && !draft.day));
  },
  text: function () {
    var q = { event: "Chuyện gì đã xảy ra?", item: "Bạn mất đồ gì?", place: "Mất ở đâu?" }[textFor];
    return "<h1><label for=\"report-input\">" + q + '</label></h1><textarea id="report-input" maxlength="' + (textFor === "event" ? 200 : 60) + '" placeholder="Gõ chữ ở đây…">' + esc(draft[textFor + "Text"]) + "</textarea>"
      + dock(button("Quay lại", "text-cancel"), button("Xong", "text-save", "btn p"));
  },
  review: function () {
    var l = labels(draft);
    function row(img, name, value, target) {
      return "<li>" + (img ? clip(img) : '<svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="34"/><path d="M50 30v20l13 9"/></svg>')
        + "<p><small>" + name + "</small>" + esc(value || "Chưa chọn") + "</p>" + button("Đổi", "change-" + target) + "</li>";
    }
    return steps(3) + '<h1>Đây có đúng ý bạn không?</h1><p class="say">' + esc(sentence(draft)) + '</p><ul class="rows">'
      + row(draft.event !== "text" && draft.event, "Sự việc", l.event, "event") + row(draft.items[0], "Đồ bị mất", l.items, "items")
      + row(draft.place !== "text" && draft.place, "Nơi mất", l.place, "where") + row("", "Thời gian", l.time, "where") + "</ul>"
      + dock(button("Quay lại", "back"), button(busy ? "Đang gửi…" : inRoom() ? "Đúng, gửi cho cán bộ" : "Đúng, cho cán bộ xem", "submit", "btn p", busy));
  },
  show: function () {
    return '<h1>' + (sent ? "✓ Đã gửi cho cán bộ" : "Đưa màn hình này cho cán bộ") + '</h1><p class="say big">' + esc(sentence(draft)) + "</p>"
      + dock(button("Sửa lại", "review"), button("Đọc lại", "say") + button(inRoom() ? "Về phiên trình báo" : "Xong", "leave", "btn p"));
  },
  danger: function () {
    var s = danger.state, title = { sending: "Đang báo cho cán bộ…", sent: "Đã báo cho cán bộ", seen: "Cán bộ đã nhận", failed: "Chưa báo được cho cán bộ", alone: "Đưa màn hình này cho người bên cạnh" }[s];
    var note = s === "sent" ? "Màn hình của cán bộ đang hiện cảnh báo đỏ." : s === "seen" ? "Cán bộ đã thấy lời báo của bạn."
      : s === "failed" ? "Máy đang thử lại. Hãy nhờ người bên cạnh giúp ngay." : s === "alone" ? "Máy này chưa vào phiên với cán bộ nên chưa gửi được cho ai." : "";
    return '<div class="alarm"><div class="ring"><svg viewBox="0 0 100 96" aria-hidden="true"><path class="tri" d="M50 8L96 88H4Z"/><path class="bang" d="M50 36v24M50 73v1"/></svg></div>'
      + '<h1 role="alert">' + title + "</h1>" + (note ? '<p class="sub">' + note + "</p>" : "") + '<p class="alarm-say">' + esc(danger.text) + "</p></div>"
      + '<div class="grid two">' + DANGERS.map(function (x) {
          return '<button type="button" class="card" data-danger="' + x[0] + '" aria-pressed="' + (danger.value === x[0]) + '">' + clip(x[1]) + "<strong>" + x[2] + "</strong></button>"; }).join("") + "</div>"
      + '<p class="sub centre">Máy không tự gọi 113. Nếu không có cán bộ, hãy nhờ người bên cạnh gọi giúp.</p>'
      + dock(button("Tôi đã an toàn", "safe"), button(inRoom() ? "Về phiên trình báo" : "Đọc lại", inRoom() ? "leave" : "say-danger", "btn p"));
  }
};
function render() {
  var home = document.getElementById("report-home");
  home.dataset.ic = inRoom() ? "messages-square" : "house";
  home.textContent = inRoom() ? "Về phiên" : "Trang chủ";
  var top = app.dataset.page === page ? app.scrollTop : 0;
  app.dataset.page = page;
  app.innerHTML = screens[page]();
  app.scrollTop = top;
}
function go(next) { page = next; render(); (app.querySelector("textarea") || app).focus(); }
var ORDER = ["event", "items", "where", "review"];
var ACTIONS = {
  leave: leave,
  next: function () { if (changing) { changing = false; go("review"); } else go(ORDER[ORDER.indexOf(page) + 1]); },
  back: function () { if (changing) { changing = false; go("review"); } else go(ORDER[ORDER.indexOf(page) - 1]); },
  review: function () { sent = false; go("review"); },
  submit: submit,
  say: function () { say(sentence(draft)); },
  danger: function () { raise("now"); },
  safe: function () { if (inRoom()) raise("safe"); else { danger = null; leave(); } },
  "say-danger": function () { say(danger.text); },
  "text-cancel": function () { go({ event: "event", item: "items", place: "where" }[textFor]); },
  "text-save": function () {
    var value = document.getElementById("report-input").value.replace(/\s+/g, " ").trim(), key = textFor;
    draft[key + "Text"] = value;
    if (key !== "item") draft[key] = value ? "text" : draft[key] === "text" ? "" : draft[key];
    ACTIONS["text-cancel"]();
  }
};
app.addEventListener("click", function (e) {
  var b = e.target.closest("button");
  if (!b || b.disabled) return;
  var d = b.dataset;
  if (d.event) { draft.event = d.event; render(); return; }
  if (d.item) { var i = draft.items.indexOf(d.item); if (i < 0) draft.items.push(d.item); else draft.items.splice(i, 1); render(); return; }
  if (d.place) { draft.place = draft.place === d.place ? "" : d.place; render(); return; }
  if (d.day) { draft.day = draft.day === d.day ? "" : d.day; render(); return; }
  if (d.part) { draft.part = draft.part === d.part ? "" : d.part; render(); return; }
  if (d.danger) { raise(d.danger); return; }
  if (/^text-(event|item|place)$/.test(d.do)) { textFor = d.do.slice(5); go("text"); return; }
  if (/^change-/.test(d.do)) { changing = true; go(d.do.slice(7)); return; }
  if (ACTIONS[d.do]) ACTIONS[d.do]();
});
document.getElementById("report-home").addEventListener("click", leave);
window.addEventListener("pagehide", stopVoice);
window.addEventListener("pageshow", function (e) { if (e.persisted) location.reload(); });
client.resume();
if (location.hash === "#danger") { history.replaceState(null, "", location.pathname); raise("now"); }
else render();
})(typeof window === "undefined" ? globalThis : window);
