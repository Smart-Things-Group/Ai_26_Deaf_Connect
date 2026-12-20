// Màn Chữ -> Ký hiệu và lối vào Mô tả triệu chứng. Chỉ bật khi server chạy với --extras (/web/features.json).
// Câu không ký trọn được thì không ký: hiện câu chữ lớn, tô từ chưa có ký hiệu và nói lý do.
(function () {
"use strict";
function $(id) { return document.getElementById(id); }
var pages = window.DeafConnectPages;
if (!pages) return;
var SAMPLES = ["Tôi là bác sĩ, tôi giúp đỡ", "Khó thở, nguy hiểm, cần cấp cứu", "Chảy máu, nguy hiểm, gọi điện cấp cứu",
  "Đau bụng, nôn ói và tiêu chảy, cần gọi điện cho bác sĩ", "Ho, sổ mũi và mệt mỏi, bác sĩ giúp đỡ"];
var player = null, loading = null, turn = 0, backTo = "home", open = false, slow = false;

function loadPlayer() {
  if (loading) return loading;
  note("Đang tải nhân vật 3D…");
  loading = import("/web/signs.js").then(function (module) {
    return module.createSignPlayer($("avatar-canvas"), { onSign: highlight, onEnd: controls });
  }).then(function (created) {
    player = created;
    player.setSpeed(slow ? 0.5 : 1);
    note("");
    return player;
  }, function (error) {
    loading = null;   // lần bấm sau thử tải lại
    note("Máy này chưa hiện được nhân vật 3D. Câu chữ vẫn xem được; bấm Ký để thử lại.");
    throw error;
  });
  return loading;
}
function note(text) { $("avatar-loading").textContent = text; $("avatar-loading").hidden = !text; }
function highlight(index) {
  Array.prototype.forEach.call($("avatar-signs").children, function (item, i) {
    if (i === index) item.setAttribute("aria-current", "true"); else item.removeAttribute("aria-current");
  });
}
function controls() {
  var button = $("avatar-play"), has = !!(player && player.duration);
  button.disabled = !has;
  button.textContent = !has || player.playing ? "Tạm dừng" : player.ended ? "Ký lại" : "Ký tiếp";
}
function clear() {
  turn += 1;
  $("avatar-sentence").textContent = ""; $("avatar-signs").textContent = "";
  $("avatar-problem").hidden = true;
  if (player) player.reset();
  controls();
}
// Tô từ chưa ký được ngay trong câu, để người nhập biết cần đổi chữ nào.
function showSentence(text, word) {
  var host = $("avatar-sentence"), at = -1;
  host.textContent = "";
  text = text.normalize("NFC");
  if (word) {
    var lower = text.toLocaleLowerCase("vi"), letter = /[\p{L}\p{N}]/u;
    for (at = lower.indexOf(word); at >= 0; at = lower.indexOf(word, at + 1)) {
      if (!letter.test(word) || (!letter.test(lower[at - 1] || " ") && !letter.test(lower[at + word.length] || " "))) break;
    }
  }
  if (at < 0) { host.textContent = text; return; }
  var mark = document.createElement("mark");
  mark.textContent = text.slice(at, at + word.length);
  host.append(text.slice(0, at), mark, text.slice(at + word.length));
}
function problem(text) { $("avatar-problem").textContent = text; $("avatar-problem").hidden = false; }

async function sign(text) {
  text = text.trim();
  if (!text) { $("avatar-text").focus(); return; }
  clear();
  var mine = turn;
  showSentence(text);
  try {
    var ready = loadPlayer();
    ready.catch(function () {});
    var response = await fetch("/v1/signs/gloss", { method: "POST", body: JSON.stringify({ text: text }),
      headers: { "Content-Type": "application/json", "X-Requested-With": "DeafConnect" } });
    if (!response.ok) throw new Error("http_" + response.status);
    var result = await response.json();
    if (mine !== turn) return;
    if (result.status !== "ok") {
      showSentence(text, result.word);
      problem(result.reason + " Câu này không được ký để tránh sai nghĩa; hãy đổi câu hoặc cho xem chữ.");
      return;
    }
    result.signs.forEach(function (item) {
      var row = document.createElement("li"); row.textContent = item.meaning; $("avatar-signs").appendChild(row);
    });
    await ready;
    if (mine !== turn || !open) return;
    player.play(result.signs.map(function (item) { return item.code; }));
    controls();
  } catch (error) {
    if (mine !== turn) return;
    if (player) problem("Chưa kết nối được máy chủ. Câu chữ vẫn hiển thị; hãy thử lại.");
  }
}
function show(from, text) {
  backTo = from; open = true;
  pages.stopMic();
  pages.show("avatar");
  clear();
  $("avatar-text").value = text || "";
  if (text) sign(text); else loadPlayer().catch(function () {});
}

window.SignAvatar = { leave: function () { open = false; clear(); } };
$("avatar-back").addEventListener("click", function () { pages.show(backTo); });
$("avatar-form").addEventListener("submit", function (event) { event.preventDefault(); $("avatar-text").blur(); sign($("avatar-text").value); });
$("avatar-text").addEventListener("keydown", function (event) {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("avatar-text").blur(); sign($("avatar-text").value); }
});
$("avatar-play").addEventListener("click", function () {
  if (!player) return;
  if (player.playing) player.pause(); else if (player.ended) player.replay(); else player.resume();
  controls();
});
$("avatar-slow").addEventListener("click", function () {
  slow = !slow;
  $("avatar-slow").setAttribute("aria-pressed", String(slow));
  if (player) player.setSpeed(slow ? 0.5 : 1);
});
document.addEventListener("visibilitychange", function () { if (document.hidden && player && player.playing) { player.pause(); controls(); } });
SAMPLES.forEach(function (text) {
  var button = document.createElement("button"); button.type = "button"; button.textContent = text;
  button.addEventListener("click", function () { $("avatar-text").value = text; sign(text); });
  $("avatar-samples").appendChild(button);
});
$("home-avatar").addEventListener("click", function () { show("home", ""); });
$("show-signs").addEventListener("click", function () { show("conversation", pages.latestText().slice(0, 300)); });
// Giữ ?camera=… và #token=… để quay về đúng chế độ của máy này.
$("home-symptoms").addEventListener("click", function () {
  try { sessionStorage.setItem("dcv_returning", "1"); } catch (e) { /* bị chặn lưu: hội thoại đang mở sẽ vào Lịch sử */ }
  location.href = "/web/symptom.html" + location.search + location.hash;
});

fetch("/web/features.json", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : {}; }).then(function (features) {
  if (!features.extras) return;
  $("home-extras").hidden = false;
  $("show-signs").hidden = false;
}).catch(function () {});
})();
